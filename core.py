"""Chess Lab: GPL-3.0-or-later. Local board recognition and move research."""
from __future__ import annotations

import math
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
from functools import lru_cache

import chess
import chess.engine
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def resource(name: str) -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


def screen_square(row: int, col: int, flipped: bool = False) -> int:
    return chess.square(7 - col if flipped else col, row if flipped else 7 - row)


def cell_for_square(square: int, flipped: bool = False) -> tuple[int, int]:
    f, r = chess.square_file(square), chess.square_rank(square)
    return (r, 7 - f) if flipped else (7 - r, f)


def square_patch(image: Image.Image, row: int, col: int) -> Image.Image:
    w, h = image.size
    # Exclude the coordinates and square border, retaining the piece itself.
    return image.crop(((col + .07) * w / 8, (row + .07) * h / 8,
                       (col + .93) * w / 8, (row + .93) * h / 8))


def changed_tiles(reader, image):
    """Cheap checks on every square; classify only squares whose pixels changed."""
    a = np.asarray(image.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR), dtype=np.int16)
    tiles = a.reshape(8,32,8,32,3).transpose(0,2,1,3,4).reshape(64,32,32,3)
    previous = getattr(reader, "_previous_tiles", None)
    changed = np.ones(64, dtype=bool) if previous is None else np.mean(np.abs(tiles-previous), axis=(1,2,3)) > .45
    reader._previous_tiles = tiles
    reader.last_changed_count = int(np.count_nonzero(changed))
    if not hasattr(reader, "_tile_records"):
        reader._tile_records = [None]*64
    return changed


