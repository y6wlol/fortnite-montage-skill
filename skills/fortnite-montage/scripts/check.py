"""Checks a finished video the way a careful viewer would, and says what is wrong.

    python check.py TIMELINE.json VIDEO.mp4

Looks for hits that miss their beat, frozen or black pictures, dull hits, clipping, wrong loudness and sound that stops dead.
It cannot judge taste: always look at a contact sheet too (render.py --look), and let the user watch the draft.
"""
import sys

import numpy as np
import scipy.signal as ss

from common import SR, load, probe, read_audio, read_frames
from retime import speed_map
from sound import loudness


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    T, video = load(sys.argv[1]), sys.argv[2]
    info, bad, notes = probe(video), [], []
    if abs(info["duration"] - T["length"]) > .15:
        bad.append(f"the video is {info['duration']:.2f} s long, the plan says {T['length']:.2f} s")

    # the picture: at every hit, the right moment of the clip must be on screen
    beats = [b * T["beat"] for b in range(int(T["beats"]) + 1)]
    hits = [(item, h) for item in T["items"] for h in item.get("hits", [])]
    for item in T["items"]:
        if item["kind"] != "clip":
            continue
        times, source, speeds = speed_map(item, T["style"], beats)
        for h in item["hits"]:
            off = abs(float(np.interp(h["time"], times, source)) - h["t"])
            if off > .008:
                bad.append(f"the hit at {h['time']:.2f} s shows the clip {off * 1000:.0f} ms off")
        inside = (times > item["start"] + .05) & (times < item["end"] - .05)
        if not item.get("freeze") and inside.any() and speeds[inside].min() < .04:
            bad.append(f"the clip at {item['start']:.2f} s nearly stands still at {times[inside][speeds[inside].argmin()]:.2f} s: use more of the clip after the hit, or a shorter \"tail\"")

    fps = 15
    frames = np.stack(read_frames(video, fps, 160, 90)).astype(np.int16)
    bright = frames.reshape(len(frames), -1).mean(1)
    change = np.abs(np.diff(frames, axis=0)).reshape(len(frames) - 1, -1).mean(1)
    t = np.arange(len(frames)) / fps
    active = (t > .5) & (t < T["end"] - 1.0)
    titles = np.zeros_like(active)
    for item in T["items"]:
        if item["kind"] != "clip":
            titles |= (t > item["start"] - .2) & (t < item["end"] + .2)
    dark = t[active & ~titles & (bright < 7)]
    if len(dark):
        bad.append(f"black picture at {', '.join(f'{x:.1f}' for x in dark[:6])} s")
    still, run = [], 0
    for k in range(len(change)):
        run = run + 1 if active[k] and not titles[k] and change[k] < .25 else 0
        if run == 5:
            still.append(t[k])
    if still:
        bad.append(f"frozen picture around {', '.join(f'{x:.1f}' for x in still[:6])} s")

    # the sound
    if not info["audio"]:
        bad.append("the video has no sound")
    else:
        x = read_audio(video)
        level, peak = loudness(x), 20 * np.log10(np.abs(x).max() + 1e-9)
        if not -15.5 < level < -10.5:
            bad.append(f"loudness is {level:.1f} LUFS, it should be close to -13")
        if peak > -.3:
            bad.append(f"the sound clips (peak {peak:.1f} dB)")
        high = np.abs(ss.sosfiltfilt(ss.butter(2, 1500, "high", fs=SR, output="sos"), x.mean(1)))
        env = np.convolve(high, np.ones(96) / 96, "same")
        late = []
        for _, h in hits:
            i = int(h["time"] * SR)
            around = env[max(0, i - int(.05 * SR)):i + int(.05 * SR)]
            if len(around) < 100:
                continue
            rise = np.diff(around[::48])
            late.append((abs(int(rise.argmax()) * 48 - min(i, int(.05 * SR))) / SR, h["time"]))
        slow = [f"{when:.2f}" for d, when in late if d > .025]
        if slow and T["style"]["sfx"] > .5:
            notes.append(f"no clear sound right on the hit at {', '.join(slow)} s (fine if the song has a loud hit of its own there)")
        smooth = np.sqrt(np.convolve((x ** 2).mean(1), np.ones(480) / 480, "same"))[::240]
        for k in range(4, len(smooth) - 60):
            when = k * 240 / SR
            if when < T["length"] - .6 and smooth[k - 4] > .04 and smooth[k:k + 60].max() < smooth[k - 4] * .004:
                bad.append(f"the sound stops dead at {when:.2f} s")
                break
        if np.abs(x[-200:]).max() > .01:
            bad.append("the sound is cut off at the very end")
        notes.append(f"loudness {level:.1f} LUFS, peak {peak:.1f} dB")

    print(f"{len(hits)} hits checked, {info['duration']:.1f} s, {info['width']}x{info['height']} at {info['fps']:.0f} fps")
    for n in notes:
        print("note:", n)
    for b in bad:
        print("PROBLEM:", b)
    print("ALL GOOD" if not bad else f"{len(bad)} problem(s)")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
