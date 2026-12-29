"""Finds the real camera of one frame of a clip, so a 3D scene can start from exactly the same view.

    python solve_camera.py FRAME.png POINTS.json OUT.json

Fortnite builds are a perfect ruler: a wall is 5.12 m wide and 3.84 m high, and its pieces split it in thirds.
Pick one wall in the frame. It is the plane y = 0: x runs to the right, z runs up, and you look at it from y < 0.
POINTS.json lists where corners of that wall are in the picture, at least five of them:

    {"points": [[[0,0,0], [232,1000]], [[1,0,0], [1185,985]], [[0,0,1], [160,180]], [[0.3333,0,1], [525,180]]], "horizon": 510}

World positions are counted in tiles, so [1,0,1] is the top right corner and [0,-1,0] is a floor corner one tile towards you.
"horizon" (the height of the horizon in the picture) is optional and helps a lot. OUT.json is read by storm_kit.solved(),
and OUT.jpg shows the grid drawn over the frame. If the lines do not sit on the wood, fix the points and run it again.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

WIDE, HIGH = 5.12, 3.84
FOCAL = 1144.0                                                    # Fortnite's usual view, for a picture 1920 wide


def axes(yaw, pitch, roll):
    cy, sy, cp, sp = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
    forward, right = np.array([sy * cp, cy * cp, sp]), np.array([cy, -sy, 0])
    up, cr, sr = np.cross(right, forward), np.cos(roll), np.sin(roll)
    return np.stack([right * cr + up * sr, up * cr - right * sr, forward])


def project(p, world):
    q = (np.asarray(world, float) - p[:3]) @ axes(*p[3:6]).T
    return np.stack([960 + p[6] * q[:, 0] / q[:, 2], 540 - p[6] * q[:, 1] / q[:, 2]], 1), q[:, 2]


def solve(world, pixels, horizon=None):
    def error(p):
        u, depth = project(p, world)
        e = [((u - pixels) / 8).ravel(), [(p[6] - FOCAL) / 60, p[5] * 60, 1e3 * max(0, .5 - depth.min())]]
        if horizon is not None:
            e.append([(540 + p[6] * np.tan(p[4]) - horizon) / 10])
        return np.concatenate(e)

    best = None
    for yaw in np.radians(range(-60, 61, 15)):                    # many starting views, the best one wins
        for pitch in np.radians([-50, -25, 0, 25]):
            for distance in (4, 7):
                start = world.mean(0) - distance * axes(yaw, pitch, 0)[2]
                try:
                    found = least_squares(error, [*start, yaw, pitch, 0, FOCAL], loss="soft_l1")
                except ValueError:
                    continue
                if best is None or found.cost < best.cost:
                    best = found
    return best.x


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    image = cv2.imdecode(np.fromfile(sys.argv[1], np.uint8), cv2.IMREAD_COLOR)
    data, scale = json.loads(Path(sys.argv[2]).read_text(encoding="utf8")), 1920 / image.shape[1]
    world = np.array([p[0] for p in data["points"]], float) * [WIDE, WIDE, HIGH]
    pixels = np.array([p[1] for p in data["points"]], float) * scale
    if len(world) < 5:
        sys.exit("at least five points are needed")
    p = solve(world, pixels, data["horizon"] * scale if "horizon" in data else None)
    miss = np.abs(project(p, world)[0] - pixels).max(1)
    print("camera at", p[:3].round(2), "m, yaw/pitch/roll", np.degrees(p[3:6]).round(1), "degrees, misses in pixels", miss.round(0))
    if miss.max() > 25:
        print("NOT GOOD ENOUGH: a point is probably on the wrong corner. Look at the picture with the grid")
    out = Path(sys.argv[3])
    out.write_text(json.dumps({"camera": [float(x) for x in p]}), encoding="utf8")
    image = cv2.resize(image, (1920, round(image.shape[0] * scale)))
    for i in range(-1, 2):
        x0, x1 = i * WIDE, (i + 1) * WIDE
        lines = [((x0, 0, 0), (x1, 0, 0)), ((x0, 0, HIGH), (x1, 0, HIGH)), ((x0, 0, 0), (x0, 0, HIGH)), ((x1, 0, 0), (x1, 0, HIGH)), ((x0, 0, 0), (x0, -WIDE, 0)), ((x1, 0, 0), (x1, -WIDE, 0))]
        for a, b in lines:
            u, depth = project(p, np.linspace(a, b, 40))
            for k in range(39):
                if depth[k] > .2 and depth[k + 1] > .2:
                    cv2.line(image, tuple(int(v) for v in u[k]), tuple(int(v) for v in u[k + 1]), (0, 0, 255) if i == 0 else (0, 160, 255), 2)
    cv2.imencode(".jpg", image)[1].tofile(str(out.with_suffix(".jpg")))


if __name__ == "__main__":
    main()
