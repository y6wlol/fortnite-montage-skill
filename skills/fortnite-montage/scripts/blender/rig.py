"""Poses and animations for game characters: sample, blend by body part, put guns in hands, let hair and cloth swing."""
import bpy, math, numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix as M, Euler
D = bpy.data
S = lambda x, a=0.0, b=1.0: (lambda t: t * t * (3 - 2 * t))(min(1.0, max(0.0, (x - a) / (b - a)))) if b != a else float(x >= a)
CV = {}


def curves(n):
    if n not in CV:
        a = D.actions[n]
        c = {}
        for l in a.layers:
            for st in l.strips:
                for bag in st.channelbags:
                    for f in bag.fcurves:
                        if '"' in f.data_path:
                            c.setdefault((f.data_path.split('"')[1], f.data_path.split('.')[-1]), {})[f.array_index] = f
        CV[n] = c
    return CV[n]
MOVE = {'pelvis', 'root'}


def pose(n, f):
    """{bone:(loc,quat)} of an animation at a frame; only the hips keep their movement so limbs never stretch"""
    r = {}
    for (b, p), c in curves(n).items():
        l, q = r.get(b, (V((0, 0, 0)), Q()))
        if p == 'location' and b in MOVE:
            l = V([c[i].evaluate(f) if i in c else 0 for i in range(3)])
        if p == 'rotation_quaternion':
            q = Q([c[i].evaluate(f) if i in c else (1, 0, 0, 0)[i] for i in range(4)]).normalized()
        r[b] = (l, q)
    return r


def mixp(a, b, w):
    """blend two poses; w is a number or a function of the bone name"""
    o = {}
    for k in set(a) | set(b):
        x = w(k) if callable(w) else w
        la, qa = a.get(k, (V((0, 0, 0)), Q()))
        lb, qb = b.get(k, (V((0, 0, 0)), Q()))
        qb = -qb if qa.dot(qb) < 0 else qb
        o[k] = (la.lerp(lb, x), qa.slerp(qb, x))
    return o
LEGS = ('thigh', 'calf', 'foot', 'ball', 'ik_foot')


def upper(k):
    return 0.0 if k in ('root', 'pelvis') or k.startswith(LEGS) else 0.35 if k == 'spine_01' else 0.7 if k == 'spine_02' else 1.0


def turn(p, b, axis, deg):
    l, q = p.get(b, (V((0, 0, 0)), Q()))
    p[b] = (l, q @ Q(axis, math.radians(deg)))
    return p


def put(arm, p):
    arm.animation_data_clear()
    for b in arm.pose.bones:
        b.rotation_mode = 'QUATERNION'
        l, q = p.get(b.name, (V((0, 0, 0)), Q()))
        b.location = l
        b.rotation_quaternion = q
        b.scale = (1, 1, 1)


def key(arm, f):
    for b in arm.pose.bones:
        b.keyframe_insert('rotation_quaternion', frame=f)
        b.keyframe_insert('location', frame=f) if b.name in MOVE else None


def hold(gun, arm, rel):
    gun.matrix_world = arm.matrix_world @ arm.pose.bones['hand_r'].matrix @ rel


def attach(gun, arm, rel):
    gun.parent = arm
    gun.parent_type = 'BONE'
    gun.parent_bone = 'hand_r'
    b = arm.data.bones['hand_r']
    gun.matrix_parent_inverse = M()
    gun.matrix_basis = M.Translation((0, -b.length, 0)) @ rel


# ---------------------------------------------------------------- recoil

def additive(base, n, f, last, w=1.0):
    """add a recoil or hit animation (stored as differences) on top of a pose"""
    a, z = (pose(n, f), pose(n, last))
    o = dict(base)
    for b in a:
        if b in ('root',):
            continue
        d = a[b][1] @ z[b][1].inverted()
        d = Q().slerp(d if d.w > 0 else -d, min(1.0, max(0.0, w)))
        l, q = o.get(b, (V((0, 0, 0)), Q()))
        o[b] = (l, d @ q)
    return o


# ---------------------------------------------------------------- hair, cloth and baking

