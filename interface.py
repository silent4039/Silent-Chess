"""Windows control panel for Silent Chess."""
import tkinter as tk

import customtkinter as ctk
from PIL import Image

from core import cell_for_square, resource


BG = "#0e1116"
CARD = "#171c23"
HERO = "#18242a"
EDGE = "#2a343e"
TEXT = "#f1f5f8"
MUTED = "#a7b6c5"
ACCENT = "#70e1c4"
HOVER = "#95efd7"
INK = "#0c2825"
FONT = "Segoe UI"


def configure_window(root):
    root.title("Silent Chess")
    scale = ctk.ScalingTracker.get_window_scaling(root)
    width = 432
    height = min(742, int((root.winfo_screenheight()-96)/scale))
    x = max(0, root.winfo_screenwidth()-round(width*scale)-28)
    root.geometry(f"{width}x{height}+{x}+38")
    root.minsize(406, min(570, height))
    root.configure(fg_color=BG)


def label(parent, text="", size=13, color=TEXT, bold=False, **kw):
    return ctk.CTkLabel(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                        text_color=color, height=kw.pop("height", 20), anchor=kw.pop("anchor", "w"), **kw)


def row(parent, pad=0, gap=0):
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(fill="x", padx=pad, pady=gap)
    return frame


def switch(parent, variable, command, text=""):
    return ctk.CTkSwitch(parent, text=text, variable=variable, command=command, width=42, height=24,
                         switch_width=36, switch_height=20, progress_color=ACCENT, fg_color="#40505f",
                         button_color=TEXT, button_hover_color=HOVER, text_color=MUTED, font=(FONT, 12))


def segment(parent, choices, variable, command, width, height=32):
    return ctk.CTkSegmentedButton(
        parent, values=choices, variable=variable, command=command, width=width, height=height,
        corner_radius=9, border_width=3, fg_color=BG, selected_color="#25564f",
        selected_hover_color="#30675e", unselected_color=BG, unselected_hover_color=EDGE,
        text_color=TEXT, font=(FONT, 12, "bold"), dynamic_resizing=False)


def rule(parent, pad=15):
    tk.Frame(parent, height=1, bg=EDGE).pack(fill="x", padx=pad)


class SettingsPanel(ctk.CTkScrollableFrame):
    """Use the full panel width until settings actually need to scroll."""
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent", corner_radius=0,
                         scrollbar_button_color=EDGE, scrollbar_button_hover_color="#455968")
        self._parent_canvas.configure(yscrollcommand=self._on_scroll)

    def _on_scroll(self, first, last):
        self._scrollbar.set(first, last)
        overflow = float(first) > 0 or float(last) < 1
        if overflow and not self._scrollbar.winfo_manager():
            self._scrollbar.grid()
        elif not overflow and self._scrollbar.winfo_manager():
            self._scrollbar.grid_remove()


class BoardPreview(tk.Canvas):
    """Render the interpreted position, never a desktop capture."""
    def __init__(self, parent):
        size = round(104*ctk.ScalingTracker.get_widget_scaling(parent))
        super().__init__(parent, width=size, height=size, highlightthickness=0, bg=HERO)
        self.position = None
        self.flipped = False
        self.bind("<Configure>", lambda _: self.draw())

    def show(self, board, flipped=False):
        self.position = board.piece_map() if board is not None else None
        self.flipped = flipped
        self.draw()

    def draw(self):
        self.delete("all")
        size = min(self.winfo_width(), self.winfo_height())
        if size < 8:
            return
        waiting = self.position is None
        light, dark = ("#30474c", "#23363c") if waiting else ("#c7dfdb", "#67938d")
        cell = size/8
        for r in range(8):
            for c in range(8):
                self.create_rectangle(round(c*cell), round(r*cell), round((c+1)*cell), round((r+1)*cell),
                                      outline="", fill=dark if (r+c) % 2 else light)
        if waiting:
            for x, dx in ((1, 1), (size-2, -1)):
                for y, dy in ((1, 1), (size-2, -1)):
                    self.create_line(x+dx*cell, y, x, y, x, y+dy*cell, fill=ACCENT, width=2)
            self.create_line(0, size/2, size, size/2, width=2, fill=ACCENT)
            return
        for square, piece in self.position.items():
            r, c = cell_for_square(square, self.flipped)
            x, y = (c+.5)*cell, (r+.48)*cell
            glyph = " ♟♞♝♜♛♚"[piece.piece_type]
            font = ("Segoe UI Symbol", -round(cell*.98))
            if piece.color:
                self.create_text(x, y+1, text=glyph, font=font, fill=INK)
            self.create_text(x, y, text=glyph, font=font, fill="white" if piece.color else "#101b25")


