#!/usr/bin/env python3
"""Sofa-fluff denial: a proud golden retriever amid an exploded sofa.

Stdlib only. Renders 1024x1024 PNG to /output/entry.png.
Variant selector: argv[1] or env SOFA_VARIANT in {"a","b"}; default "a"
(the statue-unveiling direction). Internal supersampling 2x, box downsample.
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


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


# palette
WALL_TOP, WALL_BOT = C("f2d8ae"), C("e3b98a")
WALL_B_TOP, WALL_B_BOT = C("cfe0d2"), C("a9c4ae")
FLOOR, FLOOR_D = C("9a6a44"), C("7c5233")
RUG, RUG_D, RUG_LINE = C("8e3b46"), C("74303a"), C("d9a05b")
SOFA, SOFA_L, SOFA_D, SOFA_XD = C("2e7a76"), C("3d948e"), C("22615d"), C("174743")
SOFA_B, SOFA_BL, SOFA_BD, SOFA_BXD = C("7a3b4f"), C("96506a"), C("5e2c3d"), C("45202d")
GASH, LINING, LINING_D = C("2b2118"), C("d8c9a3"), C("b3a07c")
FLUFF, FLUFF_SH, FLUFF_DP = C("fff8ec"), C("ead9bd"), C("d3ba8f")
SPRING, SPRING_L = C("5a5f66"), C("9aa1a8")
GOLD, GOLD_L, GOLD_D, GOLD_XD = C("e0a44a"), C("f2c877"), C("c07f2e"), C("9a5f1e")
CREAM, CREAM_D = C("f7e3bb"), C("e8c98f")
INK = C("3a2a1c")
NOSE = C("33241f")
TONGUE = C("e88a97")


class Canvas:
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
            col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self.span(yy, x0, x1, col)

    def poly(self, pts, col, alpha=1.0):
        P = [(p[0] * SS, p[1] * SS) for p in pts]
        ys = [p[1] for p in P]
        y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
        n = len(P)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            xs = []
            for i in range(n):
                x_a, y_a = P[i]
                x_b, y_b = P[(i + 1) % n]
                if (y_a <= yc < y_b) or (y_b <= yc < y_a):
                    xs.append(x_a + (yc - y_a) * (x_b - x_a) / (y_b - y_a))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
        if rot:
            pts = []
            cr, sr = math.cos(rot), math.sin(rot)
            for i in range(56):
                a = 2 * math.pi * i / 56
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
            self.poly(pts, col, alpha)
            return
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS), col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        self.rect(x + r, y, w - 2 * r, h, col, alpha)
        self.rect(x, y + r, w, h - 2 * r, col, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col, alpha)

    def line(self, p1, p2, width, col, alpha=1.0):
        d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(1, int(d / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, col, alpha)

    def path(self, pts, width, col, alpha=1.0):
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, alpha=1.0):
        pts = []
        steps = 28
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.path(pts, width, col, alpha)

    def outline_poly(self, pts, width, col, alpha=1.0):
        self.path(list(pts) + [pts[0]], width, col, alpha)


# ---------- shared props ----------

def fluff_cluster(cv, rng, cx, cy, scale, n=14, spread=1.0):
    """A clump of cushion stuffing: shaded puffs + fiber strokes."""
    puffs = []
    for _ in range(n):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(0, scale * 0.75) * spread
        puffs.append((cx + rad * math.cos(ang) * 1.25,
                      cy + rad * math.sin(ang) * 0.8,
                      scale * rng.uniform(0.34, 0.62)))
    for x, y, r in puffs:
        cv.circle(x + r * 0.18, y + r * 0.30, r, FLUFF_DP)
    for x, y, r in puffs:
        cv.circle(x, y, r, FLUFF_SH)
    for x, y, r in puffs:
        cv.circle(x - r * 0.16, y - r * 0.22, r * 0.78, FLUFF)
    if scale > 20:      # fibers only on big clumps; small bits stay clean
        for _ in range(int(n * 1.1)):
            x = cx + rng.uniform(-scale, scale) * 1.05
            y = cy + rng.uniform(-scale * 0.55, scale * 0.55)
            a = rng.uniform(0, math.pi)
            ln = rng.uniform(7, 14)
            cv.line((x, y), (x + ln * math.cos(a), y + ln * math.sin(a)),
                    2.0, C("c4a878"), 0.38)


def spring(cv, x, y, length, ang, coils=5, amp=13):
    """Exposed sofa spring: a helix drawn as a sine path, dark + highlight."""
    pts, pts_h = [], []
    steps = coils * 14
    ca, sa = math.cos(ang), math.sin(ang)
    for i in range(steps + 1):
        t = i / steps
        off = amp * math.sin(t * coils * 2 * math.pi)
        px = x + length * t * ca - off * sa
        py = y + length * t * sa + off * ca
        pts.append((px, py))
        pts_h.append((px - 2, py - 2))
    cv.path(pts, 7, SPRING)
    cv.path(pts_h, 2.6, SPRING_L)


def torn_flap(cv, pts, lining=LINING, edge=SOFA_D, outer=None):
    # fabric flap peeled back: sofa-coloured outside, lining showing inside,
    # jagged free edge (pts are authored as triangles/quads hinged on the tear)
    if outer is not None:
        cv.poly(pts, outer)
        # lining only as a sliver along the free (tip) half of the flap
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        tip = max(pts, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
        sliver = [(cx + (tip[0] - cx) * 0.45, cy + (tip[1] - cy) * 0.45),
                  (cx + (pts[1][0] - cx) * 0.8, cy + (pts[1][1] - cy) * 0.8),
                  tip,
                  (cx + (pts[-1][0] - cx) * 0.8,
                   cy + (pts[-1][1] - cy) * 0.8)]
        cv.poly(sliver, lining)
    else:
        cv.poly(pts, lining)
    # dark line only on the free edges (not the hinge), plus stitch dashes
    for a, b in zip(pts[1:], pts[2:] + pts[:1]):
        cv.line(a, b, 5, edge)
    for a, b in zip(pts[1:], pts[2:] + pts[:1]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs = max(1, int(d / 24))
        for i in range(segs):
            t0, t1 = i / segs, (i + 0.5) / segs
            cv.line((a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0),
                    (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1),
                    3, LINING_D, 0.8)


def gash(cv, rng, cx, cy, w, h, sofa_d, seed_pts=None):
    """Jagged dark tear with stuffing bursting out of it."""
    pts = []
    n = 16
    for i in range(n):
        a = 2 * math.pi * i / n
        jag = rng.uniform(0.62, 1.0) if i % 2 else rng.uniform(0.92, 1.12)
        pts.append((cx + w / 2 * jag * math.cos(a),
                     cy + h / 2 * jag * math.sin(a)))
    cv.poly(pts, GASH)
    cv.outline_poly(pts, 6, sofa_d)
    fluff_cluster(cv, rng, cx, cy, min(w, h) * 0.42, n=16)
    return pts


def fur_strokes(cv, rng, cx, cy, rx, ry, col, count, ang_base=math.pi / 2,
                ln=(14, 30), width=3.2, alpha=0.5):
    for _ in range(count):
        a = rng.uniform(0, 2 * math.pi)
        rr = math.sqrt(rng.uniform(0.15, 1.0))
        x, y = cx + rx * rr * math.cos(a), cy + ry * rr * math.sin(a)
        ang = ang_base + rng.uniform(-0.5, 0.5)
        length = rng.uniform(*ln)
        cv.line((x, y), (x + length * math.cos(ang), y + length * math.sin(ang)),
                width, col, alpha)


def room(cv, wall_top, wall_bot, crooked_frame=True):
    cv.vgrad(0, 0, 1024, 760, wall_top, wall_bot)
    # wallpaper stripes + dot motif
    for x in range(0, 1024, 128):
        cv.rect(x, 0, 64, 742, C("ffffff"), 0.10)
    for gy in range(48, 730, 72):
        for gx in range(32 + (gy // 72 % 2) * 32, 1024, 64):
            cv.circle(gx, gy, 4, C("000000"), 0.08)
            cv.circle(gx, gy, 2, C("ffffff"), 0.12)
    # wall panel lines
    for x in (128, 384, 640, 896):
        cv.line((x, 0), (x, 742), 3, C("000000"), 0.07)
    cv.rect(0, 742, 1024, 16, C("8a6844"))          # skirting
    cv.vgrad(0, 758, 1024, 266, FLOOR, FLOOR_D)
    for i, y in enumerate(range(792, 1024, 46)):     # floor boards
        cv.line((0, y), (1024, y), 3, C("5f3f24"), 0.55)
        for x in range((i * 173) % 340, 1024, 340):
            cv.line((x, y), (x - 14, y + 46), 3, C("5f3f24"), 0.4)
    # rug
    cv.ellipse(512, 918, 470, 118, RUG_D)
    cv.ellipse(512, 912, 452, 108, RUG)
    cv.ellipse(512, 912, 400, 88, RUG, 1.0)
    cv.arc(512, 912, 424, 97, 0, 2 * math.pi, 5, RUG_LINE, 0.8)
    cv.arc(512, 912, 372, 78, 0, 2 * math.pi, 4, RUG_LINE, 0.55)
    for i in range(28):                      # rug border diamonds
        a = 2 * math.pi * i / 28
        x, y = 512 + 398 * math.cos(a), 912 + 88 * math.sin(a)
        cv.poly([(x, y - 9), (x + 13, y), (x, y + 9), (x - 13, y)],
                RUG_LINE, 0.65)
    for i in range(16):                      # floor grain
        y = 786 + i * 15
        cv.path([(0, y), (256, y + 3), (512, y - 2), (768, y + 3),
                 (1024, y)], 2, C("5f3f24"), 0.28)
    if crooked_frame:
        # crooked picture: collateral damage sells the explosion
        cx, cy, w, h, rot = 512, 118, 250, 128, -0.09
        cr, sr = math.cos(rot), math.sin(rot)

        def rp(x, y):
            return (cx + x * cr - y * sr, cy + x * sr + y * cr)
        cv.poly([rp(-w/2, -h/2), rp(w/2, -h/2), rp(w/2, h/2), rp(-w/2, h/2)],
                C("6e4a2a"))
        cv.poly([rp(-w/2+14, -h/2+14), rp(w/2-14, -h/2+14),
                 rp(w/2-14, h/2-14), rp(-w/2+14, h/2-14)], C("bcd6dd"))
        cv.poly([rp(-w/2+14, h/2-14), rp(-40, -6), rp(30, h/2-14)], C("7ba889"))
        cv.poly([rp(0, h/2-14), rp(74, -26), rp(w/2-14, h/2-14)], C("5d8a6c"))
        sun = rp(74, -34)
        cv.circle(sun[0], sun[1], 17, C("f2c14e"))


def sofa_front(cv, rng, pal, gashes=True):
    sofa, sofa_l, sofa_d, sofa_xd = pal
    # shadow on rug/floor
    cv.ellipse(512, 812, 468, 52, C("000000"), 0.28)
    # legs
    for x in (128, 856):
        cv.poly([(x, 776), (x + 34, 776), (x + 26, 838), (x + 6, 838)],
                C("5f3f24"))
    # backrest shell
    cv.rrect(86, 292, 852, 330, 56, sofa_d)
    cv.rrect(104, 308, 816, 298, 46, sofa)
    # back cushions
    cv.rrect(128, 326, 372, 262, 40, sofa_l)
    cv.rrect(524, 326, 372, 262, 40, sofa_l)
    cv.rrect(146, 342, 336, 230, 34, sofa)
    cv.rrect(542, 342, 336, 230, 34, sofa)
    # cushion piping + stitch dashes + tuft buttons
    for x0 in (128, 524):
        cv.arc(x0 + 186, 457, 168, 118, 0, 2 * math.pi, 4, sofa_d, 0.6)
        for sx in range(x0 + 36, x0 + 350, 34):
            cv.line((sx, 356), (sx + 16, 356), 3, sofa_d, 0.55)
            cv.line((sx, 558), (sx + 16, 558), 3, sofa_d, 0.55)
        for bx in (x0 + 70, x0 + 302):
            for by in (392, 522):
                cv.circle(bx, by, 7, sofa_xd, 0.8)
                cv.circle(bx - 2, by - 2, 2.5, sofa_l)
    # arms (rolled): solid front panel, roll shaded on top, seam line
    for x0 in (52, 838):
        cv.rrect(x0, 448, 134, 330, 44, sofa_d)
        cv.rrect(x0 + 12, 470, 110, 292, 38, sofa)
        cv.ellipse(x0 + 67, 466, 70, 46, sofa_l)
        cv.ellipse(x0 + 60, 458, 52, 32, sofa)
        cv.arc(x0 + 67, 478, 58, 34, 0.15 * math.pi, 0.85 * math.pi, 5,
               sofa_d, 0.85)
        cv.line((x0 + 26, 520), (x0 + 26, 740), 4, sofa_d, 0.55)
        cv.line((x0 + 108, 520), (x0 + 108, 740), 4, sofa_d, 0.55)
        for sy in range(536, 736, 30):               # arm stitch dashes
            cv.line((x0 + 38, sy), (x0 + 38, sy + 15), 3, sofa_l, 0.65)
            cv.line((x0 + 96, sy), (x0 + 96, sy + 15), 3, sofa_l, 0.65)
    # seat cushions
    cv.rrect(150, 596, 362, 118, 30, sofa_l)
    cv.rrect(512, 596, 362, 118, 30, sofa_l)
    cv.rrect(164, 606, 334, 92, 24, sofa)
    cv.rrect(526, 606, 334, 92, 24, sofa)
    # base front
    cv.rrect(120, 700, 784, 92, 22, sofa_d)
    cv.rrect(136, 710, 752, 66, 18, sofa)
    cv.line((150, 742), (874, 742), 4, sofa_d, 0.7)
    for sx in range(168, 868, 36):                   # base + seat stitching
        cv.line((sx, 726), (sx + 18, 726), 3, sofa_l, 0.6)
        cv.line((sx, 760), (sx + 18, 760), 3, sofa_d, 0.6)
    for x0 in (164, 526):
        for sx in range(x0 + 24, x0 + 322, 34):
            cv.line((sx, 622), (sx + 16, 622), 3, sofa_d, 0.5)
    if not gashes:
        return
    # ---- explosion: two gashes in the back cushions ----
    gash(cv, rng, 268, 452, 250, 210, sofa_xd)
    gash(cv, rng, 756, 452, 250, 210, sofa_xd)
    # stuffing fountains arcing out of each gash, contained in frame
    for side in (-1, 1):
        gx = 512 + side * 244
        for i in range(13):
            t = i / 12
            x = gx + side * (26 + 206 * t)
            y = 436 - 238 * math.sin(t * math.pi * 0.78) + 150 * t * t
            fluff_cluster(cv, rng, x, y, 44 - 22 * t, n=10)
    # peeled fabric flaps hinged on the tear edges (triangular, jagged)
    torn_flap(cv, [(190, 398), (262, 338), (286, 384), (252, 396),
                   (272, 428), (214, 442)], edge=sofa_xd, outer=sofa_l)
    torn_flap(cv, [(834, 398), (762, 338), (738, 384), (772, 396),
                   (752, 428), (810, 442)], edge=sofa_xd, outer=sofa_l)
    torn_flap(cv, [(318, 500), (372, 592), (388, 548), (410, 586),
                   (404, 496)], edge=sofa_xd, outer=sofa_l)
    torn_flap(cv, [(706, 500), (652, 592), (636, 548), (614, 586),
                   (620, 496)], edge=sofa_xd, outer=sofa_l)
    # springs poking out, drawn over the stuffing so they read
    spring(cv, 296, 508, 104, -0.55)
    spring(cv, 728, 508, 104, math.pi + 0.55)
    spring(cv, 222, 436, 84, -2.15)
    spring(cv, 802, 436, 84, -0.99)
    # seat tears at the sides, stuffing overflowing the hole
    gash(cv, rng, 238, 652, 180, 74, sofa_xd)
    gash(cv, rng, 786, 652, 180, 74, sofa_xd)
    fluff_cluster(cv, rng, 232, 634, 54, n=15)
    fluff_cluster(cv, rng, 792, 634, 54, n=15)
    spring(cv, 286, 664, 72, -0.35, coils=4, amp=10)
    spring(cv, 738, 664, 72, math.pi + 0.35, coils=4, amp=10)


# ---------- direction A: statue unveiling ----------

def dog_statue(cv, rng):
    # tail sweeping out to the right, fluff stuck to it
    cv.path([(640, 740), (760, 780), (856, 748)], 58, GOLD_D)
    cv.path([(640, 732), (758, 770), (850, 740)], 40, GOLD)
    cv.ellipse(862, 744, 44, 30, CREAM, 1.0, -0.4)
    # haunches (seated, wide)
    cv.ellipse(512, 712, 208, 138, GOLD_D)
    cv.ellipse(512, 700, 196, 130, GOLD)
    cv.ellipse(392, 716, 92, 104, GOLD, 1.0, 0.35)
    cv.ellipse(632, 716, 92, 104, GOLD, 1.0, -0.35)
    # torso, chest out
    cv.poly([(408, 760), (392, 520), (438, 408), (586, 408), (632, 520),
             (616, 760)], GOLD)
    cv.ellipse(512, 566, 122, 178, GOLD)
    # cream chest with zigzag feathering
    chest = [(512, 420), (576, 470), (588, 560), (558, 632), (580, 682),
             (538, 660), (522, 690), (498, 656), (466, 686), (452, 648),
             (424, 676), (444, 618), (430, 548), (446, 468)]
    cv.poly(chest, CREAM)
    fur_strokes(cv, rng, 512, 580, 70, 140, CREAM_D, 95, ln=(12, 26),
                alpha=0.55)
    fur_strokes(cv, rng, 420, 600, 42, 150, GOLD_D, 72)
    fur_strokes(cv, rng, 604, 600, 42, 150, GOLD_D, 72)
    # left foreleg planted on the seat: slanted, tapered, feathered top
    cv.poly([(432, 548), (486, 560), (468, 672), (462, 784), (408, 784),
             (424, 668)], GOLD)
    cv.poly([(460, 556), (486, 560), (468, 672), (462, 784), (440, 784),
             (446, 664)], GOLD_D, 0.55)
    cv.ellipse(436, 796, 50, 30, GOLD_L)
    for dx in (-22, 0, 22):
        cv.line((436 + dx, 782), (436 + dx, 806), 4, GOLD_XD, 0.8)
    # right foreleg raised, palm out toward viewer ("talk to the paw"):
    # a clear stop/nope denial gesture, golden against the teal sofa
    cv.path([(600, 542), (688, 632), (726, 556)], 58, GOLD)
    cv.path([(598, 532), (676, 614), (714, 550)], 38, GOLD_L)
    cv.path([(626, 562), (694, 624), (732, 562)], 20, GOLD_D, 0.45)
    fur_strokes(cv, rng, 690, 596, 28, 52, GOLD_D, 24, ln=(10, 20),
                alpha=0.5)
    # paw facing viewer, clear of the ear: tall pad silhouette, toes up
    cv.ellipse(734, 500, 49, 60, GOLD_XD, 0.35)
    cv.ellipse(730, 494, 49, 60, GOLD_L)
    cv.ellipse(730, 512, 27, 31, C("c98a7a"))            # main pad
    cv.ellipse(730, 504, 19, 21, C("d99a8a"))
    for dx, dy in ((-33, -42), (-11, -52), (11, -52), (33, -42)):
        cv.ellipse(730 + dx, 494 + dy, 11, 15, C("c98a7a"))
        cv.ellipse(730 + dx - 2, 492 + dy, 7, 10, C("d99a8a"))
    for dx in (-22, 0, 22):                              # toe separations
        cv.line((730 + dx, 436), (730 + dx, 460), 4, GOLD_XD, 0.75)
    # hind paws forward
    for cx in (368, 656):
        cv.ellipse(cx, 822, 62, 34, GOLD_L)
        for dx in (-30, -10, 10, 30):
            cv.line((cx + dx, 806), (cx + dx, 832), 4, GOLD_XD, 0.8)
    fur_strokes(cv, rng, 512, 712, 180, 110, GOLD_D, 110)
    # ---- head, chin high, eyes serenely closed ----
    # ears first (behind skull)
    cv.ellipse(382, 372, 58, 122, GOLD_D, 1.0, 0.28)
    cv.ellipse(642, 372, 58, 122, GOLD_D, 1.0, -0.28)
    cv.ellipse(392, 386, 36, 92, GOLD_XD, 0.55, 0.28)
    cv.ellipse(632, 386, 36, 92, GOLD_XD, 0.55, -0.28)
    fur_strokes(cv, rng, 384, 390, 40, 100, GOLD_XD, 34, alpha=0.5)
    fur_strokes(cv, rng, 640, 390, 40, 100, GOLD_XD, 34, alpha=0.5)
    # skull
    cv.ellipse(512, 336, 148, 128, GOLD)
    cv.ellipse(512, 300, 128, 96, GOLD_L)
    cv.ellipse(512, 344, 132, 108, GOLD)
    fur_strokes(cv, rng, 512, 262, 110, 40, GOLD_D, 40, ln=(10, 22),
                alpha=0.45)
    # cheek feathering
    cv.poly([(398, 380), (448, 420), (420, 478), (384, 440)], GOLD_L)
    cv.poly([(626, 380), (576, 420), (604, 478), (640, 440)], GOLD_L)
    # muzzle lifted
    cv.ellipse(512, 392, 88, 62, CREAM)
    cv.ellipse(512, 378, 74, 48, C("fdf0d2"))
    cv.ellipse(512, 356, 34, 24, NOSE)
    cv.ellipse(500, 348, 12, 7, C("7a655c"))
    cv.line((512, 378), (512, 400), 5, INK, 0.8)
    # asymmetric smug grin: flat on the left, hooked up on the right,
    # small tongue tip poking out of the raised corner
    cv.arc(476, 394, 40, 24, 0.25, 1.75, 8, INK)
    cv.arc(546, 390, 40, 28, 1.3, 3.0, 8, INK)
    cv.line((580, 402), (590, 392), 7, INK)              # grin corner hook
    cv.ellipse(572, 414, 18, 11, TONGUE, 1.0, 0.45)      # tongue tip at corner
    cv.line((562, 408), (581, 419), 3, C("c96a78"), 0.8)
    # half-lidded eyes, pupils glancing sideways (away, unbothered):
    # straight slanted lids + raised pupils = awake and smug, not sleepy
    for cx, slant in ((452, 7), (572, -7)):
        cv.ellipse(cx, 334, 34, 26, C("ffffff"))
        cv.circle(cx - 15, 330, 15, C("6e4423"))         # iris, side glance
        cv.circle(cx - 16, 330, 9, INK)                  # pupil
        cv.circle(cx - 20, 324, 4, C("ffffff"))          # highlight
        # heavy lid: straight edge slanting down toward the nose
        cv.poly([(cx - 38, 300), (cx + 38, 300),
                 (cx + 38, 324 - slant), (cx - 38, 324 + slant)], GOLD)
        cv.line((cx - 34, 324 + slant), (cx + 34, 324 - slant), 8, INK)
        cv.arc(cx, 332, 32, 25, 0.18 * math.pi, 0.82 * math.pi, 4, INK, 0.5)
    # one brow raised high (left), the other low and flat: pure denial
    cv.arc(452, 274, 42, 24, 1.12 * math.pi, 1.88 * math.pi, 9, GOLD_XD)
    cv.arc(572, 302, 42, 15, 1.18 * math.pi, 1.82 * math.pi, 7, GOLD_XD)
    # blush of innocence
    cv.ellipse(416, 384, 26, 15, C("e89a7a"), 0.45)
    cv.ellipse(608, 384, 26, 15, C("e89a7a"), 0.45)
    # one small tuft of fluff perched on the head, unnoticed
    fluff_cluster(cv, rng, 578, 230, 21, n=7)


def scene_a(cv):
    rng = random.Random(20261217)
    room(cv, WALL_TOP, WALL_BOT)
    # rug weave speckle + extra floor grain (craft texture, low contrast)
    for _ in range(260):
        a = rng.uniform(0, 2 * math.pi)
        rr = math.sqrt(rng.uniform(0.1, 0.92))
        x, y = 512 + 440 * rr * math.cos(a), 912 + 104 * rr * math.sin(a)
        cv.line((x, y), (x + rng.uniform(6, 13), y + rng.uniform(-2, 2)),
                2.2, RUG_LINE, 0.35)
    for _ in range(90):
        x, y = rng.uniform(10, 1000), rng.uniform(770, 1010)
        cv.line((x, y), (x + rng.uniform(24, 70), y + rng.uniform(-3, 3)),
                2, C("5f3f24"), 0.3)
    sofa_front(cv, rng, (SOFA, SOFA_L, SOFA_D, SOFA_XD))
    # dog seated center on the exploded seat
    cv.ellipse(512, 838, 250, 40, C("000000"), 0.25)
    dog_statue(cv, rng)
    # fluff drifts in front of the sofa + airborne bits
    for cx, cy, s in ((150, 852, 58), (300, 886, 66), (724, 886, 66),
                      (884, 848, 56), (512, 918, 52), (96, 760, 40),
                      (932, 756, 40)):
        fluff_cluster(cv, rng, cx, cy, s, n=15)
    for _ in range(26):
        x, y = rng.uniform(50, 974), rng.uniform(90, 620)
        if 360 < x < 664 and 200 < y < 860:
            continue
        fluff_cluster(cv, rng, x, y, rng.uniform(11, 22), n=6)
    fluff_cluster(cv, rng, 852, 724, 26, n=8)   # on the tail tip


# ---------- direction B: showroom presenter ----------

def dog_presenter(cv, rng):
    # body in 3/4, seated right foreground, presenting left
    cv.path([(852, 760), (946, 806), (986, 752)], 54, GOLD_D)
    cv.path([(852, 752), (942, 796), (978, 746)], 38, GOLD)
    cv.ellipse(790, 724, 168, 128, GOLD_D)
    cv.ellipse(782, 712, 156, 120, GOLD)
    cv.poly([(700, 780), (676, 540), (724, 428), (856, 428), (898, 560),
             (884, 780)], GOLD)
    cv.ellipse(788, 584, 108, 168, GOLD)
    chest = [(760, 440), (824, 486), (834, 580), (804, 648), (826, 694),
             (786, 680), (772, 714), (748, 672), (714, 702), (706, 652),
             (680, 668), (698, 610), (688, 540), (706, 478)]
    cv.poly(chest, CREAM)
    fur_strokes(cv, rng, 766, 592, 58, 132, CREAM_D, 52, ln=(12, 24),
                alpha=0.55)
    fur_strokes(cv, rng, 872, 600, 34, 140, GOLD_D, 40)
    # planted foreleg, tapered
    cv.poly([(820, 558), (872, 566), (866, 680), (870, 800), (818, 800),
             (828, 676)], GOLD)
    cv.ellipse(846, 810, 44, 29, GOLD_L)
    for dx in (-20, 0, 20):
        cv.line((846 + dx, 796), (846 + dx, 820), 4, GOLD_XD, 0.8)
    # presenting foreleg sweeping toward the sofa, open paw up like a host
    cv.path([(722, 548), (640, 528), (566, 540)], 54, GOLD)
    cv.path([(722, 538), (642, 518), (570, 530)], 36, GOLD_L)
    cv.ellipse(536, 528, 42, 46, GOLD_L, 1.0, 0.25)
    cv.ellipse(530, 540, 22, 17, C("d99a8a"))          # main pad
    for dx, dy in ((-24, -26), (-8, -36), (10, -36), (24, -24)):
        cv.ellipse(536 + dx, 528 + dy, 9, 12, C("d99a8a"))
    # short sweep ticks trailing the presenting paw
    for r, a0, a1 in ((86, 0.55, 0.95), (112, 0.62, 0.92)):
        cv.arc(560, 500, r, r * 0.62, a0 * math.pi, a1 * math.pi, 5, INK, 0.32)
    # hind paw
    cv.ellipse(676, 832, 60, 33, GOLD_L)
    for dx in (-28, -9, 9, 28):
        cv.line((676 + dx, 817), (676 + dx, 842), 4, GOLD_XD, 0.8)
    fur_strokes(cv, rng, 790, 722, 140, 100, GOLD_D, 58)
    # ---- head turned to viewer, smug half-lidded ----
    cv.ellipse(668, 384, 54, 116, GOLD_D, 1.0, 0.30)
    cv.ellipse(902, 384, 54, 116, GOLD_D, 1.0, -0.30)
    cv.ellipse(678, 398, 33, 88, GOLD_XD, 0.55, 0.30)
    cv.ellipse(892, 398, 33, 88, GOLD_XD, 0.55, -0.30)
    fur_strokes(cv, rng, 670, 402, 38, 96, GOLD_XD, 30, alpha=0.5)
    fur_strokes(cv, rng, 900, 402, 38, 96, GOLD_XD, 30, alpha=0.5)
    cv.ellipse(785, 348, 140, 122, GOLD)
    cv.ellipse(785, 312, 120, 90, GOLD_L)
    cv.ellipse(785, 356, 124, 102, GOLD)
    fur_strokes(cv, rng, 785, 272, 102, 38, GOLD_D, 36, ln=(10, 20),
                alpha=0.45)
    cv.poly([(680, 392), (728, 432), (700, 488), (666, 450)], GOLD_L)
    cv.poly([(890, 392), (842, 432), (870, 488), (904, 450)], GOLD_L)
    cv.ellipse(785, 406, 84, 60, CREAM)
    cv.ellipse(785, 392, 70, 46, C("fdf0d2"))
    cv.ellipse(785, 370, 33, 23, NOSE)
    cv.ellipse(773, 362, 11, 7, C("7a655c"))
    cv.line((785, 390), (785, 408), 5, INK, 0.8)
    # open smug grin with tongue tip
    cv.poly([(742, 410), (828, 410), (812, 448), (758, 448)], C("6e3a34"))
    cv.ellipse(785, 444, 30, 15, TONGUE)
    cv.arc(785, 404, 46, 30, 0.1 * math.pi, 0.9 * math.pi, 6, INK)
    # half-lidded eyes glancing at viewer, one brow raised
    for cx in (730, 840):
        cv.ellipse(cx, 336, 27, 21, C("ffffff"))
        cv.circle(cx - 4, 340, 12, INK)
        cv.circle(cx - 8, 335, 4, C("ffffff"))
        cv.poly([(cx - 30, 310), (cx + 30, 310), (cx + 30, 330),
                 (cx - 30, 330)], GOLD)          # heavy lid
        cv.line((cx - 28, 330), (cx + 28, 330), 6, INK)
    cv.arc(730, 300, 38, 20, 1.15 * math.pi, 1.9 * math.pi, 7, GOLD_XD)
    cv.arc(840, 312, 38, 18, 1.1 * math.pi, 1.85 * math.pi, 6, GOLD_XD)
    cv.ellipse(694, 396, 24, 14, C("e89a7a"), 0.45)
    cv.ellipse(876, 396, 24, 14, C("e89a7a"), 0.45)
    fluff_cluster(cv, rng, 726, 238, 27, n=8)


def scene_b(cv):
    rng = random.Random(20261218)
    room(cv, WALL_B_TOP, WALL_B_BOT)
    sofa, sofa_l, sofa_d, sofa_xd = SOFA_B, SOFA_BL, SOFA_BD, SOFA_BXD
    cv.ellipse(420, 816, 420, 50, C("000000"), 0.28)
    for x in (110, 600):
        cv.poly([(x, 772), (x + 34, 772), (x + 26, 834), (x + 6, 834)],
                C("5f3f24"))
    # sofa in slight perspective: back top edge slopes down to the left
    cv.poly([(70, 340), (700, 288), (716, 620), (70, 660)], sofa_d)
    cv.poly([(90, 356), (682, 308), (696, 600), (90, 638)], sofa)
    cv.poly([(112, 376), (382, 356), (388, 586), (112, 604)], sofa_l)
    cv.poly([(404, 354), (664, 330), (676, 584), (410, 586)], sofa_l)
    cv.poly([(128, 392), (366, 374), (372, 568), (128, 586)], sofa)
    cv.poly([(420, 372), (648, 350), (658, 566), (426, 568)], sofa)
    # left rolled arm (near, bigger)
    cv.rrect(36, 452, 140, 322, 46, sofa_d)
    cv.rrect(50, 472, 112, 286, 40, sofa)
    cv.ellipse(106, 468, 76, 50, sofa_l)
    cv.ellipse(98, 460, 56, 34, sofa)
    cv.arc(106, 482, 62, 36, 0.15 * math.pi, 0.85 * math.pi, 5, sofa_d, 0.85)
    cv.line((72, 528), (72, 738), 4, sofa_d, 0.55)
    cv.line((140, 528), (140, 738), 4, sofa_d, 0.55)
    # seat in perspective + base
    cv.poly([(150, 600), (696, 584), (716, 700), (150, 724)], sofa_l)
    cv.poly([(166, 612), (682, 598), (696, 682), (166, 702)], sofa)
    cv.poly([(120, 706), (712, 688), (712, 788), (120, 800)], sofa_d)
    cv.poly([(138, 716), (696, 700), (696, 770), (138, 780)], sofa)
    cv.line((150, 742), (684, 726), 4, sofa_d, 0.7)
    cv.line((420, 704), (420, 776), 4, sofa_d, 0.55)
    # gutted cushions
    gash(cv, rng, 248, 478, 228, 196, sofa_xd)
    gash(cv, rng, 536, 460, 208, 180, sofa_xd)
    torn_flap(cv, [(172, 428), (244, 368), (272, 414), (238, 426),
                   (258, 458), (198, 470)], edge=sofa_xd, outer=sofa_l)
    torn_flap(cv, [(552, 396), (648, 470), (600, 462), (620, 500),
                   (546, 484)], edge=sofa_xd, outer=sofa_l)
    torn_flap(cv, [(298, 534), (380, 602), (338, 590), (352, 620),
                   (302, 612)], edge=sofa_xd, outer=sofa_l)
    spring(cv, 288, 530, 84, -0.5)
    spring(cv, 492, 518, 78, math.pi + 0.45)
    spring(cv, 202, 448, 74, -2.2)
    # stuffing fountain over the left cushion
    for i in range(8):
        t = i / 7
        x = 248 - 150 * t + 40 * math.sin(t * 3)
        y = 452 - 268 * math.sin(t * math.pi * 0.8) + 90 * t * t
        fluff_cluster(cv, rng, x, y, 44 - 22 * t, n=10)
    # seat tear spilling toward the viewer
    gash(cv, rng, 330, 648, 250, 92, sofa_xd)
    fluff_cluster(cv, rng, 330, 642, 56, n=14)
    spring(cv, 396, 652, 62, -0.25, coils=4, amp=9)
    for cx, cy, s in ((300, 742, 50), (222, 812, 58), (404, 822, 60),
                      (150, 884, 54), (512, 872, 56), (318, 916, 60)):
        fluff_cluster(cv, rng, cx, cy, s, n=14)
    # stuffing trail toward the presenter
    for cx, cy, s in ((580, 782, 40), (648, 820, 34), (596, 884, 44),
                      (700, 902, 38)):
        fluff_cluster(cv, rng, cx, cy, s, n=11)
    cv.ellipse(788, 850, 210, 38, C("000000"), 0.25)
    dog_presenter(cv, rng)
    for _ in range(22):
        x, y = rng.uniform(40, 700), rng.uniform(80, 560)
        fluff_cluster(cv, rng, x, y, rng.uniform(11, 21), n=6)
    fluff_cluster(cv, rng, 118, 856, 48, n=13)
    fluff_cluster(cv, rng, 922, 884, 52, n=13)


# ---------- output ----------

def write_png(cv, path):
    # box downsample SSxSS -> 1024x1024
    out = bytearray(1024 * 1024 * 3)
    px = cv.px
    for y in range(1024):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        obase = y * 1024 * 3
        for x in range(1024):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = obase + 3 * x
            out[o] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2
            out[o + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
            out[o + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        raw += out[y * 1024 * 3:(y + 1) * 1024 * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", comp)
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    variant = (sys.argv[1] if len(sys.argv) > 1
               else os.environ.get("SOFA_VARIANT", "a")).lower()
    cv = Canvas()
    if variant == "b":
        scene_b(cv)
    else:
        scene_a(cv)
    out = os.environ.get("SOFA_OUT", "/output/entry.png")
    size = write_png(cv, out)
    print("variant=%s wrote %s bytes=%d" % (variant, out, size))


if __name__ == "__main__":
    main()
