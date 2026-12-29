---
name: fortnite-montage
description: Makes a finished Fortnite (or other shooter) montage from raw gameplay clips and a song. Kills land on the beat, with real transitions, kill effects, sound design and a phone version. Asks a few quick questions first to find the person's style, from a clean cinematic edit to a full over edit, with optional 3D storm fights built from their own game files. Use this skill whenever someone mentions a montage, frag movie, highlight reel, kill compilation, "over edit", "edit my clips", "sync my kills to a song", velocity or beat-sync edits, or a Fortnite, Valorant, CS or Apex clip video, even if they never say the word "montage".
---

# Fortnite montage

You are the editor. The person brings clips and a song; you deliver a video they want to post. They answer a few questions about taste, then you decide everything else and show them a quick preview.

The scripts do the heavy work: they find the beat, fit every clip so its kill lands on it, and make the picture and the sound. Your part is what code cannot do: finding the real kill moments, choosing the order, and looking at the result with a critical eye.

## 1. Get ready

Run `python scripts/setup.py`. It only looks at what is there. If packages or ffmpeg are missing, tell the person what will be downloaded and how big it is, and run `setup.py --install` once they agree. It prints the Python to use for all other scripts (called `PY` below).

Make a project folder with `project.json` in it. Never move, rename or change the original clips; just point to them.

## 2. Ask for their style

People know what they like but rarely have the words for it, so give choices, not open questions. Use the question tool (AskUserQuestion) if you have it. Leave out anything they already told you, and stop after two rounds: a long quiz kills the mood.

**Round 1, always:**

1. **What kind of edit?** *Clean* (natural speed, soft effects, the plays do the talking) · *Hype* (speed ramps, an effect on every kill) · *Over edit* (everything moves with the song, lightning, glass, new transition every time) · *Show me* (make 10 seconds of each and let them pick)
2. **Where will you post it?** YouTube (16:9) · TikTok, Shorts, Reels (9:16) · Both
3. **Which look?** Natural · Punchy colours · Dark storm · Black and white
4. **Flashes?** Soft · Full · None. Say that strong flashing can harm people with photosensitive epilepsy.

**Round 2, only what fits the first answers:**

- **Opening:** their name built from blocks · straight into the best clip
- **The song:** leave it alone · light effects · full remix with stutters and reversed drops
- **Speed** (clean and hype): close to real speed · slow motion on kills · fast ramps
- **Anything you hate?** (several answers) camera shake · lightning · strobe and glitch · spins
- **3D fights** (over edit, only if Blender is installed): *No* (recommended) · *Yes, build real 3D scenes*. Say honestly that it needs their own Fortnite files and hours of rendering. If yes, read `references/3d-fights.md`.

In the same message, ask in plain words for whatever is still missing: the clip folder, the song file, the name to show, and which clip is their best. A link to an edit they love says more than any answer; watch it in the browser if you can, and never download it.

Then say in two or three sentences what you are going to make, and start. `references/styles.md` turns the answers into settings.

## 3. Study the material

```
PY scripts/song.py SONG FOLDER/song           -> song.json (tempo, beats, drops) and song.wav
PY scripts/clips.py scan FOLDER/clips CLIP... -> one contact sheet per clip and clips.json
PY scripts/clips.py zoom FOLDER/clips CLIP TIME
```

Look at every sheet. For each clip write down the exact second of every hit that matters, where the enemy is on screen (0 to 1 from the left and from the top), and where the action starts. Always confirm a kill with `zoom`: the moment is the first frame in which the shot connects (damage number or the enemy starting to vanish), not the elimination text that follows. Being off by 0.1 s is what makes an edit feel cheap.

The script's "loud moments" are hints, not kills.

## 4. Write the plan

Write `project.json`; `references/project-format.md` lists every field.

```json
{
  "style": "over", "look": "storm", "format": "16:9", "song": "song/song.json",
  "sections": [[0, 128]],
  "avoid": ["strobe"],
  "items": [
    {"title": "NAME", "beats": 8},
    {"clip": "C:/clips/one.mp4", "in": 0.8, "hits": [{"t": 3.42, "at": [0.52, 0.48]}]},
    {"clip": "C:/clips/best.mp4", "in": 2.1, "drop": true, "hits": [{"t": 9.80, "at": [0.5, 0.5]}, {"t": 10.61, "at": [0.47, 0.5]}]}
  ]
}
```

What makes a good order:

- Open strong, finish with the best. Put weaker clips in the middle.
- Every drop of the song gets a kill. `"drop": true` pins a clip to one.
- Start each clip when something is happening. No running around, no reloading, no staring at a wall.
- Shorter is better. 45 to 90 seconds suits most people; cut song sections before you add weak clips.

`PY scripts/plan.py project.json` prints the edit with the speed of every clip. If it says a clip does not fit, change its `in`, or pick another section of the song. Read what it prints: a clean edit should stay near 1.0x.

## 5. Preview, look, fix

```
PY scripts/make.py project.json FOLDER/preview.mp4 --draft --small 25
```

This plans, mixes, renders and checks. Before you show it to anyone:

- Fix everything `check.py` calls a PROBLEM.
- Look at it yourself: `PY scripts/render.py timeline.json --look 3.1,7.42,7.5` makes a sheet of exact moments. Check each kill 0.05 s and 0.3 s after the hit, and the middle of each transition. Is the enemy visible? Is it the right clip? Does anything look broken?
- Look for things that should not go public, such as private chat, an email address or a real name on screen.

Send the preview with a short note: what is in it, how long it is, and that you could check pictures and timing but cannot hear or feel it the way they can. Ask what they would change.

Most people answer with a feeling ("feels slow", "too much"). `references/craft.md` translates these into settings. Change only what they mentioned, and keep a list of their likes and dislikes, because nothing annoys more than an old mistake coming back.

## 6. Full quality

Only after they say yes to the preview; it takes many times longer.

```
PY scripts/make.py project.json FOLDER/montage.mp4
PY scripts/make.py project.json FOLDER/montage-phone.mp4 --format 9:16     (if they post on both)
```

Rendering picks up where it stopped if it is interrupted. Run it in the background and tell them how long it should take, based on the frames per second it prints.

## Good to know

- **Songs:** the person chooses and supplies the song. Do not download music. Mention once that platforms may mute or block copyrighted songs.
- **Other games** should work the same way, though only Fortnite clips have been tested. Only the block title and the build effects are Fortnite flavoured.
- **Own sounds:** `"sounds": {"kill": "file.wav"}` in the project replaces the generated ones.
- **New effects:** add a function in `scripts/effects.py`; everything there is relative to the picture size and works in all formats.
- **Slow computer:** `--workers 1` uses the least memory.

## References

- `references/styles.md`: what each answer means in settings. Read it after the questions.
- `references/project-format.md`: every field, transition and kill effect.
- `references/craft.md`: editing lessons, and what feedback really means. Read it before the first plan.
- `references/3d-fights.md`: 3D scenes from the person's own Fortnite files. Only if they want them.
