"""Neon, non-activating screen arrows for a local test chessboard."""
import ctypes
from ctypes import wintypes
import math
import sys
import time
import tkinter as tk

import chess
from core import cell_for_square, GRADES


def tint(color, fraction, toward=(0, 0, 0)):
    rgb = tuple(int(color[i:i+2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(v*fraction + t*(1-fraction)):02x}" for v, t in zip(rgb, toward))


def paint_arrow(canvas, move, w, h, flipped, color="#63dec0"):
    r1, c1 = cell_for_square(move.from_square, flipped)
    r2, c2 = cell_for_square(move.to_square, flipped)
    x1, y1 = (c1+.5)*w/8, (r1+.5)*h/8
    x2, y2 = (c2+.5)*w/8, (r2+.5)*h/8
    cell = min(w, h)/8
    dx, dy = x2-x1, y2-y1
    length = math.hypot(dx, dy)
    ux, uy = dx/length, dy/length
    px, py = -uy, ux
    head = min(cell*.40, length*.43)
    neck = (x2-ux*head, y2-uy*head)
    triangle = (x2, y2, neck[0]+px*head*.65, neck[1]+py*head*.65,
                neck[0]-px*head*.65, neck[1]-py*head*.65)
    for width, fill in ((cell*.25, "#071b22"), (cell*.19, tint(color, .35)),
                        (cell*.13, color), (cell*.035, tint(color, .2, (255, 255, 255)))):
        canvas.create_line(x1, y1, neck[0]+ux*3, neck[1]+uy*3,
                           fill=fill, width=max(2, width), capstyle="round", tags="arrow")
    canvas.create_polygon(*triangle, fill=color, outline="#071b22", width=3, tags="arrow")
    # A fine inner bevel makes the arrowhead legible over either square colour.
    inner = (x2-ux*head*.15, y2-uy*head*.15,
             neck[0]+px*head*.36, neck[1]+py*head*.36,
             neck[0]-px*head*.36, neck[1]-py*head*.36)
    canvas.create_polygon(*inner, fill=tint(color, .45, (255, 255, 255)), outline="", tags="arrow")
    radius = cell*.075
    canvas.create_oval(x1-radius, y1-radius, x1+radius, y1+radius,
                       fill=color, outline="#eafffa", width=2, tags="arrow")
    return x2, y2, cell


def native_position(window, x, y, w, h, click_through=False):
    """Use physical desktop coordinates, including monitors left of the primary."""
    if sys.platform != "win32":
        return
    u = ctypes.windll.user32
    u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u.GetAncestor.restype = wintypes.HWND
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    hwnd = u.GetAncestor(window.winfo_id(), 2)
    if click_through:
        style = u.GetWindowLongPtrW(hwnd, -20)
        u.SetWindowLongPtrW(hwnd, -20, style | 0x80000 | 0x20 | 0x08000000 | 0x80)
        # Keep the overlay independent of minimising the control panel.
        u.SetWindowLongPtrW(hwnd, -8, 0)
    u.SetWindowPos(hwnd, wintypes.HWND(-1), x, y, w, h, 0x0010 | 0x0040)


def set_capture_visibility(window, visible):
    """Standard Windows display-affinity setting for this app's own windows."""
    if sys.platform != "win32":
        return bool(visible)
    if not visible and sys.getwindowsversion().build < 19041:
        return False
    u = ctypes.windll.user32
    u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u.GetAncestor.restype = wintypes.HWND
    u.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    u.SetWindowDisplayAffinity.restype = wintypes.BOOL
    hwnd = u.GetAncestor(window.winfo_id(), 2)
    return bool(u.SetWindowDisplayAffinity(hwnd, 0 if visible else 0x11))


class ScreenArrow:
    def __init__(self, root):
        self.root, self.win = root, None
        self.key = None
        self.visible = False
        self.target = None
        self.timer = None
        self.quality = "Best"
        self.capture_visible = False
        self.affinity_applied = None

    def hide(self, clear=False):
        self.visible = False
        if self.win:
            self.win.withdraw()
        if clear:
            self.key = self.target = None

    def needs_restore(self):
        # Windows can unmap an owned overlay when the panel is minimised.
        # Keep its drawing, but don't let a stale visibility flag suppress it.
        if self.visible and self.win and not self.win.winfo_viewable():
            self.visible = False
        return not self.visible

    def show(self, region, move, flipped, color="#63dec0", board=None, my_color=chess.WHITE, markers=False):
        if sys.platform != "win32":
            return
        if self.win is None:
            self.win = tk.Toplevel(self.root)
            self.win.withdraw()
            self.win.title("Silent Chess overlay")
            self.win.overrideredirect(True)
            self.win.configure(bg="#ff00ff")
            self.win.attributes("-transparentcolor", "#ff00ff")
            self.win.attributes("-topmost", True)
            self.cv = tk.Canvas(self.win, bg="#ff00ff", highlightthickness=0)
            self.cv.pack(fill="both", expand=True)
        x1, y1, x2, y2 = region
        w, h = x2-x1, y2-y1
        key = region, str(move), flipped, color, board.board_fen() if board and markers else None, my_color, self.quality
        if key == self.key and not self.needs_restore():
            return
        if key != self.key:
            self.key = key
            self.win.geometry(f"{w}x{h}{x1:+d}{y1:+d}")
            self.cv.delete("all")
            self.target = None
            if markers and board:
                for sq, piece in board.piece_map().items():
                    row, col = cell_for_square(sq, flipped)
                    x, y = (col+.18)*w/8, (row+.81)*h/8
                    fill = color if piece.color == my_color else "#d5dbe5"
                    self.cv.create_rectangle(x-8, y-10, x+9, y+9, fill="#132029", outline=fill)
                    self.cv.create_text(x, y, text=piece.symbol().upper(), fill=fill,
                                         font=("Segoe UI", max(9, round(w/95)), "bold"))
            if move:
                self.target = paint_arrow(self.cv, move, w, h, flipped, color)
                self.ring = self.cv.create_oval(0, 0, 0, 0, outline=color, width=3)
                x, y, cell = self.target
                symbol, grade_color = GRADES.get(self.quality, GRADES["Best"])
                radius = max(10, cell*.14)
                bx, by = x+cell*.25, y-cell*.25
                self.cv.create_oval(bx-radius-2, by-radius-2, bx+radius+2, by+radius+2,
                                    fill="#101316", outline="#101316")
                self.cv.create_oval(bx-radius, by-radius, bx+radius, by+radius,
                                    fill=grade_color, outline="")
                self.cv.create_text(bx, by, text=symbol, fill="#102027",
                                    font=("Segoe UI", max(10,round(cell*.16)),"bold"))
        # Apply before the first visible frame, and again if Tk remaps its HWND.
        self.affinity_applied = self.capture_visible if set_capture_visibility(self.win, self.capture_visible) else None
        self.win.deiconify()
        self.win.update_idletasks()
        native_position(self.win, x1, y1, w, h, click_through=True)
        # Reapply after mapping: Tk can change its native wrapper while a
        # window is withdrawn between captures or games.
        self.affinity_applied = self.capture_visible if set_capture_visibility(self.win, self.capture_visible) else None
        self.visible = True
        if self.timer is None:
            self.animate()

    def share_visibility_changed(self, visible):
        self.capture_visible = bool(visible)
        if self.win:
            okay = set_capture_visibility(self.win, self.capture_visible)
            self.affinity_applied = self.capture_visible if okay else None
            return okay
        return True

    def animate(self):
        self.timer = None
        if self.visible and self.target and self.win:
            x, y, cell = self.target
            radius = cell*(.20 + .035*math.sin(time.monotonic()*4.2))
            self.cv.coords(self.ring, x-radius, y-radius, x+radius, y+radius)
        if self.visible and self.target and self.win and self.win.winfo_exists():
            self.timer = self.root.after(70, self.animate)
