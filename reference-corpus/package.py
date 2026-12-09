"""Repackage the published native CPython runtimes with the review application."""
import argparse
from copy import copy
from pathlib import Path
import plistlib
import stat
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()


def seal_mac_archive(archive):
    """Sign the final bundle and preserve its resource seal when recompressing it."""
    if sys.platform != "darwin":
        raise RuntimeError("Build the Mac ZIP on macOS with Apple's codesign and ditto.")
    with tempfile.TemporaryDirectory(dir=archive.parent) as temp:
        staging = Path(temp) / "payload"
        subprocess.run(["/usr/bin/ditto", "-x", "-k", archive, staging], check=True)
        app = staging / "Chinese Review.app"
        launcher = app / "Contents" / "MacOS" / "ChineseReview"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["/usr/bin/xcrun", "clang", "-arch", "arm64", "-mmacosx-version-min=12.0",
                        "-Wall", "-Werror", "-Wno-deprecated-declarations", "-fobjc-arc", "-Os",
                        "-framework", "Cocoa", "-framework", "UniformTypeIdentifiers", HERE / "mac_launcher.m", "-o", launcher], check=True)
        runtime = app / "Contents" / "Resources" / "runtime"
        # This runtime contains arm64 Mach-O executables, dylibs and extension modules.
        # Symlinks must stay symlinks. The outer signature seals the launcher and resources.
        for path in sorted(runtime.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                magic = stream.read(4)
            if magic == bytes.fromhex("cffaedfe"):
                subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", path], check=True)
                subprocess.run(["/usr/bin/codesign", "--verify", "--strict", path], check=True)
        subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", app], check=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", app], check=True)
        signed_zip = Path(temp) / "signed.zip"
        subprocess.run(["/usr/bin/ditto", "-c", "-k", "--norsrc", staging, signed_zip], check=True)
        signed_zip.replace(archive)


def build(platform, base, destination):
    mac = platform == "mac"
    name = "macOS_arm64" if mac else "Windows_x64"
    output = destination / f"Chinese_Review_{VERSION}_{name}.zip"
    old = "Chinese Voting.app/Contents/" if mac else "Chinese Review/"
    new = "Chinese Review.app/Contents/" if mac else "Chinese Review/"
    runtime = "Resources/runtime/" if mac else "runtime/"
    launcher = "Chinese Review.exe"
    code = new + ("Resources/app/" if mac else "app/")
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(base) as src, ZipFile(output, "w", compression=ZIP_DEFLATED) as out:
        def add(path, data):
            info = ZipInfo(path, (2026, 12, 7, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = ZIP_DEFLATED
            out.writestr(info, data)

        for entry in src.infolist():
            if not entry.filename.startswith(old):
                continue
            rel = entry.filename[len(old):]
            if rel.startswith(runtime) or (not mac and rel == launcher):
                z = copy(entry)
                z.filename = new + rel
                out.writestr(z, src.read(entry))
        if mac:
            info = plistlib.loads(src.read(old+"Info.plist"))
            info.update(CFBundleExecutable="ChineseReview", CFBundleName="Chinese Review",
                        CFBundleDisplayName="Chinese Review", CFBundleIdentifier="org.udiscourse.referencecorpus",
                        CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION)
            add(new+"Info.plist", plistlib.dumps(info))
        for path in sorted((HERE/"app").rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                add(code+path.relative_to(HERE/"app").as_posix(), path.read_bytes())
        docs = "" if mac else new
        for dest, path in [("Read me.txt", HERE/"Read me.txt"), ("LICENSE.txt", HERE.parent/"LICENSE"),
                           ("NOTICE.txt", HERE.parent/"NOTICE.txt")]:
            add(docs+dest, path.read_bytes())
    if mac:
        seal_mac_archive(output)
    with ZipFile(output) as check:
        assert check.testzip() is None
        for required in ("review_window.py", "landing.py", "ctb_sections/2.1.1-640.png", "opencc/config/s2hk.json"):
            check.getinfo(code+required)
        check.getinfo(new+("Resources/runtime/bin/python3.10" if mac else "runtime/python.exe"))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("mac", "windows"))
    parser.add_argument("base", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(build(args.platform, args.base, args.destination))
