# Silent Chess

Silent Chess 1.4 is a Windows desktop app that finds a supported visible 2D
chessboard, follows moves, and draws suggested moves on that board.
This repository and its release downloads are private.

## Download and share

Download [SilentChess.exe from the latest release](https://github.com/silent4039/Silent-Chess/releases/latest/download/SilentChess.exe).
The matching source archive and SHA-256 checksums are attached to the same release.
Friends need access to this private repository before a shared link will work.
Add them as collaborators in the repository settings; sharing the link alone
does not grant access.

## Controls

- **F2** shows or hides the controls globally; watching continues while hidden.
- The knight tray icon reopens the controls and provides Pause / Resume and Quit.
- Closing the panel hides it to the tray. Use **Quit Silent Chess** to exit.
- **Show on screen share** starts off. The controls and arrows use Windows capture
  exclusion where the recorder supports it. This does not cover every capture method.
- Watching starts automatically. There is no Setup page or embedded Board tab.

Exit older copies before opening the latest executable. When joining midgame,
use Turn to establish whose move it is. Estimated move grades and simulated Elo
are app heuristics, not official platform ratings or grades.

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

The packaged v1.4 executable passed two native capture checks covering startup,
reopening, visibility toggles, and reader fallback. Board tracking and tray
regression checks also passed. Full checks include F2 registration; close other
copies before running them so the shortcut is available. See application details
for the limits of the earlier live board tests.

## License

Original code is GPL-3.0-or-later. See [LICENSE.txt](LICENSE.txt) and
[THIRD_PARTY.md](THIRD_PARTY.md). Corresponding dependency sources and notices are
included under third_party and licenses. Keep the matching source and notices
available alongside executable downloads.
