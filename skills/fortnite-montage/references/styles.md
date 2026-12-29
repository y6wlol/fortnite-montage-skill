# From answers to settings

Set `style` first. It changes about twenty things at once (`scripts/styles.py`). Then add only what the person asked for: any value of the style can be set directly in `project.json`.

| | clean | hype | over |
|---|---|---|---|
| Speed of the clips | 0.9x to 1.15x | 0.8x to 1.6x | 0.75x to 2.3x |
| Around a kill | brief, gentle slow motion | slows into the hit | sinks to near stillness, then snaps back |
| Kill effects | a small push, a shockwave on drops | rings, echoes, lightning | eight big ones, never two alike in a row |
| Transitions | spin, whip, crossfade | nine fast ones | sixteen, all different |
| Between hits | calm | light pulse on the beat | the whole picture moves with the drums |
| Song | nearly untouched | filtered into the drops | stutters, reversed drops, risers |

## Answers

| They said | Set |
|---|---|
| YouTube / TikTok / both | `format` `"16:9"` / `"9:16"` / 16:9 first, then `make.py --format 9:16` |
| Natural / punchy / dark storm / black and white | `look` `natural` / `punchy` / `storm` / `mono` |
| Flashes: soft / full / none | `flash` 0.25 / 0.8 / 0. For none, also avoid `strobe`, `white`, `bolt`, `storm`, `finale` |
| Leave the song alone / light / full remix | `remix` 0 / 0.4 / 1 |
| Close to real speed | `speed` [0.9, 1.15], `boost` 0, `pulse` 0 |
| Slow motion on kills | `after` 0.2, `hold` 0.35 |
| Fast ramps | `boost` 1, `best_speed` 1.4, `speed` [0.8, 2.2] |
| Hates camera shake | `shake` 0 |
| Hates lightning | `avoid` ["bolt", "storm", "finale"] |
| Hates strobe and glitch | `avoid` ["strobe", "duo", "glitch"] |
| Hates spins | `avoid` ["spin", "spin-left"] |
| No game sound | `game_audio` 0 |
| Subtle / louder effects | `sfx` 0.3 / 1 |

## "Show me"

Make one small project with their best three clips and the bars around the first drop, about 10 seconds. Run it three times with `style` set to clean, hype and over (`--draft`), send all three and let them pick. It is the fastest way to find someone's taste.

## No answer, or "you choose"

Hype, natural look, soft flashes, their name as the opening. For a calm or melodic song choose clean; for hard trap, phonk or drill choose over.
