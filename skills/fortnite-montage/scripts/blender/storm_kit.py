"""Storm kit: everything a dark, cinematic 3D fight needs, for Blender 5 and EEVEE."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import *
from mathutils import noise
s = bpy.context.scene
r = s.render
A, Hh = (5.12, 3.84)
FPS = 60
UP = V((0, 0, 1))
AIM_POSE = ''
rng = np.random.default_rng(4)
ARG = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
mix = lambda a, b, t: a + (b - a) * t
T_ = lambda f: f / FPS


# ---------------------------------------------------------------- cameras

def solved(path):
    """the real camera of a clip, as saved by solve_camera.py"""
    p = json.load(open(path, encoding='utf8'))['camera']
    y, pi, ro, f = p[3:7]
    F = V((math.sin(y) * math.cos(pi), math.cos(y) * math.cos(pi), math.sin(pi)))
    a = V((math.cos(y), -math.sin(y), 0))
    u = a.cross(F)
    return dict(pos=V(p[:3]), r=a * math.cos(ro) + u * math.sin(ro), u=u * math.cos(ro) - a * math.sin(ro), f=F, lens=f / 1920 * 36, fpx=f, yaw=y)


def camm(pos, a, u, f):
    return M(((a.x, u.x, -f.x, pos.x), (a.y, u.y, -f.y, pos.y), (a.z, u.z, -f.z, pos.z), (0, 0, 0, 1)))


def lookm(p, t, roll=0, up=UP):
    f = (V(t) - V(p)).normalized()
    a = f.cross(up).normalized()
    u = a.cross(f)
    k = math.radians(roll)
    return camm(V(p), a * math.cos(k) + u * math.sin(k), u * math.cos(k) - a * math.sin(k), f)


def unproj(c, x, y, d):
    return c['pos'] + c['f'] * d + c['r'] * ((x - 960) / c['fpx'] * d) + c['u'] * ((540 - y) / c['fpx'] * d)


def spl(k, t):
    k = [(a, V(b)) for a, b in k]
    if t <= k[0][0]:
        return k[0][1]
    if t >= k[-1][0]:
        return k[-1][1]
    i = max((j for j in range(len(k) - 1) if k[j][0] <= t))
    t0, t1 = (k[i][0], k[i + 1][0])
    u = (t - t0) / (t1 - t0)

    def tan(j):
        if not 0 < j < len(k) - 1:
            return V([0] * len(k[0][1]))
        a, b = ((k[j][1] - k[j - 1][1]) / max(1e-06, k[j][0] - k[j - 1][0]), (k[j + 1][1] - k[j][1]) / max(1e-06, k[j + 1][0] - k[j][0]))
        wa, wb = (k[j + 1][0] - k[j][0], k[j][0] - k[j - 1][0])
        return (a * wa + b * wb) / (wa + wb) * (t1 - t0)
    u2, u3 = (u * u, u * u * u)
    return k[i][1] * (2 * u3 - 3 * u2 + 1) + tan(i) * (u3 - 2 * u2 + u) + k[i + 1][1] * (-2 * u3 + 3 * u2) + tan(i + 1) * (u3 - u2)


def lin(k, t):
    return float(np.interp(t, [a for a, _ in k], [b for _, b in k]))


# ---------------------------------------------------------------- the cast

def inventory():
    """prints everything in the file, so you can see what the import brought"""
    for o in D.objects:
        if o.type == 'ARMATURE':
            print('RIG', o.name, len(o.data.bones), 'bones', [c.name for c in o.children])
    print('WOOD', [o.name for o in D.objects if o.name.startswith('W_')])
    print('ANIMATIONS', [(a.name, [round(x) for x in a.frame_range]) for a in D.actions])


def stage(*names):
    """keep only the rigs this scene uses, hide the wood originals (their copies are what you see)"""
    global GREST
    for o in [o for o in s.objects if o.type in ('ARMATURE', 'MESH') and (not o.parent) and (not o.name.startswith('W_')) and (o.name not in names)]:
        for c in list(o.children_recursive) + [o]:
            D.objects.remove(c)
    for o in s.objects:
        if o.name.startswith('W_'):
            o.hide_render = True
    ref = next((D.objects[n] for n in names if D.objects[n].type == 'ARMATURE' and len(D.objects[n].data.bones) > 60), None)
    if ref:
        GREST = {k: v.to_quaternion() for k, v in restrel(ref).items()}
GREST = {}


def restrel(o):
    return {b.name: b.parent.matrix_local.inverted() @ b.matrix_local if b.parent else b.matrix_local for b in o.data.bones}


def tint(o, rgb, mul=True, grad=None, fac=None):
    """a weapon wrap: recolour the game's own texture"""
    for m in {x.material for c in o.children for x in c.material_slots}:
        nt = m.node_tree
        g = next((n for n in nt.nodes if n.type == 'GROUP' and 'Diffuse' in n.inputs and n.inputs['Diffuse'].links), None)
        if not g:
            continue
        src = g.inputs['Diffuse'].links[0].from_socket
        N, L = (nt.nodes.new, nt.links.new)
        x = N('ShaderNodeMix')
        x.data_type = 'RGBA'
        x.blend_type = 'MULTIPLY' if mul else 'MIX'
        x.inputs[0].default_value = fac or (1 if mul else 0.82)
        L(src, x.inputs[6])
        x.inputs[7].default_value = (*rgb, 1)
        if grad:
            tc = N('ShaderNodeTexCoord')
            sp = N('ShaderNodeSeparateXYZ')
            L(tc.outputs['Object'], sp.inputs[0])
            mr = N('ShaderNodeMapRange')
            mr.inputs[1].default_value = -0.62
            mr.inputs[2].default_value = 0.05
            L(sp.outputs[1], mr.inputs[0])
            cr = N('ShaderNodeValToRGB')
            e = cr.color_ramp.elements
            e[0].color = (*grad[0], 1)
            e[1].color = (*grad[1], 1)
            L(mr.outputs[0], cr.inputs[0])
            L(cr.outputs[0], x.inputs[7])
        L(x.outputs[2], g.inputs['Diffuse'])


GUN = {}


def gun(name, muzzle, back, palm):
    """where the barrel ends, where it starts and where the left palm goes, in the gun's own space"""
    GUN[name] = (V(muzzle), V(back), V(palm))
