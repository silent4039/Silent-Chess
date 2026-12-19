import ctypes,json,time,tempfile
from pathlib import Path
import tkinter as tk
import customtkinter as ctk
import chess,numpy as np
from PIL import ImageTk,ImageGrab
from controller import ChessLab
from core import AutoReader
from selftest import render
from overlay import native_position

ctypes.windll.shcore.SetProcessDpiAwareness(2)
ctk.set_appearance_mode('light')
root=ctk.CTk();root.withdraw();app=ChessLab(root)
# This test counts overlay pixels in screenshots. Make the test instance
# visible to capture, then check exclusion separately below.
app.capture_visible.set(True)
app.capture_visibility_changed()
profile=Path(__file__).parent/'live-smoke-profile.npz'
app.reader=AutoReader(profile=profile)
fixture=tk.Toplevel(root);fixture.title('Chess Lab local test board');fixture.overrideredirect(True)
size=min(720,ctypes.windll.user32.GetSystemMetrics(1)-140)
fixture.geometry(f'{size}x{size}+40+70');fixture.attributes('-topmost',True)
cv=tk.Canvas(fixture,width=size,height=size,highlightthickness=0);cv.pack()
board=chess.Board();photo=None
def draw():
 global photo
 photo=ImageTk.PhotoImage(render(board,size=size),master=fixture)
 cv.delete('all');cv.create_image(0,0,image=photo,anchor='nw')
draw();fixture.update_idletasks();native_position(fixture,40,70,size,size)
u=ctypes.windll.user32;hwnd=u.GetAncestor(fixture.winfo_id(),2);u.SetWindowLongPtrW(hwnd,-8,0)
shown_times={}
real_show=app.overlay.show
def audited_show(*args,**kw):
 real_show(*args,**kw)
 if app.board and app.suggestion:
  shown_times.setdefault(app.board.fen(),time.monotonic())
app.overlay.show=audited_show
sequence=['e4','e5','Nf3','Nc6','Bc4','Nf6'];index=0;records=[];start=time.monotonic();phase=start
report=Path(__file__).parent.parent/'live-overlay-test.json'
def finish(ok,reason):
 report.write_text(json.dumps({'passed':ok,'reason':reason,'positions':records,'last_status':app.status.get(),'events':app.events[-15:]},indent=2))
 app.close()
def check():
 global index,phase
 if time.monotonic()-start>16:
  finish(False,'Timed out');return
 if app.board and app.board.board_fen()==board.board_fen() and app.suggestion and app.suggestion['fen']==app.board.fen() and app.overlay.visible:
  region=app.region
  shot=ImageGrab.grab(bbox=region,all_screens=True,include_layered_windows=True)
  a=np.asarray(shot,dtype=np.int16);color=np.array((99,222,192) if board.turn else (186,145,255))
  pixels=int(np.sum(np.max(abs(a-color),axis=2)<6))
  if pixels>40:
   records.append({'ply':index,'fen':board.fen(),'arrow_pixels':pixels,'region':region,'response_ms':round((shown_times.get(board.fen(),time.monotonic())-phase)*1000)})
   if index==0:
    shot.save(Path(__file__).parent.parent/'live-overlay-preview.png')
    no_layers=np.asarray(ImageGrab.grab(bbox=region,all_screens=True,include_layered_windows=False),dtype=np.int16)
    records[-1]['arrow_pixels_without_layered_windows']=int(np.sum(np.max(abs(no_layers-color),axis=2)<6))
    records[-1]['capture_setting_applied']=app.overlay.share_visibility_changed(False)
    ctypes.windll.dwmapi.DwmFlush()
    hidden=np.asarray(ImageGrab.grab(bbox=region,all_screens=True,include_layered_windows=True),dtype=np.int16)
    records[-1]['arrow_pixels_hidden_from_capture']=int(np.sum(np.max(abs(hidden-color),axis=2)<6))
    app.overlay.share_visibility_changed(True)
    ctypes.windll.dwmapi.DwmFlush()
   if index == len(sequence):
    app.stop_read()
    shown_times.pop(board.fen(), None)
    if app.overlay.visible or app.suggestion:
     finish(False,'Pause left a stale arrow');return
    app.start_read()
    index+=1;phase=time.monotonic();root.after(30,check);return
   if index > len(sequence):finish(True,'Arrows updated through six moves and returned after pause/resume');return
   board.push_san(sequence[index]);index+=1;phase=time.monotonic();draw()
 root.after(16,check)
root.after(250,check);root.mainloop()
