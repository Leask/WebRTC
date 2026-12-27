import base64
import hashlib
import json
import os
import shutil
import subprocess
import unittest
from contextlib import chdir
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import release as r

ORIGINAL_BUILD = r.buildWebRTC


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"TMPDIR": os.environ.get("TMPDIR", "")}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.repo = "Example/WebRTC"
        self.target = r.NextReleaseResult(
            159, datetime(2026, 12, 8, tzinfo=timezone.utc), "branch-heads/8154"
        )
        self.commit = "a" * 40
        self.digest = "b" * 64
        self.name = "WebRTC-M159.xcframework.zip"
        self.url = f"https://github.com/{self.repo}/releases/download/159.0.0/{self.name}"
        self.pr = {
            "number": 17,
            "state": "open",
            "merged_at": None,
            "head": {"ref": "release-M159", "sha": "c" * 40, "repo": {"full_name": self.repo}},
        }
        self.draft = {
            "draft": True,
            "tag_name": "159.0.0",
            "body": f"WebRTC Branch: [{self.target.branch}]\n"
            f"WebRTC Commit: `{self.commit}`\nSHA 256 checksum: `{self.digest}`",
            "assets": [
                {"state": "uploaded", "size": 100, "name": name, "digest": f"sha256:{self.digest}"}
                for name in [self.name, "WebRTC-M159-dSYM.zip"]
            ],
        }
        self.api = {
            "pulls": [self.pr],
            "releases": [self.draft],
            "contents/Package.swift": {
                "content": base64.b64encode(
                    f'url: "{self.url}", checksum: "{self.digest}"'.encode()
                ).decode()
            },
            "git/matching-refs/heads/release-M159": [],
            "git/matching-refs/tags/159.0.0": [],
        }
        self.apply("GITHUB_REPO", self.repo)
        self.apply("repoGet", Mock(side_effect=lambda path, **kwargs: self.api[path]))
        self.apply("upstreamCommit", Mock(return_value=self.commit))
        self.apply("getNextRelease", Mock(return_value=self.target))
        self.apply("isReleaseAvailable", Mock(return_value=True))
        self.apply("get", Mock(side_effect=AssertionError("unexpected network read")))
        self.apply("requests", Mock())
        self.apply("buildWebRTC", Mock(side_effect=AssertionError("unexpected build")))

    def apply(self, name, value):
        p = patch.object(r, name, value)
        p.start()
        self.addCleanup(p.stop)

    def new_target(self):
        self.api.update(pulls=[], releases=[])

    def test_draft_with_matching_pr_needs_no_mac_or_writes(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "outputs")
            os.environ["GITHUB_OUTPUT"] = str(path)
            self.assertIsNone(r.planOrBuild(True))
            self.assertEqual(path.read_text(), "target=\n")
        r.repoGet.assert_called_with("contents/Package.swift", ref=self.pr["head"]["sha"])
        self.assertIsNone(r.planOrBuild(False))
        self.assertFalse(r.requests.mock_calls)

    def test_new_candidate_passes_pinned_identity(self):
        self.new_target()
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "outputs")
            os.environ["GITHUB_OUTPUT"] = str(path)
            r.planOrBuild(True)
            key = f"159:branch-heads/8154:{self.commit}"
            self.assertEqual(path.read_text(), f"target={key}\n")
            os.environ["EXPECTED_TARGET"] = key
            self.assertEqual(r.planOrBuild(False), (self.target, self.commit))
        self.assertFalse(r.requests.mock_calls)

    def test_not_due(self):
        r.isReleaseAvailable.return_value = False
        self.assertIsNone(r.releasePlan())
        r.upstreamCommit.assert_not_called()

    def test_released(self):
        self.draft["draft"] = False
        self.assertIsNone(r.releasePlan())

    def test_pr_merged_waits_for_publication(self):
        self.pr.update(state="closed", merged_at="2026-12-24")
        self.assertIsNone(r.releasePlan())
        r.repoGet.assert_called_with("contents/Package.swift", ref="latest")

    def test_human_closed_pr_is_not_reopened(self):
        self.pr.update(state="closed")
        self.assertIsNone(r.releasePlan())
        r.upstreamCommit.assert_not_called()

    def test_orphan_draft_or_pr(self):
        for key in ["pulls", "releases"]:
            with self.subTest(key=key), patch.dict(self.api, {key: []}):
                with self.assertRaises(ValueError):
                    r.releasePlan()

    def test_duplicate_draft_or_pr(self):
        for key in ["pulls", "releases"]:
            with self.subTest(key=key), patch.dict(self.api, {key: self.api[key] * 2}):
                with self.assertRaises(ValueError):
                    r.releasePlan()

    def test_missing_assets(self):
        self.draft["assets"].pop()
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_asset_integrity(self):
        for update in [
            {"digest": None},
            {"digest": "sha256:" + "f" * 64},
            {"size": 0},
            {"state": "starter"},
            {"name": "unrelated.zip"},
        ]:
            with self.subTest(update=update), patch.dict(self.draft["assets"][0], update):
                with self.assertRaises(ValueError):
                    r.releasePlan()

    def test_bad_manifest(self):
        self.api["contents/Package.swift"]["content"] = ""
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_unexpected_pr_origin(self):
        self.pr["head"]["repo"]["full_name"] = "other/fork"
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_branch_moved(self):
        r.upstreamCommit.return_value = "e" * 40
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_existing_release_branch(self):
        self.new_target()
        self.api["git/matching-refs/heads/release-M159"] = [{"ref": "refs/heads/release-M159"}]
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_existing_tag_without_release(self):
        self.new_target()
        self.api["git/matching-refs/tags/159.0.0"] = [{"ref": "refs/tags/159.0.0"}]
        with self.assertRaises(ValueError):
            r.releasePlan()

    def test_preflight_target_changed(self):
        self.new_target()
        os.environ["EXPECTED_TARGET"] = "different"
        with self.assertRaises(RuntimeError):
            r.planOrBuild(False)

    def test_base_moved(self):
        self.new_target()
        os.environ["GITHUB_SHA"] = "before"
        self.api["git/ref/heads/latest"] = {"object": {"sha": "after"}}
        with self.assertRaises(RuntimeError):
            r.releasePlan()

    def test_pagination_and_read_failure(self):
        first = [self.draft] * 100
        r.repoGet.side_effect = [first, [self.draft]]
        self.assertEqual(len(r.githubReleases()), 101)
        r.repoGet.side_effect = [first, TimeoutError()]
        with self.assertRaises(TimeoutError):
            r.releasePlan()
        self.assertFalse(r.requests.mock_calls)

    def test_colliding_draft_never_patched_or_deleted(self):
        meta = r.BuildMetadata(self.name, self.digest, self.commit, self.target.branch, "symbols")
        with self.assertRaises(RuntimeError):
            r.createReleaseDraft(self.target, meta, self.pr["head"]["sha"])
        self.assertFalse(r.requests.mock_calls)

    def test_asset_upload_checks_server_digest(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp, self.name)
            file.write_bytes(b"framework")
            r.requests.codes.created = 201
            resp = r.requests.post.return_value
            resp.status_code = 201
            asset = self.draft["assets"][0]
            asset["size"] = file.stat().st_size
            resp.json.return_value = asset
            draft = {"upload_url": "https://example.invalid/{?name,label}"}
            with self.assertRaises(RuntimeError):
                r.uploadReleaseAsset(draft, file, self.name)
            asset["digest"] = "sha256:" + hashlib.sha256(file.read_bytes()).hexdigest()
            self.assertTrue(r.uploadReleaseAsset(draft, file, self.name))
            r.requests.delete.assert_not_called()

    def test_full_staging_and_rerun(self):
        """Exercise the release flow using local Git and an in-memory GitHub."""
        self.new_target()
        self.apply("GITHUB_TOKEN", "unit-test")
        self.apply("validateArchives", Mock())
        self.apply("buildWebRTC", Mock(return_value=True))
        os.environ["GITHUB_REPOSITORY"] = self.repo
        os.environ["EXPECTED_TARGET"] = r.buildKey(self.target, self.commit)
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
        with TemporaryDirectory() as tmp, chdir(tmp), patch("sys.argv", ["release.py"]):
            os.environ["HOME"] = tmp

            def git(*args):
                return subprocess.check_output(["git", *args], text=True).strip()

            git("init", "-q", "-b", "latest")
            r.configureGitAuthor()
            root = Path(__file__).resolve().parents[1]
            for name in ["README.md", "Package.swift", "WebRTC-lib.podspec", "WebRTC.json"]:
                shutil.copyfile(root / name, name)
            versions = json.loads(Path("WebRTC.json").read_text())
            versions.pop("159.0.0", None)
            Path("WebRTC.json").write_text(json.dumps(versions))
            git("add", ".")
            git("commit", "-qm", "Initial metadata")
            git("init", "-q", "--bare", "remote")
            git("remote", "add", "origin", str(Path("remote").resolve()))
            Path("out").mkdir()
            Path("out/framework.zip").write_bytes(b"framework")
            Path("out/debug.zip").write_bytes(b"symbols")
            sha = hashlib.sha256(b"framework").hexdigest()
            Path("out/metadata.json").write_text(
                json.dumps(
                    {
                        "file": "framework.zip",
                        "dsym": "debug.zip",
                        "branch": self.target.branch,
                        "checksum": sha,
                        "commit": self.commit,
                    }
                )
            )
            self.apply(
                "pushReleaseBranch", Mock(side_effect=lambda name: git("push", "origin", name))
            )
            r.requests.codes.created = 201

            def post(url, **kwargs):
                revision = git("rev-parse", "HEAD")
                if url.endswith("/releases"):
                    data = kwargs["json"]
                    self.assertTrue(data["draft"])
                    self.assertEqual(data["target_commitish"], revision)
                    draft = dict(
                        data, id=1, assets=[], url=url, upload_url="https://example.invalid/assets"
                    )
                    self.api["releases"].append(draft)
                    self.api["releases/1"] = draft
                    self.api["contents/Package.swift"]["content"] = base64.b64encode(
                        Path("Package.swift").read_bytes()
                    ).decode()
                    result = draft
                elif url.endswith("/assets"):
                    raw = kwargs["data"].read()
                    result = dict(
                        name=kwargs["params"]["name"],
                        size=len(raw),
                        state="uploaded",
                        digest="sha256:" + hashlib.sha256(raw).hexdigest(),
                    )
                    self.api["releases/1"]["assets"].append(result)
                elif url.endswith("/pulls"):
                    self.assertEqual(kwargs["json"]["head"], "release-M159")
                    self.pr["head"]["sha"] = revision
                    self.api["pulls"].append(self.pr)
                    result = self.pr
                else:
                    self.fail(url)
                return Mock(status_code=201, **{"json.return_value": result})

            r.requests.post.side_effect = post
            r.main()
            self.assertEqual(json.loads(Path("WebRTC.json").read_text())["159.0.0"], self.url)
            self.assertIn(self.url, Path("WebRTC-lib.podspec").read_text())
            self.assertIn('.upToNextMajor("159.0.0")', Path("README.md").read_text())
            self.assertEqual(git("status", "--porcelain", "-uno"), "")
            r.main()
            self.assertEqual(r.requests.post.call_count, 4)
            r.buildWebRTC.assert_called_once()
            r.validateArchives.assert_called_once()
            r.pushReleaseBranch.assert_called_once()

    def test_build_environment(self):
        os.environ.update(GITHUB_TOKEN="secret", GITHUB_OUTPUT="output")
        with patch.object(r.subprocess, "run") as run:
            with patch.object(r, "buildWebRTC", ORIGINAL_BUILD):
                r.buildWebRTC(self.target.branch)
            env = run.call_args.kwargs["env"]
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("GITHUB_OUTPUT", env)
            self.assertEqual(env["VISIONOS"], "true")

    def test_new_branch_only(self):
        with patch.object(r, "runGit") as run:
            r.pushReleaseBranch("release-M159")
            self.assertIn("--force-with-lease=refs/heads/release-M159:", run.call_args.args[0])


