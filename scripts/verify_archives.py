"""Validate the Apple release archives locally before staging a GitHub draft."""

import plistlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

TARGETS = {
    "ios-arm64": {"arm64"},
    "ios-x86_64_arm64-simulator": {"arm64", "x86_64"},
    "ios-x86_64_arm64-maccatalyst": {"arm64", "x86_64"},
    "macos-x86_64_arm64": {"arm64", "x86_64"},
    "xros-arm64": {"arm64"},
    "xros-arm64-simulator": {"arm64"},
}


def uuids(path):
    output = subprocess.check_output(["xcrun", "dwarfdump", "--uuid", path], text=True)
    pairs = re.findall(r"^UUID: ([0-9A-Fa-f-]+) \((\w+)\)", output, re.M)
    if not pairs or len(pairs) != len(dict(pairs)):
        raise ValueError("Missing or duplicate Mach-O UUID")
    return dict(pairs)


def copyEntry(archive, name, path):
    # Never extract paths or symbolic links supplied by an archive.
    with archive.open(name) as src, path.open("wb") as dest:
        shutil.copyfileobj(src, dest)


def validateArchives(framework, dsym):
    root = "WebRTC.xcframework"
    with zipfile.ZipFile(framework) as binaries, zipfile.ZipFile(dsym) as symbols:
        info = plistlib.loads(binaries.read(f"{root}/Info.plist"))
        libraries = info["AvailableLibraries"]
        if (
            len(libraries) != len(TARGETS)
            or {x["LibraryIdentifier"] for x in libraries} != TARGETS.keys()
        ):
            raise ValueError("Expected six Apple framework libraries")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "WebRTC")
            for item in libraries:
                identifier = item["LibraryIdentifier"]
                prefix = f"{root}/{identifier}/WebRTC.framework"
                if f"{prefix}/Versions/A/WebRTC" in binaries.namelist():
                    prefix += "/Versions/A"
                copyEntry(binaries, f"{prefix}/WebRTC", path)
                binary = uuids(path)
                if (
                    len(binary) != len(TARGETS[identifier])
                    or set(binary.values()) != TARGETS[identifier]
                    or set(item["SupportedArchitectures"]) != TARGETS[identifier]
                ):
                    raise ValueError(f"Architecture mismatch for {identifier}")
                dwarf = f"WebRTC-{identifier}.dSYM/Contents/Resources/DWARF/WebRTC"
                copyEntry(symbols, dwarf, path)
                if binary != uuids(path):
                    raise ValueError(f"Mismatched dSYM for {identifier}")
                print(f"{identifier}: binary and dSYM UUIDs match")
