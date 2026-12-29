"""Fits the clips to the song.

    python plan.py PROJECT.json                    writes timeline.json next to it and prints the whole edit
    python plan.py PROJECT.json --format 9:16      the same edit for phones, in timeline-9x16.json

Every hit lands on a beat and, where possible, a kill lands on every drop. You choose clips, order and taste,
the search below finds the beats, so that each clip runs at a speed that suits the style.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

from common import FORMATS, load, probe, save
from effects import KILLS, LOOKS, TRANSITIONS
from styles import settings


def fail(message):
    sys.exit("PLAN PROBLEM: " + message)


class Song:
    """turns beats of the video into beats of the song. Sections let you skip parts of the song"""

    def __init__(self, project, base):
        self.path = (base / project["song"]).resolve()
        self.info = load(self.path)
        self.beat = self.info["beat"]
        self.sections, out = [], 0
        for a, b in project.get("sections") or [[0, self.info["beats"]]]:
            if not 0 <= a < b <= self.info["beats"]:
                fail(f"song section {a} to {b} is outside the song (0 to {self.info['beats']} beats)")
            self.sections.append(dict(out=out, song=a, beats=b - a))
            out += b - a
        self.beats = out

    def to_song(self, beat):
        for s in self.sections:
            if s["out"] <= beat < s["out"] + s["beats"]:
                return s["song"] + beat - s["out"]
        return None

    def to_video(self, song_beats):
        return sorted(s["out"] + b - s["song"] for b in song_beats for s in self.sections if s["song"] <= b < s["song"] + s["beats"])


def read_items(project, base, style):
    items = []
    for n, raw in enumerate(project["items"]):
        item = dict(raw, n=n)
        item["kind"] = next((k for k in ("clip", "scene", "title") if k in raw), None)
        if item["kind"] is None:
            fail(f"item {n + 1} needs a clip, a scene or a title")
        out = raw.get("out")
        if out and out not in TRANSITIONS:
            fail(f"item {n + 1}: unknown transition {out!r}. Choose from {sorted(TRANSITIONS)}")
        if item["kind"] == "clip":
            path = (base / raw["clip"]).resolve()
            if not path.exists():
                fail(f"clip not found: {path}")
            info = probe(path)
            item.update(file=str(path).replace("\\", "/"), info=info)
            item["last"] = min(raw.get("end", 1e9), info["duration"] - 0.06)
            item["in"] = float(raw.get("in", 0))
            item["hits"] = [dict(h) for h in raw.get("hits", [])]
            for h in item["hits"]:
                if not item["in"] < h["t"] < item["last"]:
                    fail(f"{path.name}: the hit at {h['t']} s is not between {item['in']} and {item['last']:.2f} s")
                if h.get("fx") and h["fx"] not in KILLS:
                    fail(f"{path.name}: unknown kill effect {h['fx']!r}. Choose from {KILLS}")
                h.setdefault("at", [0.5, 0.5])
            if not item["hits"] and "to" not in item:
                fail(f"{path.name}: a clip without hits needs \"to\", the second at which it stops")
        elif "beats" not in raw:
            fail(f"item {n + 1}: a {item['kind']} needs \"beats\", its length")
        if item["kind"] == "scene" and not list((base / raw["scene"]).glob("*.png")):
            fail(f"no PNG frames in {base / raw['scene']}")
        items.append(item)
    if not items:
        fail("there are no items")
    return items


def assign_looks(items, style):
    """kill effects and transitions that were not chosen by hand: rotate through the style's list, never twice in a row"""
    kills, trans, k, t = style["kills"], style["transitions"], 0, 0
    clips = [i for i in items if i["kind"] == "clip" and i["hits"]]
    for i, item in enumerate(items):
        if item["kind"] == "clip":
            for j, h in enumerate(item["hits"]):
                if h.get("fx"):
                    continue
                if j < len(item["hits"]) - 1:
                    h["fx"] = "tap"
                elif clips and item is clips[-1]:
                    h["fx"] = "finale" if style["name"] != "clean" and "finale" not in style["avoid"] else style["drop_kill"]
                else:
                    h["fx"], h["auto"] = kills[k % len(kills)], True
                    k += 1
        if not item.get("out"):
            after = items[i + 1] if i + 1 < len(items) else None
            if after is None:
                item["out"] = "none"
            elif after["kind"] == "scene" and item["kind"] == "clip":
                item["out"] = "into-3d"
            elif item["kind"] == "scene" and after["kind"] == "clip":
                item["out"] = "out-of-3d"
            else:
                item["out"] = trans[t % len(trans)]
                t += 1
        if item["out"] == "into-3d":
            item["freeze"] = True
    if clips:
        clips[-1]["finale"] = True