FING = [('index', 30, 34, 22), ('middle', 34, 36, 24), ('ring', 38, 36, 24), ('pinky', 40, 34, 22)]


def basis(x, y):
    x = x.normalized()
    y = (y - x * y.dot(x)).normalized()
    z = x.cross(y)
    return M((x, y, z)).transposed()
HB = basis(V((-0.8, -0.6, 0)), V((-0.3, 0.0, 0.95)))
HR = HB.to_quaternion()


# ---------------------------------------------------------------- one player

class Actor:
    """one player: pose(t) from the game's animations, place(t) -> (rotation, head position), aim(t) -> (target, weight), hand(t), look(t) -> (target, weight)"""

    def __init__(a, name, gun=None, chains=True, wrap=None):
        a.o = D.objects[name]
        a.b = Bake(a.o, chains)
        a.b.ch = [c for c in a.b.ch if len(c) > 1 and (not any((w in c[0] for w in ('hairBack', 'hood', 'collision', 'hair_bk', '_upper'))))]
        a.pose = a.place = None
        a.aim = a.look = lambda t: (None, 0)
        a.hand = lambda t: 0
        a.W = lambda t: t
        a.wind = lambda t: V((0, 0, 0))
        a.n = name
        a.mz = None
        a.slide = lambda t: 0
        a.now = 0
        R = restrel(a.o)
        a.fix = {}
        for k, q in R.items():
            if k in GREST and (not k.startswith(('dyn', 'FACIAL', 'FX', 'base_', 'cape', 'Back'))):
                d = (q.to_quaternion().inverted() @ GREST[k]).normalized()
                a.fix.__setitem__(k, d) if min(d.angle, 6.2832 - d.angle) > 0.02 else None
        a.gun = None
        if gun:
            a.gun = D.objects[gun]
            a.gm = GUN[gun]
            G = a.b.fk(a.fx(pose(AIM_POSE, 0)), M())
            f = [G[n].translation for n in ('index_01_r', 'middle_01_r', 'ring_01_r', 'pinky_01_r', 'index_03_r', 'middle_03_r', 'ring_03_r', 'thumb_02_r') if n in G]
            a.rel = G['hand_r'].inverted() @ M.Translation(sum(f, V()) / len(f))
            attach(a.gun, a.o, a.rel)
            a.HW = a.gm[2] - HB @ V((0.082, 0.024, 0.0))

    def fx(a, p):
        return {k: (l, a.fix[k] @ q if k in a.fix else q) for k, (l, q) in p.items()} | {k: (V((0, 0, 0)), q) for k, q in a.fix.items() if k not in p}

    def turn(a, p, b, q, O, G=None):
        m = (G or a.b.fk(p, O))[b].to_quaternion()
        l, o = p.get(b, (V((0, 0, 0)), Q()))
        p[b] = (l, (o @ (m.inverted() @ q @ m)).normalized())
        return p

    def solve(a, t):
        a.now = t
        p = a.fx(a.pose(t))
        R, X = a.place(t)
        O = M.Translation(X - a.b.fk(p, R)['head'].translation) @ R if X is not None else R
        tg, w = a.aim(t)
        if w > 0:
            for _ in range(3):
                G = a.b.fk(p, O)
                g = G['hand_r'] @ a.rel
                mz, br = (g @ a.gm[0], g @ a.gm[1])
                q = Q().slerp((mz - br).rotation_difference(V(tg) - br), w if _ == 0 else 1 if w > 0.98 else 0)
                p = a.turn(p, 'spine_03', Q().slerp(q, 0.5), O, G)
                p = a.turn(p, 'spine_05', Q().slerp(q, 0.5), O)
                if w <= 0.98:
                    break
        tg, w = a.look(t)
        if w > 0:
            G = a.b.fk(p, O)
            h = G['head'] @ a.o.data.bones['head'].matrix_local.inverted()
            f = (h.to_3x3() @ V((0, -1, 0))).normalized()
            q = f.rotation_difference(V(tg) - G['head'].translation)
            an = q.angle
            q = Q().slerp(q, w * min(1, math.radians(62) / max(0.001, an)))
            p = a.turn(p, 'neck_01', Q().slerp(q, 0.4), O, G)
            p = a.turn(p, 'head', Q().slerp(q, 0.6), O)
        w = a.hand(t)
        if w > 0 and a.gun:
            p = a.left(p, O, w)
        return (p, O)

    def left(a, p, O, w):
        G_ = a.b.fk(p, O)
        gm = G_['hand_r'] @ a.rel
        tq = gm.to_quaternion() @ HR
        x, b, c = [G_[n].translation for n in ('upperarm_l', 'lowerarm_l', 'hand_l')]
        hq = G_['hand_l'].to_quaternion()
        t = c.lerp(gm @ (a.HW + V((0, 0.085 * a.slide(a.now), 0))), w)
        L1, L2 = ((b - x).length, (c - b).length)
        d = t - x
        D_ = min(d.length, (L1 + L2) * 0.985)
        d = d.normalized()
        t = x + d * D_
        pole = (b - x).lerp(V((0, 0, -0.3)) + (b - x), 0.6 * w)
        pole = (pole - d * pole.dot(d)).normalized()
        ca = (L1 * L1 + D_ * D_ - L2 * L2) / (2 * L1 * D_)
        e = x + d * (L1 * ca) + pole * (L1 * math.sqrt(max(0, 1 - ca * ca)))
        p = a.turn(p, 'upperarm_l', (b - x).rotation_difference(e - x), O, G_)
        G_ = a.b.fk(p, O)
        p = a.turn(p, 'lowerarm_l', (G_['hand_l'].translation - G_['lowerarm_l'].translation).rotation_difference(t - G_['lowerarm_l'].translation), O, G_)
        G_ = a.b.fk(p, O)
        q0 = G_['hand_l'].to_quaternion()
        tq = -tq if hq.dot(tq) < 0 else tq
        p = a.turn(p, 'hand_l', hq.slerp(tq, w) @ q0.inverted(), O, G_)
        for n, *g in FING:
            for k, x in enumerate(g):
                b_ = f'{n}_0{k + 1}_l'
                l, q = p.get(b_, (V((0, 0, 0)), Q()))
                z = Q((0, 0, 1), math.radians(x - 16))
                q = -q if q.dot(z) < 0 else q
                p[b_] = (l, q.slerp(z, w))
        return p

    def bake(a, nf, pre=20, gust=1.7):
        a.H = []
        a.MZ = []
        for i in range(-pre, nf + 3):
            t = T_(i)
            p, O = a.solve(max(0, t))
            dt = max(0.0008, a.W(max(0, t) + 1 / FPS) - a.W(max(0, t))) if i >= 0 else 1 / 60
            p, G = a.b.step(p, O, dt * gust, a.wind(max(0, t)) * (1 if i >= 0 else 0.3))
            if i >= 0:
                a.b.rec_(i, p, O)
                G = a.b.fk(p, O)
                a.H.append(G['head'] @ a.o.data.bones['head'].matrix_local.inverted() @ V((0, -0.115, 1.585)))
                a.MZ.append((G['hand_r'] @ a.rel @ a.gm[0], G['hand_r'] @ a.rel @ a.gm[1])) if a.gun else None
        a.b.write(a.n + '_act')
        pb = next((b for b in a.gun.pose.bones if b.name.lower() == 'pump'), None) if a.gun else None
        if pb:
            ax = pb.bone.matrix_local.to_3x3().inverted() @ V((0, 1, 0))
            for i in range(nf + 3):
                pb.location = ax * (0.085 * a.slide(T_(i)))
                pb.keyframe_insert('location', frame=i)

    def head(a, t):
        return pick(a.H, t)

    def muz(a, t):
        return pick([x[0] for x in a.MZ], t)

    def dir(a, t):
        i = min(len(a.MZ) - 1, max(0, round(t * FPS)))
        return (a.MZ[i][0] - a.MZ[i][1]).normalized()


