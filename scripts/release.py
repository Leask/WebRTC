import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from verify_archives import validateArchives

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY", "Leask/WebRTC")
INITIAL_WEBRTC_MILESTONE = os.environ.get("INITIAL_WEBRTC_MILESTONE")
VERSION_RE = re.compile(r"^(\d+)\.\d+\.\d+$")


@dataclass
class NextReleaseResult:
    version: int
    releaseDate: datetime
    branch: str


@dataclass
class BuildMetadata:
    filename: str
    checksum: str
    commit: str
    branch: str
    dsym: str


def githubHeaders():
    headers = {"accept": "application/vnd.github.v3+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    return headers


def milestoneFromVersion(value):
    if not value:
        return None

    match = VERSION_RE.match(value.strip())
    if not match:
        return None

    return int(match.group(1))


def localMetadataMilestones():
    milestones = []

    try:
        with open("WebRTC.json", "r") as f:
            for version in json.loads(f.read()).keys():
                milestone = milestoneFromVersion(version)
                if milestone:
                    milestones.append(milestone)
    except (FileNotFoundError, json.JSONDecodeError, OSError) as e:
        print(f"Warning: failed to read WebRTC.json: {e}")

    for filename in ["Package.swift", "WebRTC-lib.podspec"]:
        try:
            with open(filename, "r") as f:
                for match in re.finditer(r"/download/([0-9]+\.[0-9]+\.[0-9]+)/", f.read()):
                    milestone = milestoneFromVersion(match.group(1))
                    if milestone:
                        milestones.append(milestone)
        except OSError as e:
            print(f"Warning: failed to read {filename}: {e}")

    try:
        tags = subprocess.check_output(["git", "tag", "--list"], text=True)
        for tag in tags.splitlines():
            milestone = milestoneFromVersion(tag)
            if milestone:
                milestones.append(milestone)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"Warning: failed to read git tags: {e}")

    return milestones


def currentMilestoneFromMetadata():
    milestones = localMetadataMilestones()
    if milestones:
        milestone = max(milestones)
        print(f"Latest local metadata release: version {milestone}")
        return milestone

    if INITIAL_WEBRTC_MILESTONE:
        try:
            milestone = int(INITIAL_WEBRTC_MILESTONE)
            print(f"Latest release fallback: version {milestone}")
            return milestone
        except ValueError:
            print(
                "Warning: INITIAL_WEBRTC_MILESTONE must be an integer, "
                f"got {INITIAL_WEBRTC_MILESTONE}"
            )

    print("❌ No GitHub releases or local metadata versions were found")
    raise SystemExit(os.EX_SOFTWARE)


def get(url, **kwargs):
    # Only retry safe reads. A failed write may already have succeeded.
    retry = Retry(
        total=2,
        backoff_factor=1,
        allowed_methods={"GET"},
        status_forcelist=(429, 500, 502, 503, 504),
    )
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        response = session.get(url, timeout=(10, 30), **kwargs)
        response.raise_for_status()
        return response


def githubReleases():
    releases = []
    page = 1
    while True:
        batch = repoGet("releases", per_page=100, page=page)
        if not isinstance(batch, list):
            raise ValueError("Invalid GitHub release list")
        releases.extend(batch)
        if len(batch) < 100:
            return releases
        page += 1


def currentMilestoneFromGitHubReleases(releases):
    publishedReleases = [
        release for release in releases if not release.get("draft") and release.get("published_at")
    ]
    releaseVersions = [
        milestoneFromVersion(release.get("tag_name", "")) for release in publishedReleases
    ]
    releaseVersions = [version for version in releaseVersions if version]

    if not releaseVersions:
        print(
            f"Warning: no published GitHub releases found for {GITHUB_REPO}; "
            "using repository metadata instead"
        )
        return currentMilestoneFromMetadata()

    latestReleaseVersion = max(releaseVersions)
    latestRelease = next(
        release
        for release in publishedReleases
        if milestoneFromVersion(release.get("tag_name", "")) == latestReleaseVersion
    )
    latestReleaseDate = datetime.fromisoformat(latestRelease["published_at"].replace("Z", ""))
    print(f"Latest release: version {latestReleaseVersion}, date: {latestReleaseDate}")
    return latestReleaseVersion


