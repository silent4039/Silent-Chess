# Silent Chess

Silent Chess follows a visible 2D chessboard on Windows. The panel previews
the position from the recognised pieces. Check this preview and the orientation
below it if a suggestion looks wrong.

## Run

Open SilentChess.exe and keep the complete board visible. Watching starts
automatically. Green arrows represent White and purple arrows represent Black.
Pause stops capture and clears the suggestion. Resume checks the board again.
Rescan starts a new search across all displays, even when paused. The app
tries to retain the move history when the same position is found again.
If the control window covers
the detected board it minimises itself. Restoring it keeps watching enabled and
gives you three seconds to move the panel aside or press Pause.

## Windows tray controls

Press **F2** anywhere in Windows to show or hide the controls. Hiding the controls
keeps board watching and arrows running. Holding F2 does not repeatedly toggle.
The shortcut is released when you quit. If another app already owns F2, the
controls show "F2 unavailable" and the tray menu remains usable.

Version 1.2 removes the main window from the Windows taskbar and Alt+Tab list.
The knight icon stays in the notification area beside the clock (it may be
inside the up-arrow overflow). Left-click it to reopen the controls. Right-click
for Show controls, Hide controls, Pause / Resume watching, and Quit Silent Chess.
The close button and Hide to tray hide the panel while watching continues.
Use Quit Silent Chess in the tray menu to exit fully. If the tray cannot start,
the app keeps its normal taskbar button and close-to-exit behaviour.

**Side to move** tracks a new game automatically. A still image taken midgame
may fit either turn. A question mark marks the estimate until a legal move
resolves it. Select White or Black once to confirm the turn yourself.
**Suggest for** controls which side receives suggestions regardless of which
colour is at the bottom of the screen. It defaults to **Both**.

If a search fails or returns no usable move, Silent Chess retries once even
when the board stays still. A disconnected Stockfish process is replaced on
the next request. For persistent failures the panel shows **Engine error**
and an explanation. Press **Rescan** to try the current board again.

## Switching games

Version 1.1 fixes recovery after matchmaking. Losing the board invalidates old
engine/vision results and clears the active game, orientation and cached frames,
while keeping learned piece styles and your settings. It checks the last known
board location before doing a full-screen search. A resumed existing game can
recover its known move history; a new opening starts a fresh session. A board
rotation or flipped colour assignment is handled without restarting the app.

If the first opening frame was missed, the shortest plausible opening history
through three plies can supply the turn and castling rights. A still image
cannot prove unseen moves, so joining much later may still require setting Turn.
The watcher timers recover after callback errors.

## Speed

- **Bullet:** a 60 ms engine-search budget, frequent pixel checks and short UI polls.
- **Fast:** a 160 ms search budget.
- **Deep:** a 550 ms search budget.

The engine starts while the first search runs. The detector looks for long
edges that reverse colour repeatedly, then checks the alternating pattern in
both directions. It refines the grid at the original screen resolution before
reading pieces. After repeated misses the watcher spaces out full-screen
searches. Rescan clears this delay.

Once a board is
located, a persistent Windows region-capture buffer avoids copying the whole
desktop for each frame. A new position needs two matching readings. After
confirmation, identical frames skip conversion and recognition. Changed frames
are compared against each square's last classified pixels so gradual changes
can accumulate. Only changed squares need classification. Move tracking checks
legal moves from vacated squares and accepts up to two uniquely recoverable
moves between scans.

The panel shows Stockfish's evaluation from White's perspective and its search
depth. **Search** is the engine time. **Update** runs from the first observed
frame of the position to the displayed result, or from a settings change
when reanalysing. Neither measurement includes time before the first reading.

The earlier controlled live Windows test measured **187–483 ms warm updates, median about
210 ms**, across six moves, with an initial board acquisition of about 1.8 s.
The engine itself took around 60–75 ms in Bullet mode. These are measurements on
this test computer, not guaranteed timings. Animation, CPU load, unusual art,
window movement and very rapid premoves can still delay or confuse a visual
reader. Bullet mode prioritises speed over search depth; it cannot promise
instant or flawless bullet assistance.

## Strength and grades