def build_analysis(parent, app):
    card = ctk.CTkFrame(parent, fg_color=HERO, border_width=1, border_color="#2e454a", corner_radius=16)
    card.pack(fill="x")
    top = row(card, 16, (16, 14))
    app.preview = BoardPreview(top)
    app.preview.pack(side="right", anchor="ne")
    info = ctk.CTkFrame(top, fg_color="transparent")
    info.pack(side="left", fill="both", expand=True)
    status = row(info)
    dot = label(status, "●", size=12, color=ACCENT)
    dot.pack(side="left", padx=(0, 5))
    state = label(status, textvariable=app.read_quality, size=12, bold=True, color=ACCENT)
    state.pack(side="left")
    label(status, "·", color=MUTED).pack(side="left", padx=6)
    label(status, textvariable=app.turn_label, size=12, color=MUTED).pack(side="left")

    def state_changed(*_):
        current = app.read_quality.get()
        color = {"Paused": MUTED, "Waiting": "#f4c07e", "Checking": "#f4c07e"}.get(current, ACCENT)
        dot.configure(text_color=color)
        state.configure(text_color=color)

    app.read_quality.trace_add("write", state_changed)
    primary = row(info, gap=(6, 0))
    move = label(primary, textvariable=app.move_label, size=25, height=44, bold=True)
    move.pack(side="left")
    app.quality_chip = label(primary, textvariable=app.quality_label, size=13, bold=True)
    app.quality_chip.pack(side="left", padx=(12, 0))
    detail = label(info, textvariable=app.detail, size=13, color=MUTED, wraplength=215, justify="left")
    detail.pack(anchor="w", pady=(2, 0))

    def format_move(*_):
        live = app.suggestion is not None
        move.configure(font=(FONT, 35 if live else 23, "bold"))
        detail.configure(font=(FONT, 16 if live else 13), text_color=TEXT if live else MUTED)

    app.move_label.trace_add("write", format_move)
    rule(card)
    stats = row(card, 10, (10, 12))
    for i, (title, var) in enumerate((("Eval (White)", app.eval_label), ("Depth", app.depth_label),
                                     ("Search", app.search_label), ("Update", app.response_label))):
        stats.grid_columnconfigure(i, weight=1, uniform="stats")
        label(stats, title, size=11, color=MUTED, anchor="center", height=17).grid(row=0, column=i)
        label(stats, textvariable=var, size=14, bold=True, anchor="center", height=22).grid(row=1, column=i)
    label(parent, textvariable=app.status, size=12, color=MUTED, justify="left",
          wraplength=360).pack(fill="x", padx=3, pady=(7, 0))


