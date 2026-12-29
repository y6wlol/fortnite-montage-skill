"""Makes the soundtrack: the song (cut and filtered to fit), the clips' own sound, and designed effects.

    python sound.py TIMELINE.json OUT.wav

Every effect is generated here, so there is nothing to download and nothing to credit. To use your own sounds, add
"sounds": {"kill": "my_kill.wav", "transition": "my_whoosh.wav"} to the project.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
import scipy.signal as ss
import soundfile as sf
from scipy.ndimage import minimum_filter1d, uniform_filter1d

from common import SR, load, read_audio, smooth
from effects import TRANSITIONS
from retime import speed_map

rng = np.random.default_rng(3)
n_of = lambda seconds: int(round(seconds * SR))
db = lambda d: 10 ** (d / 20)


# ---------------------------------------------------------------- building sounds
def band(x, kind, freq, order=2):
    return ss.sosfilt(ss.butter(order, freq, kind, fs=SR, output="sos"), x, axis=0)


def norm(x):
    return x / (np.abs(x).max() + 1e-9)


def noise(d):
    return rng.normal(0, 1, (n_of(d), 2))


def fade(x, a=.002, b=.05):
    """every sound starts and ends in silence: one that is chopped off is heard as a mistake"""
    x = np.array(x, float)
    i, o = min(len(x) // 2, n_of(a)), min(len(x) // 2, n_of(b))
    x[:i] *= np.linspace(0, 1, i)[:, None]
    x[-o:] *= (np.linspace(1, 0, o) ** 2)[:, None]
    return x


def boom(d=1.6, high=110, low=34, tau=.45):
    t = np.arange(n_of(d)) / SR
    x = np.sin(2 * np.pi * np.cumsum(low + (high - low) * np.exp(-t / .07)) / SR) * np.exp(-t / tau)
    return fade(np.repeat(np.tanh(x * 1.6)[:, None], 2, 1), .001, d * .3)


def shot(weight=1.0):
    """a pump shotgun: a sharp crack, a body and a short tail"""
    d = .7
    t = np.arange(n_of(d))[:, None] / SR
    crack = band(noise(d), "high", 1800) * np.exp(-t / .012)
    body = band(noise(d), "band", [160, 1400]) * np.exp(-t / .055) * 1.4
    tail = band(noise(d), "band", [300, 3500]) * np.exp(-t / .19) * .22
    return fade(norm(np.tanh((norm(crack) * .9 + norm(body) * weight + norm(tail) * .35) * 1.8)), .0005, .3)


def confirm(root=880.0):
    """a short two-note chime, the "got him" sound"""
    out = np.zeros((n_of(.7), 2))
    for k, (f, at) in enumerate(((root, 0), (root * 1.4983, .07))):
        t = np.arange(n_of(.6)) / SR
        x = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / q) for r, a, q in ((1, 1, .16), (2.01, .4, .09), (3.02, .18, .05)))
        out[n_of(at):n_of(at) + len(x), :] += x[:, None] * (.7 + .3 * k)
    return fade(norm(out), .002, .2)


def glass(d=.9, seed=0):
    """many tiny pieces of high, ringing glass"""
    r, out = np.random.default_rng(seed), np.zeros((n_of(d), 2))
    for k in range(70):
        at, f = r.random() ** 2.2 * d * .7, 2200 * 2 ** (r.random() * 2.1)
        t = np.arange(n_of(.18)) / SR
        x = np.sin(2 * np.pi * f * t + r.random() * 6) * np.exp(-t / (.012 + .05 * r.random())) * (.3 + .7 * r.random()) * (1 - at / d)
        i, pan = n_of(at), r.random()
        m = min(len(x), len(out) - i)
        out[i:i + m] += x[:m, None] * [1 - pan * .7, .3 + pan * .7]
    crack = band(noise(d), "high", 3000) * np.exp(-np.arange(n_of(d))[:, None] / SR / .02)
    return fade(norm(norm(out) + norm(crack) * .5), .0005, .3)


def zap(d=.9, seed=0):
    """lightning: crackling noise over a deep rumble"""
    r, t = np.random.default_rng(seed), np.arange(n_of(d)) / SR
    steps = np.maximum(0, r.random(int(d / .012) + 2) - .35) * 1.6
    gate = np.interp(t, np.arange(len(steps)) * .012, steps)
    x = band(noise(d), "band", [900, 9000]) * (gate * np.exp(-t / .16))[:, None]
    return fade(norm(norm(x) + norm(band(noise(d), "low", 220)) * (np.exp(-t / .35))[:, None] * .6), .0005, .4)


def whoosh(d, low, high, peak=.55):
    u = np.linspace(0, 1, n_of(d))
    shape = np.where(u < peak, (u / peak) ** 2.2, ((1 - u) / (1 - peak)) ** 1.6)
    pan = np.stack([np.cos(u * np.pi / 2), np.sin(u * np.pi / 2)], 1)
    return fade(norm(band(noise(d), "band", [low, high]) * shape[:, None] * (.35 + pan)), .01, .05)


def riser(d):
    u = np.linspace(0, 1, n_of(d))
    x = sum(band(noise(d), "band", [a, b]) * w[:, None] for a, b, w in ((250, 900, (1 - u) * u ** 1.2 * 2), (900, 3500, u ** 2), (3500, 11000, u ** 3.5)))
    tone = np.sin(2 * np.pi * np.cumsum(90 + 520 * u ** 2.3) / SR) * u ** 2 * .4
    return fade(norm(x) * .8 + tone[:, None], .02, .006)


def blip(f=1500, d=.05):
    t = np.arange(n_of(d)) / SR
    return fade(np.repeat((np.sin(2 * np.pi * f * t) * np.exp(-t / (d * .3)))[:, None], 2, 1), .001, .01)


def static(d, hold=.0012):
    x = noise(d)
    k = max(1, n_of(hold))
    return fade(norm(np.repeat(x[::k], k, 0)[:n_of(d)]), .001, .01)


# ---------------------------------------------------------------- mixing
class Mix:
    def __init__(self, length):
        self.n = n_of(length)
        self.t = np.arange(self.n) / SR
        self.dry, self.room = np.zeros((self.n, 2)), np.zeros((self.n, 2))
        self.duck = np.ones(self.n)

    def put(self, x, time, level, room=0.0, pan=0.0):
        i = n_of(time)
        a = max(0, -i)
        m = min(len(x) - a, self.n - i - a)
        if m <= 0:
            return
        y = x[a:a + m] * level * np.array([min(1, 1 - pan), min(1, 1 + pan)])
        if a + m < len(x):                                       # does not fit any more: fade instead of cutting
            c = min(n_of(.03), m)
            y[m - c:] *= np.linspace(1, 0, c)[:, None]
        self.dry[i + a:i + a + m] += y
        self.room[i + a:i + a + m] += y * room

    def push_down(self, time, amount, tau):
        """the song makes way for a hit"""
        i = max(0, n_of(time))
        m = min(self.n - i, n_of(tau * 7))
        if m > 0:
            self.duck[i:i + m] = np.minimum(self.duck[i:i + m], 1 - amount * np.exp(-np.arange(m) / SR / tau))


def build_song(T, mix):
    """the song, joined on the beat, then automated: filters, stutters, tape stops, reversed drops"""
    style, B, t = T["style"], T["beat"], mix.t
    remix = style["remix"]
    song, sr = sf.read(T["song"], always_2d=True)
    assert sr == SR
    out, x = np.zeros((mix.n, 2)), n_of(.012)
    for k, s in enumerate(T["sections"]):
        lead = .010 if k else 0
        i, j = n_of(s["out"] * B - lead), n_of(T["first_beat"] + s["song"] * B - lead)
        m = min(n_of(s["beats"] * B) + x, mix.n - i, len(song) - j)
        if m <= 2 * x:
            continue
        part = song[j:j + m].copy()
        if k:
            part[:x] *= np.sin(np.linspace(0, np.pi / 2, x))[:, None]
        part[-x:] *= np.cos(np.linspace(0, np.pi / 2, x))[:, None]
        out[i:i + m] += part
    original = out.copy()
    piece = lambda time, d: original[max(0, n_of(time)):max(0, n_of(time)) + n_of(d)]

    def stutter(time, size, count, source=None):
        for k in range(count):
            y, i = fade(piece(time if source is None else source, size), .0015, .004), n_of(time + k * size)
            m = min(len(y), mix.n - i)
            if i >= 0 and m > 0:
                out[i:i + m] = y[:m]

    def tape_stop(time, d):
        q = np.linspace(0, 1, n_of(d))
        pos = n_of(time) + np.cumsum((1 - q) ** 1.15)
        k = np.minimum(pos.astype(int), len(original) - 2)
        f = (pos - k)[:, None]
        y, i = (original[k] * (1 - f) + original[k + 1] * f) * (1 - q ** 6)[:, None], n_of(time)
        m = min(len(y), mix.n - i)
        out[i:i + m] = y[:m]

    # filter: 0 = only deep bass ... 4 = fully open. gain: 0..1
    cut, gain = [(-1, 4.0)], [(-1, 1.0)]
    hits = [h for item in T["items"] for h in item.get("hits", [])]
    big = [h["time"] for h in hits if h.get("drop") or h["fx"] == "finale"]
    for time in big:
        deep = 4 - 3.4 * min(1, remix + .2)
        cut += [(time - 1.2 * B, 4), (time - .5 * B, deep), (time - .012, deep), (time - .003, 4)]
        gain += [(time - 1.2 * B, 1), (time - .4 * B, .75), (time - .1 * B, 1 - .85 * min(1, remix + .2)), (time - .01, 1 - .85 * min(1, remix + .2)), (time - .003, 1)]
    for item in T["items"]:
        a, b = item["start"], item["end"]
        if item["kind"] == "scene":                             # slow motion in 3D: the song goes under water and comes back
            shots = [a + s * B for s in item.get("shots", [])] or [a + .55 * (b - a)]
            cut += [(a - .02, 4), (a + .05, .6), (a + .3 * (b - a), .4), (shots[0] - .05, 2.4), (shots[-1], 2.4), (shots[-1] + .03, 0), (b - .4, 1.0)]
            gain += [(a - .02, 1), (a + .05, .9), (shots[0] - .4, .8), (shots[-1] - .05, .2), (shots[-1] + .05, 0), (min(b - .3, shots[-1] + B), .3), (b - .1, .6)]
            if remix >= .5:
                stutter(a - B / 2, B / 8, 4)
        if item["kind"] == "title":
            cut += [(a, 2.0), (b - .3, 3.4), (b, 4)]
        if item["out"] == "tape" and remix > 0:
            tape_stop(b - .52, .52)
        for h in item.get("hits", []):
            if h["fx"] == "strobe" and remix >= .5:
                stutter(h["time"], B / 4, 4)
            elif h["fx"] == "duo" and remix >= .5:
                stutter(h["time"] + B / 4, B / 8, 4, h["time"])
    if remix >= .5:
        for time in big:                                         # the drop played backwards pulls you into the drop
            d = min(2 * B, 1.2)
            y, i = piece(time, d)[::-1], n_of(time - d)
            if i > 0 and len(y):
                out[i:i + len(y)] = out[i:i + len(y)] * .45 + band(y, "high", 220) * (np.linspace(0, 1, len(y)) ** 2.4)[:, None] * .7 * remix
    if T["length"] > T["end"] + .5:                              # the song plays on over black, then fades
        cut += [(T["end"], 4), (T["length"], 2.2)]
        gain += [(T["end"], 1)] + [(T["end"] + (T["length"] - T["end"]) * u, float(np.cos(u * np.pi / 2) ** 1.7)) for u in np.linspace(.15, 1, 10)]
    curve = lambda points: np.interp(t, *zip(*sorted(points, key=lambda p: p[0])))
    pos, result = np.clip(curve(cut), 0, 4), np.zeros_like(out)
    for k, f in enumerate((180, 420, 1100, 4000, 0)):
        result += (band(out, "low", f, 3) if f else out) * np.clip(1 - np.abs(pos - k), 0, 1)[:, None]
    return result * curve(gain)[:, None]


def add_game_audio(T, mix):
    """the clips' own sound follows the speed of the picture, and gets out of the way of the designed hits"""
    level = T["style"]["game_audio"]
    for item in T["items"]:
        if item["kind"] != "clip" or not item["info"]["audio"] or level <= 0:
            continue
        audio = read_audio(item["file"])
        times, source, speeds = speed_map(item, T["style"], [b * T["beat"] for b in range(int(T["beats"]) + 1)] if T["style"]["pulse"] else ())
        i, j = max(0, n_of(item["start"] - .1)), min(mix.n, n_of(item["end"] + .05))
        t = mix.t[i:j]
        s, v = np.interp(t, times, source) * SR, np.interp(t, times, speeds)
        k = np.clip(s.astype(int), 0, len(audio) - 2)
        x = audio[k] * (1 - (s - k)[:, None]) + audio[k + 1] * (s - k)[:, None]
        x = x * (np.clip(1.25 - v * .22, .25, 1) * np.clip(v / .35, 0, 1) * level)[:, None]
        for h in item["hits"]:
            x = x * (1 - .5 * T["style"]["sfx"] * np.exp(-np.maximum(0, t - h["time"]) / .25) * (t >= h["time"]))[:, None]
        mix.put(fade(x, .03, .06), i / SR, 1.0, .10)


