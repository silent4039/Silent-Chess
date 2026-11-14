"""Silent Chess. Copyright 2026. GPL-3.0-or-later."""
import ctypes
import sys
import traceback
from tkinter import messagebox
import customtkinter as ctk
from controller import ChessLab
from core import opening_positions

def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")
    root = ctk.CTk()
    def on_error(exc, value, tb):
        messagebox.showerror("Silent Chess", "".join(traceback.format_exception_only(exc, value)), parent=root)
    root.report_callback_exception = on_error
    app = ChessLab(root)
    app.pool.submit(app.engine.start)
    app.vision_pool.submit(opening_positions)
    root.mainloop()

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        from selftest import run_to_file
        sys.exit(run_to_file(sys.argv[2]))
    else:
        main()