def getNextRelease(releases):
    latest = currentMilestoneFromGitHubReleases(releases)
    dashboard = "https://chromiumdash.appspot.com/"
    milestones = get(dashboard + "fetch_milestones").json()
    stable = max(int(m["milestone"]) for m in milestones if m.get("schedule_phase") == "stable")
    if stable <= latest:
        print(f"Stable M{stable} is already covered by the published releases.")
        return None
    version = stable
    if stable > latest + 1:
        print(f"Skipping ahead to current stable M{stable}")
    schedule = get(dashboard + "fetch_milestone_schedule", params={"mstone": version}).json()[
        "mstones"
    ]
    entry = next(m for m in schedule if int(m["mstone"]) == version)
    date = datetime.fromisoformat(entry["stable_date"].replace("Z", "+00:00"))
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    item = next(m for m in milestones if int(m["milestone"]) == version)
    branch = item.get("webrtc_branch")
    print(f"Candidate M{version}, stable date {date.isoformat()}")
    return NextReleaseResult(version, date, f"branch-heads/{branch}")


def isReleaseAvailable(release):
    return datetime.now(timezone.utc) >= release.releaseDate + timedelta(days=1)


def buildWebRTC(branch):
    env = dict(
        os.environ, BRANCH=branch, IOS="true", MACOS="true", MAC_CATALYST="true", VISIONOS="true"
    )
    for key in ("GITHUB_TOKEN", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH"):
        env.pop(key, None)
    return subprocess.run(["sh", "scripts/build.sh"], env=env).returncode == 0


def getBuildMetadata(outputDir):
    with open(f"{outputDir}/metadata.json", "r") as f:
        jsonData = json.loads(f.read())
        return BuildMetadata(
            filename=jsonData["file"],
            checksum=jsonData["checksum"],
            commit=jsonData["commit"],
            branch=jsonData["branch"],
            dsym=jsonData["dsym"],
        )


def createReleaseDraft(release, buildMetadata, revision):
    tag_name = f"{release.version}.0.0"
    body = f"Release notes: https://webrtc.googlesource.com/src.git/+log/refs/{buildMetadata.branch}/\n"
    body += f"WebRTC Branch: [{buildMetadata.branch}](https://chromium.googlesource.com/external/webrtc/+log/{buildMetadata.branch})\n"
    body += f"WebRTC Commit: `{buildMetadata.commit}`\n"
    body += f"SHA 256 checksum: `{buildMetadata.checksum}`"

    fields = {
        "name": f"M{release.version}",
        "tag_name": tag_name,
        "draft": True,
        "target_commitish": revision,
        "body": body,
    }

    # Never replace a draft or a published release on a scheduled retry.
    if any(r["tag_name"] == tag_name for r in githubReleases()):
        raise RuntimeError(f"Release {tag_name} appeared during the build. Nothing overwritten.")

    response = requests.post(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases",
        json=fields,
        headers=githubHeaders(),
        timeout=(10, 60),
    )
    if response.status_code == requests.codes.created:
        draft = response.json()
        if (
            not draft["draft"]
            or draft["tag_name"] != tag_name
            or draft["target_commitish"] != revision
        ):
            raise RuntimeError("Draft creation returned unexpected release")
        return draft

    print(f"❌ Failed creating release draft: {response.status_code} {response.text}")
    return {}


def uploadReleaseAsset(release, assetLocalPath, assetName):
    # GitHub rejects duplicate asset names. Do not delete the existing asset.
    url = release["upload_url"].replace("{?name,label}", "")
    size = os.stat(assetLocalPath).st_size
    params = {"name": assetName}
    headers = githubHeaders()
    headers["Content-Length"] = str(size)
    headers["Content-Type"] = "Application/zip"
    with open(assetLocalPath, "rb") as fileToUpload:
        response = requests.post(
            url,
            params=params,
            data=fileToUpload,
            headers=headers,
            timeout=(10, 600),
        )
    success = response.status_code == requests.codes.created
    if success:
        asset = response.json()
        with open(assetLocalPath, "rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if (
            asset["state"] != "uploaded"
            or asset["name"] != assetName
            or asset["size"] != size
            or asset.get("digest") != f"sha256:{digest}"
        ):
            raise RuntimeError(f"Asset verification failed: {assetName}")
    if not success:
        print(
            f"❌ Failed uploading release asset {assetName}: {response.status_code} {response.text}"
        )
    return success


def createPullRequest(release, head):
    owner = GITHUB_REPO.split("/")[0]
    body = {
        "title": f"Release M{release.version}",
        "head": head,
        "base": "latest",
        "body": f"Updated files for release M{release.version}.",
    }
    response = requests.post(
        f"https://api.github.com/repos/{GITHUB_REPO}/pulls",
        json=body,
        headers=githubHeaders(),
        timeout=(10, 60),
    )
    success = response.status_code == requests.codes.created
    if success:
        return True

    existingPr = pullRequestForBranch(f"{owner}:{head}")
    if existingPr and existingPr["head"]["sha"] == remoteBranchHead(head):
        print(f"Warning: release pull request already exists: {existingPr['html_url']}")
        return True

    print(f"❌ Failed creating pull request: {response.status_code} {response.text}")
    return False


def pullRequestForBranch(head):
    prs = repoGet("pulls", state="open", head=head, base="latest")
    if len(prs) > 1:
        raise ValueError(f"Ambiguous PR for {head}")
    return prs[0] if prs else None


def runGit(args):
    if args[0] != "push":
        subprocess.run(["git", *args], check=True)
        return
    # checkout credentials are disabled. Only this specific push needs write access.
    origin = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True).strip()
    expected = f"https://github.com/{GITHUB_REPO}"
    if origin not in (expected, expected + ".git"):
        raise RuntimeError("Unexpected release repository")
    auth = base64.b64encode(f"x-access-token:{GITHUB_TOKEN}".encode()).decode()
    env = dict(
        os.environ,
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
        GIT_CONFIG_VALUE_0=f"AUTHORIZATION: basic {auth}",
    )
    subprocess.run(["git", *args], env=env, check=True)