def add_effects(T, mix, own):
    level, B = T["style"]["sfx"], T["beat"]
    put = lambda x, time, v, room=0.0, pan=0.0: mix.put(x, time, v * level, room, pan)
    if level <= 0:
        return
    for item in T["items"]:
        for q, h in enumerate(item.get("hits", [])):
            t, fx, pan = h["time"], h["fx"], float(np.clip((h["at"][0] - .5) * 2, -.4, .4))
            big = h.get("drop") or fx == "finale"
            if fx == "tap":
                put(shot(.8), t, .30, .2, pan)
                put(boom(.8, 105, 44, .2), t, .36, .1)
                mix.push_down(t, .35 * level, .07)
                continue
            if "kill" in own:
                put(own["kill"], t, .8, .2, pan)
            else:
                put(shot(), t, .46, .3, pan)
                put(confirm(), t + .05, .15, .35)
            put(boom(1.9 if big else 1.2, 118, 34, .5 if big else .32), t, .62 if big else .46, .15)
            mix.push_down(t, .40 * level, .09)
            seed = int(t * 1000)
            if big or fx == "glass":
                put(glass(.9, seed), t + .02, .26, .4, .15)
            if fx in ("bolt", "finale"):
                put(zap(.9, seed), t, .40, .5)
            if fx == "slice":
                for k in range(5):
                    put(whoosh(.09, 1800 + 500 * k, 9000, .3), t + .03 + k * .045, .18, .2, (-1) ** k * .6)
            if fx == "echo":
                for k in range(1, 5):
                    put(shot(.6), t + k * B / 4, .22 * .55 ** (k - 1), .4, (-1) ** k * .6)
            if fx in ("ring", "tunnel"):
                put(whoosh(.62, 500, 7000, .35), t + .02, .30, .4)
            if fx == "strobe":
                for k in range(4):
                    put(blip(1100 + 180 * k), t + k * B / 4, .22, .2)
            if fx == "duo":
                put(static(.28), t + .02, .10, .2)
            if fx == "finale":
                put(boom(3.0, 90, 27, .95), t, .55, .3)
        if item["kind"] == "title":                              # every wall of the title gets a small knock, every letter a hit
            letters = [c for c in item["title"] if c.strip()]
            per = min(1.0, max(.25, (item["beats"] - 2.5) / max(1, len(letters))))
            for k in range(len(letters)):
                for j in range(6):
                    put(blip(420 + 60 * j + 30 * k, .06), item["start"] + (per * (k + j * .12)) * B, .12, .35, -.6 + 1.2 * k / max(1, len(letters)))
                put(boom(1.0, 105 + 6 * k, 42, .26), item["start"] + per * (k + .55) * B, .45, .2)
        if item["kind"] == "scene":
            a, b = item["start"], item["end"]
            shots = [a + s * B for s in item.get("shots", [])]
            put(whoosh(.5, 300, 5000, .85), a - .42, .45, .3)
            put(boom(1.6, 70, 30, .55), a, .5, .2)
            for t in shots:
                put(shot(1.2), t, .62, .55)
                put(boom(1.8, 110, 31, .55), t, .5, .2)
                mix.push_down(t, .6 * level, .12)
            d = min(1.1, b - (shots[-1] if shots else a) - .2)
            if d > .3:
                put(riser(d), b - d, .36, .15)
        out, t = item["out"], item["end"]
        before, after = TRANSITIONS[out]
        if not before or out in ("into-3d", "out-of-3d"):
            continue
        d, seed = before + after, int(t * 100)
        if "transition" in own:
            put(own["transition"], t - before, .7, .2)
            continue
        if out != "crossfade":
            put(whoosh(d + .16, (260, 420, 180)[seed % 3], (4200, 6800, 5200)[seed % 3], before / (d + .01)), t - before - .05, .38, .25, (-.35, .35)[seed % 2])
        if out not in ("crossfade", "whip-left", "whip-right"):
            put(boom(.7, 82, 40, .16), t, .30, .1)
        if out == "build":
            for k in range(10):
                put(blip(520 + 55 * k, .05), t - before + k * d * .062, .15, .3, -.6 + .12 * k)
        if out == "glass":
            put(glass(1.0, seed), t, .34, .4)
        if out in ("bolt", "storm", "white"):
            put(zap(1.0, seed), t - .05, .34, .5)
        if out == "flip":
            for k in range(10):
                put(blip(1500 + 90 * k, .03), t - before + k * d / 11, .12, .3, -.7 + .14 * k)
        if out == "glitch":
            for k in range(6):
                put(static(.045, .0006 * (1 + k % 4)), t - before + k * d / 6, .09, .1, (-1) ** k * .7)
        if out == "white":
            put(riser(.62), t - .62, .34, .3)
    for d in T["drops"]:
        length = min(1.6, 3 * B)
        put(riser(length), d * B - length, .20, .3)