**Use best move** is enabled by default. Drag the **Simulated Elo** slider in
50-point steps or enter an exact value from 100 to 3000 and press Enter.
Either action selects simulated strength. Turning **Use best move** back on
preserves that value. Simulated strength is an uncalibrated engine setting.

The control window and the arrow destination show a move-quality badge:

| Badge | Estimate |
| --- | --- |
| !! Brilliant | Near-best analysed sacrifice with material conceded in the PV |
| ! Great | Near-best move with a large gap to the next analysed move |
| star Best | Within 12 centipawns of the best analysed move |
| check Excellent | Loss at most 35 centipawns |
| dot Good | Loss at most 80 centipawns |
| ?! Inaccuracy | Loss at most 150 centipawns |
| ? Mistake | Loss at most 300 centipawns |
| ?? Blunder | Larger loss |

These are transparent engine heuristics, **not official Chess.com grades**.
Brilliant is deliberately conservative: the short analysed line must concede
at least 180 centipawns of net material while the engine still evaluates the
move favourably. Shallow analysis can change both the recommendation and grade.

## Screen-share visibility

**Show on screen share** is off every time the app starts. Version 1.4 applies
Windows' WDA_EXCLUDEFROMCAPTURE setting automatically to Silent Chess's own
control window and overlay before showing them, then reapplies it on reopening.
It does not change the chess game's window. Turning it on restores normal
capture visibility for the current session. The earlier local Windows test successfully removed arrow pixels
from a supported capture while the overlay remained displayed locally.

This uses the documented Windows display-affinity API, supported for exclusion
on Windows 10 version 2004 and later. Behaviour depends on the capture software
and method. It is not an assurance against every recorder, camera or capture
path, and it does not hide the process or make it undetectable.
Microsoft documentation:
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity

## Recognition and privacy

The supplied picture-background piece style is built in. A clear flat 2D theme
can be learned automatically from its complete standard starting position. A
learned theme is reused locally. An unfamiliar theme first seen midgame may
require displaying its opening position once. This is not a universal recogniser
for every artistic or 3D set. Keep one complete board visible at a useful size.
Repeated failed reads trigger an automatic search for the board again.

A new game gets normal starting castling rights. Midgame picture reads cannot
reconstruct unseen castling or en passant history; those rights are initially
omitted. Unknown/ambiguous positions clear stale arrows while reading resumes.

Screen images stay in memory and are not uploaded. The compatible learned-piece
cache remains at %LOCALAPPDATA%/ChessLab/pieces-v2.npz. Ctrl+E exports a local
research log. The executable includes Stockfish 19 and runs without a browser
extension, debugging port or network connection.

## Source, build and validation

Original code is GPL-3.0-or-later. The source bundle includes dependency notices,
corresponding Stockfish source and the python-chess source distribution.
On Windows with Python 3.13:

    python -m pip install -r requirements.txt
    python selftest.py
    python build.py

The build downloads the exact official Stockfish 19 release if needed and checks
its SHA-256. The result is dist/SilentChess.exe. The packaged program supports
`SilentChess.exe --self-test result.json` for the automated checks.
An optional final argument selects a test pattern, for example
`SilentChess.exe --self-test capture.json "*capture*"`.

The tests cover automatic board finding and relocation, automatic theme learning,
changed-square caching, ownership and both-turn updates, quality heuristics,
special moves and the engine. live_smoke.py is the developer's real-window test:
it displays a local test board and checks visible arrow pixels through a move
sequence, as well as capture exclusion. The separate live test JSON records the
measurements. It tests a controlled local board, not every online theme or recorder.

Version 1.3 passes 24 automated checks, including native F2 message delivery,
shortcut conflicts and release on quit, native tray registration,
taskbar window styles, hide/reopen without pausing, pause/resume, clean quit,
recovery after tray failure, matchmaking state reset,
stale async-result rejection, flipped reacquisition and opening recovery. The
new live lifecycle check was stopped with Escape after checkmate and the
matchmaking gap; it did not complete the next-game visual verification.

Version 1.4 adds two checks for the default native capture-exclusion flags on
the controls and arrows, reopening and visibility toggles, and keeping arrows
out of the board reader if Windows cannot apply exclusion. These check Windows'
reported setting; they do not certify every screen-sharing application.
