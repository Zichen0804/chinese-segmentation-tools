# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch the voting app's pinned HanLP tokenizer in one HTTPS request on macOS."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urljoin

# SHA-256 values of the three publisher archives used by CTB9 ELECTRA Small.
CHECKSUMS = {
    "ctb9_electra_small_20220215_205427.zip": "07e3117dd2eb1c10ea8979d2680f7a7065b676748c8c870f160166f2463fc7be",
    "char_table_20210602_202632.json.zip": "1576a870ee9e43056485677edf82f615e68df66fb1afc6f06964cd6ac35f52d6",
    "electra_zh_small_20210706_125427.zip": "0ba4fef7aaa3354986fe7a6865c85875e4dad6dd5b2de32f94a4c9553dc7c617",
}


def matches_archive(path, checksum):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest() == checksum


def fetch(url, target):
    subprocess.run([
        "/usr/bin/curl", "--disable", "--fail", "--location", "--silent", "--show-error",
        "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "20",
        "--speed-limit", "1", "--speed-time", "60", "--output", str(target), url,
    ], check=True)


def choose_archive(url, filename):
    # This subprocess runs separately from the voting window's Tk event loop.
    script = """
    on run argv
        activate
        set choice to button returned of (display dialog "The automatic HanLP download failed. Download the model ZIP in your browser, or choose a copy you already have." buttons {"Cancel", "Open download", "Choose ZIP…"} default button "Open download" cancel button "Cancel" with title "Chinese Voting")
        if choice is "Open download" then
            open location (item 1 of argv)
            activate
            display dialog "When the download finishes, click Choose ZIP and select the original ZIP archive." buttons {"Cancel", "Choose ZIP"} default button "Choose ZIP" cancel button "Cancel" with title "Chinese Voting"
        end if
        set selectedFile to choose file with prompt ("Select " & (item 2 of argv))
        return POSIX path of selectedFile
    end run
    """
    result = subprocess.run(["/usr/bin/osascript", "-e", script, url, filename],
                            capture_output=True, text=True)
    if result.returncode:
        reason = result.stderr.strip() or "No ZIP selected."
        raise RuntimeError(f"HanLP model selection ended. {reason}") from None
    return Path(result.stdout.rstrip("\n"))


def install_archive(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".hanlp-model-", dir=destination.parent) as stage:
        partial = Path(stage) / destination.name
        checksum = CHECKSUMS[destination.name]
        print(f"Downloading HanLP in one request: {url}", flush=True)
        try:
            fetch(url, partial)
            if not matches_archive(partial, checksum):
                raise ValueError(f"Received {partial.stat().st_size:,} bytes; model checksum mismatch.")
        except (subprocess.CalledProcessError, ValueError) as error:
            print(f"HanLP download failed ({error}). Choose the model ZIP in the Mac dialog.", flush=True)
            selected = choose_archive(url, destination.name)
            shutil.copyfile(selected, partial)
            if not matches_archive(partial, checksum):
                raise ValueError(f"The selected file does not match {destination.name}. "
                                 f"Download the original ZIP from {url} and run voting again.")
        partial.replace(destination)
        print("HanLP archive verified.", flush=True)


def prepare_model(url):
    from hanlp.utils.io_util import path_from_url, temp_lock

    urls = (url, urljoin(url, "../utils/char_table_20210602_202632.json.zip"),
           urljoin(url, "../transformers/electra_zh_small_20210706_125427.zip"))
    for resource in urls:
        destination = Path(path_from_url(resource))
        checksum = CHECKSUMS[destination.name]
        # Share the download and extraction locks with HanLP and other app instances.
        with temp_lock(resource), temp_lock(str(destination)):
            extracted = destination.with_suffix("")
            if extracted.exists():
                continue
            if destination.is_file() and matches_archive(destination, checksum):
                continue
            install_archive(resource, destination)
