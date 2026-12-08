import hashlib
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time
from uuid import uuid4

asset = "Chinese_Review_1.2.1_macOS_arm64.zip"
url = "https://github.com/Zichen0804/chinese-segmentation-tools/releases/download/v1.2.1/" + asset
digest = "19aaa37fe4d49c029747405a4f9341fe5db79d83279d0ce93fe87beae60efd83"
launcher_hash = "25772d7a287568564d5f92023693289a877614308a4d65c3a0b9cb76837de4f8"
trial = os.environ["CASE"]
probe = Path(os.environ["RUNNER_TEMP"]) / "probe"
images = Path("qa-output").resolve()
images.mkdir(exist_ok=True)
pub = Path.home() / "Downloads"
stage = Path(tempfile.mkdtemp(prefix="review-first-open-", dir=Path.home()))
app = stage / "Chinese Review.app"

def cmd(*args, timeout=30, check=False):
    try:
        r = sp.run(list(map(str,args)), stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=timeout)
        print("CMD", args[0], "exit", r.returncode, r.stdout.strip(), flush=True)
        if check:
            r.check_returncode()
        return r.returncode, r.stdout
    except sp.TimeoutExpired:
        print("TIMEOUT", args[0], flush=True)
        if check: raise
        return 124, ""

def wait_file(path, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if path.exists(): return True
        time.sleep(1)
    return path.exists()

def capture(label):
    output = images / (label + ".png")
    rc, _ = cmd("screencapture","-x",output,timeout=5)
    if rc == 0 and output.exists():
        _, words = cmd(probe,"ocr",output)
        print("SCREEN_TEXT",label,repr(words[:2200]))

def quarantine(path):
    rc, val = cmd("xattr","-p","com.apple.quarantine",path)
    return val.strip() if rc == 0 else ""

cmd("sw_vers")
cmd("uname","-m")
cmd("spctl","--status")
cmd("defaults","write","com.apple.Safari","AutoOpenSafeDownloads","-bool","false")
cmd("open","-a","Safari",url)
zip_path = pub / asset
for attempt in range(5):
    if wait_file(zip_path,8): break
    cmd("screencapture","-x",images/"safari-question.png")
    cmd(probe,"allow-download",images/"safari-question.png")
via_safari = wait_file(zip_path,30) and hashlib.sha256(zip_path.read_bytes()).hexdigest() == digest
if via_safari:
    print("BROWSER: Safari downloaded the exact release archive.")
else:
    capture("safari")
    print("BROWSER: Safari archive unavailable; using exact release with a simulated Safari download attribute.")
    zip_path = stage / asset
    cmd("curl","-fsSL","--retry","3","-o",zip_path,url,check=True,timeout=75)
assert hashlib.sha256(zip_path.read_bytes()).hexdigest() == digest
zip_q = quarantine(zip_path)
if not zip_q:
    zip_q = "0083;" + format(int(time.time()),"x") + ";Safari;" + str(uuid4()).upper()
    cmd("xattr","-w","com.apple.quarantine",zip_q,zip_path,check=True)
    print("ZIP_QUARANTINE_SIMULATED")
if zip_path.parent != stage:
    dest = stage / asset
    cmd("ditto",zip_path,dest,check=True)
    zip_path = dest
cmd("open","-a","Archive Utility",zip_path)
unpacked = False
for attempt in range(25):
    found = list(stage.glob("**/Chinese Review.app/Contents/_CodeSignature/CodeResources"))
    if found:
        app = found[0].parents[2]
        unpacked = True
        break
    time.sleep(1)
time.sleep(2)
if not unpacked or not (app / "Contents/MacOS/ChineseReview").exists():
    stage = stage / "ditto-extraction"
    cmd("ditto","-x","-k",zip_path,stage,check=True)
    app = stage / "Chinese Review.app"
    print("EXTRACTION: ditto")
else:
    print("EXTRACTION: Archive Utility")
assert hashlib.sha256((app / "Contents/MacOS/ChineseReview").read_bytes()).hexdigest() == launcher_hash
cmd("codesign","--verify","--deep","--strict","--verbose=2",app,check=True)
if not quarantine(app):
    cmd("xattr","-w","com.apple.quarantine",zip_q,app,check=True)
    print("APP_QUARANTINE_SIMULATED")
if trial == "locally-approved":
    cmd("xattr","-dr","com.apple.quarantine",app,check=True)
    quarantine(app)
print("LAUNCH",trial,app)
opening = sp.Popen(["open",str(app)], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
visible = False
for i in range(3):
    time.sleep(5)
    _, state = cmd(probe,"status",app)
    capture("after-"+str(i+1))
    if "REVIEW_WINDOW_VISIBLE" in state:
        visible = True
        break
print("RESULT",trial,"review_window_visible",visible,"open_exit",opening.poll())
if opening.poll() is not None: print("OPEN_OUTPUT",opening.communicate()[0].strip())
cmd("spctl","--assess","--type","execute","--verbose=4",app)
cmd("codesign","--verify","--deep","--strict",app,check=True)
if trial == "locally-approved":
    assert visible, "The locally approved copy did not show a review window."
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    resources = app/"Contents/Resources"
    sp.run([str(resources/"runtime/bin/python3.10"),"reference-corpus/smoke.py",str(resources/"app")], check=True, env=env)
