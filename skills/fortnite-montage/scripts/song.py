"""Measures a song: tempo, beat grid, drift, drops and energy.

    python song.py SONG.mp3 OUT_DIR [--bpm 140]

Writes OUT_DIR/song.json and OUT_DIR/song.wav, and prints a bar-by-bar map to read before planning.
"""
import argparse
from pathlib import Path

import numpy as np
import scipy.signal as ss
import soundfile as sf

from common import SR, read_audio, save

ENV_SR, HOP, WIN = 24000, 240, 2048            # 10 ms steps
RATE = ENV_SR / HOP


def onsets(mono):
    """how suddenly bass, mids and highs come in, every 10 ms"""
    freqs, _, spec = ss.stft(mono, ENV_SR, nperseg=WIN, noverlap=WIN - HOP)
    mag = np.abs(spec) * 1000

    def flux(lo, hi):
        band = np.log1p(mag[(freqs >= lo) & (freqs < hi)])
        rise = np.maximum(0, np.diff(band, axis=1, prepend=band[:, :1])).sum(0)
        return rise / (rise.std() + 1e-9)

    level = lambda lo, hi: np.sqrt((mag[(freqs >= lo) & (freqs < hi)] ** 2).mean(0))
    return flux(25, 130), flux(200, 2500), flux(5000, 11000), level(25, 130), level(200, 2500), level(5000, 11000)


def comb(env, bpms):
    """how strongly the song repeats at each tempo"""
    e, t = env - env.mean(), np.arange(len(env)) / RATE
    return np.array([sum(abs((e * np.exp(-2j * np.pi * t * b * k / 60)).sum()) / k for k in (1, 2, 4)) for b in bpms])


def fit(env, low, high, bpm):
    """fine tempo and the time of the first beat"""
    fine = np.arange(bpm - 0.2, bpm + 0.2, 0.004)
    bpm = float(fine[np.argmax(comb(env, fine))])
    t, beat = np.arange(len(env)) / RATE, 60 / bpm
    phases = np.arange(0, beat, 0.002)
    score = [np.interp(np.arange(p, t[-1] - 1, beat), t, low + 0.5 * high).mean() for p in phases]
    return bpm, float(phases[int(np.argmax(score))])


