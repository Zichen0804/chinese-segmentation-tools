"""Package the review code and data for an externally installed macOS Python."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

here = Path(__file__).resolve().parent
repo = here.parent
source = repo / "reference-corpus"
version = (source / "VERSION").read_text().strip()
dest = Path("dist")
dest.mkdir(exist_ok=True)
with ZipFile(dest / f"Chinese_Review_{version}_Mac_Source.zip", "w", ZIP_DEFLATED) as out:
    for folder in [source / "app", here]:
        paths = folder.rglob("*") if folder != here else [here / "Start_Review.py", here / "README.txt"]
        for path in sorted(paths):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}:
                relative = path.relative_to(source) if folder != here else Path(path.name)
                out.write(path, "Chinese_Review_Source/" + relative.as_posix())
    for name in ["LICENSE", "NOTICE.txt"]:
        out.write(repo / name, "Chinese_Review_Source/" + name)
