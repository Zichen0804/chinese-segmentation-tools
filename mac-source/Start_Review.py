"""Start the source distribution using an independently installed Python 3.10."""
from pathlib import Path
import os
import runpy
import sys

if sys.version_info[:2] != (3, 10):
    raise SystemExit("Open this program with python3.10 (including Tk).")

app = Path(__file__).resolve().with_name("app")
os.environ["CHINESE_REVIEW_SOURCE_PYTHON"] = sys.executable
sys.path.insert(0, str(app))
runpy.run_path(str(app / "review_window.py"), run_name="__main__")