def grid_contrast(env, low, bpm, phase):
    """a true tempo has its hits ON the half-beats and little in between"""
    t, beat = np.arange(len(env)) / RATE, 60 / bpm
    on = np.arange(phase, t[-1] - 1, beat / 2)
    value = lambda x: np.interp(x, t, env + low).mean()
    return value(on) - 0.5 * (value(on + beat / 8) + value(on - beat / 8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("song")
    ap.add_argument("out")
    ap.add_argument("--bpm", type=float, help="use this tempo if the measured one is wrong (half and double are common mistakes)")
    a = ap.parse_args()

    audio = read_audio(a.song)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    sf.write(Path(a.out) / "song.wav", audio, SR, subtype="PCM_16")
    mono = ss.resample_poly(audio.mean(1), 1, SR // ENV_SR)
    low, mid, high, bass, mids, highs = onsets(mono)
    env, t = low + 0.7 * mid + 0.7 * high, np.arange(len(low)) / RATE

    if a.bpm:
        bpm, phase = fit(env, low, high, a.bpm)
        candidates = [(bpm, 0.0)]
    else:
        scan = np.arange(75, 180, 0.03)
        strength, picks = comb(env, scan), []
        for i in np.argsort(-strength):
            if all(abs(scan[i] - p) > 1.5 for p in picks):
                picks.append(float(scan[i]))
            if len(picks) == 6:
                break
        candidates = []
        for p in picks:
            b, ph = fit(env, low, high, p)
            candidates.append((b, float(grid_contrast(env, low, b, ph)), ph, float(np.interp(p, scan, strength))))
        top = max(c[3] for c in candidates)
        candidates.sort(key=lambda c: -(c[1] * (0.4 + 0.6 * c[3] / top)))
        bpm, _, phase, _ = candidates[0]
    beat = 60 / bpm
    beats = np.arange(phase, len(mono) / ENV_SR - 0.05, beat)
    print(f"BPM {bpm:.3f}, one beat {beat:.4f} s, first beat at {phase:.3f} s")
    print("other candidates:", [round(c[0], 2) for c in candidates[1:4]])

    # does a constant grid still fit at the end of the song?
    drift = []
    for lo in np.arange(0, beats[-1] - 15, 40):
        part = beats[(beats > lo + 0.2) & (beats < lo + 40)]
        shifts = np.arange(-0.1, 0.101, 0.005)
        drift.append(round(float(shifts[int(np.argmax([np.interp(part + s, t, low + 0.5 * high).sum() for s in shifts]))]) * 1000))
    print("grid error every 40 s (ms):", drift, "" if max(map(abs, drift)) <= 15 else "<- the tempo drifts or is wrong, check before planning")

    # energy of every beat, and the drops: beats where the bass comes back after a gap
    per_beat = lambda x: np.array([x[int(b * RATE):max(int(b * RATE) + 1, int((b + beat) * RATE))].mean() for b in beats])
    b_bass, b_mid, b_high = per_beat(bass), per_beat(mids), per_beat(highs)
    loud = np.percentile(b_bass, 90) + 1e-9
    power = np.minimum(b_bass / loud, 1.2) + 0.4 * np.minimum(b_high / (np.percentile(b_high, 90) + 1e-9), 1.2)
    punch = np.array([low[max(0, int(b * RATE) - 3):int(b * RATE) + 5].max() for b in beats])
    punch = np.minimum(punch / (np.percentile(punch, 95) + 1e-9), 1)
    jumps = [(power[k:k + 8].mean() - power[k - 8:k].mean() + 0.30 * punch[k] - 0.15 * punch[k - 1], k) for k in range(8, len(beats) - 8)]
    drops = []
    for gain, k in sorted(jumps, reverse=True):
        if gain < 0.42 or len(drops) == 6:
            break
        if power[k:k + 8].mean() > 0.45 and all(abs(k - d) >= 16 for d in drops):
            drops.append(int(k))
    votes = [sum(1.0 / (n + 1) for n, d in enumerate(drops) if d % 4 == phase) for phase in range(4)]
    phase = int(np.argmax(votes))                                  # drops start on the first beat of a bar: the strongest ones say which beat that is
    drops = sorted({min((k for k in range(d - 3, d + 4) if k % 4 == phase and 0 <= k < len(beats)), key=lambda k: (abs(k - d), -k), default=d) for d in drops})
    print("drops (song beat, time):", [(d, round(float(beats[d]), 2)) for d in drops])

    # which half-beats of a 4-beat bar carry the hard hits
    slots = [float(np.mean([np.interp(b + beat * s / 2, t, low + 0.6 * mid) for b in beats[:-4:4]])) for s in range(8)]
    strong = [s / 2 for s in range(8) if slots[s] > 0.75 * max(slots)]
    print("strongest places in a 4-beat bar (beats):", strong)

    print("\n bar  beat   time  bass                           highs")
    for k in range(0, len(beats) - 3, 4):
        bar_b, bar_h = b_bass[k:k + 4].mean() / loud, b_high[k:k + 4].mean() / (np.percentile(b_high, 90) + 1e-9)
        mark = "  <- drop" if any(k <= d < k + 4 for d in drops) else ""
        print(f"{k // 4:4d} {k:5d} {beats[k]:6.1f}  {'#' * int(min(bar_b, 1.2) * 25):30s} {'+' * int(min(bar_h, 1.2) * 15)}{mark}")

    save(Path(a.out) / "song.json", dict(
        file=str(Path(a.song).resolve()).replace("\\", "/"), bpm=bpm, beat=beat, first_beat=phase, beats=len(beats), duration=len(audio) / SR,
        drops=drops, strong=strong, bass=[round(float(x / loud), 3) for x in b_bass],
    ))


if __name__ == "__main__":
    main()
