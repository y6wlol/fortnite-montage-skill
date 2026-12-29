"""Every picture effect: looks, camera moves, kill effects, transitions and the block title.

Pictures are float32 BGR arrays, 0..1. All sizes scale with the picture, so drafts look like the final and vertical video works too.
"""
import cv2
import numpy as np

F = np.float32
VIOLET, CYAN, BLUEPRINT = (np.array(c, F) for c in ((1.0, .28, .62), (1.0, .86, .30), (1.0, .62, .16)))      # blue, green, red
LUMA = np.array([.11, .59, .30], F)

# seconds a transition takes before and after the cut
TRANSITIONS = {
    "none": (0, 0), "cut": (0, 0), "crossfade": (.25, .25), "whip-left": (.17, .22), "whip-right": (.17, .22), "whip-down": (.17, .22),
    "spin": (.19, .25), "spin-left": (.19, .25), "zoom": (.18, .22), "slam": (.14, .10), "cube": (.20, .26), "cube-down": (.20, .26),
    "slices": (.22, .28), "glitch": (.16, .18), "flip": (.26, .26), "build": (.30, .22), "storm": (.34, .24), "warp": (.24, .32),
    "bolt": (.10, .42), "glass": (.06, .70), "blocks": (.06, .40), "tape": (.52, .16), "white": (.50, .55), "into-3d": (0, .34), "out-of-3d": (0, .15),
}
KILLS = ("pop", "tap", "shock", "ring", "echo", "bolt", "slice", "glass", "tunnel", "strobe", "duo", "finale")
LOOKS = ("natural", "punchy", "storm", "mono")


def mix(a, b, t):
    return a + (b - a) * t


def S(x, a=0.0, b=1.0):
    k = min(1.0, max(0.0, (x - a) / (b - a)))
    return k * k * (3 - 2 * k)


def overshoot(z, k=2.2):
    """eases in and goes a little too far before it settles"""
    z = min(1.0, max(0.0, z))
    return 1 + (k + 1) * (z - 1) ** 3 + k * (z - 1) ** 2


def grade(x, look):
    """the colour of the whole video. Used once to fill a lookup table, so it may be slow"""
    luma = (x @ LUMA)[..., None]
    if look == "punchy":
        y = np.clip(luma + (x - luma) * 1.18, 0, 1)
        return y + .16 * y * (1 - y) * (2 * y - 1) * 2
    if look == "mono":
        y = np.clip(luma * 1.05, 0, 1) ** 1.12
        return np.repeat(y, 3, -1) * np.array([1.03, 1.0, .97], F)
    if look == "storm":                                      # dark, violet shadows, blue skies turn to storm, bright effects are kept
        high, low = x.max(-1, keepdims=True), x.min(-1, keepdims=True)
        y = np.clip(x, 0, 1) ** 1.55 * .95
        blue = np.clip((x[..., :1] - x[..., 2:3]) * 1.9, 0, 1) * np.clip(1.25 - luma, 0, 1) * .72
        y = y + ((luma * np.array([.62, .30, .42], F) * 1.02) ** 1.25 - y) * blue
        keep = np.clip((luma - .72) / .2, 0, 1) * np.clip(1 - (high - low), 0, 1) * .45
        return y + (x * np.array([1, .96, .95], F) - y) * keep
    y = x + .10 * x * (1 - x) * (2 * x - 1) * 2              # natural: only a touch of contrast
    return y


def write_lut(path, look, n=33):
    """the look as a .cube file, so ffmpeg can apply it while it decodes"""
    g = np.linspace(0, 1, n, dtype=F)
    b, gr, r = np.meshgrid(g, g, g, indexing="ij")
    table = np.clip(grade(np.stack([b, gr, r], -1).reshape(-1, 3), look), 0, 1)
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % (q[2], q[1], q[0]) for q in table) + "\n")


def zigzag(a, b, seed, depth=6, amount=.16):
    """points of one lightning bolt from a to b"""
    r = np.random.default_rng(seed)
    pts = [np.array(a, float), np.array(b, float)]
    offset = np.linalg.norm(pts[1] - pts[0]) * amount
    for _ in range(depth):
        new = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            d = (q - p) / (np.linalg.norm(q - p) + 1e-6)
            new += [(p + q) / 2 + np.array([-d[1], d[0]]) * r.normal() * offset, q]
        pts, offset = new, offset * .52
    return pts


def branched(a, b, seed, branches=4):
    """a bolt with smaller side bolts"""
    r = np.random.default_rng(seed)
    main = zigzag(a, b, seed)
    out = [(main, 1.0)]
    for k in range(branches):
        j = int(len(main) * (.15 + .6 * r.random()))
        v = (np.array(b) - np.array(a)) * (.25 + .25 * r.random())
        t = r.choice([-1, 1]) * (.5 + .6 * r.random())
        v = np.array([v[0] * np.cos(t) - v[1] * np.sin(t), v[0] * np.sin(t) + v[1] * np.cos(t)])
        out.append((zigzag(main[j], main[j] + v, seed + k + 7, 5), .5))
    return out


