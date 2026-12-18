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


def _alternating_edges(pixels):
    """Find straight edges which switch colour direction down the line."""
    # Sample contiguous runs, so text strokes contribute much less than long
    # square borders. A toolbar or window edge usually has only one polarity.
    delta = np.diff(pixels[::3], axis=1)
    rising = np.minimum(np.minimum(delta[:-2], delta[1:-1]), delta[2:]).clip(0, 100)
    falling = (-np.maximum(np.maximum(delta[:-2], delta[1:-1]), delta[2:])).clip(0, 100)
    positive = rising.sum(axis=0, dtype=np.int32)
    negative = falling.sum(axis=0, dtype=np.int32)
    return np.minimum(positive, negative).mean(axis=1)/len(delta)


def _axis_peaks(edges, side, count=5):
    """Best origins for a grid of this size, even at a screen boundary."""
    length = len(edges) + 1 - side
    offsets = np.rint(np.arange(1, 8)*side/8).astype(int) - 1
    # Slices are cheap views. The outside edges may not exist on full-screen
    # boards, so look for the seven internal lines on each axis.
    scores = sum(edges[k:k+length+1] for k in offsets)/7
    radius = max(3, round(side/32))
    result = []
    for _ in range(count):
        at = int(np.argmax(scores))
        if scores[at] <= 0:
            break
        result.append((at, scores[at]))
        scores[max(0, at-radius):at+radius+1] = 0
    return result


def _checker_scores(pixels, proposals):
    """Score many grids together, rejecting stripes and isolated strong edges."""
    x, y, side, weight = np.asarray(proposals).T
    cells = np.arange(8)
    squares = np.zeros((len(proposals), 8, 8, 3), dtype=np.float32)
    for ox, oy in ((.12, .12), (.88, .12), (.12, .88), (.88, .88)):
        ix = (x[:, None] + (cells+ox)*side[:, None]/8).astype(int)
        iy = (y[:, None] + (cells+oy)*side[:, None]/8).astype(int)
        squares += pixels[iy[:, :, None], ix[:, None, :]]
    squares *= .25
    parity = np.where((cells[:, None]+cells) % 2, -1., 1.).astype(np.float32)
    delta = np.einsum("nijk,ij->nk", squares, parity)/32
    contrast = np.linalg.norm(delta, axis=1)
    # Project onto the observed colour difference, including equally bright
    # hues. Adjacent pairs must alternate across the board in both directions.
    projected = np.einsum("nijk,nk->nij", squares, delta)
    threshold = contrast[:, None, None]*3
    horizontal = (-np.diff(projected, axis=2)*parity[:, :-1] > threshold).mean(axis=(1, 2))
    vertical = (-np.diff(projected, axis=1)*parity[:-1, :] > threshold).mean(axis=(1, 2))
    support = np.minimum(horizontal, vertical)
    scores = contrast*weight*support**3
    return [(scores[i], *proposals[i][:3]) for i in np.flatnonzero((contrast >= 10) & (support >= .60))]