def pick(L, t):
    x = min(len(L) - 1, max(0, t * FPS))
    i = int(x)
    return L[i].lerp(L[min(i + 1, len(L) - 1)], x - i)


def smooth(L, k=9):
    return [sum((L[max(0, min(len(L) - 1, i + j))] for j in range(-k, k + 1)), V()) / (2 * k + 1) for i in range(len(L))]


def facing(a, b):
    d = V(b) - V(a)
    return math.atan2(d.x, -d.y)


def rot(yaw=0, pitch=0, roll=0):
    return M.Rotation(yaw, 4, 'Z') @ M.Rotation(math.radians(pitch), 4, 'X') @ M.Rotation(math.radians(roll), 4, 'Y')


# ---------------------------------------------------------------- builds

def inst(n, loc, rot=0, name=None):
    """a copy of a wood piece. Name the originals W_Solid, W_Floor, W_WindowC, W_DoorC, W_StairW, W_RoofC ..."""
    if 'W_' + n not in D.objects:
        raise SystemExit(f'the wood piece W_{n} is not in this file: rename the imported piece, or use another')
    o = D.objects.new(name or n + '_i', D.objects['W_' + n].data)
    s.collection.objects.link(o)
    o.matrix_world = M.Translation(loc) @ M.Rotation(math.radians(rot), 4, 'Z')
    return o


def wall(n, cx, cy, face, z=0):
    return inst(n, (cx, cy, z), face)


def box(ix, iy, iz, back='Solid', left='Solid', right='Solid', front=None, floor=True, roof=None):
    x, y, z = (ix * A, -iy * A, iz * Hh)
    w = []
    if floor:
        w.append(inst('Floor', (x + A / 2, y, z)))
    if back:
        w.append(wall(back, x + A / 2, y, 0, z))
    if left:
        w.append(wall(left, x, y - A / 2, 90, z))
    if right:
        w.append(wall(right, x + A, y - A / 2, -90, z))
    if front:
        w.append(wall(front, x + A / 2, y - A, 180, z))
    if roof:
        w.append(inst(roof, (x + A / 2, y, z + Hh)))    # on top of the walls; for a cone on the floor use inst()
    return w


# ---------------------------------------------------------------- materials and lights

def emi(n, col, st):
    m = D.materials.new(n)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    N, L = (t.nodes.new, t.links.new)
    e = N('ShaderNodeEmission')
    e.inputs[0].default_value = (*col, 1)
    e.inputs[1].default_value = st
    o = N('ShaderNodeOutputMaterial')
    L(e.outputs[0], o.inputs[0])
    return m


def mobj(n, v, f, m, smooth=False):
    me = D.meshes.new(n)
    me.from_pydata([tuple(x) for x in v], [], f)
    me.materials.append(m)
    o = D.objects.new(n, me)
    s.collection.objects.link(o)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    return o


