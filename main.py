#!/usr/bin/env python3
"""Sofa-fluff denial, round 2: two proud-dog editorial cartoons.

Stdlib only. Renders one 1024x1024 PNG to /output/entry.png.
Variant selector: argv[1] or env SOFA_VARIANT in {"moon", "runway"};
the shipped default is set by DEFAULT below after blind judging.
Internal supersampling 2x with a box downsample for clean edges.
"""
import math
import os
import random
import struct
import sys
import zlib

SS = 2
W = 1024 * SS
H = 1024 * SS
DEFAULT = "vacuum"


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


# Shared palette: saturated fields, warm dog, near-white fluff.
INK = C("33241a")
NOSE = C("2e201c")
GOLD = C("e2a44b")
GOLD_L = C("f4cb7d")
GOLD_D = C("c07f2e")
GOLD_XD = C("96601f")
CREAM = C("f8e7c0")
CREAM_D = C("ecd09c")
TONGUE = C("ef8b9a")
TONGUE_D = C("d95f74")
FLUFF = C("fffaf0")
FLUFF_SH = C("e9d7b8")
FLUFF_DP = C("cdb083")
GASH = C("241a12")
LINING = C("e2d0a4")
SPRING = C("aeb6bf")
SPRING_D = C("5d646d")


class Canvas:
    """Tiny scanline rasteriser at supersampled resolution."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            ia = 1.0 - alpha
            r, g, b = col
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(px[i] * ia + r * alpha)
                px[i + 1] = int(px[i + 1] * ia + g * alpha)
                px[i + 2] = int(px[i + 2] * ia + b * alpha)

    def rect(self, x, y, w, h, col, alpha=1.0):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, col, alpha)

    def vgrad(self, x, y, w, h, top, bot):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        span_h = max(1, y1 - y0)
        for yy in range(y0, y1 + 1):
            t = (yy - y0) / span_h
            col = tuple(int(top[i] + (bot[i] - top[i]) * t)
                        for i in range(3))
            self.span(yy, x0, x1, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS),
                      col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, rx, ry, width, col, alpha=1.0,
             a0=0.0, a1=2 * math.pi):
        steps = max(24, int(max(rx, ry) * 2.2))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + rx * math.cos(a), cy + ry * math.sin(a),
                        width / 2.0, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * SS), int(xs[i + 1] * SS),
                          col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * 1.6))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2.0, col, alpha)

    def curve(self, pts, width, col, alpha=1.0):
        """Quadratic-bezier-ish smooth path through control points."""
        if len(pts) == 3:
            (x1, y1), (cx, cy), (x2, y2) = pts
            steps = 90
            prev = None
            for i in range(steps + 1):
                t = i / steps
                x = (1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2
                y = (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2
                if prev is not None:
                    self.line(prev[0], prev[1], x, y, width, col, alpha)
                prev = (x, y)
        else:
            for a, b in zip(pts, pts[1:]):
                self.line(a[0], a[1], b[0], b[1], width, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        self.rect(x + r, y, w - 2 * r, h, col, alpha)
        self.rect(x, y + r, w, h - 2 * r, col, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col, alpha)

    def star4(self, cx, cy, r, col, alpha=1.0):
        pts = []
        for i in range(8):
            a = i * math.pi / 4
            rad = r if i % 2 == 0 else r * 0.22
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.poly(pts, col, alpha)


def fluff_blob(cv, cx, cy, r, rng, shade=True):
    """One stuffing cloud: shadow underlay, white lobes, inner arcs."""
    lobes = []
    for _ in range(7):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0, r * 0.55)
        lobes.append((cx + d * math.cos(a), cy + d * math.sin(a) * 0.72,
                      r * rng.uniform(0.42, 0.72)))
    if shade:
        for x, y, rr in lobes:
            cv.circle(x, y + r * 0.16, rr, FLUFF_SH)
    for x, y, rr in lobes:
        cv.circle(x, y, rr, FLUFF)
    cv.circle(cx, cy, r * 0.62, FLUFF)
    for _ in range(5):
        a = rng.uniform(0, 2 * math.pi)
        x = cx + r * 0.4 * math.cos(a)
        y = cy + r * 0.3 * math.sin(a)
        cv.ring(x, y, r * 0.26, r * 0.18, max(2.5, r * 0.07), FLUFF_SH,
                a0=rng.uniform(0, 3), a1=rng.uniform(3.4, 6.0))


def fluff_field(cv, rng, count, y_lo, y_hi, r_lo, r_hi, avoid=None):
    for _ in range(count):
        x = rng.uniform(-30, 1054)
        y = rng.uniform(y_lo, y_hi)
        if avoid and avoid[0] < x < avoid[2] and avoid[1] < y < avoid[3]:
            continue
        fluff_blob(cv, x, y, rng.uniform(r_lo, r_hi), rng)


def spring(cv, x, y, length, angle, turns=5):
    """Exposed sofa spring: zig-zag coil escaping a tear."""
    pts = []
    dx, dy = math.cos(angle), math.sin(angle)
    px_, py_ = -dy, dx
    for i in range(turns * 2 + 1):
        t = i / (turns * 2)
        off = 13 if i % 2 else -13
        if i in (0, turns * 2):
            off = 0
        pts.append((x + dx * length * t + px_ * off,
                    y + dy * length * t + py_ * off))
    for a, b in zip(pts, pts[1:]):
        cv.line(a[0], a[1], b[0], b[1], 7, SPRING_D)
    for a, b in zip(pts, pts[1:]):
        cv.line(a[0] - 1.5, a[1] - 1.5, b[0] - 1.5, b[1] - 1.5, 3, SPRING)


def torn_sofa(cv, rng, body, light, dark, xdark, top=350):
    """Full-width gutted sofa: two jagged tears, springs, fluff fountains."""
    # shadow, backrest, arms, seat
    cv.ellipse(512, top + 395, 470, 52, C("000000"), alpha=0.28)
    cv.rrect(86, top, 852, 268, 64, body)
    cv.rrect(86, top, 852, 268, 64, body)
    cv.rrect(110, top + 22, 804, 220, 52, light)
    cv.rrect(126, top + 38, 772, 188, 44, body)
    # cushion seams + buttons
    for sx in (512,):
        cv.line(sx, top + 46, sx, top + 220, 6, dark)
    for bx in range(210, 900, 115):
        for by in (top + 92, top + 168):
            cv.circle(bx, by, 9, dark)
            cv.circle(bx - 2, by - 2, 3.5, light)
    # woven fabric texture: faint seeded cross-strokes on the backrest
    frng = random.Random(top * 31 + 7)
    for _ in range(420):
        x = frng.uniform(120, 904)
        y = frng.uniform(top + 34, top + 222)
        ln = frng.uniform(9, 20)
        cv.line(x, y, x + ln, y + ln * 0.35, 2.6, dark, alpha=0.30)
        cv.line(x, y + 5, x + ln * 0.8, y + 5 - ln * 0.3, 2.2, light,
                alpha=0.22)
    # arms
    for ax in (52, 852):
        cv.rrect(ax, top + 118, 122, 262, 48, dark)
        cv.rrect(ax + 12, top + 130, 98, 238, 40, body)
        cv.ellipse(ax + 61, top + 150, 52, 34, light)
    # seat cushions
    cv.rrect(150, top + 238, 724, 128, 40, dark)
    cv.rrect(166, top + 250, 332, 104, 34, body)
    cv.rrect(526, top + 250, 332, 104, 34, body)
    cv.line(512, top + 256, 512, top + 348, 6, xdark)
    # stitching dashes along seat edge
    for x in range(185, 860, 34):
        cv.line(x, top + 338, x + 16, top + 338, 4, light, alpha=0.75)
    # legs
    for lx in (140, 856):
        cv.poly([(lx, top + 372), (lx + 30, top + 372),
                 (lx + 24, top + 418), (lx + 6, top + 418)], xdark)
    # two unmistakable jagged tears with lining flaps
    tears = [(238, top + 118, 1), (792, top + 104, -1)]
    for tx, ty, flip in tears:
        jag = []
        trng = random.Random(tx * 7 + ty)
        for i in range(16):
            a = i / 16 * 2 * math.pi
            rr = trng.uniform(84, 112) if i % 2 == 0 \
                else trng.uniform(60, 78)
            jag.append((tx + flip * rr * math.cos(a) * 1.32,
                        ty + rr * math.sin(a) * 0.86))
        cv.poly(jag, LINING)
        inner = [(tx + (x - tx) * 0.80, ty + (y - ty) * 0.80)
                 for x, y in jag]
        cv.poly(inner, GASH)
        # peeled fabric flaps
        for s in (-1, 1):
            cv.poly([(tx + flip * 58, ty + s * 44),
                     (tx + flip * 138, ty + s * 96),
                     (tx + flip * 96, ty + s * 18)], dark)
            cv.poly([(tx + flip * 58, ty + s * 44),
                     (tx + flip * 122, ty + s * 84),
                     (tx + flip * 92, ty + s * 22)], LINING)
        spring(cv, tx, ty - 8, 118, -1.15 if flip > 0 else -1.99)
        spring(cv, tx + flip * 20, ty + 34, 92,
               -0.55 if flip > 0 else -2.59)
        # stuffing fountain bursting out and up
        for i in range(8):
            t = i / 7
            fx = tx - flip * (4 + 168 * t) + rng.uniform(-20, 20)
            fy = ty - 16 - 158 * math.sin(t * math.pi * 0.8) \
                + rng.uniform(-16, 16)
            fluff_blob(cv, fx, fy, 38 + 40 * math.sin(t * math.pi + 0.35),
                       rng)
        fluff_blob(cv, tx, ty, 66, rng)
    return tears


def ear(cv, cx, cy, flip, length=196):
    """Floppy retriever ear with a feathered zig-zag hem."""
    pts = [(cx, cy - 88), (cx + flip * 66, cy - 62),
           (cx + flip * 84, cy + 34), (cx + flip * 58, cy + length - 66)]
    # feathered bottom edge back toward the cheek
    steps = 6
    for i in range(steps + 1):
        t = i / steps
        x = cx + flip * (70 - 78 * t)
        y = cy + length - 66 + 34 * math.sin(t * math.pi) \
            + (20 if i % 2 else -6)
        pts.append((x, y))
    pts.append((cx - flip * 26, cy + 30))
    cv.poly(pts, GOLD_D)
    inner = [(cx + flip * 12, cy - 52), (cx + flip * 58, cy - 30),
             (cx + flip * 64, cy + 52), (cx + flip * 34, cy + length - 92),
             (cx - flip * 2, cy + 40)]
    cv.poly(inner, GOLD_XD, alpha=0.55)
    for i in range(4):
        cv.curve([(cx + flip * (20 + i * 13), cy - 34 + i * 8),
                  (cx + flip * (44 + i * 11), cy + 62),
                  (cx + flip * (30 + i * 9), cy + length - 84)],
                 5, GOLD_XD, alpha=0.5)


def paw(cv, cx, cy, rx=52, ry=36, angle=0.0):
    cv.ellipse(cx, cy + 7, rx, ry, GOLD_D)
    cv.ellipse(cx, cy, rx, ry, GOLD_L)
    for i, off in enumerate((-0.55, -0.18, 0.18, 0.55)):
        tx = cx + off * rx * 1.5
        cv.line(tx, cy - ry * 0.72, tx, cy - ry * 0.18, 5, GOLD_D,
                alpha=0.8)
    cv.ellipse(cx, cy + ry * 0.28, rx * 0.42, ry * 0.34, CREAM_D,
               alpha=0.85)


def dog_head(cv, cx, cy, s=1.0, gaze=0.0, grin=1.0, mood="proud"):
    """Big proud retriever head: open eyes, raised brows, open grin."""
    ear(cv, cx - 128 * s, cy - 6 * s, -1, int(210 * s))
    ear(cv, cx + 128 * s, cy - 6 * s, 1, int(210 * s))
    # skull and cheeks
    cv.ellipse(cx, cy, 152 * s, 138 * s, GOLD)
    cv.ellipse(cx, cy - 52 * s, 128 * s, 92 * s, GOLD_L, alpha=0.55)
    cv.ellipse(cx - 92 * s, cy + 62 * s, 66 * s, 58 * s, GOLD)
    cv.ellipse(cx + 92 * s, cy + 62 * s, 66 * s, 58 * s, GOLD)
    # forehead tuft
    for i, off in enumerate((-44, -15, 16, 45)):
        cv.poly([(cx + (off - 17) * s, cy - 122 * s),
                 (cx + off * s, cy - (168 - abs(off) // 2) * s),
                 (cx + (off + 18) * s, cy - 118 * s)], GOLD_L)
    fur(cv, cx, cy - 34 * s, 138 * s, 104 * s, 110, 777)
    # muzzle
    cv.ellipse(cx, cy + 74 * s, 92 * s, 68 * s, CREAM)
    cv.ellipse(cx, cy + 52 * s, 70 * s, 48 * s, CREAM)
    # nose
    cv.ellipse(cx, cy + 34 * s, 40 * s, 29 * s, NOSE)
    cv.ellipse(cx - 13 * s, cy + 24 * s, 13 * s, 8 * s, C("ffffff"),
               alpha=0.75)
    cv.line(cx, cy + 60 * s, cx, cy + 78 * s, 6 * s, INK)
    if mood == "denial":
        # asymmetric smirk: one corner lifted, tongue tip peeking out
        cv.curve([(cx - 58 * s, cy + 84 * s), (cx - 6 * s, cy + 98 * s),
                  (cx + 64 * s, cy + 70 * s)], 8 * s, INK)
        cv.curve([(cx + 64 * s, cy + 70 * s), (cx + 72 * s, cy + 58 * s),
                  (cx + 66 * s, cy + 48 * s)], 7 * s, INK)
        cv.ellipse(cx + 40 * s, cy + 96 * s, 20 * s, 26 * s, TONGUE)
        cv.line(cx + 40 * s, cy + 82 * s, cx + 40 * s, cy + 112 * s,
                4.5 * s, TONGUE_D)
    else:
        # open proud grin with tongue lolling to one side
        mouth = [(cx - 66 * s, cy + 76 * s), (cx + 66 * s, cy + 76 * s),
                 (cx + 44 * s, cy + (76 + 52 * grin) * s),
                 (cx - 30 * s, cy + (76 + 58 * grin) * s)]
        cv.poly(mouth, C("6e2f33"))
        cv.ellipse(cx + 26 * s, cy + (104 + 26 * grin) * s, 30 * s,
                   40 * s, TONGUE)
        cv.line(cx + 26 * s, cy + 92 * s, cx + 26 * s,
                cy + (128 + 22 * grin) * s, 5 * s, TONGUE_D)
        cv.ring(cx, cy + 72 * s, 68 * s, 40 * s, 7 * s, INK,
                a0=0.12 * math.pi, a1=0.88 * math.pi)
        # teeth hint, tucked under the lip line
        cv.rect(cx - 24 * s, cy + 75 * s, 48 * s, 9 * s, C("ffffff"))
    # eyes: wide open, looking up-and-out with pride
    for flip in (-1, 1):
        ex = cx + flip * 66 * s
        ey = cy - 26 * s
        cv.ellipse(ex, ey, 27 * s, 31 * s, C("ffffff"))
        cv.circle(ex + gaze * 9 * s, ey - 6 * s, 17 * s, INK)
        cv.circle(ex + gaze * 9 * s - 6 * s, ey - 13 * s, 6 * s,
                  C("ffffff"))
        cv.circle(ex + gaze * 9 * s + 6 * s, ey + 2 * s, 3.2 * s,
                  C("ffffff"))
        # upper lid line and proudly raised brow
        cv.ring(ex, ey - 3 * s, 28 * s, 31 * s, 6 * s, GOLD_XD,
                a0=1.08 * math.pi, a1=1.94 * math.pi)
        if mood == "denial":
            # heavy half-lid: unimpressed, above-it-all denial
            cv.ellipse(ex, ey - 20 * s, 29 * s, 17 * s, GOLD)
            cv.curve([(ex - 28 * s, ey - 12 * s), (ex, ey - 4 * s),
                      (ex + 28 * s, ey - 12 * s)], 7 * s, GOLD_XD)
            lift = -86 if flip > 0 else -64
            cv.curve([(ex - 34 * s, ey + (lift + 16) * s),
                      (ex, ey + lift * s),
                      (ex + 36 * s, ey + (lift + 14) * s)],
                     10 * s, GOLD_XD)
        else:
            cv.curve([(ex - 34 * s, ey - 58 * s),
                      (ex, ey - 78 * s), (ex + 36 * s, ey - 60 * s)],
                     10 * s, GOLD_XD)
    # cheek blush of effort / delight
    cv.ellipse(cx - 112 * s, cy + 44 * s, 26 * s, 15 * s, TONGUE,
               alpha=0.35)
    cv.ellipse(cx + 112 * s, cy + 44 * s, 26 * s, 15 * s, TONGUE,
               alpha=0.35)
    # freckle dots on muzzle
    for dx, dy in ((-52, 58), (-38, 70), (52, 58), (38, 70)):
        cv.circle(cx + dx * s, cy + dy * s, 3.4 * s, GOLD_D, alpha=0.8)


def palm_paw(cv, cx, cy, r):
    """Raised palm-out paw facing the viewer: the denial gesture."""
    cv.circle(cx, cy + 6, r, GOLD_D)
    cv.circle(cx, cy, r, GOLD_L)
    for dx, dy, rr in ((-0.62, -0.52, 0.30), (-0.22, -0.72, 0.33),
                       (0.22, -0.72, 0.33), (0.62, -0.52, 0.30)):
        cv.ellipse(cx + dx * r, cy + dy * r, rr * r * 0.78, rr * r,
                   C("e59aa4"))
    cv.ellipse(cx, cy + 0.34 * r, 0.46 * r, 0.38 * r, C("e59aa4"))


def fur(cv, cx, cy, rx, ry, count, seed, col=GOLD_D):
    """Short seeded fur strokes clipped to an ellipse region."""
    rng = random.Random(seed)
    for _ in range(count):
        a = rng.uniform(0, 2 * math.pi)
        d = math.sqrt(rng.uniform(0.08, 0.92))
        x = cx + rx * d * math.cos(a)
        y = cy + ry * d * math.sin(a)
        ln = rng.uniform(13, 26)
        ang = rng.uniform(1.1, 2.0)
        cv.line(x, y, x + ln * math.cos(ang), y + ln * math.sin(ang),
                3.2, col, alpha=0.34)


def paw_print(cv, cx, cy, s, col, alpha=1.0):
    cv.ellipse(cx, cy + 12 * s, 26 * s, 20 * s, col, alpha=alpha)
    for dx, dy in ((-30, -8), (-11, -20), (11, -20), (30, -8)):
        cv.ellipse(cx + dx * s, cy + dy * s, 10 * s, 13 * s, col,
                   alpha=alpha)


def scene_moon(cv):
    """Moon-landing triumph: gutted sofa as lander, fluff as lunar field."""
    rng = random.Random(20261218)
    cv.vgrad(0, 0, 1024, 1024, C("24365c"), C("2a646c"))
    # stars and a small Earth in the corner window of space
    for _ in range(150):
        x, y = rng.uniform(0, 1024), rng.uniform(0, 560)
        r = rng.uniform(1.4, 3.6)
        cv.circle(x, y, r, C("ffffff"), alpha=rng.uniform(0.35, 0.95))
    for _ in range(14):
        cv.star4(rng.uniform(30, 994), rng.uniform(24, 420),
                 rng.uniform(9, 18), C("ffe9a8"), alpha=0.9)
    cv.circle(916, 96, 34, C("3f7fbf"))
    cv.circle(904, 84, 13, C("57a773"))
    cv.circle(930, 108, 10, C("57a773"))
    cv.ring(916, 96, 34, 34, 4, C("bcd9f2"), alpha=0.8)
    # spotlight cone onto the hero
    cv.poly([(430, 0), (594, 0), (830, 760), (194, 760)],
            C("fff3cf"), alpha=0.16)
    # lunar floor
    cv.rect(0, 742, 1024, 282, C("44546e"))
    cv.rect(0, 742, 1024, 10, C("5a6d8c"))
    for _ in range(26):
        x, y = rng.uniform(0, 1024), rng.uniform(770, 1000)
        cv.ring(x, y, rng.uniform(22, 66), rng.uniform(8, 20), 5,
                C("33415a"), alpha=0.8)
    # the gutted sofa lander
    torn_sofa(cv, rng, C("b23a48"), C("c94a58"), C("82222f"),
              C("5c1620"), top=356)
    # fluff drifts banked against the sofa base
    fluff_field(cv, rng, 16, 668, 800, 42, 92)
    # hero dog sitting tall on the seat, chest out
    cx = 486
    # tail sweeping out to the left with a cream tip
    cv.curve([(cx - 120, 742), (cx - 268, 770), (cx - 318, 668)],
             54, GOLD_D)
    cv.circle(cx - 318, 664, 34, CREAM)
    # haunches and body
    cv.ellipse(cx - 128, 724, 104, 92, GOLD_D)
    cv.ellipse(cx + 128, 724, 104, 92, GOLD_D)
    cv.ellipse(cx, 618, 168, 196, GOLD)
    fur(cv, cx, 618, 158, 186, 240, 888)
    cv.ellipse(cx, 648, 112, 158, CREAM)
    cv.ellipse(cx, 560, 128, 104, GOLD_L, alpha=0.5)
    # chest fur zig-zag
    for i in range(5):
        y = 540 + i * 44
        cv.poly([(cx - 58 + i * 6, y), (cx, y + 34),
                 (cx + 58 - i * 6, y), (cx + 30 - i * 4, y + 6),
                 (cx, y + 20), (cx - 30 + i * 4, y + 6)], CREAM_D,
                alpha=0.55)
    # red explorer scarf knotted at the neck
    cv.ring(cx, 486, 118, 44, 34, C("cf4456"))
    cv.poly([(cx + 78, 500), (cx + 150, 560), (cx + 96, 612),
             (cx + 52, 540)], C("b23a48"))
    cv.circle(cx + 84, 506, 24, C("e05260"))
    # front legs planted wide, paws on the fluff
    for flip in (-1, 1):
        cv.curve([(cx + flip * 104, 640), (cx + flip * 138, 748),
                  (cx + flip * 142, 838)], 62, GOLD)
        paw(cv, cx + flip * 146, 856, 58, 38)
    # one foreleg raised in a proud salute beside the brow
    cv.curve([(cx - 128, 566), (cx - 292, 492), (cx - 308, 368)],
             58, GOLD)
    palm_paw(cv, cx - 308, 346, 58)
    dog_head(cv, cx, 356, s=1.06, gaze=0.85, mood="denial")
    # flag planted in the fluff field, paw-print banner, no words
    cv.line(806, 470, 806, 884, 13, SPRING_D)
    cv.line(803, 470, 803, 884, 5, SPRING)
    cv.circle(806, 462, 13, C("f2c14e"))
    flag = [(806, 478), (968, 512), (806, 574)]
    cv.poly(flag, C("cf4456"))
    cv.poly([(806, 478), (968, 512), (806, 574)], C("cf4456"))
    paw_print(cv, 866, 522, 0.92, C("ffffff"))
    fluff_blob(cv, 806, 884, 84, rng)
    fluff_blob(cv, 716, 906, 62, rng)
    # paw-print trail across the lunar fluff to the flag
    for i, (x, y) in enumerate(((238, 948), (330, 916), (428, 946),
                                (528, 912), (626, 940))):
        paw_print(cv, x, y, 0.85, C("2c3a52"), alpha=0.85)
    # foreground crater drifts, low so paws stay readable
    fluff_field(cv, rng, 13, 892, 1030, 54, 118,
                avoid=(300, 820, 700, 920))
    fluff_blob(cv, 92, 966, 104, rng)
    fluff_blob(cv, 944, 962, 108, rng)
    # airborne fluff confetti
    for _ in range(34):
        x, y = rng.uniform(20, 1004), rng.uniform(120, 720)
        if 330 < x < 650 and 190 < y < 560:
            continue
        if x > 750 and 420 < y < 640:
            continue
        fluff_blob(cv, x, y, rng.uniform(11, 26), rng, shade=False)


def scene_runway(cv):
    """Fashion runway: fluff couture train, strutting proud retriever."""
    rng = random.Random(20261219)
    cv.vgrad(0, 0, 1024, 1024, C("452a63"), C("7d3063"))
    # bokeh + camera flashes
    for _ in range(46):
        cv.circle(rng.uniform(0, 1024), rng.uniform(0, 620),
                  rng.uniform(8, 34), C("e88ac0"), alpha=0.16)
    for x, y, r in ((96, 120, 46), (928, 104, 52), (150, 330, 30),
                    (884, 318, 34), (512, 66, 28)):
        cv.star4(x, y, r, C("ffffff"), alpha=0.95)
        cv.circle(x, y, r * 0.16, C("ffe9a8"))
    # twin spotlight cones
    cv.poly([(120, 0), (250, 0), (560, 800), (250, 800)],
            C("ffd9ec"), alpha=0.13)
    cv.poly([(774, 0), (904, 0), (774, 800), (464, 800)],
            C("ffd9ec"), alpha=0.13)
    # gutted burgundy sofa as the backdrop the couture came from
    torn_sofa(cv, rng, C("7a2a4a"), C("9c3d62"), C("571d36"),
              C("3c1225"), top=300)
    # runway carpet trapezoid with edge lights
    cv.poly([(330, 664), (694, 664), (1006, 1024), (18, 1024)],
            C("c23a58"))
    cv.poly([(378, 664), (646, 664), (904, 1024), (120, 1024)],
            C("d14a68"))
    for i in range(9):
        t = i / 8
        y = 684 + 322 * t
        lx = 322 - 296 * t
        rx = 702 + 296 * t
        cv.circle(lx, y, 7 + 9 * t, C("ffe9a8"))
        cv.circle(rx, y, 7 + 9 * t, C("ffe9a8"))
    # couture train: a river of fluff flowing behind the dog
    for i in range(15):
        t = i / 14
        x = 512 + 330 * math.sin(t * 2.4) * (0.35 + t)
        y = 690 + 310 * t
        fluff_blob(cv, x, y, 46 + 74 * t, rng)
    for i in range(8):
        t = i / 7
        fluff_blob(cv, 392 - 252 * t, 700 + 268 * t, 52 + 58 * t, rng)
        fluff_blob(cv, 632 + 252 * t, 700 + 268 * t, 52 + 58 * t, rng)
    fluff_blob(cv, 150, 952, 104, rng)
    fluff_blob(cv, 880, 946, 110, rng)
    # strutting hero, front-facing, chin high
    cx = 512
    # tail up and wagging to the right, cream tip
    cv.curve([(cx + 118, 700), (cx + 262, 640), (cx + 292, 492)],
             54, GOLD_D)
    cv.circle(cx + 292, 486, 36, CREAM)
    # body with cream chest
    cv.ellipse(cx, 616, 164, 202, GOLD)
    fur(cv, cx, 616, 154, 192, 240, 999)
    cv.ellipse(cx, 646, 110, 162, CREAM)
    cv.ellipse(cx, 548, 126, 100, GOLD_L, alpha=0.5)
    # seated like royalty on the runway: haunches, planted front paws
    cv.ellipse(cx - 132, 748, 92, 88, GOLD)
    cv.ellipse(cx + 132, 748, 92, 88, GOLD)
    fur(cv, cx - 140, 756, 92, 86, 60, 555)
    fur(cv, cx + 140, 756, 92, 86, 60, 556)
    for flip in (-1, 1):
        cv.curve([(cx + flip * 96, 668), (cx + flip * 132, 796),
                  (cx + flip * 138, 896)], 62, GOLD)
        paw(cv, cx + flip * 142, 916, 60, 38)
    # front paws: one palm-out to the cameras, one sweeping low
    cv.curve([(cx - 126, 572), (cx - 256, 556), (cx - 276, 440)],
             58, GOLD)
    palm_paw(cv, cx - 278, 420, 60)
    cv.curve([(cx + 126, 584), (cx + 244, 650), (cx + 300, 742)],
             58, GOLD)
    paw(cv, cx + 306, 758, 52, 40)
    # fluff boa: double ring of stuffing around the neck
    for i in range(18):
        a = i / 18 * 2 * math.pi
        x = cx + 172 * math.cos(a)
        y = 516 + 66 * math.sin(a)
        fluff_blob(cv, x, y, 48, rng, shade=False)
    for i in range(14):
        a = i / 14 * 2 * math.pi + 0.22
        x = cx + 140 * math.cos(a)
        y = 516 + 52 * math.sin(a)
        fluff_blob(cv, x, y, 38, rng, shade=False)
    # jewel pendant resting on the boa
    cv.circle(cx, 586, 19, C("57d8c8"))
    cv.star4(cx, 586, 28, C("ffffff"), alpha=0.85)
    dog_head(cv, cx, 330, s=1.08, gaze=-0.85, mood="denial")
    # tiny fluff fascinator perched at a jaunty angle
    fluff_blob(cv, cx + 118, 196, 52, rng, shade=False)
    cv.circle(cx + 118, 196, 15, C("cf4456"))
    cv.star4(cx + 150, 168, 22, C("ffe9a8"))
    # fluff confetti in the flashlight air
    for _ in range(36):
        x, y = rng.uniform(20, 1004), rng.uniform(90, 700)
        if 340 < x < 690 and 170 < y < 540:
            continue
        fluff_blob(cv, x, y, rng.uniform(11, 27), rng, shade=False)


def scene_vacuum(cv):
    """Vacuum alibi: domestic scene, the vacuum clearly did it."""
    rng = random.Random(20261220)
    # warm living-room wall with panel seams and a crooked picture
    cv.vgrad(0, 0, 1024, 760, C("f0d3a4"), C("e2b983"))
    for x in range(96, 1024, 128):
        cv.line(x, 0, x, 742, 3, C("d8ab72"), alpha=0.7)
    for x in range(64, 1024, 128):
        for y in range(56, 720, 112):
            cv.circle(x, y, 3.5, C("d8ab72"), alpha=0.8)
    # crooked framed landscape, knocked askew by the explosion
    cv.poly([(356, 44), (676, 22), (692, 196), (372, 220)], C("6e4a2f"))
    cv.poly([(376, 62), (658, 42), (670, 178), (388, 200)], C("a8c8d8"))
    cv.poly([(388, 200), (486, 96), (566, 188), (612, 130),
             (670, 178)], C("5d8a68"))
    cv.circle(606, 82, 24, C("f2c14e"))
    fluff_blob(cv, 448, 84, 30, rng, shade=False)
    # wooden floor with planks
    cv.rect(0, 742, 1024, 282, C("9a6a44"))
    for y in range(778, 1024, 44):
        cv.line(0, y, 1024, y, 4, C("7c5233"))
    for i, y in enumerate(range(742, 1024, 44)):
        for x in range((i % 3) * 190 + 80, 1024, 380):
            cv.line(x, y, x, y + 44, 4, C("7c5233"))
    for _ in range(120):
        x, y = rng.uniform(0, 1024), rng.uniform(752, 1014)
        cv.line(x, y, x + rng.uniform(24, 70), y, 2.6, C("86592f"),
                alpha=0.55)
    # patterned rug under the hero
    cv.ellipse(500, 918, 452, 104, C("8e3b46"))
    cv.ring(500, 918, 428, 92, 6, C("d9a05b"))
    cv.ring(500, 918, 384, 76, 4, C("d9a05b"), alpha=0.8)
    for i in range(20):
        a = i / 20 * 2 * math.pi
        cv.circle(500 + 406 * math.cos(a), 918 + 84 * math.sin(a), 6,
                  C("d9a05b"))
    # the gutted teal sofa, full width, tears and fountains
    torn_sofa(cv, rng, C("2e7a76"), C("3d948e"), C("22615d"),
              C("174743"), top=306)
    fluff_field(cv, rng, 14, 650, 790, 40, 88,
                avoid=(650, 620, 1024, 830))
    # hero seated centre, palm out: not me, ask the vacuum
    cx = 500
    cv.curve([(cx - 118, 736), (cx - 262, 762), (cx - 310, 660)],
             54, GOLD_D)
    cv.circle(cx - 310, 656, 34, CREAM)
    cv.ellipse(cx - 128, 720, 102, 92, GOLD_D)
    cv.ellipse(cx + 128, 720, 102, 92, GOLD_D)
    fur(cv, cx - 128, 720, 92, 82, 60, 661)
    fur(cv, cx + 128, 720, 92, 82, 60, 662)
    cv.ellipse(cx, 612, 166, 198, GOLD)
    fur(cv, cx, 612, 156, 188, 220, 663)
    cv.ellipse(cx, 644, 112, 158, CREAM)
    cv.ellipse(cx, 554, 128, 102, GOLD_L, alpha=0.5)
    for i in range(5):
        y = 536 + i * 44
        cv.poly([(cx - 58 + i * 6, y), (cx, y + 34),
                 (cx + 58 - i * 6, y), (cx + 30 - i * 4, y + 6),
                 (cx, y + 20), (cx - 30 + i * 4, y + 6)], CREAM_D,
                alpha=0.55)
    # collar with a tag
    cv.ring(cx, 484, 112, 42, 20, C("b23a48"))
    cv.circle(cx, 530, 17, C("f2c14e"))
    cv.star4(cx, 530, 12, C("fff3cf"))
    for flip in (-1, 1):
        cv.curve([(cx + flip * 102, 640), (cx + flip * 136, 750),
                  (cx + flip * 140, 840)], 62, GOLD)
        paw(cv, cx + flip * 144, 858, 58, 38)
    cv.curve([(cx - 126, 564), (cx - 256, 540), (cx - 286, 424)],
             58, GOLD)
    palm_paw(cv, cx - 288, 404, 60)
    dog_head(cv, cx, 348, s=1.07, gaze=0.85, mood="denial")
    # the accused: canister vacuum with its hose buried in fluff
    vx, vy = 818, 782
    cv.ellipse(vx, vy + 92, 146, 30, C("000000"), alpha=0.25)
    cv.rrect(vx - 126, vy - 52, 252, 128, 54, C("c23a58"))
    cv.rrect(vx - 126, vy - 52, 252, 56, 28, C("d14a68"))
    cv.ring(vx - 30, vy + 8, 52, 52, 12, C("8e2438"))
    cv.circle(vx - 30, vy + 8, 34, C("f0d3a4"))
    cv.circle(vx - 30, vy + 8, 13, C("8e2438"))
    for dx in (-88, 62, 92):
        cv.circle(vx + dx, vy + 78, 24, C("33241a"))
        cv.circle(vx + dx, vy + 78, 10, C("8a8f96"))
    cv.curve([(vx - 60, vy - 44), (vx - 40, vy - 104),
              (vx + 44, vy - 104)], 17, C("8e2438"))
    # hose snaking from the canister into the nearest fluff drift,
    # nozzle choked with stuffing: caught in the act
    cv.curve([(vx - 104, vy - 6), (vx - 238, vy + 66),
              (vx - 330, vy + 30)], 30, C("4a4f57"))
    cv.curve([(vx - 104, vy - 14), (vx - 238, vy + 56),
              (vx - 330, vy + 20)], 9, C("7d848d"))
    cv.poly([(vx - 322, vy + 2), (vx - 396, vy + 30),
             (vx - 388, vy + 66), (vx - 318, vy + 52)], C("33241a"))
    fluff_blob(cv, vx - 392, vy + 44, 52, rng)
    fluff_blob(cv, vx - 352, vy + 76, 44, rng)
    # power cord trailing away, plug pulled: it never even ran
    cv.curve([(vx + 112, vy + 40), (vx + 196, vy + 96),
              (vx + 150, vy + 150)], 8, C("33241a"))
    cv.rrect(vx + 132, vy + 140, 40, 24, 7, C("33241a"))
    cv.line(vx + 140, vy + 164, vx + 140, vy + 182, 6, C("8a8f96"))
    cv.line(vx + 160, vy + 164, vx + 160, vy + 182, 6, C("8a8f96"))
    # fallen picture hook and a single feather of stuffing on the wall
    cv.circle(118, 300, 7, C("6e4a2f"))
    fluff_blob(cv, 118, 340, 26, rng, shade=False)
    # fluff drifts and airborne confetti, face kept clear
    fluff_field(cv, rng, 9, 856, 1010, 48, 104,
                avoid=(620, 660, 1024, 1024))
    fluff_blob(cv, 96, 940, 96, rng)
    fluff_blob(cv, 470, 972, 82, rng)
    for _ in range(32):
        x, y = rng.uniform(20, 1004), rng.uniform(110, 700)
        if 300 < x < 650 and 190 < y < 540:
            continue
        fluff_blob(cv, x, y, rng.uniform(11, 26), rng, shade=False)


def write_png(cv, path):
    """Box-downsample 2x and write a deterministic RGB PNG."""
    raw = bytearray()
    px = cv.px
    row = W * 3
    for y in range(1024):
        raw.append(0)
        r0 = (2 * y) * row
        r1 = (2 * y + 1) * row
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2)
            raw.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1]
                        + px[i1 + 4]) >> 2)
            raw.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2]
                        + px[i1 + 5]) >> 2)

    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        return out + struct.pack(">I", zlib.crc32(kind + data)
                                 & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2,
                                      0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    variant = DEFAULT
    if len(argv) > 1 and argv[1] in ("moon", "runway", "vacuum"):
        variant = argv[1]
    elif os.environ.get("SOFA_VARIANT") in ("moon", "runway", "vacuum"):
        variant = os.environ["SOFA_VARIANT"]
    cv = Canvas()
    if variant == "runway":
        scene_runway(cv)
    elif variant == "vacuum":
        scene_vacuum(cv)
    else:
        scene_moon(cv)
    out = os.environ.get("SOFA_OUT", "/output/entry.png")
    size = write_png(cv, out)
    print("wrote %s variant=%s bytes=%d" % (out, variant, size))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