def remoteBranchHead(branch):
    result = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--heads", "origin", branch],
        text=True,
        capture_output=True,
        check=False,
    )

    if result.returncode == 2:
        return None

    if result.returncode != 0:
        print(f"❌ Failed checking remote branch {branch}: {result.stderr.strip()}")
        raise SystemExit(os.EX_SOFTWARE)

    refs = result.stdout.strip().splitlines()
    if not refs:
        return None

    return refs[0].split()[0]


def pushReleaseBranch(branch):
    # Even a concurrently created branch must not be replaced.
    ref = f"refs/heads/{branch}"
    runGit(["push", f"--force-with-lease={ref}:", "origin", f"{branch}:{ref}"])


def commitReleaseMetadata(version):
    runGit(["add", "Package.swift", "WebRTC-lib.podspec", "README.md", "WebRTC.json"])
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        raise RuntimeError(f"No release metadata changes for M{version}")

    runGit(["commit", "-m", f"Updated files for release M{version}"])


def configureGitAuthor():
    runGit(["config", "user.name", "github-actions[bot]"])
    runGit(["config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])


def checkoutReleaseBranch(branch):
    runGit(["checkout", "-b", branch])


def replaceInFile(filename, replacements):
    with open(filename, "r") as f:
        content = f.read()

    for pattern, replacement in replacements:
        content, count = re.subn(pattern, replacement, content)
        if count != 1:
            raise ValueError(f"Expected one match in {filename}, found {count}")

    with open(filename, "w") as f:
        f.write(content)


def upstreamCommit(branch):
    """Gitiles refs use a JSON response with an XSSI prefix."""
    data = get(f"https://webrtc.googlesource.com/src/+refs/{branch}?format=JSON").text
    commit = json.loads(data.removeprefix(")]}'\n"))[f"refs/{branch}"]["value"]
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Invalid WebRTC branch revision")
    return commit


def repoGet(path, **params):
    return get(
        f"https://api.github.com/repos/{GITHUB_REPO}/{path}",
        headers=githubHeaders(),
        params=params,
    ).json()


def validateDraft(draft, release, commit, ref):
    version = release.version
    tag = f"{version}.0.0"
    framework = f"WebRTC-M{version}.xcframework.zip"
    required = {framework, f"WebRTC-M{version}-dSYM.zip"}
    assets = draft["assets"]
    if len(assets) != 2 or {a["name"] for a in assets} != required:
        raise ValueError(f"Unexpected draft assets for {tag}. Inspect before rebuilding.")
    for asset in assets:
        if (
            asset["state"] != "uploaded"
            or asset["size"] <= 0
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", asset.get("digest") or "")
        ):
            raise ValueError(f"Unverified draft asset {asset['name']}")
    sha = next(a["digest"][7:] for a in assets if a["name"] == framework)
    body = draft["body"] or ""
    if (
        f"WebRTC Branch: [{release.branch}]" not in body
        or f"WebRTC Commit: `{commit}`" not in body
        or f"SHA 256 checksum: `{sha}`" not in body
    ):
        raise ValueError(f"Draft {tag} has different source or checksums. Review it first.")

    # Read the file at the PR head, never execute code from the release branch.
    manifest = repoGet("contents/Package.swift", ref=ref)
    swift = base64.b64decode(manifest["content"]).decode()
    url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{framework}"
    if f'url: "{url}"' not in swift or f'checksum: "{sha}"' not in swift:
        raise ValueError(f"Package.swift does not match the draft for {tag}")


def releasePlan():
    """Return one immutable build identity, or None if no Mac is needed."""
    releases = githubReleases()
    release = getNextRelease(releases)
    if release is None or not isReleaseAvailable(release):
        print("The next milestone is not due yet.")
        return None

    if not re.fullmatch(r"branch-heads/[0-9]+", release.branch):
        raise ValueError("Missing or invalid WebRTC branch")
    version = release.version
    tag = f"{version}.0.0"
    branch = f"release-M{version}"
    matching = [r for r in releases if r["tag_name"] == tag]
    if len(matching) > 1:
        raise ValueError(f"Ambiguous release {tag}")
    if matching and not matching[0]["draft"]:
        print(f"{tag} is already published.")
        return None

    owner = GITHUB_REPO.split("/")[0]
    prs = repoGet("pulls", state="all", head=f"{owner}:{branch}", base="latest")
    if not isinstance(prs, list) or len(prs) > 1:
        raise ValueError(f"Ambiguous pull request history for {branch}")
    if prs and prs[0]["state"] == "closed" and not prs[0]["merged_at"]:
        print(f"PR #{prs[0]['number']} was closed. Skipping automatic recreation.")
        return None
    if bool(matching) != bool(prs):
        raise ValueError(f"Unpaired draft or PR for {tag}. Check release permissions and state.")

    commit = upstreamCommit(release.branch)
    if matching:
        pr = prs[0]
        if (
            pr["head"]["repo"]["full_name"].lower() != GITHUB_REPO.lower()
            or pr["head"]["ref"] != branch
        ):
            raise ValueError(f"Unexpected PR head for {branch}")
        ref = pr["head"]["sha"] if pr["state"] == "open" else "latest"
        validateDraft(matching[0], release, commit, ref)
        print(f"Verified existing draft {tag} and PR #{pr['number']} at {commit}. No build needed.")
        return None

    if os.environ.get("GITHUB_SHA"):
        if repoGet("git/ref/heads/latest")["object"]["sha"] != os.environ["GITHUB_SHA"]:
            raise RuntimeError("latest moved since checkout; wait for the next check")
    refs = repoGet("git/matching-refs/heads/" + branch)
    if any(r["ref"] == f"refs/heads/{branch}" for r in refs):
        raise ValueError(f"An existing release branch needs review: {branch}")
    tags = repoGet("git/matching-refs/tags/" + tag)
    if any(r["ref"] == f"refs/tags/{tag}" for r in tags):
        raise ValueError(f"An existing tag needs review: {tag}")
    return release, commit


def buildKey(release, commit):
    return f"{release.version}:{release.branch}:{commit}"


def planOrBuild(preflight):
    plan = releasePlan()
    key = buildKey(*plan) if plan else ""
    if preflight:
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                print(f"target={key}", file=output)
        print(f"Build target: {key or 'none'}")
        return None
    if not plan:
        return None
    if os.environ.get("EXPECTED_TARGET", key) != key:
        raise RuntimeError("Release target changed after preflight. Wait for the next check.")
    return plan


def updateMetadata(nextRelease, buildMetadata):
    print("➡️ Applying code changes...")
    nextVersion = f"{nextRelease.version}.0.0"
    releaseAssetURL = (
        f"https://github.com/{GITHUB_REPO}/releases/download/"
        f"{nextVersion}/WebRTC-M{nextRelease.version}.xcframework.zip"
    )
    releaseURLPattern = (
        r"https://github\.com/[^\"']+/releases/download/"
        r"[0-9]+\.[0-9]+\.[0-9]+/WebRTC-M[0-9]+(?:\.[0-9]+)?"
        r"\.xcframework\.zip"
    )
    replaceInFile(
        "Package.swift",
        [
            (releaseURLPattern, releaseAssetURL),
            (r'checksum: "[0-9a-f]+"', f'checksum: "{buildMetadata.checksum}"'),
        ],
    )
    replaceInFile(
        "WebRTC-lib.podspec",
        [
            (releaseURLPattern, releaseAssetURL),
            (r'spec\.version\s+= "[0-9]+\.[0-9]+\.[0-9]+"', f'spec.version      = "{nextVersion}"'),
        ],
    )
    replaceInFile(
        "README.md",
        [
            (r'\.upToNextMajor\("[0-9]+\.[0-9]+\.[0-9]+', f'.upToNextMajor("{nextVersion}'),
        ],
    )

    with open("WebRTC.json") as stream:
        versions = json.load(stream)
    if nextVersion in versions:
        raise ValueError(f"Carthage already lists {nextVersion}")
    versions[nextVersion] = releaseAssetURL
    with open("WebRTC.json", "w") as stream:
        json.dump(versions, stream, indent=4, sort_keys=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    if not GITHUB_TOKEN or not os.environ.get("GITHUB_REPOSITORY"):
        parser.error("GITHUB_TOKEN and GITHUB_REPOSITORY are required")
    plan = planOrBuild(args.preflight)
    if not plan:
        return
    nextRelease, commit = plan
    releaseBranch = f"release-M{nextRelease.version}"
    if remoteBranchHead(releaseBranch):
        raise RuntimeError("Release branch already exists")

    # Build WebRTC Frameworks
    print("➡️ Building WebRTC Library...")
    buildSuccess = buildWebRTC(nextRelease.branch)
    if not buildSuccess:
        print("❌ WebRTC Build Failed")
        raise SystemExit(os.EX_SOFTWARE)

    print("✅ WebRTC build successful\n")

    # Get metadata build file - it has all the information needed about the build
    outputDir = "./out"
    buildMetadata = getBuildMetadata(outputDir)
    print(buildMetadata)
    if buildMetadata.commit != commit or buildMetadata.branch != nextRelease.branch:
        raise RuntimeError("The built source does not match preflight")
    with open(os.path.join(outputDir, buildMetadata.filename), "rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != buildMetadata.checksum:
            raise RuntimeError("Local framework checksum mismatch")
    validateArchives(
        os.path.join(outputDir, buildMetadata.filename),
        os.path.join(outputDir, buildMetadata.dsym),
    )
    # A build takes hours. The original target must still be eligible.
    if releasePlan() != plan or remoteBranchHead(releaseBranch):
        raise RuntimeError("Release state changed during build. Nothing uploaded.")

    # Create new branch with code changes
    print("➡️ Creating local branch...")
    configureGitAuthor()
    checkoutReleaseBranch(releaseBranch)

    updateMetadata(nextRelease, buildMetadata)
    nextVersion = f"{nextRelease.version}.0.0"

    # Commit and push
    print("➡️ Committing and pushing code to remote...")
    commitReleaseMetadata(nextRelease.version)
    pushReleaseBranch(releaseBranch)

    local = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if remoteBranchHead(releaseBranch) != local:
        raise RuntimeError("Release branch readback failed")

    # Create new release draft
    print("➡️ Creating new release draft...")
    githubReleaseDraft = createReleaseDraft(nextRelease, buildMetadata, local)
    if "upload_url" not in githubReleaseDraft:
        print(f"❌ Failed creating release draft: {githubReleaseDraft}")
        raise SystemExit(os.EX_SOFTWARE)

    # Upload asset to github
    print("➡️ Uploading assets to github...")
    uploadResultFramework = uploadReleaseAsset(
        githubReleaseDraft,
        os.path.join(outputDir, buildMetadata.filename),
        f"WebRTC-M{nextRelease.version}.xcframework.zip",
    )

    if not uploadResultFramework:
        raise SystemExit("Framework upload failed. Draft retained for inspection.")
    uploadResultdSYM = uploadReleaseAsset(
        githubReleaseDraft,
        os.path.join(outputDir, buildMetadata.dsym),
        f"WebRTC-M{nextRelease.version}-dSYM.zip",
    )

    if not uploadResultdSYM:
        print("❌ Failed uploading asset to github")
        raise SystemExit(os.EX_SOFTWARE)

    print(f"✅ Created draft {githubReleaseDraft['url']}")

    draft = repoGet(f"releases/{githubReleaseDraft['id']}")
    if not draft["draft"] or draft["tag_name"] != nextVersion or draft["target_commitish"] != local:
        raise RuntimeError("Release readback failed")
    validateDraft(draft, nextRelease, commit, local)

    # Create PR
    print("➡️ Creating pull request...")
    prResult = createPullRequest(nextRelease, releaseBranch)
    if not prResult:
        print("❌ Failed creating pull request in github")
        raise SystemExit(os.EX_SOFTWARE)

    pr = pullRequestForBranch(f"{GITHUB_REPO.split('/')[0]}:{releaseBranch}")
    if not pr or pr["head"]["sha"] != local:
        raise RuntimeError("PR head readback failed")
    print("✅ Done")


if __name__ == "__main__":
    main()
