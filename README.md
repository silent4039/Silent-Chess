# Silent Chess

Private repository for Silent Chess 1.1, a Windows desktop chess-analysis research app.

## Download

Open this repository's **Releases** page and download the Windows executable.
The corresponding source archive is attached to the same release.
Access to this private repository is required to view or download releases.

## Run

Open the executable and keep a supported complete 2D chessboard visible.
The app finds the board and follows moves automatically. There is no Setup or
embedded Board tab. Pause and Resume control screen watching.
When joining midgame, use Turn to establish whose move it is.

Version 1.1 fixes tracking across matchmaking, new games and board rotations.
See [application details](docs/APP_DETAILS.md) for controls, speed modes,
recognition limits, estimated move grades and Windows capture-visibility limits.

## Build

Windows, Python 3.13:

    python -m pip install -r requirements.txt
    python selftest.py
    python build.py

The build downloads a checksum-verified official Stockfish release if necessary.
Generated binaries and build directories are ignored by Git. The executable is
published as a Release asset rather than committed to this repository.

## Validation

20 automated checks pass, including between-game state resets, stale-result
rejection, flipped-board reacquisition and opening recovery. The most recent
live lifecycle test was stopped before completing its second-game verification.

## License

Original code is GPL-3.0-or-later. See [LICENSE.txt](LICENSE.txt) and
[THIRD_PARTY.md](THIRD_PARTY.md). Corresponding dependency sources and notices are
included under third_party and licenses. Keep the matching source and notices
available alongside binary downloads.
