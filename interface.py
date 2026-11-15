"""Silent Chess: compact black dashboard, automatic board finding, no setup tabs."""
import customtkinter as ctk
from PIL import Image
from core import resource

BG = "#0c0d10"
CARD = "#15171c"
EDGE = "#292d35"
TEXT = "#edf1f5"
MUTED = "#858f9f"
ACCENT = "#6edbc3"


def label(parent, text="", size=12, color=TEXT, bold=False, **kw):
    return ctk.CTkLabel(parent,text=text,font=("Segoe UI",size,"bold" if bold else "normal"),
                       text_color=color,anchor="w",**kw)


def build_ui(app):
    root=app.root
    outer=ctk.CTkFrame(root,fg_color="transparent")
    outer.pack(fill="both",expand=True,padx=19,pady=(19,14))
    head=ctk.CTkFrame(outer,fg_color="transparent");head.pack(fill="x",pady=(0,16))
    app.logo=ctk.CTkImage(Image.open(resource("icon.png")),size=(42,42))
    ctk.CTkLabel(head,text="",image=app.logo,width=42).pack(side="left",padx=(0,11))
    names=ctk.CTkFrame(head,fg_color="transparent");names.pack(side="left")
    label(names,"SILENT CHESS",size=18,bold=True).pack(anchor="w")
    label(names,"Automatic board watching",size=10,color=MUTED).pack(anchor="w")
    app.pinned=ctk.BooleanVar(value=False)
    ctk.CTkSwitch(head,text="Pin",variable=app.pinned,width=55,switch_width=29,switch_height=16,
        font=("Segoe UI",10),progress_color=ACCENT,
        command=lambda:root.attributes("-topmost",app.pinned.get())).pack(side="right")
    body=ctk.CTkScrollableFrame(outer,fg_color="transparent",corner_radius=0,
        scrollbar_button_color=EDGE,scrollbar_button_hover_color="#414954")
    body.pack(fill="both",expand=True)
    move=ctk.CTkFrame(body,fg_color=CARD,corner_radius=13,border_width=1,border_color=EDGE)
    move.pack(fill="x",pady=(0,13))
    top=ctk.CTkFrame(move,fg_color="transparent");top.pack(fill="x",padx=15,pady=(12,5))
    label(top,"●",size=10,color=ACCENT).pack(side="left",padx=(0,7))
    label(top,textvariable=app.turn_label,size=11,color=MUTED).pack(side="left")
    label(move,textvariable=app.move_label,size=25,bold=True,wraplength=315).pack(fill="x",padx=15,pady=(1,3))
    grade=ctk.CTkFrame(move,fg_color="transparent");grade.pack(fill="x",padx=15,pady=(0,7))
    app.quality_chip=label(grade,textvariable=app.quality_label,size=12,color="#86c978",bold=True)
    app.quality_chip.pack(side="left")
    label(grade,"Engine estimate",size=9,color=MUTED).pack(side="right")
    label(move,textvariable=app.detail,size=10,color=MUTED,wraplength=315,justify="left").pack(fill="x",padx=15)
    label(move,textvariable=app.response_label,size=10,color=MUTED,wraplength=315).pack(fill="x",padx=15,pady=(4,12))
    label(body,"SPEED",size=10,color=MUTED,bold=True).pack(anchor="w",pady=(0,6))
    ctk.CTkSegmentedButton(body,values=["Bullet","Fast","Deep"],variable=app.speed_mode,
        command=app.speed_changed,height=32,fg_color=CARD,selected_color="#294e47",
        selected_hover_color="#38695f",unselected_color=CARD,unselected_hover_color=EDGE,
        text_color=TEXT,font=("Segoe UI",11,"bold")).pack(fill="x",pady=(0,13))
    strength=ctk.CTkFrame(body,fg_color=CARD,corner_radius=11)
    strength.pack(fill="x",pady=(0,12))
    row=ctk.CTkFrame(strength,fg_color="transparent");row.pack(fill="x",padx=12,pady=(10,5))
    label(row,"Strength",size=12,bold=True).pack(side="left")
    entry=ctk.CTkEntry(row,textvariable=app.elo_label,width=64,height=27,justify="center",
        fg_color=BG,border_color=EDGE,text_color=TEXT,font=("Segoe UI",12))
    entry.pack(side="right")
    def commit(_=None):
        try:number=max(100,min(3000,int(app.elo_label.get())))
        except ValueError:number=app.elo.get()
        app.set_strength(number)
    entry.bind("<Return>",commit);entry.bind("<FocusOut>",commit)
    app.scale=ctk.CTkSlider(strength,from_=100,to=3000,number_of_steps=58,
        progress_color=ACCENT,button_color=ACCENT,button_hover_color="#a4f0dd",fg_color=EDGE,
        command=app.strength_slide)
    app.scale.set(1000);app.scale.pack(fill="x",padx=13,pady=(2,6))
    app.scale.bind("<ButtonRelease-1>",lambda _:app.request_analysis(),add="+")
    ctk.CTkSwitch(strength,text="Use engine's best move",variable=app.strongest,
        command=app.request_analysis,progress_color=ACCENT,font=("Segoe UI",11),
        text_color=TEXT,switch_width=31,switch_height=17).pack(anchor="w",padx=12,pady=(0,4))
    label(strength,"Best move overrides simulated Elo.",size=9,color=MUTED).pack(anchor="w",padx=12,pady=(0,10))
    turn=ctk.CTkFrame(body,fg_color="transparent");turn.pack(fill="x",pady=(0,12))
    label(turn,"Turn",size=11,color=MUTED).pack(side="left",padx=(0,9))
    ctk.CTkOptionMenu(turn,variable=app.turn_setting,values=["Auto","White","Black"],command=app.turn_changed,
        width=103,height=29,fg_color=CARD,button_color=EDGE,button_hover_color="#404650",
        text_color=TEXT,dropdown_fg_color=CARD,dropdown_text_color=TEXT,font=("Segoe UI",11)).pack(side="left")
    ctk.CTkSwitch(turn,text="Both players",variable=app.watch_both,command=app.request_analysis,
        progress_color=ACCENT,text_color=TEXT,font=("Segoe UI",10),switch_width=29,switch_height=16,
        width=110).pack(side="right")
    share=ctk.CTkFrame(body,fg_color=CARD,corner_radius=11);share.pack(fill="x",pady=(0,11))
    ctk.CTkSwitch(share,text="Show on screen share",variable=app.capture_visible,
        command=app.capture_visibility_changed,progress_color=ACCENT,text_color=TEXT,
        font=("Segoe UI",11),switch_width=31,switch_height=17).pack(anchor="w",padx=12,pady=(11,3))
    label(share,textvariable=app.capture_status,size=9,color=MUTED,wraplength=310,justify="left").pack(fill="x",padx=12,pady=(0,10))
    controls=ctk.CTkFrame(outer,fg_color="transparent")
    controls.pack(fill="x",pady=(10,0))
    controls.grid_columnconfigure(0,weight=1)
    app.read_btn=ctk.CTkButton(controls,text="Pause",command=app.toggle_read,height=35,corner_radius=8,
        fg_color=ACCENT,hover_color="#9be8d5",text_color="#10241f",font=("Segoe UI",12,"bold"))
    app.read_btn.grid(row=0,column=0,sticky="ew",padx=(0,8))
    app.hide_btn=ctk.CTkButton(controls,text="Hide to tray",command=app.hide_window,height=35,width=112,
        corner_radius=8,fg_color=EDGE,hover_color="#414954",font=("Segoe UI",11),state="disabled")
    app.hide_btn.grid(row=0,column=1)
    label(outer,textvariable=app.shortcut_status,size=10,color=ACCENT).pack(fill="x",pady=(6,0))
    label(outer,"Tray icon: Show controls · Pause / Resume · Quit",size=9,color=MUTED).pack(fill="x",pady=(6,0))
    label(outer,textvariable=app.status,size=10,color=MUTED,wraplength=365,justify="left").pack(fill="x",pady=(9,0))
    root.bind("<Control-e>",lambda _:app.export_log())
