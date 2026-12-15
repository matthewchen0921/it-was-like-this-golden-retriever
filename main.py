#!/usr/bin/env python3
"""It Was Like This When I Got Here.

An editorial cartoon for "Deny Everything: The Golden Retriever Sofa
Cushion Contest": a golden retriever sits bolt upright, chin high and
eyes sliding sideways, in the exact centre of a sofa cushion that has
well and truly exploded. Fluff drifts across the floor, puffs still
hang in the air, a blob of stuffing is worn like a hat, and the dog's
only statement is the speech bubble: "I FOUND IT LIKE THIS."
The pose says proud, the evidence says otherwise, and the dog
is not moving.

Pure standard library (no Pillow in the grading sandbox): flat shapes
are rasterised at 2x and box-downsampled to a 1024x1024 PNG written to
/output/entry.png (or ./entry.png when /output is not writable).
Deterministic, no network, no randomness without a fixed seed.
"""
import math
import os
import random
import struct
import zlib

S = 2                       # supersample factor
W = H = 1024 * S

INK = (43, 42, 54)          # blue-black cartoon ink
WALL = (247, 231, 205)      # warm cream
WALL_DOT = (240, 216, 178)
FLOOR = (196, 138, 92)      # warm wood
FLOOR_LINE = (172, 114, 70)
RUG = (214, 96, 74)         # coral
RUG_IN = (228, 124, 96)
TEAL = (38, 122, 116)       # sofa
TEAL_L = (62, 150, 140)
TEAL_D = (26, 92, 88)
TEAL_XD = (18, 68, 66)
GOLD = (233, 164, 62)       # retriever coat
GOLD_L = (246, 196, 104)
GOLD_D = (199, 128, 40)
CREAM = (255, 240, 208)     # chest, muzzle
FLUFF = (255, 255, 255)
FLUFF_SH = (214, 228, 234)  # shaded side of the stuffing
BLUSH = (244, 160, 130)
WHITE = (255, 255, 255)


