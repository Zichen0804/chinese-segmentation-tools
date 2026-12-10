"""Prepare per-user model environments using the Python included in the app."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager

VERSION = "v1-py31017"
APP = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"


def data_dir():
    if WINDOWS:
        parent = Path(os.environ.get("LOCALAPPDATA", Path.home()/"AppData"/"Local"))
    elif sys.platform == "darwin":
        parent = Path.home()/"Library"/"Application Support"
    else:
        parent = Path.home()/".local"/"share"
    return parent/"UDiscourse Voting"/(VERSION+"-"+platform.machine().lower())


def interpreter(folder, env):
    base = folder/env
    return base/"Scripts"/"python.exe" if WINDOWS else base/"bin"/"python"


def console_python(base):
    return base/"python.exe" if WINDOWS else base/"bin"/"python3.10"


def source_python():
    if sys.platform == "darwin" and os.environ.get("CHINESE_REVIEW_SOURCE_PYTHON") == sys.executable:
        return Path(sys.executable)
    return None


def archive_runtime():
    return Path(sys.base_prefix)


@contextmanager
def setup_lock(folder):
    path = folder/"setup.lock"
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if WINDOWS:
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another app window is setting up the models. Retry after it finishes.") from exc
        yield


def run_command(args, folder, log, env=None):
    with subprocess.Popen([str(a) for a in args], cwd=folder, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            for line in proc.stdout:
                if line.strip():
                    log(line.rstrip())
        except InterruptedError:
            proc.terminate()
            proc.wait()
            raise
        code = proc.wait()
        if code:
            import signal
            reason = f"exit {code}"
            if code < 0 and os.name != "nt":
                reason = f"{signal.Signals(-code).name} ({code})"
            raise RuntimeError(f"{Path(args[0]).name}: {reason}. " + " ".join(map(str, args[1:4])))


def pip_install(python, log):
    command = [python, "-m", "pip"]
    if sys.platform == "darwin" and source_python() is None:
        # The signed release contains all wheels, including the installer itself.
        # Never fall back to a package server on the user's Mac.
        log("Installing from bundled packages without PyPI…")
        return [*command, "--isolated", "install", "--no-index", "--no-cache-dir",
                "--disable-pip-version-check", "--only-binary=:all:", "--find-links",
                APP/"wheels", "--progress-bar", "off"]
    return [*command, "install", "--progress-bar", "off"]


def prepare(folder, log, engine=".nlp"):
    folder.mkdir(parents=True, exist_ok=True)
    if engine not in (".nlp", ".lac"):
        raise ValueError(engine)
    done = folder/(engine+".ready")
    python = interpreter(folder, engine)
    if done.exists() and python.exists():
        return
    env = {**os.environ, "PYTHONIOENCODING":"utf-8", "PYTHONUTF8":"1", "PYTHONNOUSERSITE":"1",
           "PIP_DISABLE_PIP_VERSION_CHECK":"1", "PIP_NO_INPUT":"1"}
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    with setup_lock(folder):
        runtime = folder/"runtime"
        external = source_python()
        if external is None and not runtime.exists():
            log("Preparing the bundled Python for this user…")
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                stage = Path(temp)/"runtime"
                shutil.copytree(archive_runtime(), stage, symlinks=not WINDOWS)
                stage.rename(runtime)
        log("Setting up " + ("the four main tokenizers…" if engine == ".nlp" else "Baidu LAC…"))
        run_command([external or console_python(runtime), "-m", "venv", folder/engine],folder,log,env)
        pip = pip_install(python, log)
        run_command([*pip, "pip==25.1.1", "setuptools==75.8.0","wheel==0.45.1"],folder,log,env)
        if engine == ".nlp":
            intel_mac = sys.platform=="darwin" and platform.machine()=="x86_64"
            torch = "torch==2.2.2" if intel_mac else "torch==2.6.0"
            args = [torch]
            if WINDOWS or sys.platform=="linux":
                args += ["--index-url","https://download.pytorch.org/whl/cpu"]
            run_command([*pip,*args],folder,log,env)
            run_command([*pip,"--prefer-binary","--find-links",APP/"wheels","-r",APP/"models.txt"],folder,log,env)
            smoke = "import combo_seg, jieba, hanlp, thulac, xlsxwriter"
        else:
            requirements = ["numpy==1.26.4"]
            if sys.platform != "darwin":
                requirements += ["protobuf==3.20.2", "paddlepaddle==2.6.2"]
            run_command([*pip, *requirements],folder,log,env)
            run_command([*pip,"--no-deps","--no-build-isolation","--find-links",APP/"wheels","LAC==2.1.2"],folder,log,env)
            smoke = ("import sys; sys.path.insert(0, sys.argv[1]); import voting; "
                     "segment, _ = voting.load('lac'); assert ''.join(segment('北京。')) == '北京。'")
        run_command([python,"-c",smoke,APP],folder,log,env)
        done.touch()



def prepare_pkuseg(folder, log, env):
    requirements = ["numpy==1.26.4", "spacy-pkuseg==1.0.1", "requests>=2.31,<3"]
    name = ".pkuseg"
    python = interpreter(folder, name)
    marker = folder / (name + "-1.ready")
    folder.mkdir(parents=True, exist_ok=True)
    with setup_lock(folder):
        if not (marker.is_file() and python.is_file()):
            # Cache hits for the five existing voters may skip the main runtime setup.
            base = folder / "runtime"
            run_command([source_python() or console_python(base if base.is_dir() else archive_runtime()), "-m", "venv",
                         folder / name], folder, log, env)
            run_command([*pip_install(python, log), *requirements],
                        folder, log, env)
            marker.touch()
    return python
