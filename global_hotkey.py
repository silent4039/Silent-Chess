"""One Windows F2 shortcut, registered without a keyboard hook."""
import ctypes
from ctypes import wintypes
import queue
import threading


HOTKEY_ID = 0x5343
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
VK_F2 = 0x71
MOD_NOREPEAT = 0x4000


class GlobalHotkey:
    def __init__(self):
        self.commands = queue.SimpleQueue()
        self.ready = threading.Event()
        self.closing = threading.Event()
        self.registered = False
        self.error = None
        self.thread_id = None
        self.thread = threading.Thread(target=self._run, name="SilentChess-F2", daemon=True)

    def start(self):
        self.thread.start()

    def _run(self):
        user = ctypes.WinDLL("user32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user.RegisterHotKey.restype = wintypes.BOOL
        user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user.UnregisterHotKey.restype = wintypes.BOOL
        user.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user.GetMessageW.restype = wintypes.BOOL
        user.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                     wintypes.UINT, wintypes.UINT, wintypes.UINT]
        kernel.GetCurrentThreadId.restype = wintypes.DWORD
        message = wintypes.MSG()
        owns_key = False
        try:
            # Create this thread's message queue before another thread can stop it.
            user.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
            self.thread_id = kernel.GetCurrentThreadId()
            if self.closing.is_set():
                return
            owns_key = bool(user.RegisterHotKey(None, HOTKEY_ID, MOD_NOREPEAT, VK_F2))
            if not owns_key:
                code = ctypes.get_last_error()
                self.error = "F2 unavailable · use the tray icon"
                self.error_code = code
                return
            self.registered = True
            self.ready.set()
            while not self.closing.is_set():
                result = user.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result == 0:
                    break
                if result == -1:
                    raise ctypes.WinError(ctypes.get_last_error())
                if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                    self.commands.put("toggle_window")
        except Exception as exc:
            self.error = "F2 unavailable · use the tray icon"
            self.error_detail = str(exc)
        finally:
            if owns_key:
                user.UnregisterHotKey(None, HOTKEY_ID)
            self.registered = False
            self.ready.set()

    def stop(self):
        self.closing.set()
        if self.thread_id is not None and self.thread.is_alive():
            user = ctypes.WinDLL("user32", use_last_error=True)
            user.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                               wintypes.WPARAM, wintypes.LPARAM]
            user.PostThreadMessageW.restype = wintypes.BOOL
            user.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
        if self.thread.is_alive() and self.thread is not threading.current_thread():
            self.thread.join(timeout=1)
