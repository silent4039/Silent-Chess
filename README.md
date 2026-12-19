# Silent Chess

Silent Chess is a Windows desktop app for local chess analysis. It finds a
visible 2D chessboard, follows moves and shows Stockfish suggestions.
Use it for study and games where engine assistance is permitted.

<img src="docs/control-panel.png" width="378" alt="Silent Chess showing a knight move, the recognised board and analysis controls">

## Download

Download [SilentChess.exe from the latest release](https://github.com/silent4039/Silent-Chess/releases/latest/download/SilentChess.exe).
The matching source archive and SHA256SUMS.txt are included with the release.

## Controls

- **F2** shows or hides the controls globally; watching continues while hidden.
- The knight tray icon reopens the controls and provides Pause / Resume and Quit.
- Closing the panel hides it to the tray. Use **Quit Silent Chess** to exit.
- **Show on screen share** starts off. The controls and arrows use Windows capture
  exclusion where the recorder supports it. This does not cover every capture method.
- Watching starts automatically. Check the miniature board to verify the
  pieces and orientation. **Rescan** searches all displays and resumes watching.
- **Side to move** lets you confirm an estimated turn marked with a question
  mark. In Auto, the first observed move can correct the estimate.
- **Suggest for** defaults to **Both**. Green arrows show White's moves and
  purple arrows show Black's. Pick one colour to limit the arrows to its turns.
- **Simulated Elo** is always visible. Drag the slider or type a value from
  100 to 3000 and press Enter. **Use best move** restores maximum strength
  and keeps your last Elo setting.

Exit older copies from their tray menus before opening the executable so F2
is available. For an unfamiliar 2D theme, display the starting position once.
The app retries a failed engine search on the same position. If **Engine error**
persists, select **Rescan** to restart detection and analysis.
Move grades and simulated Elo are estimates.

See [application details](docs/APP_DETAILS.md) for recognition limits, speed modes,
capture support, and game-switch recovery. This release is for Windows only.

## Build

Windows with Python 3.13:

    python -m pip install -r requirements.txt
    python selftest.py
    python build.py

The build downloads a checksum-verified official Stockfish release if needed.
Generated executables and build directories are ignored by Git; binaries are
distributed as release assets.

## Validation

The self-tests include small boards on wide desktops, negative monitor origins,
flipped positions at fractional scale, captures, turn recovery, rescan and
unchanged frames. Windows integration tests also exercise the tray, capture
settings and F2 registration. Close other copies before running the full suite.

## License

Original code is GPL-3.0-or-later. See [LICENSE.txt](LICENSE.txt) and
[THIRD_PARTY.md](THIRD_PARTY.md). Corresponding dependency sources and notices are
included under third_party and licenses. Keep the matching source and notices
available alongside executable downloads.
