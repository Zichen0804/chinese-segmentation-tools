"""Fetch the original PKUSEG mixed-domain model, then load it in the portable binding."""
import hashlib
from pathlib import Path
import tempfile
from zipfile import ZipFile

from setup_runtime import data_dir, setup_lock

URL = "https://github.com/lancopku/pkuseg-python/releases/download/v0.0.16/mixed.zip"
SHA256 = "c72a6e4646916044246916c6fa69ae6f67cb8a5b06bc9ca615f1322d9d4ae8ad"


def load_mixed():
    import requests
    import spacy_pkuseg
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / ("pkuseg-mixed-" + SHA256[:12])
    with setup_lock(folder):
        if not dest.is_dir():
            print("Downloading the PKUSEG mixed-domain model…", flush=True)
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                archive = Path(temp) / "mixed.zip"
                digest = hashlib.sha256()
                with requests.get(URL, stream=True, timeout=(15, 90)) as response:
                    response.raise_for_status()
                    with archive.open("wb") as stream:
                        for block in response.iter_content(1024 * 1024):
                            digest.update(block)
                            stream.write(block)
                if digest.hexdigest() != SHA256:
                    raise ValueError("PKUSEG mixed.zip failed its SHA-256 check. Retry the download.")
                staging = Path(temp) / "mixed"
                with ZipFile(archive) as model:
                    model.extractall(staging)
                staging.rename(dest)
    return spacy_pkuseg.pkuseg(model_name=str(dest)).cut