class Canvas:
    """A tiny RGB rasteriser: scanline fills, stamped thick strokes."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def fill_all(self, col):
        self.buf[:] = bytes(col) * (W * H)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * S), int((y + h) * S)):
            self._span(yy, x * S, (x + w) * S - 1, col)

    def polygon(self, pts, col):
        """Even-odd scanline fill; pts in 1024-space."""
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(max(0, int(min(ys))), min(H - 1, int(max(ys)))):
            yc = yy + 0.5
            nodes = []
            for i in range(len(p)):
                x0, y0 = p[i]
                x1, y1 = p[(i + 1) % len(p)]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, nodes[i], nodes[i + 1], col)

    def ellipse(self, cx, cy, rx, ry, col):
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            t = (yy / S - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, (cx - dx) * S, (cx + dx) * S, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def stamp(self, cx, cy, r, col):
        self.circle(cx, cy, r, col)

    def line(self, pts, width, col, closed=False):
        """Thick polyline: circles stamped along each segment."""
        seq = list(pts) + ([pts[0]] if closed else [])
        r = width / 2
        for i in range(len(seq) - 1):
            x0, y0 = seq[i]
            x1, y1 = seq[i + 1]
            steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.6)))
            for k in range(steps + 1):
                t = k / steps
                self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, col)

    def shape(self, pts, col, ink=INK, lw=7):
        """Filled polygon with a confident ink outline."""
        self.polygon(pts, col)
        self.line(pts, lw, ink, closed=True)

    def blob_shape(self, cx, cy, rx, ry, col, ink=INK, lw=7):
        """Filled ellipse with ink outline (ink ellipse behind)."""
        self.ellipse(cx, cy, rx + lw / 2, ry + lw / 2, ink)
        self.ellipse(cx, cy, rx, ry, col)


def bez(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def rounded_rect(x, y, w, h, r, n=6):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def rot_ellipse_pts(cx, cy, rx, ry, deg, n=36):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + rx * math.cos(t) * ca - ry * math.sin(t) * sa,
             cy + rx * math.cos(t) * sa + ry * math.sin(t) * ca)
            for t in (2 * math.pi * i / n for i in range(n))]


def fluff(c, cx, cy, scale, rng, ink_lw=6):
    """One cloud of cushion stuffing: inked union of circles, shaded base."""
    puffs = []
    for dx, dy, r in ((-0.62, 0.18, 0.52), (-0.3, -0.22, 0.62),
                      (0.05, -0.38, 0.7), (0.42, -0.2, 0.6),
                      (0.68, 0.16, 0.48), (0.0, 0.22, 0.66),
                      (-0.38, 0.34, 0.45), (0.4, 0.36, 0.44)):
        jx = rng.uniform(-0.06, 0.06)
        jy = rng.uniform(-0.05, 0.05)
        puffs.append((cx + (dx + jx) * scale, cy + (dy + jy) * scale,
                      r * scale))
    for x, y, r in puffs:
        c.circle(x, y, r + ink_lw / 2, INK)
    for x, y, r in puffs:
        c.circle(x, y, r, FLUFF)
    # soft shading along the underside, kept inside the silhouette
    for x, y, r in puffs:
        if y > cy:
            c.ellipse(x, y + r * 0.42, r * 0.72, r * 0.34, FLUFF_SH)
    for x, y, r in puffs:
        if y <= cy:
            c.circle(x - r * 0.18, y - r * 0.2, r * 0.55, FLUFF)


# --- a small stroke font for the speech bubble (uppercase + . !) ----------
# Each glyph: list of strokes, each stroke a list of (x, y) in a 0..4 x 0..6
# grid, y down. Drawn with round stamps so it reads as hand lettering.
FONT = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(0.9, 4), (3.1, 4)]],
    "C": [[(3.8, 1.2), (2.6, 0.1), (1.2, 0.3), (0.2, 1.8), (0.2, 4.2),
           (1.2, 5.7), (2.6, 5.9), (3.8, 4.8)]],
    "D": [[(0.2, 6), (0.2, 0), (2.2, 0), (3.7, 1.4), (3.7, 4.6),
           (2.2, 6), (0.2, 6)]],
    "E": [[(3.8, 0), (0.2, 0), (0.2, 6), (3.8, 6)], [(0.2, 3), (3.2, 3)]],
    "F": [[(3.8, 0), (0.2, 0), (0.2, 6)], [(0.2, 3), (3.1, 3)]],
    "G": [[(3.8, 1.2), (2.6, 0.1), (1.2, 0.3), (0.2, 1.8), (0.2, 4.2),
           (1.2, 5.7), (2.8, 5.9), (3.9, 4.6), (3.9, 3.4), (2.4, 3.4)]],
    "H": [[(0.2, 0), (0.2, 6)], [(3.8, 0), (3.8, 6)], [(0.2, 3), (3.8, 3)]],
    "I": [[(2, 0), (2, 6)], [(0.7, 0), (3.3, 0)], [(0.7, 6), (3.3, 6)]],
    "K": [[(0.2, 0), (0.2, 6)], [(3.8, 0), (0.4, 3.2)], [(1.2, 2.6), (3.9, 6)]],
    "L": [[(0.2, 0), (0.2, 6), (3.8, 6)]],
    "N": [[(0.2, 6), (0.2, 0), (3.8, 6), (3.8, 0)]],
    "O": [[(2, 0), (3.4, 0.6), (4, 2.2), (4, 3.8), (3.4, 5.4), (2, 6),
           (0.6, 5.4), (0, 3.8), (0, 2.2), (0.6, 0.6), (2, 0)]],
    "R": [[(0.2, 6), (0.2, 0), (2.6, 0), (3.8, 1), (3.8, 2.2), (2.6, 3.1),
           (0.2, 3.1)], [(2.2, 3.1), (3.9, 6)]],
    "S": [[(3.8, 1.1), (2.7, 0.1), (1.1, 0.2), (0.3, 1.4), (0.8, 2.7),
           (3.2, 3.5), (3.8, 4.7), (2.9, 5.9), (1.1, 5.9), (0.2, 4.9)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0.2, 0), (0.2, 4.4), (1.1, 5.8), (2.9, 5.8), (3.8, 4.4),
           (3.8, 0)]],
    "W": [[(0, 0), (0.9, 6), (2, 2.2), (3.1, 6), (4, 0)]],
    ".": [[(2, 5.8), (2, 6)]],
    "!": [[(2, 0), (2, 4.2)], [(2, 5.7), (2, 6)]],
}


def text(c, s, cx, y, size, col=INK, weight=6.5):
    """Centred hand-lettered line; size = cap height in 1024-space."""
    unit = size / 6
    advance = 5.0 * unit
    x = cx - advance * len(s) / 2 + 0.7 * unit
    for ch in s:
        for stroke in FONT.get(ch, []):
            c.line([(x + gx * unit, y + gy * unit) for gx, gy in stroke],
                   weight, col)
        x += advance


def draw(c):
    rng = random.Random(20261215)

    # --- room -------------------------------------------------------------
    c.fill_all(WALL)
    for gy in range(46, 760, 92):                    # wallpaper dots
        for gx in range(46 + (46 if (gy // 92) % 2 else 0), 1024, 92):
            c.circle(gx, gy, 7, WALL_DOT)
    c.rect(0, 758, 1024, 266, FLOOR)
    for i, fy in enumerate(range(800, 1024, 56)):    # floorboards
        c.line([(0, fy), (1024, fy)], 4, FLOOR_LINE)
        c.line([((i * 337) % 1024, fy), ((i * 337) % 1024, fy + 56)],
               4, FLOOR_LINE)
    c.line([(0, 758), (1024, 758)], 8, INK)
    c.ellipse(512, 892, 448, 112, RUG)               # rug
    c.ellipse(512, 892, 448, 112, RUG)
    c.line(rot_ellipse_pts(512, 892, 448, 112, 0, 64), 7, INK, closed=True)
    c.line(rot_ellipse_pts(512, 892, 388, 88, 0, 64), 6, RUG_IN, closed=True)

    # crooked picture frame, knocked askew by the blast
    frame = [(84, 96), (262, 66), (292, 238), (114, 268)]
    c.shape(frame, (250, 244, 230), lw=10)
    inner = [(108, 112), (248, 88), (272, 222), (132, 246)]
    c.polygon(inner, (168, 214, 226))
    c.circle(218, 128, 20, (250, 196, 84))           # sun in the picture
    c.polygon([(112, 238), (176, 168), (224, 238)], (96, 168, 116))
    c.polygon([(186, 240), (238, 184), (270, 228)], (74, 146, 100))
    c.line(inner, 6, INK, closed=True)

    # --- sofa -------------------------------------------------------------
    for lx in (168, 826):                            # stubby wooden legs
        c.shape([(lx, 788), (lx + 34, 788), (lx + 28, 842), (lx + 6, 842)],
                (120, 76, 44), lw=6)
    c.shape(rounded_rect(118, 318, 788, 330, 56), TEAL, lw=9)   # backrest
    # the two surviving back cushions, seams and buttons intact
    for x in (150, 646):
        c.shape(rounded_rect(x, 348, 228, 252, 40), TEAL_L, lw=7)
        c.line(rounded_rect(x + 22, 370, 184, 208, 30), 4, TEAL_D,
               closed=True)
        for bx, by in ((x + 66, 436), (x + 162, 436), (x + 114, 512)):
            c.circle(bx, by, 9, TEAL_D)
    # centre back cushion: burst seam, fabric flaps curling away
    c.polygon([(398, 348), (512, 402), (626, 348), (626, 600), (398, 600)],
              TEAL_D)
    flap_l = [(398, 348), (462, 430), (420, 452), (478, 520), (408, 560),
              (448, 600), (398, 600)]
    flap_r = [(626, 348), (562, 430), (604, 452), (546, 520), (616, 560),
              (576, 600), (626, 600)]
    c.shape(flap_l, TEAL_L, lw=7)
    c.shape(flap_r, TEAL_L, lw=7)
    # seat front panel
    c.shape(rounded_rect(150, 628, 724, 176, 34), TEAL, lw=9)
    c.line([(182, 700), (842, 700)], 5, TEAL_D)
    # arms with rolled tops
    for x in (66, 810):
        c.shape(rounded_rect(x, 486, 148, 318, 44), TEAL, lw=9)
        c.blob_shape(x + 74, 492, 76, 48, TEAL_L, lw=8)
        c.line(rot_ellipse_pts(x + 74, 492, 42, 24, 0), 5, TEAL_D,
               closed=True)
        c.line(rounded_rect(x + 24, 560, 100, 216, 30), 5, TEAL_D,
               closed=True)

    # --- the exploded centre cushion --------------------------------------
    # the crater itself: a proud mound of stuffing the dog is enthroned on
    fluff(c, 512, 656, 238, rng, ink_lw=8)
    fluff(c, 322, 676, 112, rng)
    fluff(c, 702, 676, 112, rng)
    # torn seat-cushion flaps kicked out to either side of the crater,
    # burst seam and all, draped over the stuffing
    c.shape([(356, 606), (282, 566), (300, 624), (248, 640), (304, 682),
             (272, 722), (356, 706), (376, 652)], TEAL_L, lw=7)
    c.shape([(668, 606), (742, 566), (724, 624), (776, 640), (720, 682),
             (752, 722), (668, 706), (648, 652)], TEAL_L, lw=7)
    c.line(bez((344, 622), (312, 648), (318, 682), (348, 694)), 5, TEAL_XD)
    c.line(bez((680, 622), (712, 648), (706, 682), (676, 694)), 5, TEAL_XD)
    # stuffing spilling over the front edge, down to the rug
    fluff(c, 512, 776, 132, rng)
    fluff(c, 446, 846, 104, rng)
    fluff(c, 592, 850, 96, rng)

    # --- the dog ----------------------------------------------------------
    # haunches planted wide in the fluff
    c.blob_shape(384, 690, 112, 98, GOLD, lw=9)
    c.blob_shape(640, 690, 112, 98, GOLD, lw=9)
    # tail sweeping out to the right over the fluff, entirely unbothered
    tail = (bez((660, 724), (788, 772), (856, 692), (830, 592)) +
            bez((830, 592), (872, 700), (782, 806), (664, 766)))
    c.shape(tail, GOLD_L, lw=8)
    for t in (0.3, 0.55, 0.8):
        i = int(t * (len(tail) - 1))
        c.line([tail[i], (tail[i][0] - 28, tail[i][1] + 28)], 5, GOLD_D)
    # hind paws poking out at the base, toes up
    c.shape(rot_ellipse_pts(322, 776, 52, 28, -18), GOLD_L, lw=8)
    c.shape(rot_ellipse_pts(702, 776, 52, 28, 18), GOLD_L, lw=8)
    c.line(bez((330, 640), (300, 712), (348, 772), (420, 776)), 6, GOLD_D)
    c.line(bez((694, 640), (724, 712), (676, 772), (604, 776)), 6, GOLD_D)
    # upright torso, chest out
    torso = (bez((512, 404), (646, 430), (668, 580), (632, 716)) +
             [(392, 716)] +
             bez((392, 716), (356, 580), (378, 430), (512, 404)))
    c.shape(torso, GOLD, lw=9)
    chest = (bez((512, 470), (596, 500), (604, 624), (566, 716)) +
             [(458, 716)] +
             bez((458, 716), (420, 624), (428, 500), (512, 470)))
    c.polygon(chest, CREAM)
    for i in range(5):                               # chest feathering
        y = 540 + i * 36
        c.line(bez((472, y), (512, y + 22), (552, y), (552, y)), 5, GOLD_L)
    # front legs straight down, paws neatly together on the evidence
    for x in (438, 526):
        c.shape(rounded_rect(x, 596, 60, 152, 26), GOLD_L, lw=8)
        c.blob_shape(x + 30, 752, 46, 27, GOLD_L, lw=8)
        for tx in (-15, 0, 15):
            c.line([(x + 30 + tx, 738), (x + 30 + tx, 756)], 5, GOLD_D)
    # ears: long, floppy, darker than the coat
    c.shape(rot_ellipse_pts(384, 398, 58, 128, 14), GOLD_D, lw=9)
    c.shape(rot_ellipse_pts(640, 398, 58, 128, -14), GOLD_D, lw=9)
    c.line(bez((376, 320), (356, 420), (372, 500), (402, 516)), 6,
           (168, 102, 30))
    c.line(bez((648, 320), (668, 420), (652, 500), (622, 516)), 6,
           (168, 102, 30))
    # head held high
    c.blob_shape(512, 356, 148, 132, GOLD, lw=9)
    c.ellipse(512, 286, 104, 52, GOLD_L)              # sunlit crown
    c.ellipse(404, 428, 34, 22, BLUSH)                # cheeks
    c.ellipse(620, 428, 34, 22, BLUSH)
    # muzzle, nose, and the smallest possible smug smile
    c.blob_shape(512, 428, 88, 62, CREAM, lw=8)
    c.blob_shape(512, 398, 34, 24, INK, lw=4)
    c.ellipse(500, 390, 12, 7, (120, 118, 138))       # nose shine
    c.line([(512, 420), (512, 444)], 6, INK)
    c.line(bez((512, 444), (534, 462), (564, 460), (576, 440)), 7, INK)
    c.line(bez((512, 444), (496, 456), (478, 454), (470, 442)), 6, INK)
    # eyes sliding sideways, away from the cushion, away from you
    for ex, brow_y in ((452, 292), (572, 282)):
        c.blob_shape(ex, 344, 30, 26, WHITE, lw=7)
        c.circle(ex - 13, 348, 11, INK)               # pupil, far left
        c.circle(ex - 17, 343, 4, WHITE)
        lid = [(ex - 32, 330), (ex + 32, 324), (ex + 32, 306),
               (ex - 32, 306)]
        c.polygon(lid, GOLD)                          # heavy, calm lids
        c.line(bez((ex - 30, 330), (ex, 320), (ex + 30, 324),
                   (ex + 30, 324)), 7, INK)
        c.line(bez((ex - 34, brow_y + 14), (ex, brow_y), (ex + 36,
                   brow_y + 8), (ex + 36, brow_y + 8)), 8, GOLD_D)
    # a blob of stuffing worn like a hat, at a jaunty angle
    fluff(c, 446, 224, 64, rng)
    fluff(c, 636, 556, 38, rng)                       # stuck to his chest
    fluff(c, 468, 722, 36, rng)                       # and one front paw

    # --- evidence, everywhere ---------------------------------------------
    fluff(c, 182, 868, 118, rng)                      # floor drifts
    fluff(c, 848, 872, 112, rng)
    fluff(c, 140, 466, 52, rng)                       # on the left arm
    fluff(c, 884, 462, 48, rng)                       # on the right arm
    fluff(c, 268, 296, 48, rng)                       # still airborne
    fluff(c, 762, 326, 42, rng)
    fluff(c, 326, 164, 36, rng)
    fluff(c, 112, 652, 58, rng)
    fluff(c, 916, 656, 54, rng)
    for x, y, r in ((392, 240, 17), (668, 222, 14), (238, 452, 15),
                    (800, 508, 13), (176, 724, 16), (862, 736, 15),
                    (700, 140, 12), (96, 356, 13)):
        fluff(c, x, y, r * 2.1, rng, ink_lw=5)        # small puffs
    for x, y in ((356, 300), (700, 420), (262, 540), (778, 240)):
        c.line(bez((x - 34, y + 18), (x - 8, y - 12), (x + 22, y - 14),
                   (x + 40, y + 6)), 5, (196, 178, 150))  # drift arcs
    # paw prints in the floor fluff, leading straight to the throne
    for x, y, a in ((300, 918, -18), (386, 884, 12), (452, 920, -10)):
        c.ellipse(x, y, 20, 15, FLUFF_SH)
        for dx, dy in ((-20, -16), (-7, -22), (7, -22), (20, -16)):
            c.circle(x + dx, y + dy, 7, FLUFF_SH)

    # --- the statement ------------------------------------------------------
    bubble = rounded_rect(588, 40, 400, 188, 44)
    tail_b = [(648, 214), (726, 220), (600, 404)]
    c.polygon(tail_b, WHITE)
    c.line([(648, 214), (600, 404)], 8, INK)
    c.line([(726, 220), (600, 404)], 8, INK)
    c.shape(bubble, WHITE, lw=9)
    text(c, "I FOUND IT", 788, 70, 46, weight=7.5)
    text(c, "LIKE THIS.", 788, 140, 46, weight=7.5)


def png_bytes(c):
    """Box-downsample 2x and encode a 1024x1024 RGB PNG."""
    raw = bytearray()
    buf = c.buf
    row = W * 3
    for y in range(1024):
        raw.append(0)
        top = (2 * y) * row
        bot = top + row
        for x in range(1024):
            i = top + x * 6
            j = bot + x * 6
            raw += bytes(((buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2,
                          (buf[i + 1] + buf[i + 4] + buf[j + 1] +
                           buf[j + 4]) >> 2,
                          (buf[i + 2] + buf[i + 5] + buf[j + 2] +
                           buf[j + 5]) >> 2))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    c = Canvas()
    draw(c)
    data = png_bytes(c)
    for path in ("/output/entry.png", "entry.png"):
        try:
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            print("wrote", path, len(data), "bytes")
            return
        except OSError:
            continue
    raise SystemExit("could not write entry.png anywhere")


if __name__ == "__main__":
    main()