def signature(patch: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(patch.convert("RGB").resize((40, 40), Image.Resampling.LANCZOS),
                   dtype=np.float32) / 255.
    # Estimate the background from the outside of this square, so highlights
    # and either square colour can be handled without a separate piece set.
    border = np.concatenate((a[:3].reshape(-1, 3), a[-3:].reshape(-1, 3),
                             a[:, :3].reshape(-1, 3), a[:, -3:].reshape(-1, 3)))
    bg = np.median(border, axis=0)
    d = np.sqrt(np.mean((a - bg) ** 2, axis=2))
    # Flood-fill the exterior instead of thresholding the piece fill: white
    # piece interiors can be almost identical to a light square. Their dark
    # outline still encloses them. This also survives last-move highlights.
    walls = Image.fromarray(np.uint8(d > .075) * 255).copy()
    for corner in ((0, 0), (39, 0), (0, 39), (39, 39)):
        if walls.getpixel(corner) == 0:
            ImageDraw.floodfill(walls, corner, 128)
    solid = Image.fromarray(np.uint8(np.asarray(walls) != 128) * 255)
    mask = np.asarray(solid.filter(ImageFilter.GaussianBlur(.45)), dtype=np.float32) / 255.
    # Shape carries most weight; RGB separates white and black pieces.
    features = np.concatenate((mask[..., None] * 1.6,
                               a * mask[..., None] * .65), axis=2)
    return features, mask


class VisionReader:
    """Template reader, explicitly trained on a visible standard starting board."""

    def __init__(self):
        self.features = None
        self.symbols: list[str] = []
        self.flipped = False

    @property
    def ready(self):
        return self.features is not None

    def learn(self, image: Image.Image, flipped=False):
        self._previous_tiles = None
        self._tile_records = [None]*64
        features, symbols = [], []
        board = chess.Board()
        for row in range(8):
            for col in range(8):
                sq = screen_square(row, col, flipped)
                piece = board.piece_at(sq)
                f, _ = signature(square_patch(image, row, col))
                features.append(f)
                symbols.append(piece.symbol() if piece else ".")
        self.features = np.stack(features)
        self.symbols = symbols
        self.flipped = flipped
        placement, confidence, uncertain = self.read(image)
        if placement != board.board_fen() or uncertain:
            self.features = None
            raise ValueError("Cannot distinguish the pieces. Select just the 8×8 board, "
                             "use a clear 2D piece theme, and show the starting position.")
        return confidence

    def read(self, image: Image.Image):
        if not self.ready:
            raise ValueError("Learn the starting pieces first.")
        board = chess.Board.empty()
        confidence = 1.
        uncertain = []
        changed = changed_tiles(self, image)
        for row in range(8):
            for col in range(8):
                sq = screen_square(row, col, self.flipped)
                index = row*8+col
                cached = self._tile_records[index]
                if not changed[index] and cached is not None:
                    s, conf, unclear = cached
                    confidence = min(confidence, conf)
                    if unclear: uncertain.append(chess.square_name(sq))
                    if s != ".": board.set_piece_at(sq, chess.Piece.from_symbol(s))
                    continue
                f, mask = signature(square_patch(image, row, col))
                # A genuinely empty patch is much more reliable than matching
                # tiny texture differences between empty squares.
                if float(np.mean(mask)) < .018:
                    self._tile_records[index] = (".", 1., False)
                    continue
                distances = np.mean((self.features - f) ** 2, axis=(1, 2, 3))
                by_symbol = {}
                for s, d in zip(self.symbols, distances):
                    by_symbol[s] = min(by_symbol.get(s, 1e9), float(d))
                ranked = sorted(by_symbol.items(), key=lambda x: x[1])
                s, best = ranked[0]
                gap = ranked[1][1] - best
                conf = max(0., min(1., 1. - best / .11))
                confidence = min(confidence, conf)
                unclear = best > .065 or (s != "." and gap < .0012)
                self._tile_records[index] = (s, conf, unclear)
                if unclear:
                    uncertain.append(chess.square_name(sq))
                if s != ".":
                    board.set_piece_at(sq, chess.Piece.from_symbol(s))
        return board.board_fen(), confidence, uncertain


def palette_signature(patch, palette):
    a = np.asarray(patch.convert("RGB"), dtype=np.float32)
    channels = []
    for color in palette:
        distance = np.max(np.abs(a - color), axis=2)
        membership = np.clip((18. - distance) / 12., 0, 1)
        channel = Image.fromarray(np.uint8(membership * 255)).resize((40, 40), Image.Resampling.LANCZOS)
        channels.append(np.asarray(channel, dtype=np.float32) / 255.)
    return np.stack(channels, axis=2)


class ReferenceReader:
    """Recognise the opaque reference piece palette, ignoring a picture background."""
    def __init__(self, flipped=False):
        data = np.load(resource("reference_pieces.npz"), allow_pickle=False)
        self.features = data["features"]
        self.symbols = data["symbols"].tolist()
        self.palette = data["palette"]
        self.flipped = flipped
        # Regenerate with the wider colour tolerance, using the supplied fixture.
        fixture = resource("reference_fixture.png")
        if fixture.exists():
            image = Image.open(fixture).convert("RGB")
            self.features = np.stack([palette_signature(square_patch(image, r, c), self.palette)
                                      for r in range(8) for c in range(8)] + [np.zeros_like(self.features[0])])
        self.jitter = None

    @property
    def ready(self):
        return True

    def read(self, image):
        b = chess.Board.empty()
        confidence = 1.
        uncertain = []
        changed = changed_tiles(self, image)
        for row in range(8):
            for col in range(8):
                sq = screen_square(row, col, self.flipped)
                index = row*8+col
                cached = self._tile_records[index]
                if not changed[index] and cached is not None:
                    symbol, conf, unclear = cached
                    confidence = min(confidence, conf)
                    if unclear: uncertain.append(chess.square_name(sq))
                    if symbol != ".": b.set_piece_at(sq, chess.Piece.from_symbol(symbol))
                    continue
                feature = palette_signature(square_patch(image, row, col), self.palette)
                distances = np.mean((self.features - feature) ** 2, axis=(1, 2, 3))
                by_symbol = {}
                for s, d in zip(self.symbols, distances):
                    by_symbol[s] = min(by_symbol.get(s, 1e9), float(d))
                ranked = sorted(by_symbol.items(), key=lambda x: x[1])
                # Small selection offsets and browser scaling should not force
                # relearning every piece. Retry only an unclear square.
                if ranked[0][1] > .009 or ranked[1][1] - ranked[0][1] < .001:
                    if self.jitter is None:
                        variants = []
                        for dy, dx in ((-2, -2), (-2, 0), (-2, 2), (0, -2), (0, 2), (2, -2), (2, 0), (2, 2)):
                            shifted = np.roll(self.features, (dy, dx), axis=(1, 2)).copy()
                            if dy > 0: shifted[:, :dy] = 0
                            if dy < 0: shifted[:, dy:] = 0
                            if dx > 0: shifted[:, :, :dx] = 0
                            if dx < 0: shifted[:, :, dx:] = 0
                            variants.append(shifted)
                        self.jitter = np.stack(variants)
                    alt = np.min(np.mean((self.jitter - feature) ** 2, axis=(2, 3, 4)), axis=0) + .00025
                    for s, d in zip(self.symbols, alt):
                        by_symbol[s] = min(by_symbol.get(s, 1e9), float(d))
                    ranked = sorted(by_symbol.items(), key=lambda x: x[1])
                symbol, best = ranked[0]
                gap = ranked[1][1] - best
                conf = max(0., min(1., 1. - best/.04))
                confidence = min(confidence, conf)
                unclear = best > .035 or gap < max(.0008, best*.10)
                self._tile_records[index] = (symbol, conf, unclear)
                if unclear:
                    uncertain.append(chess.square_name(sq))
                if symbol != ".":
                    b.set_piece_at(sq, chess.Piece.from_symbol(symbol))
        return b.board_fen(), confidence, uncertain


class AutoReader:
    """Use a saved learned theme, with the reference theme as an automatic fallback."""
    def __init__(self, flipped=False, profile=None):
        self.reference = ReferenceReader(flipped)
        self.learned = None
        self._flipped = flipped
        self.last_method = "Reference pieces"
        self.profile = Path(profile) if profile else Path(os.environ.get("LOCALAPPDATA", ".")) / "ChessLab" / "pieces-v2.npz"
        if self.profile.exists():
            try:
                with np.load(self.profile, allow_pickle=False) as data:
                    if data["features"].shape != (64, 40, 40, 4) or data["symbols"].shape != (64,):
                        raise ValueError("Invalid saved piece profile")
                    self.learned = VisionReader()
                    self.learned.features = data["features"].copy()
                    self.learned.symbols = data["symbols"].tolist()
                    self.learned.flipped = flipped
            except (ValueError, OSError, KeyError):
                self.learned = None

    @property
    def ready(self):
        return True

    def reset_frame_cache(self):
        """Forget captured frames without throwing away learned piece styles."""
        for reader in (self.reference, self.learned):
            if reader is not None:
                reader._previous_tiles = None
                reader._tile_records = [None]*64

    @property
    def flipped(self):
        return self._flipped

    @flipped.setter
    def flipped(self, value):
        self._flipped = value
        self.reference.flipped = value
        if self.learned:
            self.learned.flipped = value

    def learn(self, image, flipped=False):
        learned = VisionReader()
        confidence = learned.learn(image, flipped)
        self.learned = learned
        self.flipped = flipped
        self.profile.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(self.profile, features=learned.features, symbols=np.array(learned.symbols))
        return confidence

    def read(self, image):
        results = []
        for name, reader in (("Learned pieces", self.learned), ("Reference pieces", self.reference)):
            if reader is None:
                continue
            result = reader.read(image)
            placement, confidence, uncertain = result
            b = chess.Board.empty()
            b.set_board_fen(placement)
            valid = b.king(chess.WHITE) is not None and b.king(chess.BLACK) is not None
            quality = (int(valid), -len(uncertain), confidence)
            results.append((quality, name, result))
            if valid and not uncertain and confidence > .6:
                self.last_method = name
                return result
        _, self.last_method, result = max(results, key=lambda r: r[0])
        return result


def fit_image_board(image, return_bounds=False):
    """Align the regular square grid in an image cropped close to the board."""
    a = np.asarray(image.convert("RGB"), dtype=np.float32)
    h, w = a.shape[:2]
    if abs(w/h - 1.) > .12:
        raise ValueError("Crop the image close to just the 8×8 board first.")
    dx = np.mean(np.abs(np.diff(a, axis=1)), axis=(0, 2))
    dy = np.mean(np.abs(np.diff(a, axis=0)), axis=(1, 2))
    def best_origin(edges, cell):
        best = (-1., 0.)
        for start in np.arange(-cell*.15, cell*.15+1, .6):
            points = start + np.arange(1, 8)*cell
            values = []
            for point in points:
                at = int(round(point))-1
                values.append(float(np.max(edges[max(0, at-1):min(len(edges), at+2)])))
            # Prefer seven consistent boundaries over a few piece-base edges.
            value = sum(sorted(values)[:6])
            if value > best[0]:
                best = value, start
        return best
    best = (-1, 0, 0, 0)
    for cell in np.arange(min(w, h)/8*.92, max(w, h)/8*1.025, .2):
        sx, x = best_origin(dx, cell)
        sy, y = best_origin(dy, cell)
        if sx + sy > best[0]:
            best = sx+sy, x, y, cell
    _, x, y, cell = best
    bounds = (round(x), round(y), round(x+8*cell), round(y+8*cell))
    crop = image.crop(bounds)
    return (crop, bounds) if return_bounds else crop


def infer_orientation(placement, fallback=False):
    """Infer once from separated kings; keep the orientation locked during play."""
    b = chess.Board.empty()
    b.set_board_fen(placement)
    white, black = b.king(chess.WHITE), b.king(chess.BLACK)
    if white is not None and black is not None:
        separation = chess.square_rank(white) - chess.square_rank(black)
        if abs(separation) >= 2:
            return separation > 0
    return fallback


def rotate_placement(placement):
    b = chess.Board.empty(); b.set_board_fen(placement)
    return b.transform(lambda bits: chess.flip_horizontal(chess.flip_vertical(bits))).board_fen()


@lru_cache(maxsize=1)
def opening_positions():
    """Shortest plausible opening histories through three plies, with rule state."""
    result, depths, ambiguous = {}, {}, set()
    b = chess.Board()
    def visit(depth):
        key, fen, plies = b.board_fen(), b.fen(), 3-depth
        # Transpositions with the same rule state are safe. Different move
        # counters don't matter here; different turn/rights/EP state does.
        if plies < depths.get(key, 99):
            depths[key] = plies; result[key] = fen; ambiguous.discard(key)
        elif plies == depths.get(key) and key not in ambiguous:
            old = result.get(key)
            if old is not None and old.split()[1:4] != fen.split()[1:4]:
                ambiguous.add(key); result.pop(key, None)
            else:
                result[key] = fen
        if depth:
            for move in list(b.legal_moves):
                b.push(move); visit(depth-1); b.pop()
    visit(3)
    return result


def opening_position(placement):
    if placement == chess.Board().board_fen():
        return chess.Board()
    # Opening recovery is relevant only while all 32 pieces are still present.
    b = chess.Board.empty(); b.set_board_fen(placement)
    if len(b.piece_map()) != 32:
        return None
    try:
        short, _ = track_position(chess.Board(), placement)
        return short
    except ValueError:
        pass
    fen = opening_positions().get(placement)
    return chess.Board(fen) if fen else None


def recognize_frame(reader, image, align=False, orientation="Auto", locked=None, my_color=True):
    """Pure worker operation: scan every cell and optionally align its grid once."""
    reader.flipped = False if locked is None else locked
    result = reader.read(image)
    bounds = None
    def quality(value):
        placement, confidence, uncertain = value
        b = chess.Board.empty(); b.set_board_fen(placement)
        kings = int(b.king(chess.WHITE) is not None and b.king(chess.BLACK) is not None)
        return kings, -len(uncertain), confidence
    if align:
        try:
            fitted, box = fit_image_board(image, return_bounds=True)
            adjusted = reader.read(fitted)
            if quality(adjusted) > quality(result):
                image, result, bounds = fitted, adjusted, box
        except ValueError:
            pass
    chosen = locked
    check = chess.Board.empty(); check.set_board_fen(result[0])
    kings = {chess.square_name(sq) for sq in (check.king(chess.WHITE),check.king(chess.BLACK)) if sq is not None}
    if locked is None and quality(result)[0] and len(result[2])<=4 and not kings.intersection(result[2]):
        chosen = infer_orientation(result[0], fallback=not my_color) if orientation=="Auto" else orientation=="Black at bottom"
        reader.flipped = chosen
        if chosen:
            result = reader.read(image)
    return result, bounds, chosen, reader.last_method


def track_position(board, placement, max_plies=2):
    """Recover a unique path of one or two moves, preserving complete rule state."""
    if placement == board.board_fen():
        return board.copy(stack=True), []
    # Most frames are unchanged or one move ahead; do that inexpensive pass first.
    next_positions = []
    for move in list(board.legal_moves):
        b = board.copy(stack=True)
        b.push(move)
        if b.board_fen() == placement:
            return b, [move]
        next_positions.append((b, move))
    if max_plies >= 2:
        found = []
        for b, first in next_positions:
            for second in list(b.legal_moves):
                b.push(second)
                if b.board_fen() == placement:
                    found.append((b.copy(stack=True), [first, second]))
                    if len(found) > 1:
                        raise ValueError("More than one move history fits. Rescan on your turn.")
                b.pop()
        if len(found) == 1:
            return found[0]
    raise ValueError("Position is out of sync. Rescan when it is your turn.")


def reconcile(board: chess.Board, placement: str):
    """Only accept unchanged or exactly one legal move; preserve all FEN state."""
    if placement == board.board_fen():
        return board.copy(stack=True), None
    matches = []
    for move in list(board.legal_moves):
        b = board.copy(stack=True)
        b.push(move)
        if b.board_fen() == placement:
            matches.append((b, move))
    if len(matches) != 1:
        raise ValueError("Board is between moves, obscured, or out of sync. "
                         "Wait for a clear board, or load its current FEN.")
    return matches[0]


def select_move(infos, board: chess.Board, elo: int, strongest: bool, rng=None):
    rng = rng or random.SystemRandom()
    ranked = sorted(infos, key=lambda i: i["score"].pov(board.turn).score(mate_score=100000),
                    reverse=True)
    if strongest or len(ranked) == 1:
        return ranked[0], ranked[0]
    # Deliberately imperfect, uncalibrated difficulty. It is NOT a platform Elo.
    temperature = max(12., 650. * math.exp(-(elo - 100) / 660.))
    uniform = .8 * max(0., 1. - elo / 1800.) ** 2
    scores = [i["score"].pov(board.turn).score(mate_score=100000) for i in ranked]
    weights = [(1. - uniform) * math.exp(max(-50., (s - scores[0]) / temperature))
               for s in scores]
    total = sum(weights)
    weights = [(1. - uniform) * w / total + uniform / len(weights) for w in weights]
    return rng.choices(ranked, weights=weights, k=1)[0], ranked[0]


class Engine:
    def __init__(self):
        self.engine = None
        self.lock = threading.Lock()

    def start(self):
        with self.lock:
            self._start()

    def _start(self):
        if self.engine is None:
            self.engine = chess.engine.SimpleEngine.popen_uci(
                str(resource("stockfish.exe")), timeout=20,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            self.engine.configure({"Threads": 1, "Hash": 64})

    def analyse(self, board: chess.Board, elo=1000, strongest=False, seconds=None):
        with self.lock:
            started = time.perf_counter()
            if board.is_game_over():
                return None
            self._start()
            budget = seconds if seconds is not None else (.65 if strongest else 1.0)
            infos = self.engine.analyse(board, chess.engine.Limit(time=budget),
                                        multipv=min(2,board.legal_moves.count()) if strongest else board.legal_moves.count())
            infos = [i for i in infos if i.get("pv") and "score" in i]
            if not infos:
                raise RuntimeError("Engine did not return a completed move; retrying next scan.")
            chosen, best = select_move(infos, board, elo, strongest)
            ranked = sorted(infos,key=lambda i:i["score"].pov(board.turn).score(mate_score=100000),reverse=True)
            cp = chosen["score"].pov(board.turn).score(mate_score=100000)
            best_cp = best["score"].pov(board.turn).score(mate_score=100000)
            alternative = ranked[1]["score"].pov(board.turn).score(mate_score=100000) if len(ranked)>1 else best_cp
            grade = move_grade(board, chosen["pv"], cp, best_cp, alternative)
            return {"move": chosen["pv"][0].uci(), "best": best["pv"][0].uci(),
                    "cp": cp, "best_cp": best_cp, "quality": grade,
                    "analysis_ms": round((time.perf_counter()-started)*1000),
                    "depth": chosen.get("depth", 0), "elo": elo, "strongest": strongest,
                    "fen": board.fen(), "engine": self.engine.id.get("name", "Stockfish")}

    def close(self):
        with self.lock:
            if self.engine:
                try:
                    self.engine.quit()
                except Exception:
                    self.engine.close()
                self.engine = None


GRADES = {
    "Brilliant": ("!!", "#36d9cf"), "Great": ("!", "#679fff"),
    "Best": ("★", "#86c978"), "Excellent": ("✓", "#a5bd80"),
    "Good": ("•", "#9da78e"), "Inaccuracy": ("?!", "#e0bd66"),
    "Mistake": ("?", "#ed9857"), "Blunder": ("??", "#eb7379"),
}


def move_grade(board, pv, score, best, second):
    """Transparent, engine-based estimates, not a platform's official grading."""
    loss = max(0, best-score)
    if loss <= 12:
        values = {chess.PAWN:100,chess.KNIGHT:320,chess.BISHOP:330,chess.ROOK:500,chess.QUEEN:900,chess.KING:0}
        def balance(b):
            return sum(values[p.piece_type]*(1 if p.color==board.turn else -1) for p in b.piece_map().values())
        # A strong move whose analysed reply concedes material is a sacrifice
        # candidate. This deliberately conservative label needs an actual PV.
        if len(pv)>=3 and score>=-30:
            line = board.copy(); before = balance(line)
            for move in pv[:2]:
                if move not in line.legal_moves: break
                line.push(move)
            else:
                if before-balance(line)>=180:
                    return "Brilliant"
        return "Great" if best-second>=130 else "Best"
    if loss<=35: return "Excellent"
    if loss<=80: return "Good"
    if loss<=150: return "Inaccuracy"
    if loss<=300: return "Mistake"
    return "Blunder"