class Effects:
    def __init__(self, width, height, step):
        """step: length of a quarter beat in seconds, the pulse of the rhythmic effects"""
        W, H = width, height
        self.W, self.H, self.step = W, H, step
        self.U = min(W, H) / 1080                             # everything measured in pixels is multiplied by this
        self.Y, self.X = np.mgrid[0:H, 0:W].astype(F)
        half = np.hypot(W, H) / 2 / 1.147
        self.half = half
        self.NX, self.NY = (self.X - W / 2) / half, (self.Y - H / 2) / half
        radius = np.sqrt(self.NX ** 2 + self.NY ** 2)
        self.vignette = np.repeat(np.clip(1 - .67 * np.clip(radius - .35, 0, 1) ** 1.5, 0, 1).astype(F)[..., None], 3, 2)
        rs = np.random.default_rng(1)
        self.noise = cv2.resize(rs.random((34, 60)).astype(F), (W, H), interpolation=cv2.INTER_AREA if W < 60 else cv2.INTER_CUBIC)
        self.liquid = self._soft_noise(5, (7, 14, 28, 56))
        self.flow_x, self.flow_y = (self._soft_noise(k, (5, 9, 18)) - .5 for k in (11, 12))
        self.grain = [np.repeat(cv2.resize(rs.normal(0, 1, (H // 2, W // 2)).astype(F), (W, H))[..., None], 3, 2) for _ in range(2)]
        self._shards = {}

    # ---------------------------------------------------------------- building blocks
    def _soft_noise(self, seed, cells):
        r, out, a = np.random.default_rng(seed), np.zeros((self.H, self.W), F), 1.0
        for c in cells:
            out += a * cv2.resize(r.random((max(2, c * 9 // 16), c)).astype(F), (self.W, self.H), interpolation=cv2.INTER_CUBIC)
            a *= .55
        return (out - out.min()) / (out.max() - out.min())

    def move(self, im, zoom=1.0, dx=0.0, dy=0.0, turn=0.0, at=None):
        cx, cy = at or (self.W / 2, self.H / 2)
        c, s = np.cos(turn) * zoom, np.sin(turn) * zoom
        m = np.array([[c, -s, cx + dx - c * cx + s * cy], [s, c, cy + dy - s * cx - c * cy]])
        return cv2.warpAffine(im, m, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    def split(self, im, k, at=None):
        """colour fringes, as if the lens were hit"""
        if k < 7e-4:
            return im
        out = im.copy()
        out[..., 0] = self.move(im[..., 0], 1 + k, at=at)
        out[..., 2] = self.move(im[..., 2], 1 / (1 + k), at=at)
        return out

    def zoom_blur(self, im, a, at=None, n=7):
        if a < .004:
            return im
        out = np.zeros_like(im)
        for k in range(n):
            out += self.move(im, 1 + a * k / (n - 1), at=at)
        return out / n

    def blur(self, im, k, vertical=False):
        k = int(k * self.U) | 1
        return im if k < 3 else cv2.blur(im, (1, k) if vertical else (k, 1), borderType=cv2.BORDER_REFLECT_101)

    def add(self, im, mask, colour, k=1.0):
        mask = np.asarray(mask, F)
        return cv2.add(im.astype(F), cv2.merge([mask * F(c * k) for c in colour]))

    def lines(self, bolts, width):
        W, H = self.W, self.H
        m = np.zeros((H // 2, W // 2), F)
        for pts, w in bolts:
            cv2.polylines(m, [np.round(np.asarray(pts) * 4).astype(np.int32)], False, 1.0, max(1, int(round(width * w * self.U))), cv2.LINE_AA, shift=3)
        glow = m * 1.2 + cv2.GaussianBlur(m, (0, 0), 4 * self.U) * 1.3 + cv2.GaussianBlur(m, (0, 0), 16 * self.U) * 1.6
        return cv2.resize(glow, (W, H))

    def bloom(self, x, threshold=.78, amount=.45):
        """bright parts glow"""
        W, H = self.W, self.H
        small = cv2.resize(x, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        hot = (small * np.clip((small.max(2, keepdims=True) - threshold) / (1 - threshold), 0, 1)).astype(F)
        tiny = cv2.resize(hot, (max(1, W // 16), max(1, H // 16)), interpolation=cv2.INTER_AREA)
        wide = cv2.GaussianBlur(tiny, (0, 0), 2.5 * self.U) * .35 + cv2.GaussianBlur(tiny, (0, 0), 7.5 * self.U) * .35
        glow = cv2.GaussianBlur(hot, (0, 0), 3 * self.U) * .5 + cv2.resize(wide, (W // 4, H // 4))
        glow = cv2.resize(np.clip(glow * amount, 0, 1).astype(F), (W, H))
        x = np.clip(x, 0, 1).astype(F)
        return cv2.add(x, glow) - cv2.multiply(x, glow)

    def ripple(self, im, at, radius, width, amount):
        U = self.U
        ux, uy = self.X - F(at[0]), self.Y - F(at[1])
        d = np.sqrt(ux * ux + uy * uy) + 1e-3
        g = F(amount * U) * np.exp(-((d - F(radius * U)) / F(width * U)) ** 2) / d
        return cv2.remap(im, self.X - ux * g, self.Y - uy * g, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    def two_tone(self, im, top=.72):
        """black, violet, pink, cyan, white by brightness"""
        ramp = np.array([[.02, 0, .02], [.42, .02, .20], [1, .20, .62], [1, .80, .40], [1, 1, 1]], F)
        p = np.clip((np.clip(im @ LUMA, 0, 1) - .10) / (top - .10), 0, 1) * 4
        i = np.minimum(p.astype(np.int32), 3)
        f = (p - i)[..., None]
        return ramp[i] * (1 - f) + ramp[i + 1] * f

    def tear(self, x, seed, a, n=9):
        """rows of the picture slip sideways"""
        r, x = np.random.default_rng(seed), x.copy()
        for _ in range(n):
            y0, h = r.integers(0, self.H * 11 // 12), r.integers(8, 90)
            h = max(2, int(h * self.U))
            x[y0:y0 + h] = np.roll(x[y0:y0 + h], int(r.normal(0, 120) * a * self.U), 1)
        return x

    def shards(self, seed, at, n=46):
        """broken glass: which piece every pixel belongs to, the cracks, and the middle of every piece"""
        key = (seed, int(at[0]), int(at[1]))
        if key not in self._shards:
            W, H, r = self.W, self.H, np.random.default_rng(seed)
            a, d = r.random(n) * 6.283, ((r.random(n) ** 1.5) * 1250 + 30) * self.half / 960
            p = np.stack([at[0] + np.cos(a) * d, at[1] + np.sin(a) * d * .75], 1)
            e = 60 * self.U
            p = np.vstack([p, [[e, e], [W - e, e], [e, H - e], [W - e, H - e]]]).astype(F)
            y, x = np.mgrid[0:H:4, 0:W:4].astype(F)
            dist = (x[..., None] - p[:, 0]) ** 2 + (y[..., None] - p[:, 1]) ** 2
            near = np.partition(dist, 1, -1)
            crack = np.exp(-((np.sqrt(near[..., 1]) - np.sqrt(near[..., 0])) / (7 * self.U)) ** 2).astype(F)
            piece = cv2.resize(dist.argmin(-1).astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST)
            self._shards = {key: (piece, cv2.resize(crack, (W, H)), p, r.normal(size=(len(p), 4)))}
        return self._shards[key]

    def burst(self, im, at, k):
        """a flash that comes out of the hit instead of a flat white sheet"""
        if k <= .01:
            return im
        m = np.exp(-(((self.X[::8, ::8] - at[0]) / (820 * self.U)) ** 2 + ((self.Y[::8, ::8] - at[1]) / (620 * self.U)) ** 2)).astype(F)
        m = cv2.resize(m, (self.W, self.H))
        return self.add(im * F(1 + .75 * k), (.12 + .62 * m) * F(k * k), (1, .94, .82))

    def spotlight(self, im, at, k):
        """everything but the hit gets darker"""
        m = np.exp(-(((self.X[::8, ::8] - at[0]) / (700 * self.U)) ** 2 + ((self.Y[::8, ::8] - at[1]) / (560 * self.U)) ** 2))
        m = cv2.resize((1 - k * .38 + k * .48 * m).astype(F), (self.W, self.H))
        return cv2.multiply(im, cv2.merge([m] * 3))

    # ---------------------------------------------------------------- kill effects
    def kill(self, name, im, u, at, n, seed, k=1.0):
        """u: seconds since the hit, at: where it hit, n: frame number, k: strength"""
        W, H, U, X, Y = self.W, self.H, self.U, self.X, self.Y
        step, flick = int(u / self.step + 1e-6), n // 2
        cx, cy = at
        if name == "pop":                                      # the clean one: a soft push of the picture and nothing else
            return self.ripple(im, at, u * 1500, 110, 16 * k * np.exp(-u * 6)) if u < .35 else im
        if name == "tap":                                      # a hit that is not a kill yet: one thin ring
            if u < .5:
                im = self.ripple(im, at, u * 1300, 70, 34 * k * np.exp(-u * 4))
            if u < .28:
                ring = np.exp(-((np.hypot(X - cx, Y - cy) / U - u * 1600) / F(5 + 30 * u)) ** 2)
                im = self.add(im, ring, CYAN, .9 * k * (1 - u / .28))
            return im
        if name == "shock":
            if u < .9:
                im = self.ripple(im, at, u * 1500, 95, 55 * k * np.exp(-u * 3.2))
            return mix(im, self.two_tone(im), .85 * min(1, k)) if u < .10 else im
        if name == "echo":
            if u >= .9:
                return im
            fade, out = np.exp(-u * 3.1), im
            for j in range(1, 5):
                copy = self.move(im, 1 + .13 * j * S(u, -.02, .28), turn=.02 * j * S(u, 0, .4), at=at)
                out = np.maximum(out, copy * (mix(CYAN, VIOLET, j / 4) * F(.95 * k * fade * .92 ** j)))
            return out
        if name == "bolt":
            if u < .05 and k > .6:
                im = np.clip(1 - im, 0, 1) * np.array([1, .72, .60], F)
            if u < .62:
                g = (1 - u / .62) ** 1.4 * (1 if flick % 3 != 2 or u < .12 else .35) * k
                rays = branched((cx + 260 * U * np.sin(seed), -40), at, seed + flick, 4)
                for q in range(4):
                    a = q * 1.57 + seed
                    end = (cx + np.cos(a) * (260 + 700 * u) * U, cy + np.sin(a) * (200 + 500 * u) * U)
                    rays.append((zigzag(at, end, seed + q * 9 + flick, 5), .55))
                im = self.add(im * F(1 - .35 * min(1, g)), self.lines(rays, 3.4 * (.4 + .6 * g)), (1, .80, .58), 1.25 * g)
            return im
        if name == "ring":                                     # a ring of blocks brings the colour back
            if u >= .70:
                return im
            q = 52 * U
            d = (np.hypot((np.floor(X / q) + .5) * q - cx, (np.floor(Y / q) + .5) * q - cy) + (self.noise - .5) * 150 * U) / U
            r = 2350 * S(u, 0, .62) ** .9 + 20
            grey = (im @ LUMA)[..., None] * np.array([.62, .34, .44], F) * .55
            im = np.where((d > r)[..., None], mix(im, grey, min(1, k)), im)
            return self.add(im, np.exp(-((d - r) / 46) ** 2) * (.55 + .9 * self.noise), CYAN, 1.2 * k * (1 - u / .70))
        if name == "slice":
            if u >= .55:
                return im
            r, fade, rows = np.random.default_rng(seed), k * np.exp(-u * 7.5), 13
            h, out = H // rows + 1, im.copy()
            for j in range(rows):
                shift = int((r.normal() * 430 + (-1) ** j * 90) * fade * U)
                out[j * h:(j + 1) * h] = np.roll(im[j * h:(j + 1) * h], shift, 1)
                y = min(H - 2, j * h)
                out[max(0, y - 1):y + 2] += CYAN * F(1.1 * fade)
            return out
        if name == "glass":
            s = self.step
            g = k * S(u, 0, .09) * (1 - S(u, 2.6 * s, 4 * s)) if u < 4.1 * s else 0
            if g <= 0:
                return im
            piece, crack, p, r = self.shards(seed, at)
            v = p - np.array(at, F)
            L = np.linalg.norm(v, axis=1, keepdims=True) + 1
            v = v / L * (46 + 90 * np.exp(-L / (420 * U))) * U * g + r[:, :2].astype(F) * 16 * U * g
            a = (r[:, 2] * .10 * g).astype(F)
            x, y = X - p[:, 0][piece] - v[:, 0][piece].astype(F), Y - p[:, 1][piece] - v[:, 1][piece].astype(F)
            ca, sa = np.cos(a)[piece], np.sin(a)[piece]
            im = cv2.remap(im, (ca * x + sa * y + p[:, 0][piece]).astype(F), (-sa * x + ca * y + p[:, 1][piece]).astype(F), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            return self.add(im * (1 + .32 * g * r[:, 3].astype(F)[piece])[..., None], crack, (1, .93, .80), .95 * g)
        if name == "tunnel":                                   # the picture inside itself, again and again
            if u >= .74:
                return im
            g, f, out, edge = k * S(u, 0, .10) * (1 - S(u, .50, .74)), (u * 3.2) % 1, im, max(1, int(3 * U))
            for j in range(1, 5):
                z = float(.70 ** (j - f))
                w, h = int(W * z), int(H * z)
                x0, y0 = int(cx - w * cx / W), int(cy - h * cy / H)
                a = min(1.0, g) * min(1, (1 - z) * 3.5)
                if a <= .02:
                    continue
                q = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
                q[:edge] = q[-edge:] = VIOLET * F(1.3)
                q[:, :edge] = q[:, -edge:] = VIOLET * F(1.3)
                out = out.copy() if out is im else out
                out[y0:y0 + h, x0:x0 + w] = out[y0:y0 + h, x0:x0 + w] * F(1 - a) + q * F(a * (1 - .06 * j))
            return out
        if name == "strobe":                                   # four punches closer, one on every quarter beat
            if step >= 5:
                return im
            z, since = (1, 1.16, 1.34, 1.55, 1)[step], u - step * self.step
            im = self.move(im, 1 + (z * (1 + .05 * np.exp(-since * 30)) - 1) * min(1, k), at=at)
            if k > .6 and (since < .034 or step == 2):
                im = self.two_tone(im)
            return self.split(im, .016 * k * np.exp(-since * 18), at)
        if name == "duo":
            if u < .52 and (u < .13 or step % 2 == 0):
                im = mix(im, self.two_tone(im, .62), min(1, k))
            return self.tear(im, seed + flick, .5 * k * np.exp(-u * 5)) if u < .5 else im
        if name == "finale":
            if u < .16 and k > .6:
                im = self.two_tone(im)
            if u < 1.1:
                im = self.ripple(im, at, u * 1250, 120, 72 * k * np.exp(-u * 2.6))
            if u < 1:
                g, rays = (1 - u) ** 1.3 * (1 if flick % 3 != 2 else .4) * k, []
                for q in range(6):
                    a = q * 1.047 + seed + .3 * np.sin(flick)
                    end = (cx + np.cos(a) * (420 + 1100 * u) * U, cy + np.sin(a) * (300 + 800 * u) * U)
                    rays.append((zigzag(at, end, seed + q * 9 + flick, 6), .7))
                rays += branched((cx - 200 * U, -40), at, seed + flick, 5)
                im = self.add(im * F(1 - .30 * min(1, g)), self.lines(rays, 3.8 * (.4 + .6 * g)), (1, .80, .58), 1.2 * g)
            return im
        raise ValueError(f"unknown kill effect {name!r}, choose from {KILLS}")

    # ---------------------------------------------------------------- transitions
    def _cube_side(self, im, angle, vertical, light):
        W, H, corners = self.W, self.H, []
        hw, hh, f = W / H, 1.0, 3.1
        c, s, d = np.cos(angle), np.sin(angle), hh if vertical else hw
        for x, y in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
            px, py, pz = (x, y * c + d * s, -y * s + d * c - d) if vertical else (x * c + d * s, y, -x * s + d * c - d)
            k = f / (f - pz)
            corners.append((W / 2 + px * k * H / 2, H / 2 + py * k * H / 2))
        m = cv2.getPerspectiveTransform(np.array([(0, 0), (W, 0), (W, H), (0, H)], F), np.array(corners, F))
        return cv2.warpPerspective(im, m, (W, H)) * F(light), cv2.warpPerspective(np.ones((H, W), F), m, (W, H))[..., None]

    def transition(self, name, A, B, p, n, seed, at=None, flash=1.0):
        """from picture A to picture B, p: 0..1, at: where it starts"""
        W, H, U, X, Y, NX, NY = self.W, self.H, self.U, self.X, self.Y, self.NX, self.NY
        at = at or (W / 2, H / 2)
        r, e, speed = np.random.default_rng(seed), S(p), 6 * p * (1 - p)
        ax, ay = (at[0] - W / 2) / self.half, (at[1] - H / 2) / self.half
        blocky = lambda: np.hypot(NX - ax, NY - ay) + (self.noise - .5) * F(.22)
        if name in ("none", "cut"):
            return B if p > .5 else A
        if name == "crossfade":
            return A * F(1 - e) + B * F(e)
        if name.startswith("whip"):
            pos, down = (min(1.0, max(0.0, overshoot(p, .9))) if p > .5 else e), name == "whip-down"
            k, out = int(pos * (H if down else W)), np.empty_like(A)
            if name == "whip-right":
                out[:, k:], out[:, :k] = A[:, :W - k], B[:, W - k:]
            elif down:
                out[:H - k], out[H - k:] = A[k:], B[:k]
            else:
                out[:, :W - k], out[:, W - k:] = A[:, k:], B[:, :k]
            return self.split(self.blur(out, speed * (110 if down else 170), down), .010 * speed)
        if name in ("spin", "spin-left"):
            sign = 1 if name == "spin" else -1
            im, turn, zoom = (A, sign * 2.4 * e, 1 + .9 * e) if p < .5 else (B, sign * 2.4 * (e - 1), 1 + .9 * (1 - e))
            out = np.zeros_like(A)
            for q in range(6):
                out += self.move(im, zoom, turn=turn + sign * speed * .16 * (q / 5 - .5))
            return self.split(out / 6, .012 * speed)
        if name == "zoom":
            if p < .5:
                k = (p / .5) ** 2.2
                out = self.zoom_blur(self.move(A, 1 + 2.6 * k, at=at), .55 * k, at, 8)
            else:
                k = (1 - (p - .5) / .5) ** 2.4
                out = self.zoom_blur(self.move(B, 1 + 1.1 * k), .45 * k, n=8)
            return self.split(out, .018 * speed) + np.array([1, .86, .78], F) * F(.55 * flash * np.exp(-((p - .5) / .07) ** 2))
        if name == "slam":
            if p < .58:
                k = (p / .58) ** 2
                return self.zoom_blur(self.move(A, 1 + 1.7 * k), .6 * k, n=8)
            return B + F((1 - (p - .58) / .42) ** 2 * .9 * flash)
        if name in ("cube", "cube-down"):
            down, a = name == "cube-down", e * np.pi / 2
            f1, m1 = self._cube_side(A, -a, down, 1 - .75 * e)
            f2, m2 = self._cube_side(B, np.pi / 2 - a, down, .25 + .75 * e)
            back = cv2.resize(cv2.GaussianBlur(cv2.resize(B if p > .5 else A, (W // 8, H // 8)), (0, 0), 14 * U), (W, H)) * np.array([.34, .20, .24], F)
            out = f1 * m1 + back * (1 - m1)
            out = f2 * m2 + out * (1 - m2) if p > .08 else out
            return self.split(self.blur(self.move(out, 1 - .107 * speed), speed * 26, down), .006 * speed)
        if name == "slices":
            out, rows = np.empty_like(A), 9
            edges = np.linspace(0, H, rows + 1).astype(int)
            for j in range(rows):
                k = int(min(1.0, max(0.0, overshoot((p - .035 * abs(j - 4)) / .80, 1.0))) * W)
                a, b = A[edges[j]:edges[j + 1]], B[edges[j]:edges[j + 1]]
                row = out[edges[j]:edges[j + 1]]
                row[:] = np.concatenate([a[:, k:], b[:, :k]], 1) if j % 2 else np.concatenate([b[:, W - k:], a[:, :W - k]], 1)
                if 0 < k < W:
                    x = W - k if j % 2 else k
                    row[:, max(0, x - 4):x + 4] = CYAN * F(1.2)
            return self.split(self.blur(out, speed * 60), .006 * speed)
        if name == "glitch":
            cells = cv2.resize(r.random((H // max(1, int(90 * U)) + 1, W // max(1, int(160 * U)) + 1)).astype(F), (W, H), interpolation=cv2.INTER_NEAREST)
            out = np.where((cells * .8 + self.noise * .2 < S(p, .15, .85))[..., None], B, A)
            return self.split(self.tear(out, n * 3 + seed, speed, 16), .022 * speed)
        if name == "flip":
            cols, rows = (8, 5) if W >= H else (5, 8)
            xs, ys, out = np.linspace(0, W, cols + 1).astype(int), np.linspace(0, H, rows + 1).astype(int), np.zeros_like(A)
            for i in range(cols):
                for j in range(rows):
                    q = S(p, .05 * i + .03 * j, .05 * i + .03 * j + .50)
                    w0, turn = xs[i + 1] - xs[i], abs(np.cos(q * np.pi))
                    w = max(1, int(turn * w0))
                    cell = (slice(ys[j], ys[j + 1]), slice(xs[i], xs[i + 1]))
                    out[cell] = VIOLET * F(.10)
                    x = xs[i] + (w0 - w) // 2
                    out[ys[j]:ys[j + 1], x:x + w] = cv2.resize((A if q < .5 else B)[cell], (w, ys[j + 1] - ys[j])) * F(.35 + .65 * turn)
            return self.split(out, .004 * speed)
        if name == "build":                                    # the next clip is built out of blueprint tiles
            return self._build(A, B, p, r)
        if name == "storm":                                    # the storm circle closes over the old clip
            d = np.hypot(NX - ax * .6, NY - ay * .6) + (self.liquid - .5) * F(.16) + .02 * np.sin(np.arctan2(NY, NX) * 9 + n * .5)
            radius = mix(1.45, -.30, e)
            outside = np.clip((d - radius) / .012, 0, 1)[..., None]
            edge = np.exp(-((d - radius) / .018) ** 2) * 1.3 + .5 * np.exp(-((d - radius) / .09) ** 2)
            far = np.clip(d - radius, 0, 9)
            fog = B * (1 - .55 * np.exp(-far / .35))[..., None] + VIOLET * (F(.36) * np.exp(-far / .30))[..., None]
            return self.add(A * (1 - outside) + fog * outside, edge * (.7 + .6 * self.liquid), (1, .45, .80), 1.1 * S(p, 0, .1) * (1 - S(p, .88, 1)))
        if name == "warp":                                     # the picture melts
            k = F(173 * speed * U)
            a = cv2.remap(A, X + self.flow_x * k * 2, Y + self.flow_y * k * 2, 1, borderMode=cv2.BORDER_REFLECT_101)
            b = cv2.remap(B, X - self.flow_x * k * 1.6, Y - self.flow_y * k * 1.6, 1, borderMode=cv2.BORDER_REFLECT_101)
            d, edge = self.liquid * .8 + .2 * (NX + 1) / 2, mix(-.06, 1.06, S(p, .12, .88))
            m = np.clip((edge - d) / .02, 0, 1)[..., None]
            line = np.exp(-((d - edge) / .016) ** 2) + .4 * np.exp(-((d - edge) / .06) ** 2)
            return self.add(a * (1 - m) + b * m, line, (1, .40, .72), 1.15 * S(p, 0, .15) * (1 - S(p, .85, 1)))
        if name == "bolt":                                     # lightning tears the picture in two
            pts = np.array(zigzag((W * .60, -10), (W * .40, H + 10), seed, 7, .10))
            line = np.interp(np.arange(H), pts[:, 1], pts[:, 0])[:, None].astype(F)
            gap = F(.66 * W * S(p, .12, 1) ** 1.15)
            out = np.where((X < line - gap)[..., None], np.roll(A, -int(gap), 1), np.where((X > line + gap)[..., None], np.roll(A, int(gap), 1), B))
            d = np.minimum(np.abs(X - (line - gap)), np.abs(X - (line + gap))) / U
            out = self.add(out, np.exp(-(d / 5) ** 2) * 1.2 + .5 * np.exp(-(d / 42) ** 2), (1, .80, .60), 1.3 * (1 - S(p, .75, 1)))
            light = flash * np.exp(-((p - .17) / .08) ** 2)
            return out * F(1 - .5 * light) + np.array([1, .92, .86], F) * F(.85 * light)
        if name == "glass":                                    # the picture breaks and falls off the screen
            return self._shatter(A, B, p, seed, at)
        if name in ("blocks", "into-3d", "out-of-3d"):         # square by square, starting where the action is
            closing, d = name == "out-of-3d", blocky()
            edge = mix(1.75, -.15, S(p, 0, .95)) if closing else mix(-.12, 1.75, S(p, 0, .90) ** .85)
            m = np.clip((edge - d) / .03, 0, 1)[..., None]
            line = np.exp(-((d - edge) / .030) ** 2) + .30 * np.exp(-((d - edge) / .10) ** 2)
            out = A * m + B * (1 - m) if closing else A * (1 - m) + B * m
            return self.add(out, line, (1, .80, .55), 1.15 * (1 if closing else 1 - S(p, .75, 1)))
        if name == "tape":                                     # an old tape stops, the tube switches off and on
            if p >= .76:
                q = (p - .76) / .24
                h, out = max(3, int(H * S(q))), np.zeros_like(B)
                out[(H - h) // 2:(H - h) // 2 + h] = cv2.resize(B, (W, h)) + F(.7 * flash * (1 - q))
                return out
            q = p / .76
            k = q ** 1.8
            out = np.roll(A, int(-H * 1.35 * k * q), 0)
            out = out * (1 - F(.75 * k)) + (out @ LUMA)[..., None] * F(.75 * k) * np.array([1.05, .80, .90], F)
            out = self.tear(out, n // 2, .9 * k, 8) * (1 - F(.35 * k) * ((Y % 6) < 3)[..., None])
            squeeze = S(q, .86, 1)
            if squeeze > 0:
                h, flat = max(3, int(H * (1 - squeeze))), out
                out = np.zeros_like(out)
                out[(H - h) // 2:(H - h) // 2 + h] = cv2.resize(flat, (W, h)) * F(1 + 1.5 * squeeze * flash)
            return out
        if name == "white":
            if p < .48:
                q = p / .48
                return self.zoom_blur(self.move(A, 1 + .10 * q), .10 * q) * F(1 + 2 * q * q) + F(1.02 * q ** 3 * max(.35, flash))
            return B + F((1 - S((p - .48) / .52)) ** 1.3 * max(.35, flash))
        raise ValueError(f"unknown transition {name!r}, choose from {tuple(TRANSITIONS)}")

    def _build(self, A, B, p, r):
        W, H, U = self.W, self.H, self.U
        cols, rows = (6, 4) if W >= H else (4, 7)
        xs, ys, out = np.linspace(0, W, cols + 1).astype(int), np.linspace(0, H, rows + 1).astype(int), A * F(1 - .55 * S(p, 0, .7))
        order = sorted((abs(i - cols / 2 + .5) * .05 + (rows - 1 - j) * .13 + r.random() * .10, i, j) for i in range(cols) for j in range(rows))
        last, line = max(o[0] for o in order), max(2, int(5 * U))
        for start, i, j in order:
            q = p - start / last * .62
            if q < -.10:
                continue
            x0, y0, w0, h0 = xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]
            cell = out[y0:y0 + h0, x0:x0 + w0]
            if q < 0:                                          # first only the blue plan of the wall
                cell *= F(.45)
                cell += BLUEPRINT * F(.42 * (1 + q / .10))
                cell[:line] = cell[-line:] = BLUEPRINT * F(1.3)
                cell[:, :line] = cell[:, -line:] = BLUEPRINT * F(1.3)
                cell[h0 // 2 - 1:h0 // 2 + 1] += BLUEPRINT * F(.5)
                cell[:, w0 // 2 - 1:w0 // 2 + 1] += BLUEPRINT * F(.5)
                continue
            z, glow = .55 + .45 * overshoot(min(1, q / .20), 2.6), max(0, 1 - q / .26)
            w, h = int(w0 * z), int(h0 * z)
            tile = cv2.resize(B[y0:y0 + h0, x0:x0 + w0], (w, h)) * F(1 - .5 * glow) + BLUEPRINT * F(.75 * glow)
            if glow > .02:
                b = max(1, int((2 + 5 * glow) * U))
                for side in (tile[:b], tile[-b:], tile[:, :b], tile[:, -b:]):
                    side[:] = side * F(1 - glow) + BLUEPRINT * F(1.4 * glow)
            px, py = x0 + (w0 - w) // 2, y0 + (h0 - h) // 2
            a0, b0, a1, b1 = max(0, -px), max(0, -py), min(w, W - px), min(h, H - py)
            out[py + b0:py + b1, px + a0:px + a1] = tile[b0:b1, a0:a1]
        return out

    def _shatter(self, A, B, p, seed, at):
        W, H, U = self.W, self.H, self.U
        piece, crack, centre, r = self.shards(seed, at)
        q, out = max(0, (p - .08) / .92), B.copy()
        if q <= 0:
            return self.add(A, crack, (1, .93, .80), .9 * p / .08)
        if p > .96:                                            # everything has left the screen by now
            return out
        dist, scale = np.hypot(centre[:, 0] - at[0], centre[:, 1] - at[1]), H / 1080
        for j in np.argsort(-dist):
            t = max(0, q - dist[j] / (9000 * U))
            v = (centre[j] - np.array(at)) / (dist[j] + 1)
            dx, dy = (v * (420 * t + 300 * t * t) + r[j, :2] * 60 * t) * U
            dy += 2900 * t * t * scale
            zoom, turn = max(.05, 1 + .5 * t * (1 if r[j, 3] > 0 else -.6)), r[j, 2] * 1.7 * t
            mask = (piece == j).astype(np.uint8)
            bx, by, bw, bh = cv2.boundingRect(mask)
            c, s, (px, py) = np.cos(turn) * zoom, np.sin(turn) * zoom, centre[j]
            m = np.array([[c, -s, px + dx - c * px + s * py], [s, c, py + dy - s * px - c * py]])
            box = (m @ np.array([[bx, by, 1], [bx + bw, by, 1], [bx, by + bh, 1], [bx + bw, by + bh, 1]]).T).T
            x0, y0 = np.maximum(0, np.floor(box.min(0))).astype(int)
            x1, y1 = min(W, int(box[:, 0].max()) + 1), min(H, int(box[:, 1].max()) + 1)
            if x1 - x0 < 2 or y1 - y0 < 2:
                continue
            m[:, 2] += m[:, :2] @ np.array([bx, by]) - np.array([x0, y0])
            cut, size = (slice(by, by + bh), slice(bx, bx + bw)), (x1 - x0, y1 - y0)
            cover = cv2.warpAffine(mask[cut].astype(F), m, size)[..., None]
            glass = cv2.warpAffine(A[cut], m, size, borderMode=cv2.BORDER_REPLICATE) * F(1 + .35 * r[j, 3] * min(1, q * 4))
            rim = cv2.warpAffine((crack * mask)[cut], m, size)[..., None]
            area = out[y0:y1, x0:x1]
            area *= 1 - cover
            area += glass * cover + rim * np.array([1, .93, .80], F) * F(.8 * (1 - q))
        return out

    # ---------------------------------------------------------------- the title, built out of walls
    def title(self, im, text, beats_in, beats_total, wall=(.86, .93, .97)):
        """letters made of square build pieces: each one appears as a blue plan, then turns solid. One letter per beat"""
        W, H, U, rows = self.W, self.H, self.U, 5
        letters = [FONT[c] for c in text.upper() if c in FONT]
        if not letters:
            return im
        width = sum(len(q[0]) + 1 for q in letters) - 1
        cell = int(min(W * .78 / width, H * .34 / rows))
        x0, y0 = (W - width * cell) // 2, (H - rows * cell) // 2
        out = im * F(1 - .62 * S(beats_in, 0, 1) * (1 - S(beats_in, beats_total - .5, beats_total)))
        per, x, line = min(1.0, max(.25, (beats_total - 2.5) / len(letters))), x0, max(1, int(4 * U))
        for k, rows_ in enumerate(letters):
            for j, row in enumerate(rows_):
                for i, on in enumerate(row):
                    if on != "#":
                        continue
                    start = per * (k + (rows - 1 - j) * .12 + i * .06)      # bottom row first, like a real wall
                    q = beats_in - start
                    leave = S(beats_in, beats_total - .6 + .05 * i, beats_total - .1 + .02 * j)
                    if q < 0 or leave >= 1:
                        continue
                    solid, z = S(q, .30, .55), .5 + .5 * overshoot(min(1, q / .25), 2.4)
                    size = max(2, int(cell * z * (1 - leave) * .96))
                    a, b = x + i * cell + (cell - size) // 2, y0 + j * cell + (cell - size) // 2 + int(leave * leave * H * .2)
                    tile = out[max(0, b):b + size, max(0, a):a + size]
                    if tile.size == 0:
                        continue
                    pulse = max(0, 1 - q / .7)
                    face = np.array(wall, F) * F(.92 + .10 * ((i + j + k) % 2))
                    tile[:] = (tile * F(.35) + BLUEPRINT * F(.55)) * F(1 - solid) + face * F(solid) + BLUEPRINT * F(.5 * pulse)
                    edge = BLUEPRINT * F(1.3 * (1 - solid)) + face * F(.62 * solid)
                    tile[:line] = tile[-line:] = edge
                    tile[:, :line] = tile[:, -line:] = edge
            x += (len(rows_[0]) + 1) * cell
        return out

    def finish(self, im, n, bars=0.0, vignette=.8, grain=1.9):
        """last step of every frame: vignette, grain, black bars, 8 bits"""
        im = cv2.multiply(im, 1 - (1 - self.vignette) * F(vignette))
        im = im * 255 + np.roll(self.grain[n % 2], (n * 37) % 400, 1) * F(grain)
        im = np.clip(im, 0, 255).astype(np.uint8)
        h = int(self.H * .128 * bars)
        if h > 0:
            im[:h] = im[self.H - h:] = 0
        return im


_ROWS = {
    "A": "### #.# ### #.# #.#", "B": "##. #.# ##. #.# ##.", "C": "### #.. #.. #.. ###", "D": "##. #.# #.# #.# ##.", "E": "### #.. ##. #.. ###",
    "F": "### #.. ##. #.. #..", "G": "### #.. #.# #.# ###", "H": "#.# #.# ### #.# #.#", "I": "### .#. .#. .#. ###", "J": "..# ..# ..# #.# ###",
    "K": "#.# #.# ##. #.# #.#", "L": "#.. #.. #.. #.. ###", "M": "#...# ##.## #.#.# #...# #...#", "N": "#..# ##.# #.## #..# #..#", "O": "### #.# #.# #.# ###",
    "P": "### #.# ### #.. #..", "Q": "### #.# #.# ### ..#", "R": "### #.# ##. #.# #.#", "S": "### #.. ### ..# ###", "T": "### .#. .#. .#. .#.",
    "U": "#.# #.# #.# #.# ###", "V": "#.# #.# #.# #.# .#.", "W": "#...# #...# #.#.# ##.## #...#", "X": "#.# #.# .#. #.# #.#", "Y": "#.# #.# ### .#. .#.",
    "Z": "### ..# .#. #.. ###", "0": "### #.# #.# #.# ###", "1": ".#. ##. .#. .#. ###", "2": "### ..# ### #.. ###", "3": "### ..# .## ..# ###",
    "4": "#.# #.# ### ..# ..#", "5": "### #.. ### ..# ###", "6": "### #.. ### #.# ###", "7": "### ..# ..# ..# ..#", "8": "### #.# ### #.# ###",
    "9": "### #.# ### ..# ###", " ": ".. .. .. .. ..", "-": "... ... ### ... ...", "_": "... ... ... ... ###", ".": ". . . . #", "!": "# # # . #",
}
FONT = {k: v.split() for k, v in _ROWS.items()}
