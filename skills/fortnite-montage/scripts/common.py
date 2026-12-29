"""Small helpers shared by every montage script."""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

SR = 48000                                    # sample rate of everything we make
FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}


def run(cmd, **kw):
    result = subprocess.run([str(c) for c in cmd], capture_output=True, **kw)
    if result.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {result.stderr.decode(errors='replace')[-1500:]}")
    return result.stdout


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def write_image(path, image, quality=90):
    """cv2.imwrite cannot handle every Windows path, this can"""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(Path(path).suffix, image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tofile(str(path))


def probe(path):
    """size, frame rate and length of a clip"""
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    num, den = map(int, video["avg_frame_rate"].split("/"))
    return dict(
        width=video["width"], height=video["height"], fps=round(num / max(den, 1), 3),
        duration=float(video.get("duration") or info["format"]["duration"]),
        audio=any(s["codec_type"] == "audio" for s in info["streams"]),
        hdr=video.get("color_transfer") in ("smpte2084", "arib-std-b67"),
    )


def read_audio(path, sr=SR, channels=2):
    raw = run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", channels, "-ar", sr, "-f", "f32le", "-"])
    return np.frombuffer(raw, "<f4").reshape(-1, channels)


def read_frames(path, fps, width, height, start=0.0, length=None):
    """a short piece of video as an array, for contact sheets"""
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}"] + (["-t", f"{length:.3f}"] if length else [])
    cmd += ["-i", path, "-an", "-vf", f"fps={fps},scale={width}:{height}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    return np.frombuffer(run(cmd), np.uint8).reshape(-1, height, width, 3)


def contact_sheet(path, images, labels, columns):
    """many small pictures in one, each with its time written on it"""
    tiles = []
    for image, label in zip(images, labels):
        tile = np.array(image)                                   # a copy: frames from ffmpeg are read-only
        cv2.putText(tile, label, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(tile, label, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    while len(tiles) % columns:
        tiles.append(np.zeros_like(tiles[0]))
    write_image(path, np.vstack([np.hstack(tiles[k:k + columns]) for k in range(0, len(tiles), columns)]), 88)


def smooth(x, a=0.0, b=1.0):
    """0 before a, 1 after b, a soft S-curve in between"""
    k = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)
