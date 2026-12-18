"""Persistent region-only Windows capture; avoid copying the entire desktop per frame."""
import ctypes
from ctypes import wintypes
import sys
from PIL import Image, ImageGrab


class Header(ctypes.Structure):
    _fields_ = [("size",wintypes.DWORD),("width",wintypes.LONG),("height",wintypes.LONG),
                ("planes",wintypes.WORD),("bit_count",wintypes.WORD),("compression",wintypes.DWORD),
                ("image_size",wintypes.DWORD),("xppm",wintypes.LONG),("yppm",wintypes.LONG),
                ("used",wintypes.DWORD),("important",wintypes.DWORD)]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("header",Header),("colors",wintypes.DWORD*3)]


class RegionCapture:
    def __init__(self):
        self.desktop = self.memory = self.bitmap = self.old = None
        self.size = None
        self.bits = ctypes.c_void_p()
        self.previous = None

    def grab(self, box, skip_unchanged=False):
        if sys.platform != "win32":
            return ImageGrab.grab(bbox=box)
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        u.GetDC.argtypes=[wintypes.HWND]; u.GetDC.restype=wintypes.HDC
        u.ReleaseDC.argtypes=[wintypes.HWND,wintypes.HDC]
        g.CreateCompatibleDC.argtypes=[wintypes.HDC]; g.CreateCompatibleDC.restype=wintypes.HDC
        g.CreateDIBSection.argtypes=[wintypes.HDC,ctypes.POINTER(BitmapInfo),wintypes.UINT,
                                     ctypes.POINTER(ctypes.c_void_p),wintypes.HANDLE,wintypes.DWORD]
        g.CreateDIBSection.restype=wintypes.HBITMAP
        g.SelectObject.argtypes=[wintypes.HDC,wintypes.HANDLE];g.SelectObject.restype=wintypes.HANDLE
        g.DeleteObject.argtypes=[wintypes.HANDLE];g.DeleteDC.argtypes=[wintypes.HDC]
        g.BitBlt.argtypes=[wintypes.HDC,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,
                           wintypes.HDC,ctypes.c_int,ctypes.c_int,wintypes.DWORD]
        x1,y1,x2,y2=box;w,h=x2-x1,y2-y1
        if min(w,h)<=0:
            raise ValueError("Empty capture region")
        if self.size!=(w,h):
            self.close()
            self.desktop=u.GetDC(None)
            self.memory=g.CreateCompatibleDC(self.desktop)
            info=BitmapInfo();info.header.size=ctypes.sizeof(Header)
            info.header.width=w;info.header.height=-h;info.header.planes=1;info.header.bit_count=32
            self.bitmap=g.CreateDIBSection(self.memory,ctypes.byref(info),0,ctypes.byref(self.bits),None,0)
            if not self.bitmap or not self.bits.value:
                self.close();raise OSError("Cannot allocate capture buffer")
            self.old=g.SelectObject(self.memory,self.bitmap);self.size=(w,h)
        if not g.BitBlt(self.memory,0,0,w,h,self.desktop,x1,y1,0x00CC0020 | 0x40000000):
            raise OSError("Screen capture failed")
        g.GdiFlush()
        pixels = ctypes.string_at(self.bits, w*h*4)
        return self._decode(pixels, (w, h), skip_unchanged)

    def _decode(self, pixels, size, skip_unchanged):
        # Never skip the second frame used to confirm a new position. Once
        # synchronised, avoid conversion and recognition for identical pixels.
        if skip_unchanged and pixels == self.previous:
            return None
        self.previous = pixels
        return Image.frombytes("RGB", size, pixels, "raw", "BGRX")

    def close(self):
        if sys.platform=="win32":
            u,g=ctypes.windll.user32,ctypes.windll.gdi32
            if self.old and self.memory:g.SelectObject(self.memory,self.old)
            if self.bitmap:g.DeleteObject(self.bitmap)
            if self.memory:g.DeleteDC(self.memory)
            if self.desktop:u.ReleaseDC(None,self.desktop)
        self.desktop=self.memory=self.bitmap=self.old=None
        self.size=None
        self.previous=None
