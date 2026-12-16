"""Sofa Fluff Denial: one 1024x1024 editorial-cartoon picture.

A golden retriever sits proudly on a red sofa, side-eyeing the
viewer, a wig of cushion stuffing perched on its head, while the
cushion beside it bursts open and fluff drifts over the whole
room. It was napping. Obviously.

Standard library only: the grader image has no Pillow, so the
scene is rasterised by hand (scanline spans, ellipses, polygons,
thick lines) and written as a PNG with zlib.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024

INK = (43, 32, 28)
WALL = (38, 110, 116)
FLOOR = (146, 96, 62)
FLOOR_D = (124, 78, 48)
SOFA = (172, 58, 64)
SOFA_D = (138, 40, 48)
SOFA_L = (198, 84, 88)
GOLD = (232, 164, 76)
GOLD_D = (196, 126, 50)
GOLD_L = (248, 198, 118)
CREAM = (252, 236, 204)
FLUFF = (250, 248, 240)
FLUFF_S = (210, 213, 220)
PINK = (238, 150, 150)
DARK_GASH = (72, 28, 34)
STEEL = (122, 126, 136)


class Canvas:
    """A tiny RGB rasteriser: spans are the fast path."""

    def __init__(self, bg):
        self.px = bytearray(bg * (W * H))

    def set(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            self.px[i:i + 3] = bytes(c)

    def span(self, y, x0, x1, c):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1) + 1):
            self.span(y, int(x0), int(x1), c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(y, int(cx - dx), int(cx + dx), c)
            return
        ca, sa = math.cos(rot), math.sin(rot)
        r = max(rx, ry)
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                dx, dy = x - cx, y - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1:
                    self.set(x, y, c)

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        n = len(pts)
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]), c)

    def line(self, x0, y0, x1, y1, w, c):
        r = w / 2
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1
        for y in range(int(min(y0, y1) - r - 1), int(max(y0, y1) + r + 2)):
            for x in range(int(min(x0, x1) - r - 1), int(max(x0, x1) + r + 2)):
                t = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / length2))
                if (x - (x0 + t * dx)) ** 2 + (y - (y0 + t * dy)) ** 2 <= r * r:
                    self.set(x, y, c)

    def arc(self, cx, cy, rx, ry, a0, a1, w, c):
        steps = 90
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], w, c)
            prev = p

    def save(self, path):
        raw = b"".join(
            b"\x00" + bytes(self.px[y * W * 3:(y + 1) * W * 3])
            for y in range(H)
        )

        def chunk(tag, data):
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        png = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b"")
        )
        with open(path, "wb") as fh:
            fh.write(png)
        return len(png)


# A 5x7 bitmap font, only the letters the speech bubble needs.
FONT = {
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_text(cv, text, cx, cy, scale, c):
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    y = cy - 7 * scale / 2
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "#":
                    cv.rect(x + col * scale, y + row * scale,
                            x + (col + 1) * scale - 1, y + (row + 1) * scale - 1, c)
        x += 6 * scale


def fluff_cloud(cv, cx, cy, s):
    """One burst of cushion stuffing: overlapping outlined blobs."""
    blobs = [(0, 0, 1.0), (-0.8, 0.25, 0.72), (0.8, 0.25, 0.75),
             (-0.45, -0.4, 0.66), (0.45, -0.42, 0.68), (0, 0.42, 0.8)]
    for dx, dy, r in blobs:
        cv.ellipse(cx + dx * s, cy + dy * s, r * s + 5, r * s * 0.82 + 5, INK)
    for dx, dy, r in blobs:
        cv.ellipse(cx + dx * s, cy + dy * s, r * s, r * s * 0.82, FLUFF)
    for dx, dy, r in blobs[:3]:
        cv.arc(cx + dx * s, cy + dy * s + r * s * 0.25, r * s * 0.55,
               r * s * 0.4, 0.25 * math.pi, 0.8 * math.pi, 5, FLUFF_S)


def room(cv):
    cv.rect(0, 0, W, 762, WALL)
    cv.rect(0, 762, W, H, FLOOR)
    for x in range(0, W, 128):
        cv.line(x, 762, x - 90, H, 6, FLOOR_D)
    cv.line(0, 762, W, 762, 8, INK)
    # A picture knocked crooked by the explosion.
    cv.poly([(92, 88), (322, 66), (336, 262), (106, 286)], INK)
    cv.poly([(108, 102), (308, 82), (320, 248), (120, 266)], (240, 224, 186))
    cv.ellipse(212, 164, 50, 50, (244, 178, 84))
    cv.poly([(120, 266), (320, 248), (316, 194), (238, 234),
             (174, 202), (124, 236)], (92, 140, 110))
    # A floor lamp, still standing, judging silently.
    cv.line(930, 762, 930, 486, 12, INK)
    cv.ellipse(930, 774, 62, 15, INK)
    cv.poly([(866, 486), (994, 486), (962, 374), (898, 374)], INK)
    cv.poly([(878, 474), (982, 474), (956, 386), (904, 386)], (250, 206, 110))


def sofa(cv):
    # Backrest.
    cv.poly([(66, 478), (958, 478), (958, 706), (66, 706)], INK)
    cv.poly([(80, 492), (944, 492), (944, 692), (80, 692)], SOFA)
    cv.line(512, 492, 512, 692, 7, SOFA_D)
    # Arms.
    for x0 in (36, 856):
        cv.ellipse(x0 + 64, 628, 72, 148, INK)
        cv.ellipse(x0 + 64, 628, 60, 136, SOFA_D)
        cv.ellipse(x0 + 64, 528, 60, 44, SOFA_L)
    # The innocent left cushion, untouched. Allegedly.
    cv.poly([(118, 664), (502, 664), (502, 794), (118, 794)], INK)
    cv.poly([(132, 678), (488, 678), (488, 780), (132, 780)], SOFA_L)
    # The right cushion: gutted.
    cv.poly([(522, 664), (906, 664), (906, 794), (522, 794)], INK)
    cv.poly([(536, 678), (892, 678), (892, 780), (536, 780)], SOFA_L)
    cv.poly([(578, 700), (668, 652), (742, 706), (838, 664), (896, 724),
             (884, 780), (760, 786), (676, 744), (584, 776)], INK)
    cv.poly([(598, 702), (670, 672), (740, 714), (830, 684), (874, 724),
             (864, 764), (762, 768), (680, 730), (604, 756)], DARK_GASH)
    # Torn fabric flaps curling away from the wound.
    cv.poly([(578, 700), (624, 616), (668, 652)], SOFA_D)
    cv.poly([(838, 664), (918, 600), (896, 724)], SOFA_D)
    # A second rip torn through the backrest, where nothing hides it.
    cv.poly([(648, 566), (724, 522), (792, 568), (866, 536), (884, 612),
             (796, 640), (716, 604), (656, 634)], INK)
    cv.poly([(666, 570), (726, 540), (790, 580), (848, 554), (862, 600),
             (796, 620), (718, 588), (674, 612)], DARK_GASH)
    cv.poly([(648, 566), (612, 506), (690, 532)], SOFA_D)
    cv.poly([(866, 536), (916, 492), (884, 612)], SOFA_D)
    fluff_cloud(cv, 762, 578, 46)
    cv.poly([(584, 776), (540, 836), (650, 800)], SOFA_D)
    # Springs escaping.
    for sx, top in ((686, 668), (800, 656)):
        pts = [(sx + (15 if i % 2 else -15), top - i * 14) for i in range(6)]
        for a, b in zip(pts, pts[1:]):
            cv.line(a[0], a[1], b[0], b[1], 7, STEEL)
    # Stuffing bursting straight out of the gash, kept high and to
    # the sides so the dark wound itself stays readable.
    fluff_cloud(cv, 706, 656, 52)
    fluff_cloud(cv, 618, 700, 40)
    fluff_cloud(cv, 842, 690, 44)
    # Explosion ticks around the wound.
    for x0, y0, x1, y1 in [(560, 620, 520, 576), (724, 596, 724, 540),
                           (884, 612, 928, 568), (620, 560, 596, 512)]:
        cv.line(x0, y0, x1, y1, 9, (250, 206, 110))


def dog(cv, cx=414, top=188, s=1.0):
    def X(v):
        return cx + v * s

    def Y(v):
        return top + v * s

    # Tail: a proud plume sweeping right, wagging at the wreckage.
    cv.arc(X(158), Y(452), 158 * s, 96 * s, -0.55, 0.95, 50 * s, INK)
    cv.arc(X(158), Y(452), 158 * s, 96 * s, -0.55, 0.95, 38 * s, GOLD)
    cv.arc(X(158), Y(452), 158 * s, 96 * s, -0.2, 0.7, 14 * s, GOLD_L)
    # Haunches.
    for dx in (-152, 152):
        cv.ellipse(X(dx), Y(478), 106 * s, 132 * s, INK)
        cv.ellipse(X(dx), Y(478), 93 * s, 119 * s, GOLD_D)
    # Body, chest out like a medal ceremony.
    cv.ellipse(X(0), Y(386), 176 * s, 228 * s, INK)
    cv.ellipse(X(0), Y(386), 163 * s, 215 * s, GOLD)
    cv.ellipse(X(0), Y(428), 106 * s, 168 * s, CREAM)
    for i in range(5):
        yy = Y(306 + i * 47)
        cv.line(X(-58), yy, X(0), yy + 31 * s, 6 * s, GOLD_L)
        cv.line(X(0), yy + 31 * s, X(58), yy, 6 * s, GOLD_L)
    # Front legs: tapered, planted, prim.
    for dx in (-80, 80):
        cv.poly([(X(dx - 38), Y(438)), (X(dx + 38), Y(438)),
                 (X(dx + 27), Y(612)), (X(dx - 27), Y(612))], INK)
        cv.poly([(X(dx - 26), Y(448)), (X(dx + 26), Y(448)),
                 (X(dx + 17), Y(602)), (X(dx - 17), Y(602))], GOLD)
        cv.ellipse(X(dx), Y(622), 54 * s, 31 * s, INK)
        cv.ellipse(X(dx), Y(618), 46 * s, 25 * s, GOLD_L)
        for t in (-19, 0, 19):
            cv.line(X(dx + t), Y(604), X(dx + t), Y(630), 5 * s, INK)
    # One paw crossed over the other. The denial pose.
    cv.ellipse(X(4), Y(610), 64 * s, 31 * s, INK)
    cv.ellipse(X(4), Y(606), 56 * s, 25 * s, GOLD_L)
    for t in (-25, 0, 25):
        cv.line(X(4 + t), Y(594), X(4 + t), Y(622), 5 * s, INK)
    # Long floppy retriever ears with feathering.
    for dx, rot in ((-150, 0.22), (150, -0.22)):
        cv.ellipse(X(dx), Y(132), 63 * s, 130 * s, INK, rot=rot)
        cv.ellipse(X(dx), Y(132), 51 * s, 118 * s, GOLD_D, rot=rot)
        for i in range(3):
            cv.line(X(dx - 20 + i * 20), Y(178), X(dx - 24 + i * 22),
                    Y(224), 5 * s, GOLD)
    # Head, chin high.
    cv.ellipse(X(0), Y(106), 159 * s, 141 * s, INK)
    cv.ellipse(X(0), Y(106), 147 * s, 129 * s, GOLD)
    cv.ellipse(X(0), Y(50), 118 * s, 72 * s, GOLD_L)
    # Muzzle and nose.
    cv.ellipse(X(0), Y(170), 93 * s, 67 * s, INK)
    cv.ellipse(X(0), Y(166), 83 * s, 58 * s, CREAM)
    cv.ellipse(X(0), Y(133), 35 * s, 26 * s, INK)
    cv.ellipse(X(-12), Y(125), 11 * s, 7 * s, (122, 112, 110))
    # The smug grin, one corner kicked up, tongue tip out.
    cv.arc(X(-6), Y(160), 53 * s, 35 * s, 0.12 * math.pi, 0.86 * math.pi,
           8 * s, INK)
    cv.line(X(45), Y(180), X(68), Y(159), 8 * s, INK)
    cv.ellipse(X(29), Y(199), 27 * s, 13 * s, PINK)
    # Side-eye: pupils slid hard away, lids half down, brows up.
    for dx in (-67, 67):
        cv.ellipse(X(dx), Y(90), 31 * s, 33 * s, INK)
        cv.ellipse(X(dx), Y(90), 25 * s, 27 * s, (255, 255, 255))
        cv.ellipse(X(dx - 14), Y(86), 12 * s, 15 * s, INK)
        cv.ellipse(X(dx - 18), Y(79), 4 * s, 5 * s, (255, 255, 255))
        cv.poly([(X(dx - 31), Y(58)), (X(dx + 31), Y(58)),
                 (X(dx + 31), Y(74)), (X(dx - 31), Y(82))], GOLD)
        cv.line(X(dx - 31), Y(80), X(dx + 31), Y(72), 7 * s, INK)
        cv.arc(X(dx), Y(38), 35 * s, 19 * s, 1.08 * math.pi,
               1.92 * math.pi, 8 * s, INK)
    # Blush: the portrait of innocence.
    cv.ellipse(X(-106), Y(152), 27 * s, 15 * s, PINK)
    cv.ellipse(X(106), Y(152), 27 * s, 15 * s, PINK)


def speech_bubble(cv):
    # The official statement.
    cv.poly([(672, 200), (578, 268), (712, 240)], INK)
    cv.poly([(678, 206), (596, 262), (708, 236)], (255, 255, 255))
    cv.ellipse(800, 138, 204, 98, INK)
    cv.ellipse(800, 138, 192, 86, (255, 255, 255))
    draw_text(cv, "I WAS", 800, 106, 6, INK)
    draw_text(cv, "NAPPING.", 800, 164, 6, INK)


def fabric_scraps(cv, rng):
    # Red scraps in the white drifts: this was a cushion, once.
    for _ in range(7):
        cx, cy = rng.uniform(90, 940), rng.uniform(830, 965)
        w, h = rng.uniform(18, 32), rng.uniform(8, 14)
        a = rng.uniform(0, math.pi)
        pts = []
        for dx, dy in ((-w, -h), (w, -h * 0.4), (w * 0.6, h), (-w * 0.7, h * 0.6)):
            pts.append((cx + dx * math.cos(a) - dy * math.sin(a),
                        cy + dx * math.sin(a) + dy * math.cos(a)))
        cv.poly(pts, INK)
        inner = [(cx + (px - cx) * 0.78, cy + (py - cy) * 0.78) for px, py in pts]
        cv.poly(inner, SOFA)


def main():
    rng = random.Random(20261216)
    cv = Canvas(WALL)
    room(cv)
    sofa(cv)
    # Fluff already on the seat before the star takes his place.
    fluff_cloud(cv, 196, 660, 54)
    fluff_cloud(cv, 316, 700, 44)
    dog(cv)
    # The wig of evidence, perched high so the side-eye stays clear.
    fluff_cloud(cv, 414, 162, 56)
    fluff_cloud(cv, 326, 190, 27)
    fluff_cloud(cv, 506, 184, 30)
    speech_bubble(cv)
    # Foreground drifts, notched low in the middle so the planted
    # paws stay visible above the sea of stuffing.
    for cx, cy, s in [(128, 912, 92), (308, 958, 104), (700, 952, 108),
                      (908, 900, 88), (520, 972, 84), (452, 902, 46)]:
        fluff_cloud(cv, cx, cy, s)
    fabric_scraps(cv, rng)
    # A few airborne tufts, clustered near the blast, not confetti.
    for cx, cy, s in [(664, 540, 30), (806, 512, 26), (916, 560, 24),
                      (150, 560, 26), (240, 470, 22), (586, 448, 20)]:
        fluff_cloud(cv, cx, cy, s)
    os.makedirs("/output", exist_ok=True)
    size = cv.save("/output/entry.png")
    print("entry.png", W, H, size)


if __name__ == "__main__":
    main()
