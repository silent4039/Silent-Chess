"""Build on Windows with Python 3.13: python build.py [--onedir]."""
import hashlib
from pathlib import Path
import subprocess
import sys
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
URL = "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-windows-x86-64-universal.zip"
SHA = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"


def main():
    engine = HERE / "stockfish.exe"
    if not engine.exists():
        archive = HERE / "stockfish-release.zip"
        urllib.request.urlretrieve(URL, archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
            raise RuntimeError("Engine release checksum mismatch")
        with zipfile.ZipFile(archive) as z:
            name = next(n for n in z.namelist() if n.endswith("stockfish-windows-x86-64-universal.exe"))
            engine.write_bytes(z.read(name))
    mode = "--onedir" if "--onedir" in sys.argv else "--onefile"
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", mode,
               "--windowed", "--name", "SilentChess", "--icon", str(HERE / "icon.ico"),
               "--hidden-import", "PIL._tkinter_finder", "--collect-data", "customtkinter",
               "--hidden-import", "pystray._win32",
               "--add-binary", f"{engine};."]
    for name in ("reference_pieces.npz", "reference_fixture.png", "icon.ico", "icon.png", "logo.svg", "LICENSE.txt", "THIRD_PARTY.md"):
        command.extend(["--add-data", f"{HERE / name};."])
    command.extend(["--add-data", f"{HERE / 'licenses'};licenses"])
    command.append(str(HERE / "app.py"))
    subprocess.run(command, cwd=HERE, check=True)


if __name__ == "__main__":
    main()