class DashboardTests(unittest.TestCase):
    def test_stable_ahead_and_published_up_to_date(self):
        for published, candidate in [(154, 159), (159, 160)]:
            with self.subTest(published=published), patch.object(r, "get") as read:
                milestones = [
                    {"milestone": 159, "schedule_phase": "stable", "webrtc_branch": "8154"},
                    {"milestone": 160, "schedule_phase": "stable_cut", "webrtc_branch": "8195"},
                ]
                schedule = {
                    "mstones": [{"mstone": candidate, "stable_date": "2026-12-08T00:00:00Z"}]
                }
                read.side_effect = [
                    Mock(**{"json.return_value": v}) for v in [milestones, schedule]
                ]
                tag = {"tag_name": f"{published}.0.0", "published_at": "2026-09-01T00:00:00Z"}
                result = r.getNextRelease([tag, {"tag_name": "170.0.0", "draft": True}])
                if published == 159:
                    self.assertIsNone(result)
                    self.assertEqual(read.call_count, 1)
                    continue
                self.assertEqual(result.version, candidate)
                self.assertEqual(result.releaseDate.tzinfo, timezone.utc)

    def test_gitiles_commit(self):
        ref = "branch-heads/8154"
        with patch.object(r, "get") as read:
            read.return_value.text = ")]}'\n" + json.dumps({"refs/" + ref: {"value": "e" * 40}})
            self.assertEqual(r.upstreamCommit(ref), "e" * 40)

    def test_unavailable_date(self):
        release = r.NextReleaseResult(159, datetime.now(timezone.utc), "branch-heads/8154")
        self.assertFalse(r.isReleaseAvailable(release))
