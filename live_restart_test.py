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
ctk.set_appearance_mode('dark')
root=ctk.CTk();root.withdraw();app=ChessLab(root)
app.capture_visible.set(True)
app.capture_visibility_changed()
temp=tempfile.TemporaryDirectory();app.reader=AutoReader(profile=Path(temp.name)/'pieces.npz')
u=ctypes.windll.user32;sw,sh=u.GetSystemMetrics(0),u.GetSystemMetrics(1)
fixture=tk.Toplevel(root);fixture.overrideredirect(True);fixture.attributes('-topmost',True)
fixture.geometry(f'{sw}x{sh}+0+0')
cv=tk.Canvas(fixture,width=sw,height=sh,bg='#30343b',highlightthickness=0);cv.pack()
size=min(720,sh-140);board=chess.Board();photo=None;flipped=False
records=[];stage=0;start=time.monotonic();menu_since=None;menu_cleared=False
report=Path(__file__).parent.parent/'live-restart-test.json'
sequence=['f3','e5','g4','Qh4#']

def draw(menu=False):
 global photo
 cv.delete('all')
 cv.create_text(sw/2,27,text='Silent Chess restart test — closes automatically.  Esc stops the test.',fill='#e8edf5',font=('Segoe UI',13))
 if menu:
  cv.create_text(40+size/2,70+size/2,text='Finding a new game…',fill='#cbd3df',font=('Segoe UI',24))
 else:
  photo=ImageTk.PhotoImage(render(board,size=size,flipped=flipped),master=fixture)
  cv.create_image(40,70,image=photo,anchor='nw')

def finish(ok,reason):
 report.write_text(json.dumps({'passed':ok,'reason':reason,'positions':records,'menu_old_state_cleared':menu_cleared,'last_status':app.status.get(),'events':app.events[-40:]},indent=2))
 app.close();temp.cleanup()
fixture.bind('<Escape>',lambda _:finish(False,'Test stopped'))
draw();fixture.update_idletasks();native_position(fixture,0,0,sw,sh)
u.SetWindowLongPtrW(u.GetAncestor(fixture.winfo_id(),2),-8,0)

def check():
 global stage,board,flipped,menu_since,menu_cleared
 if time.monotonic()-start>60:finish(False,'Timed out');return
 if menu_since is not None:
  if app.board is None and app.reading:menu_cleared=True
  if time.monotonic()-menu_since>2.6:
   board=chess.Board();board.push_san('d4');flipped=True;draw();menu_since=None;stage=5
  root.after(30,check);return
 matches=app.board and app.board.fen()==board.fen() and app.sync
 ready=matches and (board.is_game_over() or (app.suggestion and app.suggestion['fen']==app.board.fen() and app.overlay.visible))
 if ready:
  pixels=0
  if not board.is_game_over():
   shot=ImageGrab.grab(bbox=app.region,all_screens=True,include_layered_windows=True)
   a=np.asarray(shot,dtype=np.int16);color=np.array((99,222,192) if board.turn else (186,145,255))
   pixels=int(np.sum(np.max(abs(a-color),axis=2)<6))
   if pixels<40:root.after(20,check);return
  records.append({'stage':stage,'fen':board.fen(),'flipped':app.flipped,'arrow_pixels':pixels,'session':app.session_id,'watching':app.reading})
  if stage<4:
   board.push_san(sequence[stage]);stage+=1;draw()
  elif stage==4:
   menu_since=time.monotonic();draw(menu=True)
  elif stage==5:
   board.push_san('d5');stage=6;draw()
  elif stage==6:
   board.push_san('c4');stage=7;draw()
  elif stage==7:
   board=chess.Board();flipped=False;stage=8;draw()
  elif stage==8:
   board.push_san('Nf3');stage=9;draw()
  else:
   finish(menu_cleared and app.session_id>=3,'Followed game over, matchmaking, a flipped new game, and a rematch');return
 root.after(20,check)
root.after(250,check);root.mainloop()