def cube(n, lo, hi, m):
    return mobj(n, [(x, y, z) for z in (lo[2], hi[2]) for x, y in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)


class Env:
    pass
E_ = Env()


def lamp(kind, p, t, en, col, size=1.0, spot=60, vol=1.0, name='L'):
    d = D.lights.new(name, kind)
    d.energy = en
    d.color = col
    d.volume_factor = vol
    o = D.objects.new(name, d)
    s.collection.objects.link(o)
    o.location = p
    o.rotation_euler = (V(t) - V(p)).to_track_quat('-Z', 'Y').to_euler()
    if kind == 'SPOT':
        d.spot_size = math.radians(spot)
        d.spot_blend = 0.4
        d.shadow_soft_size = size
    elif kind == 'AREA':
        d.size = size
    elif kind == 'POINT':
        d.shadow_soft_size = size
    elif kind == 'SUN':
        d.angle = size
    return o


# ---------------------------------------------------------------- sea, sky, storm

def env(c, fwd, sea=-3 * Hh - 1.5, far=True, seed=0, air=12, sky=1.0, keyd=(9, 3, 7.3), rimd=(-7, -6, 5)):
    """sea, islands, storm sky, air, lights. c: middle of the fight, fwd: from the player to the rival"""
    c = V(c)
    fw = V((fwd[0], fwd[1], 0)).normalized()
    rt = fw.cross(UP)
    e = E_
    e.c, e.fw, e.rt = (c, fw, rt)
    if far:
        q = np.random.default_rng(seed + 7)
        for k in range(7):
            an = k / 7 * 6.283 + 0.5 + q.random() * 0.5
            dd = 16 + 14 * q.random()
            ix, iy = (round((c.x + math.cos(an) * dd) / A), round(-(c.y + math.sin(an) * dd) / A))
            n = int(3 + 3 * q.random())
            z0 = math.ceil((sea + 0.5) / Hh)
            for z in range(z0, z0 + n):
                box(ix, iy, z, back=('Solid', 'WindowC', 'DoorC', 'Windows')[k % 4], front='Solid', roof='RoofC' if z == z0 + n - 1 else None)
            for j in range(2):
                inst('StairW', (ix * A + A / 2, -(iy - 1 - j) * A, (z0 + n - 1 - j) * Hh), 180)
    m = D.materials.new('sea')
    o = mobj('sea', [(-1500, -1500, 0), (1500, -1500, 0), (1500, 1500, 0), (-1500, 1500, 0)], [(0, 1, 2, 3)], m)
    o.location.z = sea
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.004, 0.035, 0.05, 1)
    b.inputs['Roughness'].default_value = 0.12
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = 0.55
    n.inputs['Detail'].default_value = 7
    tc = nt.nodes.new('ShaderNodeTexCoord')
    nt.links.new(tc.outputs['Object'], n.inputs['Vector'])
    bp = nt.nodes.new('ShaderNodeBump')
    bp.inputs['Strength'].default_value = 0.55
    bp.inputs['Distance'].default_value = 0.6
    nt.links.new(n.outputs[0], bp.inputs['Height'])
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    sand = D.materials.new('sand')
    sand.use_nodes = True
    sb = sand.node_tree.nodes['Principled BSDF']
    sb.inputs['Base Color'].default_value = (0.23, 0.15, 0.11, 1)
    sb.inputs['Roughness'].default_value = 0.9
    for cx, cy, R, H in ((-10, 70, 60, 7), (70, 40, 42, 5), (-85, -20, 45, 8), (-30, -110, 70, 10), (60, -90, 50, 8)):
        K = 48
        v = []
        for i in range(K):
            for j in range(K):
                x, y = ((i / (K - 1) - 0.5) * 2, (j / (K - 1) - 0.5) * 2)
                d = math.hypot(x, y)
                h = max(0, 1 - d) ** 0.7 * (1 + 0.7 * noise.fractal(V((x * 2.2 + cx, y * 2.2 + cy, 0)), 1, 2, 5)) * H - 1.2
                v.append((c.x + cx + x * R, c.y + cy + y * R * 0.6, sea + h))
        mobj('isle', v, [(i * K + j, (i + 1) * K + j, (i + 1) * K + j + 1, i * K + j + 1) for i in range(K - 1) for j in range(K - 1)], sand, True)
    w = D.worlds.new('w')
    s.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    N, L = (nt.nodes.new, nt.links.new)
    tc = N('ShaderNodeTexCoord')
    sp = N('ShaderNodeSeparateXYZ')
    L(tc.outputs['Generated'], sp.inputs[0])
    cr = N('ShaderNodeValToRGB')
    g = cr.color_ramp.elements
    g[0].position = 0.46
    g[0].color = (0.1, 0.035, 0.22, 1)
    g[1].position = 0.8
    g[1].color = (0.004, 0.01, 0.03, 1)
    q = g.new(0.56)
    q.color = (0.055, 0.04, 0.17, 1)
    mr = N('ShaderNodeMapRange')
    mr.inputs[1].default_value = -1
    L(sp.outputs[2], mr.inputs[0])
    L(mr.outputs[0], cr.inputs[0])
    nz = N('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 3.2
    nz.inputs['Detail'].default_value = 9
    nz.inputs['Roughness'].default_value = 0.62
    nz.inputs['Distortion'].default_value = 0.7
    e.map = N('ShaderNodeMapping')
    e.map.inputs['Scale'].default_value = (1, 1, 3.2)
    L(tc.outputs['Generated'], e.map.inputs[0])
    L(e.map.outputs[0], nz.inputs['Vector'])
    cl = N('ShaderNodeMapRange')
    cl.inputs[1].default_value = 0.38
    cl.inputs[2].default_value = 0.72
    cl.inputs[3].default_value = 0.35
    cl.inputs[4].default_value = 2.6
    L(nz.outputs[0], cl.inputs[0])
    mu = N('ShaderNodeMix')
    mu.data_type = 'RGBA'
    mu.blend_type = 'MULTIPLY'
    mu.inputs[0].default_value = 1
    L(cr.outputs[0], mu.inputs[6])
    L(cl.outputs[0], mu.inputs[7])
    dc = N('ShaderNodeValToRGB')
    g = dc.color_ramp.elements
    g[0].position = 0.49
    g[0].color = (0.25, 0.62, 0.72, 1)
    g[1].position = 0.66
    g[1].color = (0.02, 0.22, 0.72, 1)
    L(mr.outputs[0], dc.inputs[0])
    e.day = N('ShaderNodeMix')
    e.day.data_type = 'RGBA'
    L(mu.outputs[2], e.day.inputs[6])
    L(dc.outputs[0], e.day.inputs[7])
    e.bg = N('ShaderNodeBackground')
    L(e.day.outputs[2], e.bg.inputs[0])
    o = N('ShaderNodeOutputWorld')
    L(e.bg.outputs[0], o.inputs[0])
    e.sky = sky
    P = lambda q: c + fw * q[0] + rt * q[1] + UP * q[2]
    e.key = lamp('SPOT', P(keyd), c + UP * -0.2, 30000, (0.4, 0.68, 1.0), 0.09, 48, 1.6, 'key')
    e.key.data.spot_blend = 0.85
    e.rim = lamp('SPOT', P(rimd), c, 17000, (0.66, 0.2, 1.0), 0.3, 40, 0.18, 'rim')
    e.fill = lamp('AREA', c + UP * 1.4 - fw * 0.6 + rt * 0.5, c + UP * 0.0, 30, (0.62, 0.78, 1.0), 0.9, 0, 0, 'fill')
    e.sun = lamp('SUN', (0, 0, 20), (1.4, 3.2, 0), 4.2, (1, 0.95, 0.86), 0.02, 0, 0, 'sun')
    e.blt = lamp('SUN', (0, 0, 30), fw * 13 + rt * 4, 0, (0.75, 0.82, 1.0), 0.01, 0, 0.0, 'bolt')
    e.K = [30000, 12500, 30]
    vm = D.materials.new('air')
    vm.use_nodes = True
    nt = vm.node_tree
    nt.nodes.clear()
    e.vo = nt.nodes.new('ShaderNodeVolumePrincipled')
    e.vo.inputs['Density'].default_value = 0.04
    e.vo.inputs['Anisotropy'].default_value = 0.45
    e.vo.inputs['Color'].default_value = (0.8, 0.87, 1, 1)
    ou = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(e.vo.outputs[0], ou.inputs['Volume'])
    e.air = 0.036
    if air:
        cube('air', (c.x - air, c.y - air, sea - 0.5), (c.x + air, c.y + air, c.z + air * 0.8), vm)
    e.fillp = None
    e.flash = []
    e.storm = lambda t: S(t, 0.1, 0.55)
    return e


def light_at(t):
    e = E_
    st = e.storm(t)
    e.day.inputs[0].default_value = 1 - st
    b = sum((a * math.exp(-max(0, t - t0) * k) * (t >= t0) for t0, a, k in e.flash))
    e.b = b
    e.bg.inputs[1].default_value = mix(1.0, 0.55 * e.sky, st) + 1.3 * b
    e.sun.data.energy = 4.2 * (1 - st)
    e.key.data.energy = e.K[0] * st
    e.rim.data.energy = e.K[1] * st
    e.fill.data.energy = e.K[2] * st
    e.blt.data.energy = 7 * b
    e.vo.inputs['Density'].default_value = e.air * st + 0.0005
    e.map.inputs[1].default_value = (t * 0.006, 0, t * 0.004)
    if e.fillp:
        p, q, k = e.fillp(t)
        e.fill.location = p
        e.fill.rotation_euler = (V(q) - V(p)).to_track_quat('-Z', 'Y').to_euler()
        e.fill.data.energy = k * st


# ---------------------------------------------------------------- lightning

def bolt(a, b, seed, w=0.1, depth=7, m=[None]):
    """a jagged bolt with branches; show it for a few frames"""
    m[0] = m[0] or emi('bolt', (0.62, 0.78, 1.0), 55)
    q = np.random.default_rng(seed)
    segs = []

    def go(a, b, w, k, lv):
        P = [np.array(a), np.array(b)]
        off = np.linalg.norm(P[1] - P[0]) * 0.16
        for _ in range(k):
            n = [P[0]]
            for x, y in zip(P, P[1:]):
                z = (x + y) / 2 + q.normal(size=3) * off
                n += [z, y]
            P = n
            off *= 0.52
        segs.append((P, w))
        if lv < 2:
            for i in range(3 if lv == 0 else 1):
                j = int(len(P) * (0.2 + 0.6 * q.random()))
                d = (P[-1] - P[0]) * (0.22 + 0.2 * q.random()) + q.normal(size=3) * np.linalg.norm(P[-1] - P[0]) * 0.12
                go(P[j], P[j] + d, w * 0.38, max(3, k - 2), lv + 1)
    go(a, b, w, depth, 0)
    v = []
    f = []
    for P, w in segs:
        for i, p in enumerate(P):
            ww = w * 0.5 * (1 - 0.6 * i / len(P))
            b0 = len(v)
            v += [p + np.array(x) * ww for x in ((1, 0, 0), (-0.5, 0.87, 0), (-0.5, -0.87, 0))]
            if i:
                f += [(b0 - 3 + j, b0 - 3 + (j + 1) % 3, b0 + (j + 1) % 3, b0 + j) for j in range(3)]
    o = mobj('bolt', v, f, m[0])
    o.visible_shadow = False
    o.hide_render = True
    return o


# ---------------------------------------------------------------- rain, sparks, shots

class Bits:
    """many tiny streaks in one mesh: rain and sparks"""

    def __init__(b, n, m):
        b.n = n
        f = np.array([(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)])
        b.o = mobj('bits', np.zeros((n * 6, 3)), [tuple((i * 6 + k for k in q)) for i in range(n) for q in f], m)
        b.o.visible_shadow = False

    def set(b, p, d, w, l):
        d = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-09)
        a = np.cross(d, [0.31, 0.95, 0.07])
        a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-09
        c = np.cross(d, a)
        w = np.asarray(w).reshape(-1, 1)
        l = np.asarray(l).reshape(-1, 1)
        v = np.stack([p + a * w, p - a * w, p + c * w, p - c * w, p + d * l, p - d * l], 1)
        b.o.data.vertices.foreach_set('co', v.astype('f').ravel())
        b.o.data.update()


