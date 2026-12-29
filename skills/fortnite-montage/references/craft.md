# Craft

Lessons from real montages and from what players said about them.

## What separates good from cheap

- **The hit frame.** The shot, the flash, the sound and the beat are one moment. Two frames late is felt by everyone, even people who cannot say why.
- **Save something.** If every kill explodes, none does. Drops and the last kill get the big effects, the rest stay quicker and smaller.
- **Slow after, not before.** Slowing down long before the shot looks like a frozen video. Slow motion belongs to the moment after the hit.
- **Never stop the picture.** If a clip ends too early after a kill, slow it down gently. A frozen last frame looks like a crash.
- **No dead time.** Cut the walking, looting, reloading and waiting. Start on the first edit, jump or build.
- **Every change is a transition.** In a montage a plain cut feels like a mistake. Two of the same in a row feels like a template.
- **Fade every sound.** Rumbles, risers and echoes have to end in silence. A chopped sound is the first thing people notice.
- **Quiet makes loud.** Pull the music down just before a drop. It feels twice as big.
- **Keep the crosshair visible.** Zoom towards the enemy, and do not cover them with the effect.
- **Do not decorate.** Light streaks, floating particles and lens dirt date a video. Every effect needs a reason in the song or the fight.
- **The name goes at the start.** A name on black at the end is where people close the video.

## What feedback means

| They say | Usually means | Try |
|---|---|---|
| "feels slow" | too long before the kills | later `in`, shorter `run_up`, `best_speed` up |
| "too fast, can't see it" | speed over 1.5x | `speed` maximum down, `after` up |
| "it froze" | too much slow motion, or too little clip after the hit | `after` up to 0.4, shorter `tail`, later `end` |
| "too much" / "overedited" | flashes and shaking, rarely the transitions | `intensity` 0.6, `flash` 0.3, `shake` 0.4 |
| "boring" | all kills look equal, or the drop is empty | `drop: true` on a better clip, choose `fx` by hand |
| "off beat" | the hit second is wrong, not the music | `clips.py zoom` on that kill, correct `t` |
| "sound is weird" | song effects | `remix` down, then `sfx` down |
| "ends suddenly" | no room after the last kill | `outro_beats` up, `tail` 4 on the last clip |
| "love it, but..." | everything else is right | change only that one thing |

## Finding the kill

Go through the contact sheet and look for the damage number, the hit marker, the shield breaking and the enemy dissolving. Zoom in around it. With a shotgun the hit is the frame of the muzzle flash. With a rifle use the last bullet. With a sniper use the frame of the impact, not of the shot.

## Checking your own work

You cannot watch the video play, so be systematic. Look at each kill just before, on and after the hit; at each transition in the middle; at the first and the last second. Then say honestly what you could not judge: rhythm, sound and flow are for the person's eyes and ears.