class Bake:

    def __init__(s, arm, chains=True):
        s.a = arm
        B = arm.data.bones
        s.o = []
        st = [b for b in B if not b.parent]
        while st:
            b = st.pop(0)
            s.o.append(b.name)
            st += list(b.children)
        s.par = {b.name: b.parent.name if b.parent else None for b in B}
        s.rel = {b.name: b.parent.matrix_local.inverted() @ b.matrix_local if b.parent else b.matrix_local.copy() for b in B}
        s.ch = []
        if chains:
            dyn = lambda n: n.startswith('dyn_')
            for b in B:
                if dyn(b.name) and (not (b.parent and dyn(b.parent.name))):
                    c = [b.name]
                    while True:
                        k = [x for x in B[c[-1]].children if dyn(x.name)]
                        if not k:
                            break
                        c.append(k[0].name)
                    s.ch.append(c)
        s.pos = {}
        s.rec = {}
        s.B = B
        s.hairwind = 1.0
        s.skirtwind = 1.0
        s.skirtstiff = 9.0

    def fk(s, p, W):
        G = {}
        for n in s.o:
            l, q = p.get(n, (V((0, 0, 0)), Q()))
            m = s.rel[n] @ M.Translation(l) @ q.to_matrix().to_4x4()
            G[n] = (G[s.par[n]] if s.par[n] else W) @ m
        return G

    def caps(s, G):
        h = lambda n: G[n].translation
        c = []
        for k in 'lr':
            c += [(h('thigh_' + k), h('calf_' + k), 0.088, 0.068), (h('calf_' + k), h('foot_' + k), 0.062, 0.045)]
        c += [(h('pelvis'), h('spine_03'), 0.115, 0.105), (h('spine_03'), h('spine_05'), 0.105, 0.115), (h('spine_05'), h('neck_01'), 0.115, 0.06), (h('head'), h('head') + G['head'].to_3x3() @ V((0, 0, 0)) + V((0, 0, 0.09)), 0.085, 0.095)]
        return c

    def step(s, p, W, dt, wind=V((0, 0, 0)), sub=6):
        """rigid pose first, then let every chain swing, fall and slide over the body"""
        G = s.fk(p, W)
        C = s.caps(G) if s.ch else []
        out = dict(p)
        for i, c in enumerate(s.ch):
            sk = 'skirt' in c[0]
            wk = s.hairwind if 'hair' in c[0] else s.skirtwind if sk else 1.0
            R = [G[n].translation.copy() for n in c]
            e = G[c[-1]]
            L = (R[-1] - R[-2]).length if len(R) > 1 else 0.08
            R.append(e @ (s.rel[c[-1]].translation.normalized() * 0 + V((0, 0, 0))) + ((R[-1] - R[-2]).normalized() * max(0.05, L) if len(R) > 1 else V((0, 0, -0.1))))
            P = s.pos.get(i)
            if P is None:
                P = s.pos[i] = [[v.copy(), v.copy()] for v in R]
            ln = [(R[k + 1] - R[k]).length for k in range(len(R) - 1)]
            n = max(1, sub)
            h = dt / n
            stiff = s.skirtstiff if sk else 5.0
            for _ in range(n):
                P[0][0] = R[0].copy()
                for k in range(1, len(R)):
                    x, o = P[k]
                    v = (x - o) * 0.985
                    acc = V((0, 0, -9.8)) * 0.55 + wind * wk * (k / len(R)) + (R[k] - x) * stiff * 60 * (1 - 0.55 * k / len(R))
                    P[k][1] = x.copy()
                    P[k][0] = x + v + acc * h * h
                for it in range(3):
                    for k in range(1, len(R)):
                        a, b = (P[k - 1][0], P[k][0])
                        d = b - a
                        P[k][0] = a + d * (ln[k - 1] / max(1e-05, d.length))
                    for k in range(1, len(R)):
                        x = P[k][0]
                        for a, b, ra, rb in C[:5] if sk else C[4:]:
                            d = b - a
                            t = min(1, max(0, (x - a).dot(d) / max(1e-06, d.length_squared)))
                            q = a + d * t
                            rr = ra + (rb - ra) * t + (0.012 if sk else 0.008)
                            e = x - q
                            if e.length < rr and e.length > 1e-05:
                                x = q + e * (rr / e.length)
                        P[k][0] = x
            pm = G[s.par[c[0]]]
            for k, nm in enumerate(c):
                m = pm @ s.rel[nm]
                m0 = G[nm]
                d0 = R[k + 1] - R[k]
                d1 = P[k + 1][0] - P[k][0]
                w = d0.rotation_difference(d1).to_matrix().to_4x4() if d0.length > 1e-06 and d1.length > 1e-06 else M()
                rot = w @ m0.to_quaternion().to_matrix().to_4x4()
                nw = M.Translation(m.translation) @ rot
                b = m.to_quaternion().inverted() @ nw.to_quaternion()
                out[nm] = (V((0, 0, 0)), b.normalized())
                pm = nw
        return (out, G)

    def rec_(s, f, p, W):
        for n, (l, q) in p.items():
            s.rec.setdefault(n, []).append((f, l, q))
        s.rec.setdefault('__obj', []).append((f, W.translation.copy(), W.to_quaternion()))

    def write(s, name):
        """all poses into one fast keyframed action"""
        a = s.a
        a.animation_data_clear()
        for b in a.pose.bones:
            b.rotation_mode = 'QUATERNION'
            b.location = (0, 0, 0)
            b.rotation_quaternion = (1, 0, 0, 0)
            b.scale = (1, 1, 1)
        a.rotation_mode = 'QUATERNION'
        act = D.actions.new(name)
        ad = a.animation_data_create()
        ad.action = act
        slot = act.slots.new('OBJECT', a.name)
        ad.action_slot = slot
        bag = act.layers.new('l').strips.new(type='KEYFRAME').channelbag(slot, ensure=True)

        def cur(path, i, F, vals):
            c = bag.fcurves.new(path, index=i)
            c.keyframe_points.add(len(F))
            c.keyframe_points.foreach_set('co', np.column_stack([F, vals]).astype('f').ravel())
            c.keyframe_points.foreach_set('interpolation', [1] * len(F))
            c.update()
        for n, L in s.rec.items():
            if n != '__obj' and n not in a.pose.bones:
                continue
            F = [x[0] for x in L]
            q = np.array([x[2][:] for x in L])
            l = np.array([x[1][:] for x in L])
            for k in range(1, len(q)):
                if q[k] @ q[k - 1] < 0:
                    q[k] = -q[k]
            pre = '' if n == '__obj' else f'pose.bones["{n}"].'
            for i in range(4):
                cur(pre + 'rotation_quaternion', i, F, q[:, i])
            if n == '__obj' or n in MOVE:
                for i in range(3):
                    cur(pre + 'location', i, F, l[:, i])
