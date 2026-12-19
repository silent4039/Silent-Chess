"""Meaningful engine, rules, and image-recognition regression checks."""
import json
from pathlib import Path
import random
import tempfile
import unittest

import chess
from PIL import Image, ImageDraw, ImageFont

from core import Engine, VisionReader, ReferenceReader, AutoReader, recognize_frame, track_position, reconcile, screen_square, resource, fit_image_board


def render(board, size=640, flipped=False, highlight=()):
    image = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(image)
    cell = size / 8
    font = ImageFont.truetype("C:/Windows/Fonts/seguisym.ttf", int(cell*.72))
    glyphs = dict(zip("KQRBNPkqrbnp", "♚♛♜♝♞♟♚♛♜♝♞♟"))
    for row in range(8):
        for col in range(8):
            sq = screen_square(row, col, flipped)
            bg = (227, 232, 216) if (row+col) % 2 == 0 else (119, 146, 140)
            if sq in highlight:
                bg = (195, 199, 107)
            d.rectangle((col*cell, row*cell, (col+1)*cell, (row+1)*cell), fill=bg)
            p = board.piece_at(sq)
            if p:
                fill = (250, 249, 238) if p.color else (25, 35, 44)
                stroke = (32, 42, 50) if p.color else (236, 239, 230)
                d.text(((col+.5)*cell, (row+.50)*cell), glyphs[p.symbol()], font=font,
                       anchor="mm", fill=fill, stroke_width=1, stroke_fill=stroke)
    return image