def loudness(x):
    """integrated loudness in LUFS, measured by ffmpeg"""
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", "ebur128=framelog=quiet", "-f", "null", "-"]
    text = subprocess.run(cmd, input=x.astype("<f4").tobytes(), capture_output=True).stderr.decode(errors="replace")
    return float(text.split("I:")[-1].split()[0])


def limit(x, ceiling):
    """catches peaks before they happen, so nothing clips"""
    peak, w = np.abs(x).max(1), n_of(.005)
    need = np.minimum(1, ceiling / np.maximum(peak, 1e-9))
    g = uniform_filter1d(minimum_filter1d(need, 2 * w + 1), 2 * w + 1)
    a = np.exp(-1 / (.12 * SR))
    g = np.minimum(g, ss.lfilter([1 - a], [1, -a], g - 1) + 1)
    return x * g[:, None], g


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    T = load(sys.argv[1])
    mix = Mix(T["length"])
    own = {k: read_audio(Path(T["base"]) / v) for k, v in T.get("sounds", {}).items()}
    music = build_song(T, mix)
    add_game_audio(T, mix)
    add_effects(T, mix, own)
    t = np.arange(n_of(2.2)) / SR
    space = band(band(rng.normal(0, 1, (len(t), 2)) * np.exp(-t / .45)[:, None], "low", 5200), "high", 180)
    space /= np.sqrt((space ** 2).sum(0))
    wet = np.stack([ss.fftconvolve(mix.room[:, c], space[:, c])[:mix.n] for c in (0, 1)], 1)
    total = music * mix.duck[:, None] * .8 + (mix.dry + wet * .55) * .72
    total *= smooth(mix.t, -.01, .02)[:, None] * (1 - smooth(mix.t, T["length"] - .5, T["length"] - .03))[:, None]
    gain = db(np.clip(-12.6 - loudness(total), -12, 9))
    y, g = limit(total * gain, db(-2.6))
    y *= min(1, db(-2.6) / np.abs(y).max())
    Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
    sf.write(sys.argv[2], y, SR, subtype="PCM_24")
    print(f"{T['length']:.1f} s, loudness {loudness(y):.1f} LUFS, peak {20 * np.log10(np.abs(y).max()):.1f} dB, limiter busy {float((g < .7).mean()) * 100:.1f} % of the time")


if __name__ == "__main__":
    main()
