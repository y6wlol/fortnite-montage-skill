# project.json

All paths are relative to the file itself (or absolute). Beats are counted in the song's own beats; times inside clips are in seconds of the original clip.

## Whole project

| Field | Meaning |
|---|---|
| `style` | `clean`, `hype` or `over` |
| `look` | `natural`, `punchy`, `storm`, `mono` |
| `format` | `16:9` (1920x1080), `9:16` (1080x1920), `1:1` (1080x1080) |
| `fps` | 60 if left out |
| `song` | the `song.json` that `song.py` wrote |
| `sections` | the parts of the song to use, in song beats: `[[0, 70], [78, 230]]`. Leave it out for the whole song. Cut at multiples of 4, better 16 or 32, where the song repeats |
| `drops` | your own list of drops (song beats) if the ones found are wrong |
| `outro_beats` | how long the song rings out over black, 8 if left out |
| `avoid` | names of kill effects and transitions the person does not want |
| `sounds` | `{"kill": "file.wav", "transition": "file.wav"}`, their own sounds |
| `intensity` `flash` `remix` `sfx` `game_audio` `shake` `beat_zoom` | 0 to 1, how strong. The style sets them; write them here to overrule it |
| `speed` `best_speed` `run_up` `tail` | slowest and fastest speed, the preferred one, seconds before the first hit, beats after the last |

## Items, in the order they play

**A clip**

| Field | Meaning |
|---|---|
| `clip` | the video file |
| `in` | second to start from. If the run-up is too long, more is skipped, unless `keep_start` is true |
| `end` | last usable second |
| `hits` | `t` second of the hit, `at` [x, y] position of the enemy (0 to 1), `fx` an effect (optional), `gap` beats since the hit before (optional), `strength` 1 is normal |
| `drop` | true: the last hit has to land on a drop |
| `beat` | the last hit has to land on exactly this beat of the video |
| `beats` | the clip has to be exactly this long |
| `tail` | beats after the last hit |
| `out` | the transition to the next item |
| `focus_x` | which part to keep in a vertical video, 0 left to 1 right |
| `zoom` | 1.1 crops the edges, for instance to hide something |
| `to` | for a clip without hits: where it stops |

With several hits, all but the last get a light `tap`, so the final one feels biggest.

**A title:** `{"title": "NAME", "beats": 8}`. Letters, digits and simple signs, up to about ten characters.

**A 3D scene:** `{"scene": "folder/with/png/frames", "beats": 8, "shots": [3]}`. `shots` are the beats at which guns fire. See `3d-fights.md`.

## Kill effects (`fx`)

`pop` small push · `tap` light hit · `shock` shockwave · `ring` energy ring · `echo` ghost images · `bolt` lightning · `slice` picture cut in strips · `glass` shatters · `tunnel` zoom tunnel · `strobe` flashes on the beat · `duo` two colours · `finale` everything, for the last kill

## Transitions (`out`)

`whip-left` `whip-right` `whip-down` · `spin` `spin-left` · `zoom` · `slam` · `warp` · `cube` `cube-down` · `slices` · `glitch` · `flip` tiles turn over · `build` built from blueprint pieces · `blocks` · `storm` · `bolt` · `glass` · `tape` the song stops like a tape · `white` · `crossfade` · `cut` · `into-3d` and `out-of-3d` around scenes, chosen automatically
