"""Checks this computer and prepares Python for the montage tools.

    python setup.py              only looks: says what is there and what is missing, installs nothing
    python setup.py --install    downloads the Python packages (about 100 MB, 340 MB on disk) into a private folder

Ask the user before using --install. It prints the Python to use for every other script.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PACKAGES = ["numpy", "scipy", "soundfile", "opencv-python-headless"]
HOME = Path(os.environ.get("MONTAGE_HOME", Path.home() / ".fortnite-montage"))
VENV = HOME / "venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def works(python):
    test = "import numpy, scipy.signal, soundfile, cv2"
    return Path(python).exists() and subprocess.run([str(python), "-c", test], capture_output=True).returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="download the Python packages from PyPI")
    install = ap.parse_args().install
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if missing:
        print("MISSING:", ", ".join(missing))
        print("Install ffmpeg first. Windows: winget install Gyan.FFmpeg | macOS: brew install ffmpeg | Linux: sudo apt install ffmpeg")
        sys.exit(1)

    if not works(PYTHON):
        if not install:
            print(f"NOT SET UP: needs the packages {', '.join(PACKAGES)} from PyPI, in {VENV}. With the user's OK, run: setup.py --install")
            sys.exit(1)
        HOME.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        subprocess.run([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", *PACKAGES], check=True)
        if not works(PYTHON):
            sys.exit("The Python packages did not install correctly.")

    blender = shutil.which("blender") or next(
        (str(p) for p in sorted(Path("C:/Program Files/Blender Foundation").glob("*/blender.exe"), reverse=True)), None
    ) or ("/Applications/Blender.app/Contents/MacOS/Blender" if Path("/Applications/Blender.app").exists() else None)

    print(json.dumps({"python": str(PYTHON).replace("\\", "/"), "cpu_threads": os.cpu_count(), "blender": blender}, indent=1))


if __name__ == "__main__":
    main()
