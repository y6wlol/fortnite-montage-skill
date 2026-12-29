<p align="center"><img src="assets/banner.jpg" alt="Fortnite Montage: your clips, your song, your style" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Claude-skill-8b5cf6?style=for-the-badge" alt="Claude skill">
  <img src="https://img.shields.io/badge/kills-on_the_beat-38bdf8?style=for-the-badge" alt="Kills on the beat">
  <img src="https://img.shields.io/badge/effects-35-f59e0b?style=for-the-badge" alt="35 effects">
  <img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge" alt="MIT license">
</p>

<h3 align="center">Drop in your raw clips and a song. Answer a few questions. Get a montage back.</h3>

<p align="center"><img src="assets/demo.webp" alt="Gameplay breaks into blocks, turns into a 3D storm, a slow shotgun shot, and back for the kill" width="100%"></p>
<p align="center"><sub>Gameplay breaks apart into a 3D storm made from your own game files, one slow shot, then back for the kill.</sub></p>

## Pick your style

Claude asks what you like before it touches anything. Same clip, three answers:

| Clean | Hype | Over edit |
|:---:|:---:|:---:|
| <img src="assets/style-clean.webp" width="100%" alt="Clean style"> | <img src="assets/style-hype.webp" width="100%" alt="Hype style"> | <img src="assets/style-over.webp" width="100%" alt="Over edit style"> |
| Real speed, soft effects. The plays do the talking. | Speed ramps and a hit on every kill. | Everything moves with the song. |

It also asks where you will post it, which look you want, how strong the flashes should be, what to do with the song, and **what you hate**. Not sure? Say "show me" and it makes ten seconds of each.

## What it looks like

| | | |
|:---:|:---:|:---:|
| <img src="assets/kill-bolt.webp" width="100%" alt="Lightning"><br>**Lightning** | <img src="assets/kill-ring.webp" width="100%" alt="Energy ring"><br>**Energy ring** | <img src="assets/kill-slice.webp" width="100%" alt="Slice"><br>**Slice** |
| <img src="assets/change-build.webp" width="100%" alt="Blueprint build"><br>**Blueprint build** | <img src="assets/change-glass.webp" width="100%" alt="Glass"><br>**Glass** | <img src="assets/change-storm.webp" width="100%" alt="Storm circle"><br>**Storm circle** |
| <img src="assets/change-warp.webp" width="100%" alt="Warp"><br>**Warp** | <img src="assets/kill-tunnel.webp" width="100%" alt="Tunnel"><br>**Tunnel** | <img src="assets/change-blocks.webp" width="100%" alt="Blocks"><br>**Blocks** |

12 kill effects and 23 transitions, and no two clip changes in a row look the same.

## What it does for you

- **Finds the beat and the drops** in any song, and lands every kill on them.
- **Speeds clips up and slows them down** so they fit, with smooth slow motion.
- **Designs the sound:** shots, impacts, whooshes, filtered build-ups, reversed drops, tape stops. All generated, nothing to download.
- **Makes the phone version** (9:16) from the same edit, framed around the fight.
- **Checks its own work:** missed beats, frozen frames, black frames, clipping, chopped sounds.
- **Shows a quick preview first.** The full render only starts when you like it.
- **3D fights** (optional): rebuilds your fight in Blender from your own Fortnite files.

Your original clips are only read, never changed. Everything runs on your own computer.

## Install

**Claude Code**, in two lines:

```
/plugin marketplace add y6wlol/fortnite-montage-skill
/plugin install fortnite-montage@fortnite-montage-skill
```

**Or by hand:** download this repository and copy the folder `skills/fortnite-montage` into `.claude/skills` in your home folder.

You need [Python 3.10+](https://www.python.org/downloads/) and [ffmpeg](https://ffmpeg.org/download.html). Claude checks both and asks before it installs its Python packages. [Blender 5](https://www.blender.org/download/) is only for the 3D fights.

## Use it

Just say what you want:

> Make a montage from the clips in my Videos/Fortnite folder, the song is phonk.mp3

> I want an over edit for TikTok, my best clip is the double pump one

> Edit these 12 clips to this song, nothing crazy, keep it clean

Then answer the questions, watch the preview, and say what to change. "Feels slow", "too much" or "the third kill is off" is enough.

## Good to know

- **Flashing lights.** Hype and over edits can flash. Choose "None" to take the flashes out, and add a warning if you post a strong one.
- **Music is yours to choose, and to clear.** Platforms may mute or block copyrighted songs.
- **3D takes patience.** A few seconds of 3D take an hour or more to render.
- **Claude cannot hear or watch video like you do.** It checks timing and pictures, you have the final say.
- **Other shooters** should work the same way, but so far it has only been tested with Fortnite clips.

## What is inside

```
skills/fortnite-montage/
  SKILL.md              how Claude works through an edit, and the questions it asks
  scripts/              song analysis, planner, effects, sound, renderer, checks
  scripts/blender/      camera matching and the 3D storm kit
  references/           styles, project format, editing lessons, 3D guide
```

You can also use the scripts without Claude. `python scripts/make.py --help` is the place to start.

## License

Code: [MIT](LICENSE). The pictures on this page show Fortnite and belong to their owners.

This is a fan project. It is not made, sponsored or endorsed by Epic Games. Fortnite is a trademark of Epic Games, Inc. No game files, models, sounds or songs are included.