def build_settings(body, app):
    engine = ctk.CTkFrame(body, fg_color=CARD, corner_radius=14)
    engine.pack(fill="x", pady=(0, 12))
    speed = row(engine, 15, (12, 8))
    label(speed, "Analysis speed", bold=True).pack(side="left")
    budget = label(speed, size=12, color=ACCENT)
    budget.pack(side="right")

    def update_budget(*_):
        budget.configure(text=f"{round(app.timing[0]*1000)} ms per search")

    app.speed_mode.trace_add("write", update_budget)
    update_budget()
    segment(engine, ["Bullet", "Fast", "Deep"], app.speed_mode, app.speed_changed,
            320, 36).pack(fill="x", padx=14, pady=(0, 11))
    rule(engine)
    strength = row(engine, 15, (11, 12))
    label(strength, "Use best move", bold=True).pack(side="left")
    options = ctk.CTkFrame(engine, fg_color="transparent")
    entry = ctk.CTkEntry(options, textvariable=app.elo_label, width=62, height=27, justify="center",
                         fg_color=BG, border_color=EDGE, text_color=TEXT, font=(FONT, 12))
    entry.pack(side="right")
    label(options, "Simulated Elo", size=12, color=MUTED).pack(side="left")

    def commit(_=None):
        try:
            number = max(100, min(3000, int(app.elo_label.get())))
        except ValueError:
            number = app.elo.get()
        if number != app.elo.get():
            app.set_strength(number)
        else:
            app.elo_label.set(str(number))

    entry.bind("<Return>", commit)
    entry.bind("<FocusOut>", commit)
    app.scale = ctk.CTkSlider(options, from_=100, to=3000, number_of_steps=58, width=130,
                              progress_color=ACCENT, button_color=ACCENT, button_hover_color=HOVER,
                              fg_color=EDGE, command=app.strength_slide)
    app.scale.set(app.elo.get())
    app.scale.pack(side="left", fill="x", expand=True, padx=10)
    app.scale.bind("<ButtonRelease-1>", lambda _: app.request_analysis(), add="+")

    def toggle_strength():
        if app.strongest.get():
            options.pack_forget()
        else:
            options.pack(fill="x", padx=15, pady=(0, 12))
        app.request_analysis()

    switch(strength, app.strongest, toggle_strength).pack(side="right")
    tracking = ctk.CTkFrame(body, fg_color=CARD, corner_radius=14)
    tracking.pack(fill="x")
    for title, choices, variable, command in (
            ("Side to move", ["Auto", "White", "Black"], app.turn_setting, app.turn_changed),
            ("Suggest for", ["Both", "White", "Black"], app.suggest_for, app.suggestion_side_changed)):
        setting = row(tracking, 15, 10)
        label(setting, title, bold=True).pack(side="left")
        segment(setting, choices, variable, command, 208).pack(side="right")
        rule(tracking)
    share = row(tracking, 15, (11, 12))
    switch(share, app.capture_visible, app.capture_visibility_changed).pack(side="right")
    label(share, "Show on screen share", bold=True).pack(anchor="w")
    label(share, textvariable=app.capture_status, size=11, color=MUTED, wraplength=280,
          justify="left").pack(anchor="w")


def build_ui(app):
    root = app.root
    outer = ctk.CTkFrame(root, fg_color="transparent")
    outer.pack(fill="both", expand=True, padx=20, pady=(17, 12))
    header = row(outer, gap=(0, 15))
    app.logo = ctk.CTkImage(Image.open(resource("icon.png")), size=(40, 40))
    ctk.CTkLabel(header, text="", image=app.logo, width=40).pack(side="left", padx=(0, 10))
    label(header, "Silent Chess", size=21, bold=True).pack(side="left")
    app.pinned = ctk.BooleanVar(value=False)
    switch(header, app.pinned, lambda: root.attributes("-topmost", app.pinned.get()),
           "Pin on top").pack(side="right")

    footer = ctk.CTkFrame(outer, fg_color="transparent")
    footer.pack(side="bottom", fill="x", pady=(12, 0))
    controls = row(footer)
    controls.grid_columnconfigure((0, 1, 2), weight=1, uniform="actions")
    button = dict(height=40, width=95, corner_radius=10, font=(FONT, 13, "bold"),
                  fg_color=EDGE, hover_color="#394852", text_color=TEXT)
    app.read_btn = ctk.CTkButton(controls, text="Pause", command=app.toggle_read,
                                 **{**button, "fg_color": ACCENT, "hover_color": HOVER, "text_color": INK})
    app.read_btn.grid(row=0, column=0, sticky="ew")
    ctk.CTkButton(controls, text="Rescan", command=app.rescan, **button).grid(
        row=0, column=1, sticky="ew", padx=8)
    app.hide_btn = ctk.CTkButton(controls, text="Hide to tray", command=app.hide_window,
                                 state="disabled", **button)
    app.hide_btn.grid(row=0, column=2, sticky="ew")
    shortcuts = row(footer, gap=(7, 0))
    label(shortcuts, textvariable=app.shortcut_status, color=MUTED, size=11).pack(side="left")
    label(shortcuts, "Ctrl+E · Export log", color=MUTED, size=11).pack(side="right")

    build_analysis(outer, app)
    body = SettingsPanel(outer)
    body.pack(fill="both", expand=True, pady=(13, 0))
    build_settings(body, app)
    root.bind("<Control-e>", lambda _: app.export_log())