class Rain:

    def __init__(a, c, n=3600, r_=(4.2, 5.6, 3.4), wind=(0.6, -1.1, -9.0)):
        wm = D.materials.new('rain')
        wm.use_nodes = True
        b = wm.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (0.75, 0.88, 1, 1)
        b.inputs['Roughness'].default_value = 0.08
        b.inputs['Emission Color'].default_value = (0.45, 0.72, 1, 1)
        b.inputs['Emission Strength'].default_value = 0.55
        b.inputs['Alpha'].default_value = 0.75
        c = np.array(c)
        r_ = np.array(r_)
        a.lo = c - r_
        a.sz = r_ * 2
        a.p = a.lo + rng.random((n, 3)) * a.sz
        a.l = 0.018 + 0.03 * rng.random(n)
        a.v = np.array(wind, float)
        a.b = Bits(n, wm)
        a.n = n

    def at(a, W, st, cen=None):
        lo = a.lo if cen is None else np.array(cen) - a.sz / 2
        p = lo + np.mod(a.p + a.v * W - lo, a.sz)
        dd = np.linalg.norm(p - np.array(co.matrix_world.translation), axis=1)
        a.b.set(p, np.repeat(a.v[None], a.n, 0), 0.0013 * np.clip((dd - 0.55) / 0.8, 0, 1) * st, a.l * st)


def ell(n, L, R, m, K=8, tail=0):
    v = [(0, L, 0)] + [(math.cos(a) * R * c, y, math.sin(a) * R * c) for y, c in ((L * 0.45, 0.8), (0, 1), (-L * 0.5, 0.72)) for a in np.linspace(0, 2 * math.pi, K, endpoint=False)] + [(0, -L - tail, 0)]
    f = [(0, 1 + (i + 1) % K, 1 + i) for i in range(K)] + [(1 + r * K + i, 1 + r * K + (i + 1) % K, 1 + (r + 1) * K + (i + 1) % K, 1 + (r + 1) * K + i) for r in range(2) for i in range(K)] + [(1 + 2 * K + i, 1 + 2 * K + (i + 1) % K, 1 + 3 * K) for i in range(K)]
    return mobj(n, v, f, m, True)


