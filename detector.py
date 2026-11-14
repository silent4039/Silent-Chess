"""Find regular eight-by-eight chessboards in a desktop image; no manual region."""
from dataclasses import dataclass
import numpy as np
from PIL import Image
import chess

from core import recognize_frame, signature, square_patch, fit_image_board


@dataclass
class Detection:
    box: tuple
    reading: tuple
    flipped: bool
    method: str


def _peaks(values, step, count=4):
    work = values.copy()
    result = []
    for _ in range(count):
        at = int(np.argmax(work))
        result.append((at, float(work[at])))
        radius = max(3, round(step*.23))
        work[max(0, at-radius):at+radius+1] = -1e9
    return result


def board_candidates(image, limit=14):
    scale = min(1., 1200/max(image.size))
    small = image.convert("RGB").resize((round(image.width*scale), round(image.height*scale)), Image.Resampling.BILINEAR)
    a = np.asarray(small, dtype=np.float32)
    h, w = a.shape[:2]
    if min(w, h)<144:
        return []
    dx = np.mean(np.abs(np.diff(a, axis=1)), axis=2)
    dy = np.mean(np.abs(np.diff(a, axis=0)), axis=2)
    px, py = np.mean(dx, axis=0), np.mean(dy, axis=1)
    # A few pixels of tolerance covers non-integer browser zoom/grid sizes.
    def spread(p):
        return np.maximum.reduce([np.pad(p, (2, 2), mode="edge")[i:i+len(p)] for i in range(5)])
    px, py = spread(px), spread(py)
    # Browser toolbars can make one screen-wide edge far stronger than a grid.
    px = np.minimum(px, max(3., float(np.percentile(px, 96))))
    py = np.minimum(py, max(3., float(np.percentile(py, 96))))
    proposals = []
    rows, cols = np.indices((8, 8))
    even = (rows+cols)%2==0
    for cell in np.arange(18., min(w, h)/8+.01, .5):
        nx, ny = int(w-8*cell), int(h-8*cell)
        if nx<0 or ny<0:
            continue
        xs, ys = np.arange(nx+1), np.arange(ny+1)
        ex = sum(px[np.clip(np.rint(xs+k*cell).astype(int)-1, 0, len(px)-1)] for k in range(9))/9
        ey = sum(py[np.clip(np.rint(ys+k*cell).astype(int)-1, 0, len(py)-1)] for k in range(9))/9
        for x, sx in _peaks(ex, cell):
            for y, sy in _peaks(ey, cell):
                # Empty square corners carry checker colours while avoiding
                # most piece artwork; picture backgrounds cancel across cells.
                samples = []
                for ox, oy in ((.12,.12),(.88,.12),(.12,.88),(.88,.88)):
                    ix = np.clip(np.rint(x+(cols+ox)*cell).astype(int), 0, w-1)
                    iy = np.clip(np.rint(y+(rows+oy)*cell).astype(int), 0, h-1)
                    samples.append(a[iy, ix])
                squares = np.mean(samples, axis=0)
                contrast = float(np.linalg.norm(np.mean(squares[even], axis=0)-np.mean(squares[~even], axis=0)))
                if contrast<12:
                    continue
                # Suppress alternate-colour website tables with weak grid edges.
                score = contrast*np.sqrt(max(0., sx)*max(0., sy))
                proposals.append((score, x, y, cell))
    proposals.sort(reverse=True)
    result = []
    for score, x, y, cell in proposals:
        box = (round(x/scale), round(y/scale), round((x+8*cell)/scale), round((y+8*cell)/scale))
        # Keep genuinely different locations/sizes, not dozens of pixel shifts.
        if any(max(abs(box[i]-old[i]) for i in range(4))<max(10, cell/scale*.22) for old in result):
            continue
        result.append(box)
        if len(result)>=limit:
            break
    return result


def learn_visible_opening(image, reader):
    """Learn a flat 2D theme only when the complete opening arrangement is visible."""
    fields = [[signature(square_patch(image, r, c)) for c in range(8)] for r in range(8)]
    for row in range(8):
        for col in range(8):
            occupied = float(np.mean(fields[row][col][1])) > .035
            if occupied != (row in (0, 1, 6, 7)):
                return None
    for row in (1, 6):
        reference = fields[row][0][0]
        if any(float(np.mean((fields[row][col][0]-reference)**2))>.05 for col in range(1, 8)):
            return None
    for row in (0, 7):
        if any(float(np.mean((fields[row][a][0]-fields[row][b][0])**2))>.06 for a,b in ((0,7),(1,6),(2,5))):
            return None
    def brightness(row):
        patch = np.asarray(square_patch(image, row, 4).convert("RGB").resize((40, 40)), dtype=float)/255
        mask = fields[row][4][1]>.5
        return float(np.mean(patch[mask])) if np.any(mask) else 0.
    top, bottom = brightness(0), brightness(7)
    if abs(top-bottom)<.13:
        return None
    flipped = top>bottom
    reader.learn(image, flipped)
    return flipped


def find_board(image, reader, origin=(0, 0), previous=None, hint=None):
    """Validate grid proposals with actual chess pieces; refuse empty checkerboards."""
    def candidates():
        if hint:
            ox, oy = origin
            local = (hint[0]-ox,hint[1]-oy,hint[2]-ox,hint[3]-oy)
            if 0<=local[0]<local[2]<=image.width and 0<=local[1]<local[3]<=image.height:
                yield local, True
        for box in board_candidates(image, limit=6):
            yield box, False
    for box, from_hint in candidates():
        crop = image.crop(box)
        reading, alignment, flipped, method = recognize_frame(reader, crop, align=not from_hint)
        placement, confidence, uncertain = reading
        b = chess.Board.empty(); b.set_board_fen(placement)
        if (b.king(chess.WHITE) is None or b.king(chess.BLACK) is None or
                len(b.piece_map())<3 or len(b.piece_map())>32 or len(uncertain)>2):
            try:
                learned_direction = learn_visible_opening(crop, reader)
                learned_crop, learned_alignment = crop, None
                if learned_direction is None:
                    learned_crop, learned_alignment = fit_image_board(crop, return_bounds=True)
                    learned_direction = learn_visible_opening(learned_crop, reader)
                    if learned_direction is None:
                        continue
                reading, _, flipped, method = recognize_frame(reader, learned_crop, align=False,
                                                                      locked=learned_direction)
                alignment = learned_alignment
                placement, confidence, uncertain = reading
                b = chess.Board.empty(); b.set_board_fen(placement)
            except (ValueError, OSError):
                continue
        valid = False
        for turn in (chess.WHITE, chess.BLACK):
            b.turn = turn
            if b.is_valid():
                valid = True
        if not valid:
            continue
        x1, y1, x2, y2 = box
        if alignment:
            x2, y2 = x1+alignment[2], y1+alignment[3]
            x1, y1 = x1+alignment[0], y1+alignment[1]
        ox, oy = origin
        return Detection((x1+ox, y1+oy, x2+ox, y2+oy), reading, flipped, method)
    return None
