"""Screen-only controller: continuous full-board recognition and ownership-aware arrows."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import queue
import sys
import threading
import ctypes
import time
import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog

import chess
from PIL import Image, ImageGrab

from core import AutoReader, Engine, GRADES, opening_position, rotate_placement, recognize_frame, resource, track_position
from overlay import ScreenArrow, set_capture_visibility
from detector import find_board
from screen_capture import RegionCapture


class ChessLab:
    def __init__(self, root):
        self.root = root
        root.title("Silent Chess 1.4")
        height = min(735, root.winfo_screenheight()-85)
        root.geometry(f"410x{height}+{max(0, root.winfo_screenwidth()-440)}+40")
        root.minsize(390, min(650, height))
        root.configure(fg_color="#0c0d10")
        root.iconbitmap(str(resource("icon.ico")))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.board = None
        self.region = None
        self.reading = self.sync = self.closed = False
        self.tray = None
        self.tray_enabled = False
        self.hotkey = None
        self.needs_alignment = False
        self.locked_orientation = None
        self.pending, self.stable = None, 0
        self.suggestion = None
        self.busy = self.needs_analysis = False
        self.version = 0
        self.capture_generation = 0
        self.vision_busy = False
        self.scan_failures = 0
        self.automatically_minimized = False
        self.scan_fail_started = None
        self.pending_since = None
        self.position_since = None
        self.resume_board = None
        self.hint_region = None
        self.session_id = 0
        self.seed_source = None
        self.overlap_grace_until = 0.
        self.events = []
        self.elo = tk.IntVar(value=1000)
        self.elo_label = tk.StringVar(value="1000")
        self.strongest = tk.BooleanVar(value=True)
        self.speed_mode = tk.StringVar(value="Bullet")
        self.capture_visible = tk.BooleanVar(value=False)
        self.capture_status = tk.StringVar(value="Applying Windows capture exclusion…")
        self.quality_label = tk.StringVar(value="—  Waiting")
        self.response_label = tk.StringVar(value="Waiting for a board")
        self.my_color = tk.StringVar(value="White")
        self.watch_both = tk.BooleanVar(value=True)
        self.turn_setting = tk.StringVar(value="Auto")
        self.orientation = tk.StringVar(value="Auto")
        self.first_turn = tk.StringVar(value="My turn")
        self.markers = tk.BooleanVar(value=False)
        self.auto_minimize = tk.BooleanVar(value=False)
        self.arrow_color = "#63dec0"
        self.status = tk.StringVar(value="Looking for a chessboard on your screen…")
        self.recognition = tk.StringVar(value="Waiting for a screen board")
        self.ownership = tk.StringVar(value="Your pieces: —    Opponent: —")
        self.turn_label = tk.StringVar(value="Waiting for a position")
        self.move_label = tk.StringVar(value="Looking for board…")
        self.detail = tk.StringVar(value="Arrows follow both players automatically.")
        self.eval_label = tk.StringVar(value="—")
        self.depth_label = tk.StringVar(value="—")
        self.read_quality = tk.StringVar(value="Paused")
        self.shortcut_status = tk.StringVar(value="F2 · Show / hide controls")
        self.reader = AutoReader()
        self.engine = Engine()
        self.overlay = ScreenArrow(root)
        self.capture = RegionCapture()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.vision_pool = ThreadPoolExecutor(max_workers=1)
        self.results = queue.Queue()
        self.vision_results = queue.Queue()
        from interface import build_ui
        build_ui(self)
        root.bind("<Map>", self.window_restored, add="+")
        self.capture_visibility_changed()
        self.start_read()
        root.after(70, self.poll_results)
        root.after(200, self.scan_tick)

    def enable_tray(self):
        """Keep the taskbar button until a working tray icon can reopen us."""
        if sys.platform != "win32":
            self.root.deiconify()
            return
        try:
            from desktop_tray import DesktopTray
            self.tray = DesktopTray()
            self.tray.set_watching(self.reading)
            self.tray.start()
            self.tray_deadline = time.perf_counter()+5.
            self.root.after(50, self.poll_tray)
        except Exception as exc:
            self.restore_taskbar(str(exc))

    def restore_taskbar(self, reason):
        """A tray failure must never leave the app inaccessible."""
        self.tray_enabled = False
        self.root.wm_attributes("-toolwindow", False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.hide_btn.configure(state="disabled")
        self.capture_visibility_changed()
        self.root.deiconify()
        self.status.set("Tray unavailable. The taskbar button is enabled.")
        self.log("tray_unavailable", reason=reason)
        if self.tray:
            self.tray.stop()

    def poll_tray(self):
        if self.closed:
            return
        tray = self.tray
        if tray.error or tray.stopped.is_set():
            self.restore_taskbar(tray.error or "Tray service stopped")
            return
        if not self.tray_enabled:
            if tray.ready.is_set():
                self.root.wm_attributes("-toolwindow", True)
                self.tray_enabled = True
                self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
                self.hide_btn.configure(state="normal")
                self.capture_visibility_changed()
                self.root.deiconify()
                self.log("tray_ready")
            elif time.perf_counter() > self.tray_deadline:
                self.restore_taskbar("Tray startup timed out")
                return
        try:
            while True:
                command = tray.commands.get_nowait()
                if command == "show":
                    self.show_window()
                elif command == "hide":
                    self.hide_window()
                elif command == "toggle":
                    self.toggle_read()
                elif command == "quit":
                    self.close()
                    return
        except queue.Empty:
            pass
        self.root.after(80, self.poll_tray)

    def show_window(self):
        self.overlap_grace_until = time.perf_counter()+3.
        self.capture_visibility_changed()
        self.root.deiconify()
        self.root.lift()

    def toggle_window(self):
        if self.root.state() in ("withdrawn", "iconic"):
            self.show_window()
        else:
            self.hide_window()

    def enable_shortcuts(self):
        if sys.platform != "win32":
            self.root.bind("<F2>", lambda event: self.toggle_window())
            self.shortcut_status.set("F2 · Show / hide controls while focused")
            return
        try:
            from global_hotkey import GlobalHotkey
            self.hotkey = GlobalHotkey()
            self.hotkey.start()
        except Exception as exc:
            self.shortcut_status.set("F2 unavailable · use the tray icon")
            self.log("hotkey_unavailable", reason=str(exc))

    def drain_shortcuts(self):
        if self.hotkey is None:
            return
        if self.hotkey.error:
            self.shortcut_status.set(self.hotkey.error)
        try:
            while True:
                if self.hotkey.commands.get_nowait() == "toggle_window":
                    self.toggle_window()
        except queue.Empty:
            pass

    def hide_window(self):
        if self.tray_enabled and self.tray and not self.tray.stopped.is_set():
            self.root.withdraw()
        else:
            self.root.iconify()

    def log(self, event, **fields):
        self.events.append({"time_utc": datetime.now(timezone.utc).isoformat(), "event": event, **fields})

    @property
    def color(self):
        return self.my_color.get() == "White"

    @property
    def flipped(self):
        if self.orientation.get() != "Auto":
            return self.orientation.get() == "Black at bottom"
        return self.locked_orientation if self.locked_orientation is not None else not self.color

    def set_my_color(self, value):
        self.my_color.set(value)
        self.update_position_labels()
        self.request_analysis()
        self.status.set(f"You play {value}. Arrows only appear for your pieces, on your turn.")

    def orientation_changed(self, _=None):
        self.capture_generation += 1
        self.locked_orientation = None
        self.board = None
        self.sync = False
        self.pending, self.stable = None, 0
        self.overlay.hide(clear=True)
        self.request_analysis()
        self.status.set("Board direction changed. The next stable scan loads the position.")

    def update_position_labels(self):
        if not self.board:
            self.ownership.set("Your pieces: —    Opponent: —")
            self.turn_label.set("Waiting for a position")
            return
        own = sum(p.color == self.color for p in self.board.piece_map().values())
        other = len(self.board.piece_map())-own
        self.ownership.set(f"Your {self.my_color.get().lower()} pieces: {own}    Opponent: {other}")
        if self.watch_both.get():
            self.turn_label.set("White to move" if self.board.turn else "Black to move")
        else:
            self.turn_label.set("Your turn" if self.board.turn == self.color else "Opponent's turn")
        if self.board.is_check():
            self.turn_label.set(self.turn_label.get()+" · check")
        if self.board.is_game_over():
            self.turn_label.set("Game over · "+self.board.result())

    def strength_slide(self, value):
        number = max(100, min(3000, round(float(value)/50)*50))
        self.elo.set(number)
        self.elo_label.set(str(number))

    def set_strength(self, number):
        self.scale.set(number)
        self.elo.set(number)
        self.elo_label.set(str(number))
        self.request_analysis()

    @property
    def timing(self):
        return {"Bullet":(.06,12,12), "Fast":(.16,30,18), "Deep":(.55,80,25)}.get(self.speed_mode.get(),(.06,12,12))

    def speed_changed(self, _=None):
        self.request_analysis()

    def capture_visibility_changed(self):
        visible = self.capture_visible.get()
        root_okay = set_capture_visibility(self.root, visible)
        overlay_okay = self.overlay.share_visibility_changed(visible)
        if root_okay and overlay_okay:
            self.capture_status.set("Shown on screen share" if visible else "Hidden where Windows capture exclusion is supported")
        else:
            self.capture_status.set("Windows could not apply this capture setting")

    def request_analysis(self):
        self.version += 1
        self.suggestion = None
        self.eval_label.set("—")
        self.depth_label.set("—")
        self.overlay.hide()
        self.needs_analysis = False
        self.quality_label.set("…  Analysing" if self.board else "—  Waiting")
        if not self.board:
            self.move_label.set("Looking for board…")
            self.detail.set("Keep the full chessboard visible.")
        elif self.board.is_game_over():
            self.move_label.set("Game over")
            self.detail.set(self.board.result())
        elif not self.watch_both.get() and self.board.turn != self.color:
            self.move_label.set("Opponent's turn")
            self.detail.set("Watching all pieces. Your arrow updates after their move.")
        else:
            self.move_label.set("Finding a move…")
            self.detail.set("Analysing the recognised position locally.")
            self.needs_analysis = True
            self.dispatch_analysis()

    def dispatch_analysis(self):
        if self.busy or not self.needs_analysis or self.closed:
            return
        self.busy = True
        self.needs_analysis = False
        version, board = self.version, self.board.copy(stack=True)
        elo, strongest = self.elo.get(), self.strongest.get()
        budget = self.timing[0]
        output, engine = self.results, self.engine
        def task():
            try:
                if isinstance(engine, Engine):
                    result = engine.analyse(board, elo, strongest, seconds=budget)
                else:
                    result = engine.analyse(board, elo, strongest)
                output.put((version, result, None))
            except Exception as exc:
                output.put((version, None, str(exc)))
        self.pool.submit(task)

    def poll_results(self):
        if self.closed:
            return
        try:
            self.drain_shortcuts()
            self._drain_results()
        except Exception as exc:
            if not self.closed:
                self.log("watcher_recover", reason=str(exc))
                self.enter_board_search("Recovering screen watching…")
        finally:
            if not self.closed:
                self.root.after(self.timing[2], self.poll_results)

    def _drain_results(self):
        if self.closed:
            return
        try:
            while True:
                version, result, error = self.results.get_nowait()
                self.busy = False
                if version == self.version:
                    if error:
                        self.move_label.set("Engine unavailable")
                        self.detail.set(error)
                        self.log("engine_error", error=error)
                    elif result and self.board and result["fen"] == self.board.fen():
                        self.suggestion = result
                        move = chess.Move.from_uci(result["move"])
                        self.move_label.set(self.board.san(move)+"   "+move.uci()[:2]+" → "+move.uci()[2:4])
                        self.detail.set("Engine's strongest move" if result["strongest"] else f"Simulated {result['elo']} strength")
                        quality = result.get("quality","Best")
                        icon, color = GRADES.get(quality,GRADES["Best"])
                        self.quality_label.set(f"{icon}  {quality}")
                        self.quality_chip.configure(text_color=color)
                        elapsed = round((time.perf_counter()-self.position_since)*1000) if self.position_since else result.get("analysis_ms",0)
                        self.response_label.set(f"{result.get('analysis_ms',0)} ms search · {elapsed} ms update")
                        cp = result["best_cp"]*(1 if self.board.turn else -1)
                        self.eval_label.set(f"{cp/100:+.2f}" if abs(cp)<90000 else "Mate")
                        self.depth_label.set(str(result["depth"]))
                        self.log("suggestion", **result, update_ms=elapsed)
                        self.update_arrows()
                self.dispatch_analysis()
        except queue.Empty:
            pass
        try:
            while True:
                generation, result, error = self.vision_results.get_nowait()
                self.vision_busy = False
                if generation != self.capture_generation or not self.reading:
                    continue
                try:
                    if error:
                        raise ValueError(error)
                    if result is None:
                        self.read_quality.set("Searching")
                        self.status.set("Looking for a chessboard. Keep the full board visible.")
                        continue
                    reading, box, orientation, method, detected_region = result
                    if detected_region:
                        self.region = detected_region
                        self.pending, self.stable = None, 0
                        self.log("board_found", region=detected_region)
                        self.status.set("Board found. Following both players automatically.")
                    self.needs_alignment = False
                    if box is not None:
                        x, y, _, _ = self.region
                        self.region = x+box[0], y+box[1], x+box[2], y+box[3]
                        self.log("grid_aligned", width=box[2]-box[0], height=box[3]-box[1])
                    self.locked_orientation = orientation
                    self.consume_reading(*reading)
                except Exception as exc:
                    self.report_scan_error(exc)
        except queue.Empty:
            pass

    def update_arrows(self):
        if not (self.reading and self.sync and self.region and self.board):
            self.overlay.hide()
            return
        move = None
        if self.suggestion and self.suggestion["fen"] == self.board.fen() and (self.watch_both.get() or self.board.turn == self.color):
            move = chess.Move.from_uci(self.suggestion["move"])
            # Ownership is checked on the actual piece, independently of screen orientation.
            piece = self.board.piece_at(move.from_square)
            if piece is None or piece.color != self.board.turn or move not in self.board.legal_moves:
                move = None
        if move or self.markers.get():
            self.overlay.quality = self.suggestion.get("quality","Best") if self.suggestion else "Best"
            color = self.arrow_color if self.board.turn == chess.WHITE else "#ba91ff"
            self.overlay.show(self.region, move, self.flipped, color,
                               self.board, self.color, self.markers.get())
        else:
            self.overlay.hide()

    def start_read(self):
        self.reading = True
        self.capture_generation += 1
        self.sync = False
        self.pending, self.stable = None, 0
        self.read_btn.configure(text="Pause")
        self.read_quality.set("Reading")
        self.status.set("Watching your screen. The board is found automatically.")
        self.log("reader_start", color=self.my_color.get())
        if self.tray:
            self.tray.set_watching(True)
        if self.auto_minimize.get():
            self.hide_window()

    def toggle_read(self):
        self.stop_read() if self.reading else self.start_read()

    def stop_read(self):
        self.capture_generation += 1
        self.reading = False
        self.sync = False
        self.overlay.hide(clear=True)
        self.read_quality.set("Paused")
        self.status.set("Paused · screen watching is off")
        if hasattr(self, "read_btn"):
            self.read_btn.configure(text="Resume")
        if self.tray:
            self.tray.set_watching(False)

    def overlaps_board(self):
        if not self.region or self.root.state() != "normal":
            return False
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        x1, y1, x2, y2 = self.region
        return max(x, x1)<min(x+w, x2) and max(y, y1)<min(y+h, y2)

    def initial_board(self, placement):
        if placement != chess.Board().board_fen() and self.resume_board is not None:
            try:
                b, _ = track_position(self.resume_board, placement)
                self.seed_source = "resume"
                self.resume_board = None
                return b
            except ValueError:
                pass
        opening = opening_position(placement)
        if opening is None:
            opening = opening_position(rotate_placement(placement))
            if opening is not None:
                self.correct_orientation()
                self.pending, self.stable = opening.board_fen(), 2
        if opening is not None:
            self.seed_source = "opening"
            self.resume_board = None
            self.turn_setting.set("Auto")
            return opening
        self.seed_source = "midgame"
        self.resume_board = None
        turn = self.turn_setting.get() != "Black" if self.turn_setting.get() != "Auto" else self.color
        b = chess.Board(f"{placement} {'w' if turn else 'b'} - - 0 1")
        if self.turn_setting.get()=="Auto" and not b.is_valid():
            b.turn = not b.turn
        if not b.is_valid():
            raise ValueError("Check your colour, first-turn setting, board direction, and recognised pieces.")
        return b

    def consume_reading(self, placement, confidence, uncertain):
        if placement == rotate_placement(chess.Board().board_fen()):
            self.correct_orientation()
            placement = chess.Board().board_fen()
        if uncertain:
            # Do not freeze forever on a low-confidence piece that has not moved.
            # A unique legal history can support those unchanged classifications.
            supported = False
            if self.board is not None and len(uncertain)<=4:
                try:
                    candidate, _ = track_position(self.board, placement)
                    changed = {chess.square_name(sq) for sq in chess.SQUARES
                               if self.board.piece_at(sq) != candidate.piece_at(sq)}
                    supported = not changed.intersection(uncertain)
                except ValueError:
                    pass
            if not supported and len(uncertain)<=4 and confidence>=.25:
                supported = (opening_position(placement) is not None or
                             opening_position(rotate_placement(placement)) is not None)
            if not supported:
                raise ValueError("Waiting for the pieces to settle…")
        if placement == self.pending:
            self.stable += 1
        else:
            self.pending, self.stable = placement, 1
            self.pending_since = time.perf_counter()
        if self.stable < 2:
            self.sync = False
            self.overlay.hide()
            self.recognition.set("Scanning all pieces · waiting for a settled position…")
            return
        changed = False
        if self.board is None:
            self.board = self.initial_board(placement)
            changed = True
            if self.seed_source != "resume":
                self.session_id += 1
            self.log("initial_position", fen=self.board.fen())
        elif placement == chess.Board().board_fen() and placement != self.board.board_fen():
            self.board = chess.Board()
            self.resume_board = None
            self.session_id += 1
            self.turn_setting.set("Auto")
            changed = True
            self.log("new_game_detected", fen=self.board.fen())
        else:
            try:
                b, moves = track_position(self.board, placement)
            except ValueError:
                b = opening_position(placement)
                if b is None:
                    b = opening_position(rotate_placement(placement))
                    if b is not None:
                        self.correct_orientation()
                if b is None:
                    raise
                moves = []
                self.board = b
                self.resume_board = None
                self.session_id += 1
                self.turn_setting.set("Auto")
                self.pending = b.board_fen()
                self.log("new_game_detected", fen=b.fen(), session=self.session_id)
                changed = True
            if moves:
                self.log("screen_moves", fen=self.board.fen(), moves=[m.uci() for m in moves])
                self.board = b
                changed = True
        self.sync = True
        self.scan_failures = 0
        self.scan_fail_started = None
        self.read_quality.set("Live")
        self.recognition.set(f"All 64 squares read · {self.reader.last_method}\n"+
                             ("Black at bottom" if self.flipped else "White at bottom"))
        self.update_position_labels()
        self.status.set(("White" if self.board.turn else "Black")+" to move · following the game")
        if changed:
            self.position_since = self.pending_since
            self.request_analysis()
        self.update_arrows()

    def scan_tick(self):
        if self.closed:
            return
        try:
            if self.reading and not self.vision_busy:
                if self.capture_visible.get() or getattr(self.overlay, "affinity_applied", None) is not False:
                    was_visible = self.overlay.visible
                    self.overlay.hide()
                    self.root.update_idletasks()
                    if was_visible:
                        ctypes.windll.dwmapi.DwmFlush()
                self.root.after(1, self.scan_capture)
            else:
                self.root.after(self.timing[1], self.scan_tick)
        except Exception as exc:
            if not self.closed:
                self.report_scan_error(exc)
                self.root.after(200, self.scan_tick)

    def scan_capture(self):
        if self.closed:
            return
        if self.reading:
            try:
                if self.overlaps_board():
                    if time.perf_counter()<self.overlap_grace_until:
                        self.status.set("Move this panel beside the board, or press Pause.")
                        self.root.after(180, self.scan_capture)
                        return
                    self.automatically_minimized = True
                    self.hide_window()
                    self.root.after(180, self.scan_capture)
                    return
                searching = self.region is None
                image = ImageGrab.grab(all_screens=True) if searching else self.capture.grab(self.region)
                # Restore the existing arrow immediately after capture. Matching
                # runs on a worker so its animation and the panel remain smooth.
                self.update_arrows()
                generation = self.capture_generation
                reader = self.reader
                options = dict(align=self.needs_alignment, orientation=self.orientation.get(),
                               locked=self.locked_orientation, my_color=self.color)
                hint = self.hint_region
                origin = (ctypes.windll.user32.GetSystemMetrics(76), ctypes.windll.user32.GetSystemMetrics(77))
                self.vision_busy = True
                output = self.vision_results
                def task():
                    try:
                        if searching:
                            found = find_board(image, reader, origin=origin, hint=hint)
                            result = None if found is None else (found.reading, None, found.flipped, found.method, found.box)
                        else:
                            result = recognize_frame(reader, image, **options)+(None,)
                        output.put((generation, result, None))
                    except Exception as exc:
                        output.put((generation, None, str(exc)))
                self.vision_pool.submit(task)
            except Exception as exc:
                self.report_scan_error(exc)
        self.root.after(self.timing[1] if self.region else 350, self.scan_tick)

    def report_scan_error(self, exc):
        self.sync = False
        self.pending, self.stable = None, 0
        self.overlay.hide()
        self.read_quality.set("Waiting")
        self.recognition.set(str(exc))
        self.status.set(str(exc))
        self.scan_failures += 1
        if self.scan_fail_started is None:
            self.scan_fail_started = time.perf_counter()
        self.log("scan_wait", reason=str(exc))
        if time.perf_counter()-self.scan_fail_started > 1.2:
            self.enter_board_search("Waiting for the next game. Looking for a board…")

    def correct_orientation(self):
        flipped = not self.flipped
        self.orientation.set("Auto")
        self.locked_orientation = flipped
        self.pending, self.stable = None, 0
        self.version += 1
        self.capture_generation += 1
        self.suggestion = None
        self.needs_analysis = False
        self.overlay.hide(clear=True)
        self.log("orientation_recovered", flipped=flipped)

    def enter_board_search(self, message):
        """Invalidate the old game/jobs, but keep a possible same-game resume."""
        if self.board is not None:
            self.resume_board = self.board.copy(stack=True)
        if self.region is not None:
            self.hint_region = self.region
        self.version += 1
        self.capture_generation += 1
        self.board = self.region = self.locked_orientation = None
        self.pending, self.stable = None, 0
        self.pending_since = self.position_since = None
        self.suggestion = None
        self.needs_analysis = self.sync = False
        self.scan_failures = 0
        self.scan_fail_started = None
        self.overlay.hide(clear=True)
        self.capture.close()
        self.reader.reset_frame_cache()
        self.move_label.set("Looking for the next board…")
        self.detail.set("Watching continues between games.")
        self.turn_label.set("Waiting for a game")
        self.quality_label.set("—  Waiting")
        self.response_label.set("Waiting for a board")
        self.read_quality.set("Searching")
        self.status.set(message)
        self.log("board_lost", session=self.session_id)

    def window_restored(self, event):
        if event.widget != self.root:
            return
        self.capture_visibility_changed()
        if self.automatically_minimized and self.root.state()=="normal":
            self.automatically_minimized = False
            self.overlap_grace_until = time.perf_counter()+3.
            self.status.set("Watching continues. Move the panel aside or press Pause.")

    def turn_changed(self, value):
        if self.board is not None and value != "Auto":
            self.board.turn = value == "White"
            if not self.board.is_valid():
                self.board.turn = not self.board.turn
                self.status.set("That turn does not fit the position.")
                return
            self.update_position_labels()
            self.request_analysis()

    def rescan(self):
        self.capture_generation += 1
        self.board = None
        self.sync = False
        self.pending, self.stable = None, 0
        self.needs_alignment = True
        self.request_analysis()
        self.start_read()

    def export_log(self):
        name = filedialog.asksaveasfilename(parent=self.root, title="Export research log",
            defaultextension=".jsonl", filetypes=[("JSON Lines", "*.jsonl")], initialfile="silent-chess-session.jsonl")
        if name:
            try:
                Path(name).write_text("".join(json.dumps(e)+"\n" for e in self.events), encoding="utf-8")
                self.status.set(f"Exported {len(self.events)} research events.")
            except OSError as exc:
                messagebox.showerror("Export failed", str(exc), parent=self.root)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop_read()
        if self.hotkey:
            self.hotkey.stop()
        if self.tray:
            self.tray.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.vision_pool.shutdown(wait=False, cancel_futures=True)
        self.capture.close()
        threading.Thread(target=self.engine.close, daemon=False).start()
        # Cancel timers before destroying Tcl commands, including tray polling.
        for callback in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            try:
                self.root.after_cancel(callback)
            except tk.TclError:
                pass
        self.root.destroy()
        self.read_btn = self.scale = None
        self.hide_btn = None
        self.quality_chip = self.logo = None
        # Release Tcl variables on the UI thread, even if Python later collects
        # a completed worker task from another thread.
        for name, value in list(vars(self).items()):
            if isinstance(value, tk.Variable):
                setattr(self, name, None)
        import gc
        gc.collect()