def fire_mesh(seed, n, ln, wd, fw):
    q = np.random.default_rng(seed)
    v = []
    f = []
    for k in range(n):
        an = q.random() * 6.28
        sp = fw * q.random() ** 0.7
        d = V((math.cos(an) * sp, 1, math.sin(an) * sp)).normalized()
        L = ln * (0.45 + 0.75 * q.random()) * (1 - 0.35 * sp)
        w = wd * (0.6 + 0.8 * q.random())
        u = d.cross(UP).normalized() * w
        x = d.cross(u).normalized() * w
        b = len(v)
        md = d * L * 0.32
        v += [V((0, 0, 0)), md + u, md + x, md - u, md - x, d * L]
        f += [(b, b + 1 + i, b + 1 + (i + 1) % 4) for i in range(4)] + [(b + 5, b + 1 + (i + 1) % 4, b + 1 + i) for i in range(4)]
    return (v, f)


class Shot:
    """a shotgun or SMG shot in slow motion: fire, smoke, light, sparks and glowing pellets. mz, dr: muzzle and direction, tgt: where it lands, t0: fired, t1: arrives"""

    def __init__(a, mz, dr, tgt, t0, t1, n=9, spread=0.052, size=1.0, smoke=True, prog=None, power=1.0, sparks=150):
        a.mz, a.dr, a.tgt, a.t0, a.t1, a.pw = (V(mz), V(dr).normalized(), V(tgt), t0, t1, power)
        a.size = size
        a.fly = (a.tgt - a.mz).normalized()
        QD = a.fly.to_track_quat('Y', 'Z')
        a.gap = (a.tgt - a.mz).length
        dt = t1 - t0
        a.prog = prog or (lambda t: lin([(t0, 0), (t0 + 0.035, 0.16 * min(1, 2.2 / a.gap)), (t1 - 0.16 * min(1, dt), 0.7), (t1 - 0.03, 0.97), (t1, 1.0)], t))
        if 'hot' not in D.materials:
            emi('hot', (1.0, 0.5, 0.16), 60)
            emi('trail', (1.0, 0.3, 0.06), 9)
            emi('spk', (1.0, 0.42, 0.1), 40)
        a1 = a.fly.cross(UP).normalized()
        a2 = a1.cross(a.fly)
        a.pel = []
        for k in range(n):
            an = k * 2.39996
            rr = spread * math.sqrt(k / 8.0)
            o = ell('pel', 0.0085 * size, 0.0046 * size, D.materials['hot'])
            tr = ell('trl', 0.004 * size, 0.003 * size, D.materials['trail'], tail=(0.13 + 0.08 * rng.random()) * size)
            a.pel.append((o, tr, a1 * math.cos(an) * rr + a2 * math.sin(an) * rr, 0.93 + 0.12 * rng.random() if n > 1 else 1.0))
        for o, tr, _, _ in a.pel:
            for x in (o, tr):
                x.rotation_mode = 'QUATERNION'
                x.rotation_quaternion = QD
                x.visible_shadow = False
        if 'fire' in D.materials:
            fm = D.materials['fire']
        else:
            fm = D.materials.new('fire')
            fm.use_nodes = True
            nt = fm.node_tree
            nt.nodes.clear()
            fm.surface_render_method = 'BLENDED'
            N, L = (nt.nodes.new, nt.links.new)
            lw = N('ShaderNodeLayerWeight')
            lw.inputs[0].default_value = 0.35
            iv = N('ShaderNodeMath')
            iv.operation = 'SUBTRACT'
            iv.inputs[0].default_value = 1
            L(lw.outputs['Facing'], iv.inputs[1])
            tcf = N('ShaderNodeTexCoord')
            ln = N('ShaderNodeVectorMath')
            ln.operation = 'LENGTH'
            L(tcf.outputs['Object'], ln.inputs[0])
            fr = N('ShaderNodeMapRange')
            fr.inputs[1].default_value = 0
            fr.inputs[2].default_value = 0.42
            fr.inputs[3].default_value = 1
            fr.inputs[4].default_value = 0
            L(ln.outputs['Value'], fr.inputs[0])
            cr = N('ShaderNodeValToRGB')
            g = cr.color_ramp.elements
            g[0].color = (1.0, 0.1, 0.01, 1)
            g[1].color = (1.0, 0.82, 0.5, 1)
            q = g.new(0.45)
            q.color = (1.0, 0.36, 0.05, 1)
            L(fr.outputs[0], cr.inputs[0])
            em = N('ShaderNodeEmission')
            em.name = 'EM'
            L(cr.outputs[0], em.inputs[0])
            ml = N('ShaderNodeMath')
            ml.operation = 'MULTIPLY'
            L(iv.outputs[0], ml.inputs[0])
            L(fr.outputs[0], ml.inputs[1])
            fo = N('ShaderNodeMath')
            fo.name = 'FO'
            fo.operation = 'MULTIPLY'
            fo.use_clamp = True
            L(ml.outputs[0], fo.inputs[0])
            tr = N('ShaderNodeBsdfTransparent')
            mx = N('ShaderNodeMixShader')
            L(fo.outputs[0], mx.inputs[0])
            L(tr.outputs[0], mx.inputs[1])
            L(em.outputs[0], mx.inputs[2])
            ou = N('ShaderNodeOutputMaterial')
            L(mx.outputs[0], ou.inputs[0])
        a.fm = fm.copy()
        sd = int(t0 * 997) % 991
        a.fire = [mobj('fire', *fire_mesh(sd + k, 34, 0.4 - 0.1 * k, 0.017, 0.55 + 0.55 * k), a.fm) for k in range(2)]
        qd = a.dr.to_track_quat('Y', 'Z')
        for o in a.fire:
            o.rotation_mode = 'QUATERNION'
            o.rotation_quaternion = qd
            o.location = a.mz
            o.visible_shadow = False
        a.lt = lamp('POINT', a.mz, (0, 0, 0), 0, (1.0, 0.46, 0.14), 0.05, 0, 0.1, 'flash')
        a.smk = None
        if smoke:
            sm = D.materials.new('smoke')
            sm.use_nodes = True
            nt = sm.node_tree
            nt.nodes.clear()
            N, L = (nt.nodes.new, nt.links.new)
            tcs = N('ShaderNodeTexCoord')
            a.MS = N('ShaderNodeMapping')
            L(tcs.outputs['Object'], a.MS.inputs[0])
            ns = N('ShaderNodeTexNoise')
            ns.inputs['Scale'].default_value = 2.4
            ns.inputs['Detail'].default_value = 6
            ns.inputs['Distortion'].default_value = 0.8
            L(a.MS.outputs[0], ns.inputs['Vector'])
            le = N('ShaderNodeVectorMath')
            le.operation = 'LENGTH'
            L(tcs.outputs['Object'], le.inputs[0])
            mrs = N('ShaderNodeMapRange')
            mrs.inputs[1].default_value = 0.25
            mrs.inputs[2].default_value = 0.95
            mrs.inputs[3].default_value = 0.42
            mrs.inputs[4].default_value = -0.55
            L(le.outputs['Value'], mrs.inputs[0])
            ad = N('ShaderNodeMath')
            L(ns.outputs[0], ad.inputs[0])
            L(mrs.outputs[0], ad.inputs[1])
            su = N('ShaderNodeMath')
            su.operation = 'SUBTRACT'
            L(ad.outputs[0], su.inputs[0])
            su.inputs[1].default_value = 0.55
            a.SD = N('ShaderNodeMath')
            a.SD.operation = 'MULTIPLY'
            L(su.outputs[0], a.SD.inputs[0])
            mxx = N('ShaderNodeMath')
            mxx.operation = 'MAXIMUM'
            mxx.inputs[1].default_value = 0
            L(a.SD.outputs[0], mxx.inputs[0])
            vs = N('ShaderNodeVolumePrincipled')
            vs.inputs['Color'].default_value = (0.75, 0.78, 0.85, 1)
            vs.inputs['Anisotropy'].default_value = 0.2
            L(mxx.outputs[0], vs.inputs['Density'])
            ou = N('ShaderNodeOutputMaterial')
            L(vs.outputs[0], ou.inputs['Volume'])
            a.smk = cube('smoke', (-1, -1, -1), (1, 1, 1), sm)
            a.smk.rotation_mode = 'QUATERNION'
            a.smk.rotation_quaternion = qd
        a.ns = sparks
        if sparks:
            a.sv = np.array(a.dr)[None] * (1.2 + 3.2 * rng.random((sparks, 1))) + rng.normal(size=(sparks, 3)) * 0.75
            a.sl = 0.35 + 0.65 * rng.random(sparks)
            a.sp = Bits(sparks, D.materials['spk'])

    def key(a, nf):
        """pellets have real keyframes so they get motion blur"""
        f0, f1 = (math.floor(a.t0 * FPS) - 2, min(nf + 2, math.ceil(a.t1 * FPS) + 3))
        for o, tr, off, v in a.pel:
            for x in (o, tr):
                x.scale = (0, 0, 0)
                x.location = a.mz
                x.keyframe_insert('scale', frame=0)
            for i in range(max(1, f0), f1 + 1):
                t = T_(i)
                k = min(1, a.prog(t) * v) if t >= a.t0 else 0
                p = a.mz + (a.tgt - a.mz) * k + off * (0.18 + 0.82 * k)
                on = 1 if a.t0 <= t < a.t1 + 0.02 else 0
                for x in (o, tr):
                    x.location = p
                    x.scale = (on, on * (min(1, k * a.gap / (0.14 * a.size)) if x is tr else 1), on)
                    [x.keyframe_insert(c, frame=i) for c in ('location', 'scale')]

    def at(a, t):
        k = t - a.t0
        on = t >= a.t0
        pw = a.pw
        a.lt.data.energy = (190 * math.exp(-k * 9) + 16 * math.exp(-k * 1.8)) * pw if on else 0
        a.lt.location = a.mz + a.dr * (0.1 + 0.2 * min(1, max(0, k) * 2))
        for q, o in enumerate(a.fire):
            g = (S(k, -0.02, 0.03) * (0.88 - 0.4 * S(k, 0.03, 0.42)) if on else 0) * (1 - S(k, 0.22, 0.5)) * a.size ** 0.5 * min(1, 0.4 + 0.6 * pw)
            o.scale = (g, g * (1 + 0.2 * q), g)
            o.hide_render = g < 0.01
        nd = a.fm.node_tree.nodes
        nd['EM'].inputs[1].default_value = 5.5 * math.exp(-max(0, k) * 3.4)
        nd['FO'].inputs[1].default_value = 1.9 * (1 - S(k, 0.16, 0.5))
        if a.smk:
            a.smk.hide_render = not on
            g = 0.1 + 0.3 * S(k, 0, 0.25) + 0.16 * max(0, k)
            a.smk.scale = (g * 0.85, g * 1.15, g * 0.85)
            a.smk.location = a.mz + a.dr * (0.06 + 0.3 * S(k, 0, 0.5))
            a.SD.inputs[1].default_value = 7 * S(k, 0, 0.05) * (1 - 0.7 * S(k, 0.3, 1.5))
            a.MS.inputs[1].default_value = (0, -0.5 * k, 0.25 * k)
        if a.ns:
            a.sp.o.hide_render = not on
            if on:
                kk = (1 - np.exp(-k * 3.2)) / 3.2 * 0.55
                q = np.array(a.mz) + a.sv * kk + np.array([0, 0, -0.1]) * k * k
                a.sp.set(q, a.sv, np.full(a.ns, 0.0008) * np.clip(1.25 * a.sl - k * 0.75, 0, 1), 0.006 + 0.035 * np.exp(-k * 3) * a.sl)

    def front(a, t):
        return a.mz.lerp(a.tgt, min(1, a.prog(t)))
