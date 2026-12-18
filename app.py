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
    root.withdraw()
    def on_error(exc, value, tb):
        messagebox.showerror("Silent Chess", "".join(traceback.format_exception_only(exc, value)), parent=root)
    root.report_callback_exception = on_error
    app = ChessLab(root)
    app.enable_tray()
    app.enable_shortcuts()
    app.pool.submit(app.engine.start)
    # Let the first scan run while the engine and opening index warm up.
    app.pool.submit(opening_positions)
    root.mainloop()

if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--self-test":
        from selftest import run_to_file
        sys.exit(run_to_file(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None))
    else:
        main()