def options(item, style, song, drops, entering):
    """every sensible way to place one item: (length in beats, first hit after n beats, in point, cost)"""
    B = song.beat
    if item["kind"] != "clip":
        return [(int(item["beats"]), None, None, 0.0)]
    lo, hi = style["speed"]
    hits, out = item["hits"], []
    settle = TRANSITIONS[entering][1] * 0.7 + 0.12               # the picture must be clear of the last transition before a hit
    if not hits:
        lengths = [item["beats"]] if "beats" in item else range(1, 33)
        for n in lengths:
            v = (item["to"] - item["in"]) / (n * B)
            if "beats" in item or lo <= v <= hi:
                out.append((n, None, item["in"], abs(np.log(v / style["best_speed"])) * 6))
        return out
    gaps = []                                                    # between several hits in one clip: the nearest half beat
    for h0, h1 in zip(hits, hits[1:]):
        gaps.append(h1.get("gap") or max(0.5, round((h1["t"] - h0["t"]) / style["best_speed"] / B * 2) / 2))
    inner = sum(gaps)
    item["gaps"] = gaps
    pre = hits[0]["t"] - item["in"]
    lone = item.get("after_scene")                               # comes back from 3D right before the shot
    shortest, longest = (0.1, 3.0) if lone else (min(style["run_up"][0], 0.8 * pre / style["best_speed"]), style["run_up"][1])   # short clips use what they have
    tails = item.get("tail") or ((4, 3) if item.get("finale") else style["tail"])
    tails = [tails] if isinstance(tails, (int, float)) else tails
    for half in range(1, 81):
        n = half / 2
        if (n + inner) % 1 or n * B < max(shortest, settle if not lone else 0) or n * B > longest * 1.15:
            continue
        v, start = pre / (n * B), item["in"]
        cost = 0.0
        if not lone:
            if v < lo:
                continue
            if v > hi:
                if item.get("keep_start"):
                    continue
                start = hits[0]["t"] - style["best_speed"] * n * B   # the clip is long: skip some of its beginning
                cost += 0.8 + 0.25 * (start - item["in"])
                v = style["best_speed"]
            cost += (abs(np.log(v / style["best_speed"])) * 4) ** 2
        for tail in tails:
            length = n + inner + tail
            if length % 1:
                continue
            if "beats" in item and length != item["beats"]:
                continue
            room = item["last"] - hits[-1]["t"]
            short = max(0.0, 0.4 * tail * B - room)
            out.append((int(length), n + inner, start, cost + (short * 5) ** 2 + 0.3 * abs(tail - tails[0])))
    return out


