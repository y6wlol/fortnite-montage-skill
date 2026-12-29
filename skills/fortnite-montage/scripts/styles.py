"""What each editing style means in numbers. Everything here can be overruled in project.json."""

STYLES = {
    # calm and cinematic: close to natural speed, soft effects, the plays do the talking
    "clean": dict(
        speed=(0.90, 1.15), best_speed=1.0, run_up=(2.0, 11.0), tail=(2, 3),
        boost=0.0, pulse=0.0, before=0.0, after=0.45, hold=0.10, rise=0.60,
        beat_zoom=0.0, shake=0.5, look="natural", intensity=0.45, flash=0.25, remix=0.3, sfx=0.35, game_audio=0.5,
        kills=["pop"], drop_kill="shock", transitions=["spin", "whip-left", "crossfade", "spin-left", "whip-right"],
    ),
    # fast and punchy: speed ramps, a visible effect on every kill
    "hype": dict(
        speed=(0.80, 1.60), best_speed=1.15, run_up=(1.4, 7.0), tail=(2, 3),
        boost=0.5, pulse=0.4, before=0.35, after=0.30, hold=0.18, rise=0.50,
        beat_zoom=0.5, shake=0.8, look="punchy", intensity=0.8, flash=0.5, remix=0.6, sfx=0.7, game_audio=0.5,
        kills=["ring", "echo", "pop", "strobe", "bolt", "slice"], drop_kill="shock",
        transitions=["whip-left", "spin", "zoom", "slices", "whip-right", "glitch", "cube", "spin-left", "bolt"],
    ),
    # the over edit: everything moves with the song, no two clip changes look the same
    "over": dict(
        speed=(0.75, 2.30), best_speed=1.40, run_up=(1.1, 5.5), tail=(1, 2),
        boost=1.0, pulse=1.1, before=0.66, after=0.15, hold=0.34, rise=0.50,
        beat_zoom=1.0, shake=1.0, look="storm", intensity=1.0, flash=0.8, remix=1.0, sfx=1.0, game_audio=0.5,
        kills=["bolt", "strobe", "echo", "ring", "slice", "glass", "tunnel", "duo"], drop_kill="shock",
        transitions=["glass", "whip-left", "build", "spin", "zoom", "cube", "storm", "slices", "whip-right", "glitch", "flip", "spin-left", "warp", "cube-down", "bolt", "whip-down"],
    ),
}


def settings(project):
    """the chosen style, with the project's own wishes on top"""
    name = project.get("style", "clean")
    if name not in STYLES:
        raise SystemExit(f"style must be one of {list(STYLES)}, not {name!r}")
    chosen = dict(STYLES[name], name=name)
    for key in chosen:
        if key in project and key != "name":
            chosen[key] = project[key]
    avoid = set(project.get("avoid", []))                         # things the user does not want to see
    for key, safe in (("kills", "pop"), ("transitions", "crossfade")):
        chosen[key] = [x for x in chosen[key] if x not in avoid] or [safe]
    if chosen["drop_kill"] in avoid:
        chosen["drop_kill"] = "pop"
    chosen["avoid"] = sorted(avoid)
    return chosen
