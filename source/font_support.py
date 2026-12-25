"""Load the bundled display font on macOS for this process, without installing it globally."""
from pathlib import Path
import sys
FONT_PATH=Path(__file__).resolve().parent/"fonts"/"FallTeletext.ttf"
FONT_NAME="Fall Teletext"
def register_font():
    if sys.platform != "darwin" or not FONT_PATH.is_file(): return False
    try:
        import ctypes as c
        cf=c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        ct=c.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
        cf.CFURLCreateFromFileSystemRepresentation.argtypes=[c.c_void_p,c.c_char_p,c.c_long,c.c_bool]
        cf.CFURLCreateFromFileSystemRepresentation.restype=c.c_void_p
        cf.CFRelease.argtypes=[c.c_void_p];cf.CFRelease.restype=None
        ct.CTFontManagerRegisterFontsForURL.argtypes=[c.c_void_p,c.c_uint32,c.c_void_p]
        ct.CTFontManagerRegisterFontsForURL.restype=c.c_bool
        path=str(FONT_PATH).encode("utf-8")
        url=cf.CFURLCreateFromFileSystemRepresentation(None,path,len(path),False)
        if not url:return False
        try:return bool(ct.CTFontManagerRegisterFontsForURL(url,1,None))
        finally:cf.CFRelease(url)
    except Exception:
        return False
def select_font(root):
    import tkinter.font as tf
    return FONT_NAME if FONT_NAME.casefold() in {x.casefold() for x in tf.families(root)} else "Menlo"