def place(items, style, song, drops):
    """dynamic programming over beats: cheapest way to lay all items end to end"""
    strong, best = song.info["strong"], {0: (0.0, [])}
    for i, item in enumerate(items):
        if i and items[i - 1]["kind"] == "scene":
            item["after_scene"] = True
        new = {}
        choices = options(item, style, song, drops, items[i - 1]["out"] if i else "none")
        if not choices:
            fail(f"item {i + 1} ({Path(item['file']).name}): no length fits. Its run-up is {item['hits'][0]['t'] - item['in'] if item['hits'] else 0:.2f} s; "
                 f"the style allows {style['speed'][0]}x to {style['speed'][1]}x. Move \"in\", or widen \"speed\" in the project.")
        for beat, (cost, path) in best.items():
            for length, kill, start, extra in choices:
                end = beat + length
                if end > song.beats:
                    continue
                total = cost + extra
                if kill is not None:
                    at = beat + kill
                    if "beat" in item and at != item["beat"]:
                        continue
                    if item.get("drop") and at not in drops:
                        continue
                    where = song.to_song(int(at))
                    if where is not None and at not in drops and (where % 4) not in strong:
                        total += 0.7
                    total += sum(4.0 for d in drops if beat < d <= end and d != at)      # a drop without a kill is a waste
                elif item["kind"] == "clip":
                    total += sum(4.0 for d in drops if beat < d < end)
                if end not in new or total < new[end][0]:
                    new[end] = (total, path + [(beat, length, kill, start)])
        if not new:
            wish = f" exactly on beat {item['beat']}" if "beat" in item else " on a drop" if item.get("drop") else ""
            fail(f"item {i + 1} cannot be placed{wish}. Reachable start beats: {sorted(best)[:12]}..., drops at {drops}, song length {song.beats} beats.")
        best = new
    final = min(best, key=lambda b: best[b][0])
    return best[final][1], final


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--format", choices=list(FORMATS))
    a = ap.parse_args()
    path = Path(a.project).resolve()
    project, base = load(path), path.parent
    shape = a.format or project.get("format", "16:9")
    if shape not in FORMATS:
        fail(f"format must be one of {list(FORMATS)}")
    style = settings(project)
    if style["look"] not in LOOKS:
        fail(f"look must be one of {LOOKS}")
    song = Song(project, base)
    drops = song.to_video(project.get("drops", song.info["drops"]))
    items = read_items(project, base, style)
    assign_looks(items, style)
    placed, end = place(items, style, song, drops)
    B = song.beat

    print(f"style {style['name']}, look {style['look']}, {song.info['bpm']:.2f} BPM, drops on video beats {drops}\n")
    for item, (beat, length, kill, start) in zip(items, placed):
        item.update(start=beat * B, end=(beat + length) * B, beat_start=beat, beat_end=beat + length)
        label = item.get("scene") or item.get("title") or Path(item.get("file", "")).stem
        line = f"{item['start']:7.2f} s  beat {beat:4d}  {item['kind']:5s} {label[-30:]:30s}"
        if item["kind"] == "clip":
            item["in"] = start
            if kill is not None:
                at = beat + kill - sum(item["gaps"])
                for h, gap in zip(item["hits"], item["gaps"] + [0]):
                    h.update(beat=at, time=at * B, drop=at in drops)
                    if h["drop"] and h.pop("auto", None):
                        h["fx"] = style["drop_kill"]
                    at += gap
                first = item["hits"][0]
                line += f" from {start:5.2f} s at {(first['t'] - start) / max(1e-6, first['time'] - item['start']):.2f}x  "
                line += ", ".join(f"{h['fx']} on beat {h['beat']:g}{' DROP' if h['drop'] else ''}" for h in item["hits"])
            else:
                line += f" from {start:5.2f} s at {(item['to'] - start) / (length * B):.2f}x"
        print(line + f"  -> {item['out']}")
    outro = min(project.get("outro_beats", 8), song.beats - end)
    width, height = FORMATS[shape]
    timeline = dict(
        name=path.stem, style=style, width=width, height=height, fps=project.get("fps", 60), beat=B, first_beat=song.info["first_beat"], strong=song.info["strong"],
        song=str(song.path.parent / "song.wav").replace("\\", "/"), sections=song.sections, drops=[d for d in drops if d < end], end=end * B, length=(end + outro) * B,
        beats=end + outro, items=items, sounds=project.get("sounds", {}), base=str(base).replace("\\", "/"),
    )
    save(base / (f"timeline-{a.format.replace(':', 'x')}.json" if a.format else "timeline.json"), timeline)
    hits = sum(len(i.get("hits", [])) for i in items)
    missed = [d for d in timeline["drops"] if not any(h.get("drop") and h["beat"] == d for i in items for h in i.get("hits", []))]
    print(f"\n{timeline['length']:.1f} s, {len(items)} parts, {hits} hits" + (f". No kill on the drops at beats {missed}: add a clip or move a section" if missed else ". A kill on every drop"))


if __name__ == "__main__":
    main()
