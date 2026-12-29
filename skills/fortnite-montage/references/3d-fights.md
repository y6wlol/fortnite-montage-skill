# 3D fights

The gameplay freezes, breaks into blocks, and the same fight goes on as a cinematic 3D scene in a storm. A slow shot, pellets in the air, and back to the real clip for the kill. It is the strongest thing an over edit can do, and by far the slowest.

Contents: [Before you start](#before-you-start) · [The game files](#the-game-files) · [The set](#the-set) · [The camera](#the-camera) · [The scene](#the-scene) · [Rendering](#rendering) · [Into the edit](#into-the-edit) · [Mistakes to avoid](#mistakes-to-avoid)

## Before you start

Tell the person, and get a yes:

- It needs **Blender 5** and **their own Fortnite installation**. Nothing from the game comes with this skill, and nothing from it may be passed on.
- Extracting models reads files on the disk; it does not touch the running game. Epic has not given anyone a promise about it, so it is their decision. Keep the game closed meanwhile.
- **Never sign in to an Epic account** in any tool, and never ask for the login. If a tool wants it, stop.
- Rendering takes 3 to 6 seconds per frame on a good graphics card, so about 10 to 20 minutes per second of 1080p60 video. Two scenes of 3 seconds beat six mediocre ones.

Do not replace missing game models with home-made figures or a made-up world. People notice at once, and it was the first thing a real player rejected. No files means no 3D scene.

## The game files

[Fortnite Porting](https://github.com/h4lfheart/FortnitePorting) is a free, open tool with a Blender add-on. Let the person download it themselves, or ask before you do. Its on-demand mode can fetch the needed game files without a local copy.

Get:

- both **skins**: ask for the exact name of theirs, and look closely at the clip for the enemy's,
- the **guns** in the clip,
- the **wooden building pieces**: wall, wall with window, door wall, floor, stairs, roof (search for `PBWA_W1`),
- three or more **animations**: aiming, running with a gun, holding a gun, and if needed a jump or an idle one.

## The set

Put everything into one file, `set.blend`:

1. Name the rigs `ME`, `RIVAL`, `PUMP`, `RIFLE`, and the wood `W_Solid`, `W_WindowC`, `W_DoorC`, `W_Floor`, `W_StairW`, `W_RoofC`, `W_Windows`.
2. Scale: a wall is 5.12 m wide and 3.84 m high, a player about 1.8 m. Apply it to everything.
3. `File > External Data > Pack Resources`, then save.

`storm_kit.inventory()` prints all rigs, wood pieces and animations, so you can check from the command line. Render a turntable of every skin and compare it with the clip before you go on. A wrong skin ruins the scene.

## The camera

Because every build has the same size, one wall in the picture is enough to find where the game's camera was:

1. Save the frame of the clip at which the scene starts.
2. Mark at least five corners of one wall in a points file (the format is at the top of `scripts/blender/solve_camera.py`).
3. `PY scripts/blender/solve_camera.py frame.png points.json camera.json`, then look at `camera.jpg`: the lines must lie on the wood.

Now the 3D scene can start on exactly the frame the clip ended on.

## The scene

Copy `scripts/blender/example_fight.py` and change it. The kit does the hard parts:

| | |
|---|---|
| `box`, `wall`, `inst` | builds on the grid. Copy the ones in the clip |
| `env` | sea, islands, storm sky, volumetric air, blue key light, violet rim light |
| `Actor` | a player: `pose`, `place`, `aim`, `look`, `hand` (left hand on the gun), `wind` for hair and cloth |
| `Shot` | muzzle fire, smoke, sparks and pellets that fly in slow motion |
| `Rain`, `bolt` | rain that follows the camera, lightning |
| `Cam` | a camera on smooth paths, with focus, roll and shake; starts from the clip's own camera |
| `run` | renders, and skips frames that are already done |

One idea per scene: a circle around the player, a ride with the pellets, a look past the barrel. Let something always move: rain, hair, camera. End on a strong frame, because that is where the picture breaks back into the clip.

## Rendering

```
blender -b set.blend --python scene.py -- test 0,20,40,60 960 540 8      quick look first
blender -b set.blend --python scene.py -- frames/fight1 all               the real thing
```

- **One Blender at a time.** Two run out of memory and both get slower.
- Look at test frames for: feet in the floor, fingers off the gun, camera inside a wall (`run` warns you), face in the dark, clothes in odd places.
- Run it in the background. A file called `STOP` next to the frame folder ends it cleanly; starting it again carries on.

## Into the edit

`{"scene": "frames/fight1", "beats": 6, "shots": [2.5]}` between two items with the same clip: the first ends where the scene begins (`"to"` or its last hit), the second starts just before the kill. The transitions `into-3d` and `out-of-3d`, the slow glide to a standstill and the sound (music under water, one heavy shot, silence, riser) come by themselves.

The number of frames has to match: `beats` x 60 / BPM x 60.

## Mistakes to avoid

- An invented world, or generic soldiers instead of the real skins.
- A camera that starts somewhere else than the clip: the change feels like a different video.
- Too dark. Faces and guns need a light of their own.
- Long scenes. Two to four seconds, then back to the game.
- Showing the hit in 3D and again in the clip. The 3D scene ends just before it lands.
