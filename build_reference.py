"""Build shape/palette templates from the user's supplied board image."""
import sys
import numpy as np
import chess
from PIL import Image
from core import palette_signature, square_patch, screen_square, resource


def main(filename):
    image = Image.open(filename).convert("RGB").crop((9, -5, 880, 866))
    board = chess.Board("rnb1kbnr/pppp1ppp/5q2/2P1p3/8/6P1/PP1PPP1P/RNBQKBNR w - - 0 1")
    palette = np.array([(249, 249, 249), (209, 208, 207), (92, 89, 87), (71, 69, 67), (37, 35, 33)], dtype=np.float32)
    features, symbols = [], []
    for row in range(8):
        for col in range(8):
            p = board.piece_at(screen_square(row, col))
            symbols.append(p.symbol() if p else ".")
            features.append(palette_signature(square_patch(image, row, col), palette))
    # Multiple examples retain shading and antialiasing variation; a zero
    # template covers empty squares on an entirely different background.
    features.append(np.zeros_like(features[0])); symbols.append(".")
    np.savez_compressed(resource("reference_pieces.npz"), features=np.stack(features),
                        symbols=np.array(symbols), palette=palette)
    image.save(resource("reference_fixture.png"))


if __name__ == "__main__":
    main(sys.argv[1])
