"""Private configuration; never stores images."""
import hashlib, json, os, tempfile, math
from pathlib import Path
BASE=Path.home()/"Library/Application Support/VIGIE"
PREFS=BASE/"preferences-v04.json"
CAL=BASE/"calibration-v04.json"

def read(path):
    try:
        data=json.loads(path.read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".vigie-",dir=path.parent)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"w") as f:json.dump(data,f)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def camera_key(src,w,h):
    return hashlib.sha256(f"{src!r}|{w}x{h}".encode()).hexdigest()

def load_calibration(src,w,h):
    ref=read(CAL).get(camera_key(src,w,h))
    if isinstance(ref,list) and len(ref)==2 and all(type(x) in (float,int) and math.isfinite(x) for x in ref):
        floor,height=ref
        if 0 < floor <= 1 and .18 < height <= floor:
            return tuple(ref)
    return None

def save_calibration(src,w,h,ref):
    data=read(CAL)
    data[camera_key(src,w,h)]=list(ref)
    write(CAL,data)

def remove_calibration(src,w,h):
    data=read(CAL)
    data.pop(camera_key(src,w,h),None)
    write(CAL,data)