cam = D.cameras.new('c')
co = D.objects.new('c', cam)
s.collection.objects.link(co)
s.camera = co
cam.sensor_width = 36
cam.clip_start = 0.02
cam.clip_end = 2500
cam.dof.use_dof = True
co.rotation_mode = 'QUATERNION'


# ---------------------------------------------------------------- the camera of the scene

class Cam:
    """keys: (t, position), (t, target), (t, lens), (t, roll). c0: a clip's real camera to start on, c1: one to land on"""

    def __init__(a, P, T, L, R=((0, 0),), foc=None, fst=((0, 8),), c0=None, hold=0.4, c1=None, land=0.5, end=None, shake=(), hand=0.006):
        a.P, a.T, a.L, a.R, a.foc, a.fst, a.c0, a.hold, a.c1, a.land, a.end, a.shake, a.hand = (P, T, L, R, foc, fst, c0, hold, c1, land, end, shake, hand)

    def __call__(a, t):
        p, g = (spl(a.P, t), spl(a.T, t))
        sh = S(t, 0.3, 1.0) if a.c0 else 1.0
        k = a.hand * sh
        if a.end and a.c1:
            k *= 1 - S(t, a.end - a.land, a.end)
        p = p + V((math.sin(t * 1.9), math.sin(t * 2.3 + 1), math.sin(t * 2.9 + 2))) * k
        for t0, am, de in a.shake:
            if t >= t0:
                e = math.exp(-(t - t0) * de) * am
                p = p + V((math.sin(t * 61), math.sin(t * 73 + 1), math.sin(t * 57 + 2))) * e
        m = lookm(p, g, spl([(x, (y, 0, 0)) for x, y in a.R], t)[0] * sh + 1.6 * math.sin(t * 1.1) * sh * (1 if a.hand else 0))
        l = spl([(x, (y, 0, 0)) for x, y in a.L], t)[0]
        if a.c0 and t < a.hold:
            C = a.c0
            m0 = camm(C['pos'], C['r'], C['u'], C['f'])
            q = m0.to_quaternion().slerp(m.to_quaternion(), S(t, 0, a.hold)).to_matrix().to_4x4()
            q.translation = p
            m = q if t > 0 else m0
            l = mix(C['lens'], l, S(t, 0, a.hold))
        if a.c1 and t > a.end - a.land:
            C = a.c1
            w = S(t, a.end - a.land, a.end)
            m1 = camm(C['pos'], C['r'], C['u'], C['f'])
            q = m.to_quaternion().slerp(m1.to_quaternion(), w).to_matrix().to_4x4()
            q.translation = m.translation.lerp(C['pos'], w)
            m = q
            l = mix(l, C['lens'], w)
        f = a.foc(t) if a.foc else g
        return (m, l, max(0.2, (V(f) - m.translation).dot(-m.to_3x3().col[2])))


