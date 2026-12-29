"""Makes the picture.

    python render.py TIMELINE.json OUT.mp4 --draft          half size, 30 fps: fast, for checking
    python render.py TIMELINE.json OUT.mp4                  full quality
    python render.py TIMELINE.json --look 12.3,14.75,20     only these moments, as one contact sheet (OUT is not needed)

The video is made in short parts. If it stops half way, run the same command again and it carries on.
If --sound FILE.wav is given, the sound is joined to the picture.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np

import effects
from common import contact_sheet, load, run
from effects import F, S, TRANSITIONS, Effects, write_lut
from retime import speed_map

cv2.setNumThreads(2)


class Reader:
    """reads a clip forwards only, so memory stays small. Every picture comes twice: as it is, and with the look"""

    def __init__(self, item, start, width, height, lut):
        self.item, self.start, self.size, self.lut = item, max(0.0, start), (width, height), lut
        self.fps = 120 if item["info"]["fps"] > 90 else 60
        self.n, self.cache, self.flow, self.tries = -1, {}, None, 0
        self.open()

    def open(self):
        (W, H), info = self.size, self.item["info"]
        scale = max(W / info["width"], H / info["height"]) * self.item.get("zoom", 1.0)
        w, h = int(np.ceil(info["width"] * scale / 2) * 2), int(np.ceil(info["height"] * scale / 2) * 2)
        x = int(np.clip(self.item.get("focus_x", 0.5) * w - W / 2, 0, w - W))
        tone = "zscale=t=linear:npl=203,tonemap=hable,zscale=t=bt709:m=bt709:p=bt709:r=tv," if info["hdr"] else ""
        chain = (f"[0:v]{tone}fps={self.fps},scale={w}:{h}:flags=bicubic,crop={W}:{H}:{x}:{(h - H) // 2},format=gbrp,split[a][b];"
                 f"[b]lut3d=file={self.lut}:interp=tetrahedral[c];[a][c]vstack,format=bgr24")
        cmd = ["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{self.start:.4f}", "-i", self.item["file"], "-an", "-filter_complex", chain, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=W * H * 6)

    def frame(self, k):
        k, (W, H) = max(0, k), self.size
        while self.n < k:
            data = self.process.stdout.read(W * H * 6)
            if len(data) < W * H * 6:
                if not self.cache and self.tries < 4:             # ffmpeg could not start (often: no free memory), wait and try again
                    self.tries += 1
                    self.close()
                    time.sleep(0.5 * self.tries)
                    self.open()
                    continue
                if not self.cache:
                    raise RuntimeError(f"no picture in {self.item['file']} at {self.start:.2f} s")
                self.n = 10 ** 9
                break
            self.n += 1
            self.cache[self.n] = np.frombuffer(data, np.uint8).reshape(2 * H, W, 3)
            self.cache.pop(self.n - 10, None)
        return self.cache.get(k, self.cache[min(self.cache, key=lambda q: abs(q - k))])

    def mixed(self, k, look):
        both, H = self.frame(k), self.size[1]
        return cv2.addWeighted(both[:H], 1 - look, both[H:], look, 0)

    def at(self, source, speed, look, out_fps):
        """the clip at this second. Fast: several frames blend like a real shutter. Slow: new frames are made in between"""
        x, advance = max(0.0, (source - self.start) * self.fps), speed * self.fps / out_fps
        if advance >= 1.05:
            m = max(1, int(round(advance * 0.55)))
            picks = [int(round(x - j * advance * 0.55 / m)) for j in range(m)][::-1]
            total = self.mixed(picks[0], look).astype(F)
            for k in picks[1:]:
                cv2.accumulate(self.mixed(k, look), total)
            return total * F(1 / (255 * m))
        a, f = int(x), x - int(x)
        first = self.mixed(a, look)
        if f < 0.04 or speed > 0.97:
            return (first if f < 0.5 else self.mixed(a + 1, look)).astype(F) / 255
        second, (W, H) = self.mixed(a + 1, look), self.size
        if self.flow is None or self.flow[0] != a:
            small = [cv2.resize(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), (W // 2, H // 2), interpolation=cv2.INTER_AREA) for q in (first, second)]
            d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST).calc(*small, None)
            self.flow = (a, cv2.resize(cv2.GaussianBlur(d, (0, 0), 2), (W, H)) * 2)
        d = self.flow[1]
        push = lambda im, k: cv2.remap(im, FX.X + d[..., 0] * F(k), FX.Y + d[..., 1] * F(k), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(F)
        return ((1 - f) * push(first, -f) + f * push(second, 1 - f)) * F(1 / 255)

    def close(self):
        self.process.kill()
        self.process.stdout.close()
        self.process.wait()


# ---------------------------------------------------------------- one frame
FX = T = STYLE = None
READERS, FIRST, CURVES = {}, {}, {}


def prepare(timeline, size, fps, lut):
    global FX, T, STYLE
    T, STYLE = timeline, timeline["style"]
    T.update(W=size[0], H=size[1], out_fps=fps, lut=lut)
    FX = Effects(*size, T["beat"] / 4)
    T["pulses"] = [b * T["beat"] for b in range(int(T["beats"]) + 1) if (b % 4) in T["strong"]] or [b * T["beat"] for b in range(int(T["beats"]) + 1)]
    for item in T["items"]:
        if item["kind"] == "clip":
            CURVES[item["n"]] = speed_map(item, STYLE, T["pulses"])


def on_screen(t):
    """-> item, next item or None, transition, progress"""
    items = T["items"]
    i = max(0, sum(1 for item in items if item["start"] <= t + 1e-6) - 1)
    if i + 1 < len(items):
        before, after = TRANSITIONS[items[i]["out"]]
        if before and t >= items[i]["end"] - before:
            return i, i + 1, items[i]["out"], (t - items[i]["end"] + before) / (before + after)
    if i:
        before, after = TRANSITIONS[items[i - 1]["out"]]
        if t < items[i]["start"] + after:
            return i - 1, i, items[i - 1]["out"], (t - items[i]["start"] + before) / (before + after)
    return i, None, None, 0.0


def point(item, at):
    """a point in the clip (0..1) as a point on the screen, after cropping"""
    W, H, info = T["W"], T["H"], item["info"]
    scale = max(W / info["width"], H / info["height"]) * item.get("zoom", 1.0)
    w, h = info["width"] * scale, info["height"] * scale
    x0 = np.clip(item.get("focus_x", 0.5) * w - W / 2, 0, w - W)
    return float(np.clip(at[0] * w - x0, 0, W)), float(np.clip(at[1] * h - (h - H) / 2, 0, H))


def pulse(t, times, tau):
    d = t - np.asarray(times)
    d = d[(d >= -1e-4) & (d < 0.5)]
    return float(np.exp(-d / tau).sum()) if len(d) else 0.0


def clip_frame(item, t, n):
    times, source, speeds = CURVES[item["n"]]
    now, speed = float(np.interp(t, times, source)), float(np.interp(t, times, speeds))
    if item["n"] not in READERS:
        READERS[item["n"]] = Reader(item, FIRST[item["n"]], T["W"], T["H"], T["lut"])
    reader, U, power, W, H = READERS[item["n"]], FX.U, STYLE["intensity"], T["W"], T["H"]
    over, beat = STYLE["beat_zoom"], pulse(t, T["pulses"], .085)
    zoom, dx, dy, turn, fringe = 1.0 + .035 * over + .034 * beat * over, 0.0, 0.0, .006 * over * np.sin(t * 1.7 + item["n"]), .0008 * over
    centre, past, coming = (W / 2, H / 2), [h for h in item["hits"] if h["time"] <= t + 1e-4], [h for h in item["hits"] if h["time"] > t + 1e-4]
    dim, look = 0.0, 1.0 if over < 1 else .68                    # the over edit saves the full look for the kills
    if past:
        h = past[-1]
        u, name, seed, centre = t - h["time"], h["fx"], int(h["time"] * 997) % 9973, point(item, h["at"])
        big, amount = h.get("drop") or name == "finale", power * (.45 if name == "tap" else 1.0)
        kick, linger = np.exp(-u * 5.5) * amount, np.exp(-max(0, u - .35) * 2.6) * amount
        zoom += .13 * linger + .16 * kick + (.04 * u * power if big else 0)
        dx, dy, turn = np.sin(n * 2.7) * 22 * U * kick, np.cos(n * 3.9) * 18 * U * kick, turn + np.sin(n * 1.9) * .012 * kick
        fringe += .013 * kick
        look, dim = min(1, look + .32 * linger), linger if name not in ("tap", "pop") else .25 * linger
        im = FX.kill(name, reader.at(now, speed, look, T["out_fps"]), u, centre, n, seed, h.get("strength", 1.0) * min(1.2, .35 + .65 * power))
    else:
        im = reader.at(now, speed, look, T["out_fps"])
    dx, dy, turn = (v * STYLE["shake"] for v in (dx, dy, turn))
    if coming and coming[0]["time"] - t < .45:                    # the camera leans in just before a hit
        k = S(t, coming[0]["time"] - .45, coming[0]["time"])
        target = point(item, coming[0]["at"])
        zoom += .07 * k * k * power
        centre = tuple(a + (b - a) * k for a, b in zip(centre, target))
    if dim > .05:
        im = FX.spotlight(im, centre, min(1, dim))
    im = FX.split(FX.move(im, zoom, dx, dy, turn, centre), fringe, centre)
    im = FX.bloom(im, .78 if dim < .1 else .66, (.20 + .25 * over) + .38 * min(1, dim))
    if past:
        h, soft = past[-1], .28 if past[-1]["fx"] == "tap" else 1.0
        im = FX.burst(im, centre, float(np.exp(-(t - h["time"]) * 17)) * soft * STYLE["flash"] * 1.15)
    return im


def scene_frame(item, t):
    """a rendered 3D scene: numbered PNG files at 60 frames a second"""
    files = item.setdefault("files", sorted(Path(T["base"], item["scene"]).glob("*.png")))
    k = int(np.clip(round((t - item["start"]) * item.get("fps", 60)), 0, len(files) - 1))
    im = cv2.imdecode(np.fromfile(files[k], np.uint8), cv2.IMREAD_UNCHANGED)
    im = im[..., :3].astype(F) / (65535 if im.dtype == np.uint16 else 255)
    W, H = T["W"], T["H"]
    scale = max(W / im.shape[1], H / im.shape[0])
    im = cv2.resize(im, (int(np.ceil(im.shape[1] * scale)), int(np.ceil(im.shape[0] * scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    y, x = (im.shape[0] - H) // 2, int((im.shape[1] - W) * item.get("focus_x", .5))
    shots = pulse(t, [item["start"] + s * T["beat"] for s in item.get("shots", [])], .11)
    im = FX.bloom(np.ascontiguousarray(im[y:y + H, x:x + W]), .70, .62)
    return FX.split(FX.move(im, 1.012 + .05 * shots * STYLE["intensity"]), .010 * shots)


def title_frame(item, t, n):
    b, first = (t - item["start"]) / T["beat"], next((i for i in T["items"] if i["kind"] == "clip"), None)
    back = np.zeros((T["H"], T["W"], 3), F)
    if first is not None:                                        # behind the letters: the first clip, slow, dark and out of focus
        if "title" not in READERS:
            READERS["title"] = Reader(first, FIRST["title"], T["W"], T["H"], T["lut"])
        back = READERS["title"].at(FIRST["title0"] + (t - item["start"]) * .35, .35, 1.0, T["out_fps"])
        k = 1 - S(b, item["beats"] - 1, item["beats"])
        small = cv2.resize(back, (T["W"] // 6, T["H"] // 6), interpolation=cv2.INTER_AREA)
        back = back * F(1 - k) + cv2.resize(cv2.GaussianBlur(small, (0, 0), 3 * FX.U + .1), (T["W"], T["H"])) * F(k)
    zoom = 1.06 - .05 * S(b, 0, item["beats"]) + .012 * pulse(t, T["pulses"], .1)
    return FX.bloom(FX.title(FX.move(back, zoom), item["title"], b, item["beats"]), .8, .4)


def base_frame(i, t, n):
    item = T["items"][i]
    return clip_frame(item, t, n) if item["kind"] == "clip" else scene_frame(item, t) if item["kind"] == "scene" else title_frame(item, t, n)


def bars(t):
    """black cinema bars, only around 3D scenes and the title"""
    if T["W"] < T["H"]:
        return 0.0
    return max([S(t, i["start"] - .1, i["start"] + .35) * (1 - S(t, i["end"] - .25, i["end"] + .12)) for i in T["items"] if i["kind"] != "clip"] or [0.0])


def frame(n):
    t = n / T["out_fps"]
    if t >= T["end"]:                                            # after the last clip the song rings out over black
        return np.zeros((T["H"], T["W"], 3), np.uint8)
    i, j, name, p = on_screen(t)
    if name is None:
        im = base_frame(i, t, n)
    else:
        A, B = base_frame(i, t, n), base_frame(j, t, n)
        item, at = T["items"][i], None
        if item["kind"] == "clip" and item["hits"]:
            at = point(item, item["hits"][-1]["at"])
        elif T["items"][j]["kind"] == "clip" and T["items"][j]["hits"] and name == "out-of-3d":
            at = point(T["items"][j], T["items"][j]["hits"][0]["at"])
        im = FX.transition(name, A, B, min(1, max(0, p)), n, int(item["end"] * 1000) % 9973, at, STYLE["flash"])
    im = im * F(S(t, -.02, .30) * (1 - S(t, T["end"] - .9, T["end"] - .05)))
    return FX.finish(im, n, bars(t), .55 + .25 * STYLE["beat_zoom"], 1.0 + .9 * STYLE["beat_zoom"])


# ---------------------------------------------------------------- parts
def open_readers(frames):
    """each clip is opened once per part, at the first second this part needs"""
    for r in READERS.values():
        r.close()
    READERS.clear()
    FIRST.clear()
    for n in frames:
        t = n / T["out_fps"]
        if t >= T["end"]:
            continue
        i, j, _, _ = on_screen(t)
        for k in (i, j):
            if k is None:
                continue
            item = T["items"][k]
            if item["kind"] == "clip":
                s = float(np.interp(t, *CURVES[item["n"]][:2])) - .08
                FIRST[item["n"]] = min(FIRST.get(item["n"], 1e9), s)
            elif item["kind"] == "title":
                clip = next((c for c in T["items"] if c["kind"] == "clip"), None)
                if clip:
                    FIRST["title0"] = max(0.0, clip["in"] - item["beats"] * T["beat"] * .35)
                    FIRST["title"] = min(FIRST.get("title", 1e9), FIRST["title0"] + (t - item["start"]) * .35 - .08)


def make_part(job):
    path, start, stop, quality = job
    if path.exists():
        return stop - start
    frames, half = range(start, stop), path.with_suffix(".tmp.mp4")
    open_readers(frames)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{T['W']}x{T['H']}", "-r", str(T["out_fps"]), "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", *quality, "-g", str(T["out_fps"]), "-threads", "3",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", str(half)]
    out = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in frames:
        out.stdin.write(frame(n).tobytes())
    out.stdin.close()
    for r in READERS.values():
        r.close()
    READERS.clear()
    if out.wait():
        raise RuntimeError("ffmpeg could not write a part")
    half.replace(path)                                           # only whole parts get their final name
    return stop - start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timeline")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--look")
    ap.add_argument("--sound")
    ap.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 4) // 3)))
    a = ap.parse_args()
    path = Path(a.timeline).resolve()
    timeline = load(path)
    os.chdir(path.parent)                                        # so the lookup table has a short, simple path for ffmpeg
    work = Path("work")
    work.mkdir(exist_ok=True)
    small = a.draft or a.look
    size = tuple(x // 2 for x in (timeline["width"], timeline["height"])) if small else (timeline["width"], timeline["height"])
    fps = 30 if a.draft else timeline["fps"]
    lut = f"work/{timeline['style']['look']}.cube"
    write_lut(lut, timeline["style"]["look"])

    if a.look:
        prepare(timeline, size, fps, lut)
        moments, images = [float(x) for x in a.look.split(",")], []
        for t in moments:
            open_readers([int(round(t * fps))])
            im = frame(int(round(t * fps)))
            images.append(cv2.resize(im, (im.shape[1] * 540 // im.shape[0], 540) if im.shape[0] > im.shape[1] else (480, 480 * im.shape[0] // im.shape[1])))
        open_readers([])
        target = work / "look.jpg"
        contact_sheet(target, images, [f"{t:.2f}" for t in moments], 4 if size[0] > size[1] else 8)
        print(target.resolve())
        return
    if not a.out:
        sys.exit("say where to save the video")

    code = b"".join(Path(__file__).with_name(f).read_bytes() for f in ("render.py", "effects.py", "retime.py"))
    key = hashlib.sha1(path.read_bytes() + code + str((size, fps)).encode()).hexdigest()[:10]
    parts = work / f"parts_{key}"                                # a change in the plan or the code means new parts
    parts.mkdir(exist_ok=True)
    total, length = int(round(timeline["length"] * fps)), fps * 4
    quality = ["-preset", "veryfast", "-crf", "24"] if a.draft else ["-preset", "medium", "-crf", "16"]
    jobs = [(parts / f"{k:04d}.mp4", s, min(total, s + length), quality) for k, s in enumerate(range(0, total, length))]
    began, done = time.time(), 0
    with get_context("spawn").Pool(a.workers, prepare, (timeline, size, fps, lut)) as pool:
        for count in pool.imap(make_part, jobs):
            done += count
            print(f"{done}/{total} frames, {time.time() - began:.0f} s", flush=True)
    listing = parts / "list.txt"
    listing.write_text("".join(f"file '{j[0].name}'\n" for j in jobs))
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing]
    cmd += ["-i", a.sound, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k" if a.draft else "320k"] if a.sound else []
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    run(cmd + ["-c:v", "copy", "-movflags", "+faststart", out])
    print(f"saved {out.resolve()}, {out.stat().st_size / 2 ** 20:.1f} MB")
    shutil.rmtree(parts)


if __name__ == "__main__":
    main()
