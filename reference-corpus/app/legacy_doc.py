"""Read a legacy Word document through a local office installation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import is_zipfile

from word_input import word_lines


def libreoffice():
    for name in ("soffice.com", "soffice.exe", "soffice"):
        found = shutil.which(name)
        if found:
            return found
    for base in (Path("/Applications"), Path.home() / "Applications"):
        exe = base / "LibreOffice.app/Contents/MacOS/soffice"
        if sys.platform == "darwin" and exe.is_file():
            return str(exe)
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            exe = Path(root) / "LibreOffice" / "program" / "soffice.exe"
            if exe.is_file():
                return str(exe)


def legacy_lines(path):
    if is_zipfile(path):
        return word_lines(path)
    errors = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        target = folder / (path.stem + ".docx")
        if sys.platform == "darwin":
            try:
                subprocess.run(["/usr/bin/textutil", "-convert", "docx", "-output", str(target),
                                str(path.resolve())], check=True, capture_output=True, timeout=120)
                return word_lines(target)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                errors.append(str(exc))
        office = libreoffice()
        if office:
            try:
                subprocess.run([office, "-env:UserInstallation=" + (folder/"profile").as_uri(),
                                "--headless", "--convert-to", "docx", "--outdir", str(folder), str(path)],
                               timeout=120, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                return word_lines(target)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                errors.append(str(exc))
        if os.name == "nt":
            # Use paths as environment data so filenames are never PowerShell code.
            script = Path(__file__).with_name("convert_doc.ps1")
            try:
                result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                                         "-Command", script.read_text(encoding="utf-8")],
                                        env={**os.environ, "REVIEW_DOC_INPUT":str(path.resolve()),
                                             "REVIEW_DOC_OUTPUT":str(target)}, timeout=120,
                                        capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
                if result.returncode:
                    raise ValueError(result.stderr.decode("utf-8", "replace")[-500:])
                return word_lines(target)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                errors.append(str(exc))
    if sys.platform == "darwin":
        raise ValueError("Could not read this .doc using macOS text conversion. Save it as .docx. " +
                         " ".join(errors))
    raise ValueError("Legacy .doc needs a working local copy of Microsoft Word, LibreOffice or "
                     "COM-compatible WPS Writer. You can also save the document as .docx. "
                     + " ".join(errors))


