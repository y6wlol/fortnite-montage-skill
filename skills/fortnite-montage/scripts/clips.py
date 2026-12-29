"""Looks through raw clips (reads only, never changes them).

    python clips.py scan OUT_DIR CLIP...             one contact sheet per clip, plus hints where the kills may be
    python clips.py zoom OUT_DIR CLIP TIME           every 60th of a second around TIME, to find the exact frame of a hit
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from common import contact_sheet, probe, read_audio, read_frames, save


def sound_peaks(path, count=8):
    """loudest sudden sounds: shots, elimination sounds"""
    x = read_audio(path, 16000, 1)[:, 0]
    n = len(x) // 160
    level = np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(1))
    rise = np.maximum(0, np.diff(np.log(level + 1e-3), prepend=0)) * level
    peaks = []
    for k in np.argsort(-rise):
        if all(abs(k - p) > 25 for p in peaks):
            peaks.append(int(k))
        if len(peaks) == count:
            break
    return sorted(round(p / 100, 2) for p in peaks)


def scan(path, out):
    info = probe(path)
    tall = info["height"] > info["width"]
    w, h = (252, 448) if tall else (448, 252)
    step = max(0.2, info["duration"] / 90)                        # long clips get wider steps, so a sheet stays readable
    frames = read_frames(path, 1 / step, w, h)
    contact_sheet(Path(out) / f"{Path(path).stem}.jpg", frames, [f"{k * step:.2f}" for k in range(len(frames))], 6)
    return dict(file=str(Path(path).resolve()).replace("\\", "/"), **info, sound_peaks=sound_peaks(path) if info["audio"] else [])


def main():
    mode, out, files = sys.argv[1], sys.argv[2], sys.argv[3:]
    if mode == "zoom":
        path, time = files[0], float(files[1])
        start = max(0, time - 0.2)
        frames = read_frames(path, 60, 640, 360, start, 0.4)
        target = Path(out) / f"{Path(path).stem}_{time:.2f}.jpg"
        contact_sheet(target, frames, [f"{start + k / 60:.3f}" for k in range(len(frames))], 4)
        print(target)
        return
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda f: scan(f, out), files))
    save(Path(out) / "clips.json", found)
    for c in found:
        print(f"{Path(c['file']).name}: {c['width']}x{c['height']} {c['fps']:g} fps {c['duration']:.1f} s{' HDR' if c['hdr'] else ''} | loud moments {c['sound_peaks']}")


if __name__ == "__main__":
    main()