def near(NF, camera, lim=0.3):
    from mathutils.bvhtree import BVHTree
    B = {}
    W = [o for o in s.objects if o.type == 'MESH' and o.data.name in {x.data.name for x in s.objects if x.name.startswith('W_') and x.type == 'MESH'} and (not o.name.startswith('W_'))]
    bad = []
    for i in range(0, NF, 2):
        p = camera(T_(i))[0].translation
        d = 9.0
        for o in W:
            if (o.matrix_world.translation - p).length > 9:
                continue
            if o.data.name not in B:
                B[o.data.name] = BVHTree.FromPolygons([v.co for v in o.data.vertices], [q.vertices for q in o.data.polygons])
            h = B[o.data.name].find_nearest(o.matrix_world.inverted_safe() @ p, lim) if o.matrix_world.determinant() > 1e-06 else (None,) * 4
            if h[0] is not None:
                d = min(d, h[3])
        if d < lim:
            bad.append((i, round(d, 2)))
    print('INFO camera close to wood:', bad or 'never', flush=True)


# ---------------------------------------------------------------- rendering

def setup(W=1920, H=1080, smp=28, vend=45, vs=64, mb=True):
    r.engine = 'BLENDER_EEVEE'
    r.resolution_x, r.resolution_y = (W, H)
    r.resolution_percentage = 100
    r.fps = FPS
    e = s.eevee
    e.taa_render_samples = smp
    e.use_raytracing = True
    e.ray_tracing_options.resolution_scale = '2'
    e.volumetric_tile_size = '4'
    e.volumetric_samples = vs
    e.volumetric_start = 0.05
    e.volumetric_end = vend
    e.use_volumetric_shadows = True
    e.volumetric_shadow_samples = 16
    e.use_shadows = True
    r.use_motion_blur = mb
    r.motion_blur_shutter = 0.5
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.color_depth = '16'
    r.image_settings.compression = 15
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = 'AgX - Medium High Contrast'
    s.view_settings.exposure = 0.35


def run(NF, camera, tick, shots=(), **kw):
    """key the camera and pellets, then render the wanted frames, skipping finished ones.
    blender -b set.blend --python scene.py -- OUT_FOLDER all|0:60|0,30,90 [WIDTH HEIGHT SAMPLES]. A file called STOP next to the folder ends it cleanly"""
    for i in range(NF + 3):
        m, l, f = camera(T_(i))
        co.matrix_world = m
        cam.lens = l
        cam.dof.focus_distance = f
        [co.keyframe_insert(x, frame=i) for x in ('location', 'rotation_quaternion')]
        cam.keyframe_insert('lens', frame=i)
    for x in shots:
        x.key(NF)
    near(NF, camera)
    F = range(*[int(x) for x in ARG[1].split(':')]) if ':' in ARG[1] else range(NF) if ARG[1] == 'all' else [int(x) for x in ARG[1].split(',')]
    W, H, sm = [int(x) for x in ARG[2:5]] if len(ARG) > 4 else (1920, 1080, 28)
    setup(W, H, sm, **kw)
    os.makedirs(ARG[0], exist_ok=True)
    print('FRAMES', NF, 'objects', len(s.objects), flush=True)
    for i in F:
        f = os.path.abspath(f'{ARG[0]}/{i:04d}.png')
        if os.path.exists(f) and os.path.getsize(f) > 1000:
            continue
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(ARG[0])), 'STOP')):
            print('STOPPED', i, flush=True)
            break
        t0 = time.time()
        t = T_(i)
        s.frame_set(i)
        cam.dof.focus_distance = camera(t)[2]
        cam.dof.aperture_fstop = lin(camera.fst, t)
        light_at(t)
        [x.at(t) for x in shots]
        tick(t, i)
        r.filepath = f
        bpy.ops.render.render(write_still=True)
        print('F', i, round(time.time() - t0, 2), flush=True)
