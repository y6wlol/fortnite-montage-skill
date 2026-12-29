"""Speed curves: which second of the clip is on screen at every moment of the video.

A hit always lands exactly on its beat. Around it the clip can run fast, sink into slow motion, and pick up again.
"""
import numpy as np

from common import smooth

DT = 1 / 480


def speed_map(item, style, pulses=()):
    """-> output times, source seconds, speeds"""
    start, end, hits = item["start"], item["end"], item["hits"]
    keys = [(start, item["in"])] + [(h["time"], h["t"]) for h in hits]
    if not hits:
        keys.append((end, item["to"]))
    t = np.arange(start - 1.0, end + 1.2, DT)
    v = np.zeros_like(t)

    for i, ((t0, s0), (t1, s1)) in enumerate(zip(keys, keys[1:])):
        m = (t >= t0) & (t < t1)
        x, w = t[m], np.ones(m.sum())
        for p in pulses:                                          # little pushes on the beat
            if t0 - 0.05 < p < t1 - 0.28:
                w += style["pulse"] * np.where(x >= p - 0.03, np.exp(-np.maximum(0, x - p) / 0.10), 0)
        if i == 0 and t1 - t0 > 0.5:
            w += style["boost"] * np.exp(-(x - t0) / 0.12)        # shoots out of the transition
        if t1 - t0 > 0.35:
            if hits:
                w *= 1 - style["before"] * smooth(x, t1 - 0.36, t1 - 0.08)
            elif item.get("freeze"):
                w *= 1 - 0.90 * smooth(x, t1 - 0.40, t1)          # glides to a standstill, for the change into 3D
            if i > 0:
                a = min(1.0, style["after"] + 0.10)
                w *= a + (1 - a) * smooth(x, t0 + 0.4 * style["hold"], t0 + style["hold"] + 0.1)
        v[m] = w * (s1 - s0) / max(1e-9, w.sum() * DT)

    first = v[(t >= start) & (t < start + 0.1)]
    v[t < start] = first.mean() if len(first) else 1.0
    last_t, last_s = keys[-1]
    room = item["last"] - last_s                                  # how much clip is left after the last hit
    tail = t >= last_t
    if hits:
        x = t[tail] - last_t
        hold = style["hold"] * (2.6 if item.get("finale") else 1)
        v[tail] = style["after"] + (1.1 - style["after"]) * smooth(x, hold, hold + style["rise"])
    else:
        v[tail] = 0.05 if item.get("freeze") else 1.0
    shown = tail & (t < end + 0.45)
    if room > 0 and v[shown].sum() * DT > room:                   # the clip ends early: hold the speed down instead of freezing
        low, high = 0.0, float(v[shown].max())
        for _ in range(30):
            middle = (low + high) / 2
            low, high = (middle, high) if np.minimum(v[shown], middle).sum() * DT <= room else (low, middle)
        v[tail] = np.minimum(v[tail], low)

    s = np.cumsum(v) * DT
    s += keys[0][1] - np.interp(keys[0][0], t, s)
    for tk, sk in keys[1:]:                                       # remove rounding errors, so every hit is exact
        s[t >= tk] += sk - np.interp(tk, t, s)
    return t, np.clip(s, 0, item["last"]), v
