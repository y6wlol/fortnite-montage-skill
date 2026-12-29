"""A complete 3D scene to copy and change: two players in a wooden box, one slow shotgun shot, in a storm.

    blender -b set.blend --python example_fight.py -- OUT_FOLDER all                     final quality, 1920x1080
    blender -b set.blend --python example_fight.py -- OUT_FOLDER 0,20,40,60 960 540 8    a few quick test frames

set.blend holds the user's own Fortnite files (references/3d-fights.md tells how to make it).
Everything written in capitals below has to match the names in that file. storm_kit.inventory() prints them.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storm_kit
from storm_kit import *

ME, RIVAL, PUMP, RIFLE = "ME", "RIVAL", "PUMP", "RIFLE"
AIM, RUN, HOLD = "AIM", "RUN", "HOLD"                             # three animations: aiming, running, carrying a gun
CAMERA = None                                                     # or the file solve_camera.py wrote, to start from the clip's own view
BEAT = 60 / 130                                                   # one beat of the song in seconds
LENGTH, FIRE, LAND = 5 * BEAT, 2.5 * BEAT, 5.4 * BEAT             # the pellets land after the scene ends: the clip shows the hit

storm_kit.AIM_POSE = AIM
gun(PUMP, muzzle=(.02, -.83, .091), back=(.02, -.30, .091), palm=(.022, -.432, .010))
gun(RIFLE, muzzle=(0, -.70, .092), back=(0, -.20, .092), palm=(0, -.36, .045))
stage(ME, RIVAL, PUMP, RIFLE)
frames = round(LENGTH * FPS) + 1

# the box: copy what the clip shows, piece by piece. box(column, row, floor, which walls)
box(0, 0, 0, back="WindowC", left="Solid", right=None)
box(1, 0, 0, back="Solid", left=None, right=None)
box(0, 1, -1, floor=False)
inst("StairW", (A * 2.5, -A, 0), 180)                            # behind the rival, out of the line of fire

# where the two heads are, in metres
me_head, rival_head = V((A * .25, -A * .62, 1.55)), V((A * 1.25, -A * .38, 1.62))
way = rival_head - me_head
world = env(mix(me_head, rival_head, .5), way, seed=9)
world.storm = lambda t: S(t, .04, .30) if CAMERA else 1.0         # with a clip's camera: day turns into night
world.flash = [(.06, 1.1, 9), (FIRE, .5, 9), (LENGTH - .4, .9, 8)]    # lightning: (when, how bright, how fast it fades)

me, rival = Actor(ME, PUMP), Actor(RIVAL, RIFLE)
slow = lambda t: lin([(0, 0), (FIRE, .55), (LENGTH, .80)], t)     # how much game time has passed: under half speed
yaw = facing(me_head, rival_head)
me.pose = lambda t: mixp(pose(HOLD, slow(t) * 20), pose(AIM, 0), S(t, .2, FIRE - .3))
me.place = lambda t: (rot(yaw, -4), me_head + V((0, 0, .02 * math.sin(t * 2))))
me.aim, me.hand, me.look = (lambda t: (rival_head - UP * .15, S(t, .2, FIRE - .3))), (lambda t: 1), (lambda t: (rival_head, .8))
rival.pose = lambda t: mixp(pose(RUN, slow(t) * 16), pose(HOLD, slow(t) * 20), upper)
rival.place = lambda t: (rot(yaw + math.pi, 6), rival_head + V((0, -.25 * slow(t), 0)))
rival.look, rival.hand = (lambda t: (me_head, .8)), (lambda t: .9)
me.wind = rival.wind = lambda t: V((3, -2 + 1.5 * math.sin(t * 5), 2))
me.W = rival.W = slow
me.bake(frames)
rival.bake(frames)

shot = Shot(me.muz(FIRE), me.dir(FIRE), rival.head(LENGTH) - UP * .2, FIRE, LAND)
rain = Rain(mix(me_head, rival_head, .5))
side = shot.fly.cross(UP).normalized()
far = rival_head + way.normalized() * 55
strike = bolt(np.array(far + UP * 40), np.array(far + side * 8 - UP * 12), 20, .15)

# the camera: beside the player, along the barrel at the shot, then riding with the pellets
start = solved(CAMERA) if CAMERA else None
first = start["pos"] if start else me_head - way * .12 + side * 1.0 + UP * .25
path = [(0, first), (FIRE * .6, me_head + side * 1.5 - UP * .35), (FIRE, shot.mz + side * .75 - UP * .12), (LENGTH, shot.front(LENGTH) + side * .7 + UP * .05)]
aim = [(0, start["pos"] + start["f"] * 2.6 if start else mix(me_head, rival_head, .4)), (FIRE * .6, me_head - UP * .1), (FIRE, shot.mz), (LENGTH, rival.head(LENGTH) - UP * .1)]
lens = [(0, start["lens"] if start else 22), (FIRE * .6, 24), (FIRE, 28), (LENGTH, 25)]
focus = lambda t: me.head(t) if t < FIRE * .8 else mix(shot.mz, rival.head(t), S(t, FIRE + .1, LENGTH - .2))
camera = Cam(path, aim, lens, R=((0, 0), (FIRE * .6, -7), (LENGTH, 6)), foc=focus, fst=((0, 11), (FIRE, 7), (LENGTH, 6)), c0=start, shake=((FIRE, .02, 6),))
world.fillp = lambda t: (mix(me.head(t), rival.head(t), .5) + side * 1.5 + UP * .7, mix(me.head(t), rival.head(t), .5), 20)


def tick(t, i):
    """runs before every frame"""
    rain.at(slow(t) + t * .02, world.storm(t), cen=co.matrix_world.translation + co.matrix_world.to_3x3() @ V((0, 0, -2.4)))
    strike.hide_render = not (LENGTH - .4 <= t < LENGTH - .15 and (i // 2) % 3 != 2)


run(frames, camera, tick, (shot,), vend=50)
