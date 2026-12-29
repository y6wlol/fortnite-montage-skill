"""Does everything in one go: plan, sound, picture, checks.

    python make.py PROJECT.json OUT.mp4 --draft             a quick preview: half size, 30 fps
    python make.py PROJECT.json OUT.mp4                     the full quality video, only after the user liked the preview
    python make.py PROJECT.json OUT.mp4 --format 9:16       the same edit for TikTok, Shorts and Reels
    ... --small 10                                          also makes OUT-small.mp4, below 10 MB, for sending in a chat
"""
import argparse
import subprocess
import sys
from pathlib import Path

from common import probe, run

HERE = Path(__file__).parent


def step(script, *args):
    return subprocess.run([sys.executable, str(HERE / script), *map(str, args)]).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("out")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--format")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--small", type=float, metavar="MB")
    a = ap.parse_args()
    project, out = Path(a.project).resolve(), Path(a.out).resolve()
    shape = ["--format", a.format] if a.format else []
    timeline = project.parent / (f"timeline-{a.format.replace(':', 'x')}.json" if a.format else "timeline.json")
    sound = project.parent / "work" / "sound.wav"
    if step("plan.py", project, *shape) or step("sound.py", timeline, sound):
        sys.exit(1)
    if step("render.py", timeline, out, "--sound", sound, *(["--draft"] if a.draft else []), *(["--workers", a.workers] if a.workers else [])):
        sys.exit(1)
    bad = step("check.py", timeline, out)
    if a.small:
        small, info = out.with_name(out.stem + "-small.mp4"), probe(out)
        rate = max(300, int(a.small * 8192 * .92 / info["duration"]) - 128)
        size = "scale='min(1280,iw)':-2" if info["width"] > info["height"] else "scale=-2:'min(1280,ih)'"
        run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"{size},fps=30", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{rate}k", "-maxrate", f"{rate * 1.3:.0f}k",
             "-bufsize", f"{rate * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", small])
        print(f"saved {small}, {small.stat().st_size / 2 ** 20:.1f} MB")
    sys.exit(bad)


if __name__ == "__main__":
    main()