def board_candidates(image, limit=14):
    scale = min(1., 1440/max(image.size))
    width, height = (round(n*scale) for n in image.size)
    if min(width, height) < 64 or min(image.size) < 144 or limit <= 0:
        return []
    small = image.resize((width, height), Image.Resampling.BILINEAR, reducing_gap=2.)
    pixels = np.asarray(small if small.mode == "RGB" else small.convert("RGB"), dtype=np.int16)
    px = _alternating_edges(pixels)
    py = _alternating_edges(pixels.transpose(1, 0, 2))
    if min(px.max(), py.max()) < .08:
        return []

    def spread(p):
        # Allow a pixel either side for non-integer zoom. Limit the influence
        # of toolbar lines without clipping a small board out of a wide screen.
        padded = np.pad(p, 1, mode="edge")
        values = np.maximum.reduce([padded[i:i+len(p)] for i in range(3)])
        return np.minimum(values, max(1., float(np.percentile(values, 98))))

    px, py = spread(px), spread(py)
    # The minimum applies to the original board, not the scaled desktop.
    # Search down to eight pixels per cell on large multi-monitor captures.
    proposals = []
    for side in range(max(64, int(144*scale)//4*4), min(width, height)+1, 4):
        xs = _axis_peaks(px, side)
        ys = _axis_peaks(py, side)
        proposals.extend((x, y, side, np.sqrt(sx*sy)) for x, sx in xs for y, sy in ys)

    ranked = []
    for i in range(0, len(proposals), 512):
        ranked.extend(_checker_scores(pixels, proposals[i:i+512]))
    result = []
    for _, x, y, side in sorted(ranked, reverse=True):
        box = (round(x/scale), round(y/scale), round((x+side)/scale), round((y+side)/scale))
        if any(max(abs(a-b) for a, b in zip(box, old)) < max(10, side/scale*.028) for old in result):
            continue
        result.append(box)
        if len(result) >= limit:
            break
    return result


def learn_visible_opening(image, reader):
    """Learn a flat 2D theme only when the complete opening arrangement is visible."""
    fields = [[] for _ in range(8)]
    for row in range(8):
        for col in range(8):
            fields[row].append(signature(square_patch(image, row, col)))
            occupied = float(np.mean(fields[row][col][1])) > .035
            if occupied != (row in (0, 1, 6, 7)):
                return None
    def same_shape(row, a, b, tolerance):
        left, right = fields[row][a][0], fields[row][b][0]
        if np.mean((left-right)**2) <= tolerance:
            return True
        # At small or fractional square sizes a single pixel can separate
        # otherwise identical silhouettes. Compare only the shared interior.
        return any(np.mean((left[:, 2:-2]-right[:, 2+dx:38+dx])**2) <= tolerance
                   for dx in (-2, -1, 1, 2))

    for row in (1, 6):
        if not all(same_shape(row, 0, col, .05) for col in range(1, 8)):
            return None
    for row in (0, 7):
        if not all(same_shape(row, a, b, .06) for a, b in ((0, 7), (1, 6), (2, 5))):
            return None
    def brightness(row):
        # Average over both square colours. A single outlined piece can
        # appear much darker than its peers when a small board is scaled.
        values = []
        for col in range(8):
            patch = np.asarray(square_patch(image, row, col).convert("RGB").resize((40, 40)))
            mask = fields[row][col][1] > .5
            if np.any(mask):
                values.append(float(np.mean(patch[mask]))/255)
        return float(np.median(values)) if values else 0.
    top, bottom = brightness(0), brightness(7)
    if abs(top-bottom)<.13:
        return None
    flipped = top>bottom
    reader.learn(image, flipped, fields=fields)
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
        if not from_hint:
            # Refine before classifying any pieces. Crop from the original
            # desktop so an underestimated bounding box never adds black bands.
            _, (dx, dy, right, _) = fit_image_board(image.crop(box), return_bounds=True)
            x, y = box[:2]
            side = min(right-dx, image.width, image.height)
            left = min(max(0, x+dx), image.width-side)
            top = min(max(0, y+dy), image.height-side)
            box = (left, top, left+side, top+side)
        crop = image.crop(box)
        reading, _, flipped, method = recognize_frame(reader, crop)
        placement, _, uncertain = reading
        b = chess.Board.empty()
        b.set_board_fen(placement)
        if (b.king(chess.WHITE) is None or b.king(chess.BLACK) is None or
                not 3 <= chess.popcount(b.occupied) <= 32 or len(uncertain) > 2):
            try:
                learned_direction = learn_visible_opening(crop, reader)
                if learned_direction is None:
                    continue
                reading, _, flipped, method = recognize_frame(reader, crop, locked=learned_direction)
                b.set_board_fen(reading[0])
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
        ox, oy = origin
        return Detection((x1+ox, y1+oy, x2+ox, y2+oy), reading, flipped, method)
    return None