class Checks(unittest.TestCase):
    def test_engine_recovers_after_terminated_search(self):
        from unittest.mock import Mock, patch
        engine = Engine()
        broken = Mock()
        broken.analyse.side_effect = chess.engine.EngineTerminatedError("engine stopped")
        replacement = Mock()
        replacement.id = {"name": "Test engine"}
        replacement.analyse.return_value = [{
            "pv": [chess.Move.from_uci("e2e4")],
            "score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE),
            "depth": 8,
        }]
        with patch("chess.engine.SimpleEngine.popen_uci", side_effect=[broken, replacement]):
            try:
                with self.assertRaises(chess.engine.EngineTerminatedError):
                    engine.analyse(chess.Board(), strongest=True)
                broken.close.assert_called_once()
                self.assertIsNone(engine.engine)
                self.assertEqual(engine.analyse(chess.Board(), strongest=True)["move"], "e2e4")
            finally:
                engine.close()

    def test_arrow_retry_without_another_frame_and_bounded_failure(self):
        import customtkinter as ctk
        from controller import ChessLab
        from unittest.mock import Mock
        root = ctk.CTk()
        root.withdraw()
        app = ChessLab(root)
        app.engine = Mock()
        app.overlay = Mock()
        app.region = (0, 0, 640, 640)
        board = chess.Board()
        good = dict(move="e2e4", best_cp=30, depth=9, fen=board.fen())
        app.engine.analyse.side_effect = [None, good, RuntimeError("offline"), RuntimeError("offline")]

        def drain():
            # No new camera frames arrive on an unchanged board.
            for _ in range(2):
                app.pool.submit(lambda: None).result(timeout=3)
                app._drain_results()

        try:
            self.assertTrue(app.watch_both.get())
            for _ in range(2):
                app.consume_reading(board.board_fen(), 1., [])
            drain()
            self.assertEqual(app.suggestion, good)
            self.assertEqual(app.overlay.show.call_args.args[1], chess.Move.from_uci("e2e4"))
            self.assertEqual(app.read_quality.get(), "Live")
            app.request_analysis()
            drain()
            self.assertIsNone(app.suggestion)
            self.assertEqual(app.engine.analyse.call_count, 4)
            self.assertFalse(app.busy or app.needs_analysis)
            self.assertEqual(app.read_quality.get(), "Engine error")
            self.assertIn("Rescan", app.detail.get())
        finally:
            app.close()

    def test_elo_is_visible_and_editing_it_selects_simulated_strength(self):
        import customtkinter as ctk
        from controller import ChessLab
        from unittest.mock import Mock
        root = ctk.CTk()
        root.withdraw()
        app = ChessLab(root)
        app.request_analysis = Mock()
        try:
            self.assertTrue(app.strongest.get())
            self.assertEqual(app.scale.master.winfo_manager(), "pack")
            app.elo_label.set("1637")
            app.commit_elo(confirm=True)
            self.assertEqual(app.elo.get(), 1637)
            self.assertEqual(app.scale.get(), 1637)
            self.assertFalse(app.strongest.get())
            app.request_analysis.assert_called_once()
            app.strongest.set(True)
            app.commit_elo()
            self.assertTrue(app.strongest.get())
            app.elo_label.set("invalid")
            app.commit_elo(confirm=True)
            self.assertEqual(app.elo_label.get(), "1637")
            self.assertTrue(app.strongest.get())
            app.strength_slide(1241)
            self.assertEqual(app.elo.get(), 1250)
            self.assertFalse(app.strongest.get())
            for text, value in (("-10", 100), ("6000", 3000)):
                app.elo_label.set(text)
                app.commit_elo()
                self.assertEqual(app.elo.get(), value)
        finally:
            app.close()

    def test_small_boards_on_wide_cluttered_displays(self):
        from detector import find_board
        expected = "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR"
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"pieces.npz")
            for desktop, size, x, y in [((3840, 2160), 422, 735, 502),
                                         ((5120, 1440), 370, 2681, 34)]:
                with self.subTest(desktop=desktop):
                    screen = Image.new("RGB", desktop, "#39383c")
                    draw = ImageDraw.Draw(screen)
                    for row in range(0, desktop[1], 33):
                        draw.line((0, row, desktop[0], row), fill="#888990", width=2)
                        draw.text((50, row+10), "Move history", fill="white")
                    for col in range(0, desktop[0], 180):
                        draw.line((col, 0, col, desktop[1]), fill="#8e9097")
                    with Image.open(resource("reference_fixture.png")) as fixture:
                        screen.paste(fixture.resize((size, size)), (x, y))
                    origin = (-3000, -128)
                    found = find_board(screen, reader, origin=origin, hint=(-2550, 0, -2110, 440))
                    self.assertIsNotNone(found)
                    self.assertEqual(found.reading[0], expected)
                    left, top = x+origin[0], y+origin[1]
                    wanted = (left, top, left+size, top+size)
                    self.assertLessEqual(max(abs(a-b) for a, b in zip(found.box, wanted)), 2)

    def test_fractional_flipped_board_and_queen_capture(self):
        from detector import find_board
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"pieces.npz")
            screen = Image.new("RGB", (1920, 1080), "#30343b")
            board = chess.Board()
            def draw():
                screen.paste(render(board, size=290, flipped=True), (272, 300))
            draw()
            found = find_board(screen, reader)
            self.assertIsNotNone(found)
            self.assertTrue(found.flipped)
            for san in ("e4", "d5", "exd5", "Qxd5", "Nc3", "Qd8"):
                board.push_san(san)
                draw()
                (placement, _, uncertain), *_ = recognize_frame(reader, screen.crop(found.box), locked=True)
                self.assertEqual(placement, board.board_fen(), san)
                self.assertFalse(uncertain, san)

    def test_empty_grid_does_not_train_reader(self):
        from detector import find_board
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"pieces.npz")
            self.assertIsNone(find_board(render(chess.Board.empty(), size=400), reader))
            self.assertIsNone(reader.learned)
            self.assertFalse(reader.profile.exists())

    def test_changed_tiles_compare_with_last_classification(self):
        from core import changed_tiles
        from types import SimpleNamespace
        reader = SimpleNamespace()
        image = Image.new("RGB", (256, 256), "#101010")
        self.assertTrue(changed_tiles(reader, image).all())
        for i in range(1, 4):
            ImageDraw.Draw(image).rectangle((0, 0, 7, 31), fill=(16+i,)*3)
            indices = changed_tiles(reader, image).nonzero()[0].tolist()
            self.assertEqual(indices, [0] if i == 2 else [])

    def test_identical_frames_are_skipped_only_after_confirmation(self):
        from screen_capture import RegionCapture
        capture = RegionCapture()
        pixels = bytes(16)
        for _ in range(2):
            self.assertIsNotNone(capture._decode(pixels, (2, 2), False))
        self.assertIsNone(capture._decode(pixels, (2, 2), True))
        changed = bytes([255])+pixels[1:]
        self.assertEqual(capture._decode(changed, (2, 2), True).getpixel((0, 0)), (0, 0, 255))
        capture.close()
        self.assertIsNotNone(capture._decode(changed, (2, 2), True))

    def test_midgame_auto_turn_can_correct_first_move(self):
        import customtkinter as ctk
        from controller import ChessLab
        from unittest.mock import Mock
        root = ctk.CTk()
        root.withdraw()
        app = ChessLab(root)
        app.overlay = Mock()
        app.dispatch_analysis = Mock()
        app.region = (0, 0, 640, 640)
        board = chess.Board("4k3/3p4/8/8/8/8/4P3/4K3 b - - 0 1")
        def settle():
            for _ in range(2):
                app.consume_reading(board.board_fen(), 1., [])
        try:
            settle()
            self.assertTrue(app.turn_uncertain)
            self.assertIn("?", app.turn_label.get())
            board.push_san("d5")
            settle()
            self.assertFalse(app.turn_uncertain)
            self.assertEqual(app.board.fen(), board.fen())
            self.assertEqual(app.turn_label.get(), "White to move")
            self.assertEqual(app.preview.position, board.piece_map())
            app.suggestion_side_changed("Black")
            self.assertFalse(app.needs_analysis)
            app.stop_read()
            self.assertIsNone(app.preview.position)
            self.assertEqual(app.eval_label.get(), "—")
            app.rescan()
            self.assertTrue(app.reading)
            self.assertIsNone(app.region)
            self.assertIsNone(app.hint_region)
            self.assertIsNone(app.suggestion)
            self.assertEqual(app.resume_board.fen(), board.fen())
            app.region = (70, 55, 710, 695)
            settle()
            self.assertEqual(app.board.fen(), board.fen())
            self.assertEqual(app.session_id, 1)
        finally:
            app.close()

    def test_tracking_special_moves_and_capture_on_reply(self):
        from core import opening_position
        board = chess.Board()
        for move in ("e4", "d5", "exd5"):
            board.push_san(move)
        self.assertEqual(opening_position(board.board_fen()).fen(), board.fen())
        for fen, moves in [
                ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", ["e1g1", "e8c8"]),
                ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", ["e5d6"]),
                ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ["a7a8n"]),
                ("4k3/8/8/3p4/8/8/4P3/4K3 w - - 0 1", ["e2e4", "d5e4"])]:
            start = chess.Board(fen)
            target = start.copy()
            for move in moves:
                target.push_uci(move)
            actual, recovered = track_position(start, target.board_fen())
            self.assertEqual([move.uci() for move in recovered], moves)
            self.assertEqual(actual.fen(), target.fen())
            self.assertEqual(actual.move_stack, target.move_stack)
            self.assertEqual(start.fen(), fen)

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows capture integration")
    def test_capture_exclusion_defaults_and_reopening(self):
        import ctypes
        from ctypes import wintypes
        from types import SimpleNamespace
        import customtkinter as ctk
        from controller import ChessLab
        user=ctypes.windll.user32
        user.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
        user.GetAncestor.restype=wintypes.HWND
        user.GetWindowDisplayAffinity.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        user.GetWindowDisplayAffinity.restype=wintypes.BOOL
        def affinity(window):
            value=wintypes.DWORD()
            self.assertTrue(user.GetWindowDisplayAffinity(user.GetAncestor(window.winfo_id(),2),ctypes.byref(value)))
            return value.value
        root=ctk.CTk();root.withdraw()
        app=ChessLab(root)
        app.stop_read()
        try:
            self.assertFalse(app.capture_visible.get())
            self.assertFalse(app.overlay.capture_visible)
            self.assertEqual(affinity(root),0x11)
            # Render only outside the virtual desktop: no panel or arrow is
            # placed over the user's game, and no global shortcut is registered.
            x=user.GetSystemMetrics(76)-2000
            y=user.GetSystemMetrics(77)-2000
            region=(x,y,x+160,y+160)
            move=chess.Move.from_uci("e2e4")
            app.overlay.show(region,move,False)
            self.assertEqual(affinity(app.overlay.win),0x11)
            app.overlay.win.withdraw()
            self.assertTrue(app.overlay.needs_restore())
            app.overlay.show(region,move,False)
            self.assertTrue(app.overlay.win.winfo_viewable())
            app.overlay.hide()
            app.overlay.show(region,move,False)
            self.assertEqual(affinity(app.overlay.win),0x11)
            self.assertIs(app.overlay.affinity_applied,False)
            # Simulate Tk resetting a native wrapper; restoration must reapply.
            from overlay import set_capture_visibility
            self.assertTrue(set_capture_visibility(root,True))
            app.window_restored(SimpleNamespace(widget=root))
            self.assertEqual(affinity(root),0x11)
            root.deiconify=lambda:None
            root.lift=lambda:None
            self.assertTrue(set_capture_visibility(root,True))
            app.show_window()
            self.assertEqual(affinity(root),0x11)
            app.capture_visible.set(True)
            app.capture_visibility_changed()
            self.assertEqual(affinity(root),0)
            self.assertEqual(affinity(app.overlay.win),0)
            app.capture_visible.set(False)
            app.capture_visibility_changed()
            self.assertEqual(affinity(root),0x11)
            self.assertEqual(affinity(app.overlay.win),0x11)
            self.assertFalse(app.reading)
        finally:
            app.close()

    def test_capture_failure_keeps_the_reader_clear_of_its_own_arrow(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import customtkinter as ctk
        from controller import ChessLab
        root=ctk.CTk();root.withdraw()
        app=ChessLab(root)
        hidden=[]
        try:
            with patch("controller.set_capture_visibility",return_value=False):
                app.capture_visibility_changed()
                self.assertIn("could not apply",app.capture_status.get())
            app.overlay=SimpleNamespace(visible=True,affinity_applied=None,
                hide=lambda **kw:hidden.append(True))
            app.reading=True
            app.vision_busy=False
            app.scan_tick()
            self.assertTrue(hidden,"An unexcluded arrow would be read as a board piece")
        finally:
            app.close()

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows F2 integration")
    def test_global_f2_messages_show_hide_without_pausing(self):
        import ctypes
        from ctypes import wintypes
        import threading
        import time
        from types import SimpleNamespace
        import customtkinter as ctk
        from controller import ChessLab
        from global_hotkey import HOTKEY_ID, WM_HOTKEY, VK_F2
        root=ctk.CTk();root.withdraw()
        app=ChessLab(root)
        state=["withdrawn"]
        actions=[]
        ui_thread=threading.get_ident()
        def change(value):
            state[0]=value
            actions.append(threading.get_ident())
        # Keep the actual test panel withdrawn while exercising its controller.
        root.state=lambda:state[0]
        root.deiconify=lambda:change("normal")
        root.withdraw=lambda:change("withdrawn")
        root.lift=lambda:None
        app.tray_enabled=True
        app.tray=SimpleNamespace(stopped=threading.Event(),stop=lambda:None,set_watching=lambda value:None)
        try:
            app.enable_shortcuts()
            self.assertTrue(app.hotkey.ready.wait(3))
            self.assertTrue(app.hotkey.registered,app.hotkey.error)
            user=ctypes.WinDLL("user32",use_last_error=True)
            user.PostThreadMessageW.argtypes=[wintypes.DWORD,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
            user.PostThreadMessageW.restype=wintypes.BOOL
            for expected in ("normal","withdrawn","normal"):
                # Deliver a notification to our own registered hotkey loop.
                # No keystrokes are sent to the user's foreground application.
                self.assertTrue(user.PostThreadMessageW(app.hotkey.thread_id,WM_HOTKEY,HOTKEY_ID,VK_F2<<16))
                deadline=time.monotonic()+2
                while app.hotkey.commands.empty() and time.monotonic()<deadline:
                    time.sleep(.005)
                self.assertFalse(app.hotkey.commands.empty())
                app.drain_shortcuts()
                self.assertEqual(state[0],expected)
                self.assertTrue(app.reading)
                self.assertEqual(actions[-1],ui_thread)
            self.assertGreater(app.overlap_grace_until,time.perf_counter())
        finally:
            app.close()
        self.assertFalse(app.hotkey.thread.is_alive())
        self.assertFalse(app.hotkey.registered)

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows F2 integration")
    def test_global_f2_conflict_and_release(self):
        from global_hotkey import GlobalHotkey
        primary=GlobalHotkey();other=GlobalHotkey();replacement=GlobalHotkey()
        try:
            primary.start()
            self.assertTrue(primary.ready.wait(3))
            self.assertTrue(primary.registered,primary.error)
            other.start()
            self.assertTrue(other.ready.wait(3))
            self.assertFalse(other.registered)
            self.assertIsNotNone(other.error)
            self.assertTrue(primary.registered)
            primary.stop()
            self.assertFalse(primary.thread.is_alive())
            replacement.start()
            self.assertTrue(replacement.ready.wait(3))
            self.assertTrue(replacement.registered,replacement.error)
        finally:
            primary.stop();other.stop();replacement.stop()

    def test_windows_tray_hide_reopen_pause_and_quit(self):
        """Register a real tray icon; exercise controls without mapping a panel."""
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows notification-area integration")
        import ctypes
        from ctypes import wintypes
        import threading
        import time
        import customtkinter as ctk
        from controller import ChessLab
        from desktop_tray import DesktopTray
        root=ctk.CTk();root.withdraw()
        app=ChessLab(root)
        tray=DesktopTray();app.tray=tray
        shown=[]
        # A real WM toolwindow is used, but no test panel steals screen space.
        root.deiconify=lambda:shown.append(threading.get_ident())
        root.lift=lambda:None
        ui_thread=threading.get_ident()
        try:
            tray.start()
            self.assertTrue(tray.ready.wait(5),tray.error)
            self.assertTrue(tray.icon.visible)
            app.tray_deadline=time.perf_counter()+5
            app.poll_tray()
            self.assertTrue(app.tray_enabled)
            self.assertTrue(root.wm_attributes("-toolwindow"))
            u=ctypes.windll.user32
            u.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
            u.GetAncestor.restype=wintypes.HWND
            u.GetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int]
            u.GetWindowLongPtrW.restype=ctypes.c_ssize_t
            style=u.GetWindowLongPtrW(u.GetAncestor(root.winfo_id(),2),-20)
            self.assertTrue(style & 0x80,"WS_EX_TOOLWINDOW was not set")
            self.assertFalse(style & 0x40000,"WS_EX_APPWINDOW forces a taskbar button")
            # Menu callbacks execute on the tray thread; only queued commands
            # may change Tk or start/stop the watcher.
            def select(index):
                worker=threading.Thread(target=lambda:tuple(tray.icon.menu)[index](tray.icon))
                worker.start();worker.join(2)
                self.assertFalse(worker.is_alive())
                app.poll_tray()
            select(1)
            self.assertEqual(root.state(),"withdrawn")
            self.assertTrue(app.reading)
            select(0)
            self.assertEqual(shown[-1],ui_thread)
            self.assertTrue(app.reading)
            select(2)
            self.assertFalse(app.reading)
            self.assertFalse(tray.watching)
            self.assertEqual(tuple(tray.icon.menu)[2].text,"Resume watching")
            select(2)
            self.assertTrue(app.reading)
            self.assertTrue(tray.watching)
            self.assertGreater(app.overlap_grace_until,time.perf_counter())
            select(4)
            self.assertTrue(app.closed)
            tray.thread.join(3)
            self.assertFalse(tray.thread.is_alive(),"Quit left the tray thread running")
            self.assertFalse(tray.icon.visible)
        finally:
            if not app.closed:
                app.close()

    def test_tray_failure_restores_an_accessible_window(self):
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows taskbar integration")
        import customtkinter as ctk
        from types import SimpleNamespace
        from controller import ChessLab
        root=ctk.CTk();root.withdraw()
        app=ChessLab(root)
        shown=[];stopped=[]
        root.deiconify=lambda:shown.append(True)
        app.tray=SimpleNamespace(error="Simulated shell failure",
            stop=lambda:stopped.append(True),set_watching=lambda value:None)
        try:
            root.wm_attributes("-toolwindow",True)
            app.tray_enabled=True
            app.poll_tray()
            self.assertFalse(app.tray_enabled)
            self.assertFalse(root.wm_attributes("-toolwindow"))
            self.assertTrue(shown)
            self.assertTrue(stopped)
            self.assertEqual(app.hide_btn.cget("state"),"disabled")
            self.assertTrue(app.reading)
        finally:
            app.close()

    def test_reacquire_flipped_new_game_using_last_board_location(self):
        from detector import find_board
        with tempfile.TemporaryDirectory() as d:
            reader=AutoReader(profile=Path(d)/"pieces.npz")
            first=chess.Board();reader.learn(render(first,size=720))
            for san in ("f3","e5","g4","Qh4#"):first.push_san(san)
            reader.read(render(first,size=720))
            reader.reset_frame_cache()
            self.assertIsNone(reader.learned._previous_tiles)
            screen=Image.new("RGB",(1920,1080),"#30343b")
            hint=(40,70,760,790)
            self.assertIsNone(find_board(screen,reader,hint=hint))
            second=chess.Board();second.push_san("d4")
            screen.paste(render(second,size=720,flipped=True),(40,70))
            found=find_board(screen,reader,hint=hint)
            self.assertIsNotNone(found)
            self.assertEqual(found.box,hint)
            self.assertTrue(found.flipped)
            self.assertEqual(found.reading[0],second.board_fen())
            from core import opening_position
            self.assertEqual(opening_position(found.reading[0]).fen(),second.fen())

    def test_opening_recovery_includes_turn_rights_and_third_ply(self):
        from core import opening_position, rotate_placement
        board=chess.Board()
        for san in ("d4","Nf6","c4"):
            board.push_san(san)
            recovered=opening_position(board.board_fen())
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered.fen(),board.fen())
        rotated=rotate_placement(board.board_fen())
        self.assertEqual(rotate_placement(rotated),board.board_fen())

    def test_changed_square_cache_keeps_every_piece_correct(self):
        board = chess.Board(); reader = VisionReader(); image = render(board)
        reader.learn(image)
        reader.read(image)
        self.assertEqual(reader.last_changed_count, 0)
        board.push_uci("e2e4")
        found, _, uncertain = reader.read(render(board))
        self.assertEqual(reader.last_changed_count, 2)
        self.assertEqual(found, board.board_fen())
        self.assertFalse(uncertain)

    def test_quality_icons_and_fast_engine(self):
        from core import move_grade, GRADES
        board=chess.Board(); pv=[chess.Move.from_uci(x) for x in ("e2e4","e7e5","g1f3")]
        self.assertEqual(move_grade(board,pv,40,40,30),"Best")
        self.assertEqual(move_grade(board,pv,40,40,-120),"Great")
        self.assertEqual(move_grade(board,pv,-400,40,30),"Blunder")
        self.assertEqual(move_grade(board,pv,-100,40,30),"Inaccuracy")
        engine=Engine()
        try:
            engine.start();result=engine.analyse(board,1000,True,seconds=.06)
            self.assertIn(chess.Move.from_uci(result["move"]),board.legal_moves)
            self.assertIn(result["quality"],GRADES)
            self.assertGreater(result["analysis_ms"],0)
        finally:engine.close()

    def test_find_board_on_desktop_and_relocate(self):
        from detector import find_board
        expected = "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR"
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"profile.npz")
            for size, x, y in ((520,180,140), (400,920,280)):
                desktop = Image.new("RGB", (1600,1000), "#30343b")
                ImageDraw.Draw(desktop).rectangle((0,0,1600,80), fill="#eeeeee")
                board = Image.open(resource("reference_fixture.png")).resize((size,size))
                desktop.paste(board, (x,y))
                found = find_board(desktop, reader)
                self.assertIsNotNone(found)
                self.assertLess(max(abs(a-b) for a,b in zip(found.box,(x,y,x+size,y+size))), 7)
                self.assertEqual(found.reading[0], expected)
            self.assertIsNone(find_board(Image.new("RGB", (1280,800), "#30343b"), reader))

    def test_auto_learns_opening_then_reads_every_move(self):
        from detector import find_board
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"profile.npz")
            board = chess.Board()
            def desktop():
                image = Image.new("RGB",(1920,1080),"#30343b")
                image.paste(render(board,size=720),(40,70))
                return image
            found = find_board(desktop(), reader)
            self.assertIsNotNone(found)
            self.assertEqual(found.reading[0], board.board_fen())
            previous = board.copy()
            for san in ("e4","e5","Nf3","Nc6","Bc4","Nf6","d3","Bc5","O-O","d6"):
                board.push_san(san)
                reading, _, _, _ = recognize_frame(reader, desktop().crop(found.box), locked=found.flipped)
                self.assertEqual(reading[0], board.board_fen(), san)
                tracked, moves = track_position(previous, reading[0])
                self.assertEqual(tracked.fen(), board.fen())
                previous = tracked

    def test_neon_arrow_maps_to_screen_squares_in_both_directions(self):
        from overlay import paint_arrow
        class Canvas:
            def __getattr__(self, _):
                return lambda *args, **kwargs: None
        move = chess.Move.from_uci("e2e4")
        self.assertEqual(paint_arrow(Canvas(), move, 800, 800, False), (450., 450., 100.))
        self.assertEqual(paint_arrow(Canvas(), move, 800, 800, True), (350., 350., 100.))

    def test_auto_direction_is_independent_of_players_colour(self):
        image = Image.open(resource("reference_fixture.png")).convert("RGB")
        with tempfile.TemporaryDirectory() as d:
            reader = AutoReader(profile=Path(d)/"new.npz")
            reading, bounds, flipped, method = recognize_frame(reader, image, my_color=chess.BLACK)
            self.assertFalse(flipped)
            self.assertFalse(reading[2])
            self.assertEqual(reading[0], "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR")

    def test_two_moves_between_scans(self):
        board = chess.Board()
        target = board.copy()
        target.push_uci("e2e4"); target.push_uci("c7c5")
        found, moves = track_position(board, target.board_fen())
        self.assertEqual([m.uci() for m in moves], ["e2e4", "c7c5"])
        self.assertEqual(found.fen(), target.fen())
        target.push_uci("g1f3")
        with self.assertRaises(ValueError):
            track_position(board, target.board_fen())

    def test_saved_piece_theme_is_reused(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/"theme.npz"
            reader = AutoReader(profile=file)
            reader.learn(render(chess.Board()))
            restored = AutoReader(profile=file)
            board = chess.Board(); board.push_uci("e2e4")
            found, _, uncertain = restored.read(render(board))
            self.assertEqual(found, board.board_fen())
            self.assertFalse(uncertain)
            self.assertEqual(restored.last_method, "Learned pieces")

    def test_reference_colour_and_selection_tolerance(self):
        import numpy as np
        source = Image.open(resource("reference_fixture.png")).convert("RGB").resize((640, 640))
        expected = "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR"
        bright = Image.fromarray(np.uint8(np.clip(np.asarray(source, dtype=np.int16)+5, 0, 255)))
        shifted = source.transform(source.size, Image.Transform.AFFINE, (1, 0, -3, 0, 1, -2))
        for image in (bright, shifted):
            found, _, uncertain = ReferenceReader().read(image)
            self.assertEqual(found, expected)
            self.assertFalse(uncertain)

    def test_screen_controller_owns_pieces_and_updates_after_moves(self):
        import customtkinter as ctk
        from controller import ChessLab
        class DummyEngine:
            def analyse(self, board, elo, strongest):
                move = list(board.legal_moves)[0]
                return dict(move=move.uci(), best=move.uci(), cp=0, best_cp=0, depth=1,
                            elo=elo, strongest=strongest, fen=board.fen(), engine="Test")
            def close(self): pass
        class DummyOverlay:
            def __init__(self): self.move = None
            def hide(self, clear=False): self.move = None
            def share_visibility_changed(self, visible): return True
            def show(self, region, move, flipped, color, board, own, markers):
                self.move = move
                if move:
                    self.assert_owner = board.piece_at(move.from_square).color == board.turn
        root = ctk.CTk(); root.withdraw()
        app = ChessLab(root)
        app.engine = DummyEngine(); app.overlay = DummyOverlay()
        app.region = (0, 0, 640, 640); app.reading = True
        try:
            self.assertFalse(hasattr(app, "tabs"))
            def scan_twice(board):
                app.consume_reading(board.board_fen(), 1., [])
                app.consume_reading(board.board_fen(), 1., [])
                # Drain the bounded worker result without mapping a window.
                import time
                deadline = time.monotonic()+2
                while app.busy and time.monotonic()<deadline:
                    app.poll_results(); time.sleep(.01)
            board = chess.Board(); scan_twice(board)
            self.assertTrue(app.overlay.assert_owner)
            self.assertIsNotNone(app.overlay.move)
            board.push_uci("e2e4"); scan_twice(board)
            self.assertIsNotNone(app.overlay.move)
            self.assertTrue(app.overlay.assert_owner)
            self.assertEqual(app.turn_label.get(), "Black to move")
            board.push_uci("e7e5"); scan_twice(board)
            self.assertTrue(app.overlay.assert_owner)
            # Uncertainty in an unchanged piece must not permanently stop play.
            app.consume_reading(board.board_fen(), .45, ["d1"])
            self.assertTrue(app.sync)
            self.assertIsNotNone(app.overlay.move)
            board.push_uci("g1f3"); board.push_uci("b8c6"); scan_twice(board)
            self.assertEqual(app.board.fen(), board.fen())
            self.assertTrue(app.overlay.assert_owner)
            app.set_my_color("Black")
            board.push_uci("f1c4"); scan_twice(board)
            self.assertEqual(app.board.turn, chess.BLACK)
            self.assertTrue(app.overlay.assert_owner)
            # Matchmaking removes the board. Old game state and async results
            # must not poison the next game, even if its opening is already moving.
            old_generation, old_version = app.capture_generation, app.version
            old_result = app.engine.analyse(app.board.copy(), 1000, True)
            app.enter_board_search("Waiting for another game")
            self.assertTrue(app.reading)
            self.assertIsNone(app.board)
            self.assertIsNone(app.suggestion)
            self.assertIsNone(app.region)
            self.assertGreater(app.capture_generation, old_generation)
            self.assertGreater(app.version, old_version)
            app.results.put((old_version,old_result,None))
            app.vision_results.put((old_generation,None,None))
            app.poll_results()
            self.assertIsNone(app.board)
            self.assertIsNone(app.suggestion)
            new_board=chess.Board();new_board.push_san("d4");new_board.push_san("d5")
            app.region=(30,30,670,670)
            scan_twice(new_board)
            self.assertEqual(app.board.fen(),new_board.fen())
            self.assertEqual(app.board.castling_rights,new_board.castling_rights)
            self.assertTrue(app.overlay.assert_owner)
            self.assertIsNotNone(app.overlay.move)
            new_board.push_san("c4");scan_twice(new_board)
            self.assertEqual(app.board.fen(),new_board.fen())
            self.assertIsNotNone(app.overlay.move)
            # A same-location colour flip without a long menu pause also resets.
            from core import rotate_placement
            app.locked_orientation=False
            app.consume_reading(rotate_placement(chess.Board().board_fen()),1.,[])
            scan_twice(chess.Board())
            self.assertTrue(app.locked_orientation)
            self.assertEqual(app.board.fen(),chess.Board().fen())
            self.assertIsNotNone(app.overlay.move)
            # Restoring the panel must not silently pause screen watching.
            from types import SimpleNamespace
            app.root.state=lambda:"normal"
            app.automatically_minimized=True
            app.window_restored(SimpleNamespace(widget=root))
            self.assertTrue(app.reading)
            self.assertFalse(app.automatically_minimized)
        finally:
            app.close()
    def test_reconcile_random_legal_play(self):
        b = chess.Board()
        rng = random.Random(25)
        for _ in range(160):
            if b.is_game_over():
                b.reset()
            move = rng.choice(list(b.legal_moves))
            expected = b.copy(stack=True)
            expected.push(move)
            actual, found = reconcile(b, expected.board_fen())
            self.assertEqual(actual.fen(), expected.fen())
            self.assertEqual(found, move)
            b = actual

    def test_castling_en_passant_promotions(self):
        for fen, uci in [
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6"),
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8n"),
        ]:
            b = chess.Board(fen)
            next_b = b.copy()
            next_b.push_uci(uci)
            actual, move = reconcile(b, next_b.board_fen())
            self.assertEqual(move.uci(), uci)
            self.assertEqual(actual.fen(), next_b.fen())

    def test_dont_guess_missed_moves(self):
        b = chess.Board()
        next_b = b.copy()
        next_b.push_san("e4")
        next_b.push_san("e5")
        with self.assertRaises(ValueError):
            reconcile(b, next_b.board_fen())

    def test_starting_board_recognition_both_orientations(self):
        for flip in (False, True):
            r = VisionReader()
            r.learn(render(chess.Board(), flipped=flip), flip)
            found, confidence, uncertain = r.read(render(chess.Board(), flipped=flip))
            self.assertEqual(found, chess.Board().board_fen())
            self.assertFalse(uncertain)

    def test_recognition_moved_pieces_and_highlights(self):
        rng = random.Random(27)
        for flip in (False, True):
            r = VisionReader()
            b = chess.Board()
            r.learn(render(b, flipped=flip), flip)
            for _ in range(36):
                if b.is_game_over():
                    break
                move = rng.choice(list(b.legal_moves))
                b.push(move)
                img = render(b, size=640, flipped=flip, highlight=(move.from_square, move.to_square))
                found, confidence, uncertain = r.read(img)
                self.assertEqual(found, b.board_fen(), f"After {move}: {uncertain}")
                self.assertFalse(uncertain, f"Uncertain: {uncertain}")

    def test_user_reference_picture_background(self):
        expected = "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR"
        image = Image.open(resource("reference_fixture.png")).convert("RGB")
        for flip in (False, True):
            r = ReferenceReader(flipped=flip)
            for size in (435, 640, 871):
                resized = image.resize((size, size), Image.Resampling.LANCZOS)
                if flip:
                    resized = resized.transpose(Image.Transpose.ROTATE_180)
                    # A board flip changes square order, never the orientation
                    # of each piece. Flip each tile back upright for the test.
                    upright = Image.new("RGB", (size, size))
                    for row in range(8):
                        for col in range(8):
                            box = (round(col*size/8), round(row*size/8), round((col+1)*size/8), round((row+1)*size/8))
                            upright.paste(resized.crop(box).transpose(Image.Transpose.ROTATE_180), box[:2])
                    resized = upright
                found, confidence, uncertain = r.read(resized)
                self.assertEqual(found, expected, f"size={size}, flipped={flip}, uncertain={uncertain}")
                self.assertFalse(uncertain)

    def test_import_grid_alignment(self):
        image = Image.open(resource("reference_fixture.png")).convert("RGB")
        cropped = image.crop((0, 5, 869, 867))
        found, _, uncertain = ReferenceReader().read(fit_image_board(cropped))
        self.assertEqual(found, "rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR")
        self.assertFalse(uncertain)

    def test_strongest_finds_mate_and_low_strength_stays_legal(self):
        e = Engine()
        try:
            b = chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
            result = e.analyse(b, 1000, True)
            b.push_uci(result["move"])
            self.assertTrue(b.is_checkmate())
            for elo in (100, 1000):
                b = chess.Board()
                result = e.analyse(b, elo, False)
                self.assertIn(chess.Move.from_uci(result["move"]), b.legal_moves)
                self.assertEqual(result["elo"], elo)
            self.assertIsNone(e.analyse(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")))
        finally:
            e.close()


def run_to_file(filename, pattern=None):
    import io
    buffer = io.StringIO()
    loader=unittest.TestLoader()
    if pattern:
        loader.testNamePatterns=[pattern]
    result = unittest.TextTestRunner(stream=buffer, verbosity=2).run(loader.loadTestsFromTestCase(Checks))
    Path(filename).write_text(json.dumps({"passed": result.wasSuccessful(), "tests": result.testsRun,
                                         "details": buffer.getvalue()}, indent=2), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    unittest.main(verbosity=2)
