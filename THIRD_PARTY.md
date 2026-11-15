# Third-party software

Silent Chess's original source is licensed GPL-3.0-or-later. It uses the following
unmodified projects. Full notices are included in the source bundle's licenses
directory and the packaged program's resources.

- **Stockfish 19**, the Stockfish developers: GPL-3.0.
  Official binary: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
  Corresponding release source is included in `third_party/stockfish-19`.
  Its source Makefile includes the network download/build instructions.
  https://github.com/official-stockfish/Stockfish
- **python-chess / chess 1.11.2**, Niklas Fiekas and contributors:
  GPL-3.0-or-later. Original source distribution is included under `third_party`.
  https://github.com/niklasf/python-chess
- **Python 3.13**, Python Software Foundation: PSF License, with bundled component
  notices. https://www.python.org/
- **Pillow 12.3.0**, Pillow contributors: HPND and bundled component notices.
  https://github.com/python-pillow/Pillow
- **NumPy 2.5.4**, NumPy developers: BSD-3-Clause and bundled component notices.
  https://github.com/numpy/numpy
- **CustomTkinter 6.0.0**, Tom Schimansky: MIT.
  https://github.com/TomSchimansky/CustomTkinter
- **darkdetect 0.8.0**, Alberto Sottile: BSD-3-Clause.
  https://github.com/albertosottile/darkdetect
- **pystray 0.19.5**, Moses Palmér: LGPL-3.0-or-later.
  Corresponding unmodified source is included under `third_party`.
  https://github.com/moses-palmer/pystray
- **six 1.17.0**, Benjamin Peterson: MIT.
  https://github.com/benjaminp/six
- **PyInstaller 6.22.3**, PyInstaller contributors: GPL-2.0-or-later with its
  bootloader distribution exception. https://pyinstaller.org/

The two supplied reference archives were inspected for interface and workflow
ideas. Their code, browser automation masking and bundled executables are not
part of this app. The supplied board image is used for a recognition test fixture
and derived shape/palette templates.
