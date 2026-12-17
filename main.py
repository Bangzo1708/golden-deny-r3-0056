#!/usr/bin/env python3
"""Editorial cartoon: a golden retriever denying everything.

Stdlib only. Draws procedurally at 2x and box-downsamples for clean
anti-aliased edges, then writes a 1024x1024 PNG by hand.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS
px = bytearray(CW * CH * 3)

# palette
INK = (43, 26, 18)
WALL = (250, 231, 194)
WALL2 = (244, 214, 166)
FLOOR = (176, 106, 66)
FLOOR2 = (158, 92, 55)
RUG = (201, 79, 66)
RUG2 = (176, 61, 52)
TEAL = (20, 102, 107)
TEAL_D = (13, 74, 84)
TEAL_L = (35, 130, 133)
GOLD = (233, 163, 61)
GOLD_D = (198, 123, 46)
GOLD_L = (246, 195, 106)
CREAM = (253, 231, 180)
FLUFF = (255, 253, 245)
FLUFF_S = (224, 236, 238)
PINK = (232, 130, 120)
WHITE = (255, 255, 255)


def put(x, y, c):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        px[i:i + 3] = bytes(c)


def rect(x0, y0, x1, y1, c):
    x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
    row = bytes(c) * max(0, min(x1, CW) - max(x0, 0))
    for y in range(max(y0, 0), min(y1, CH)):
        i = (y * CW + max(x0, 0)) * 3
        px[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, c, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt(rx * rx + ry * ry)
    x0, x1 = int(cx - ext), int(cx + ext)
    y0, y1 = int(cy - ext), int(cy + ext)
    for y in range(max(y0, 0), min(y1 + 1, CH)):
        dy = y - cy
        # solve row span in rotated frame approximately via sampling bounds
        # direct per-pixel test is fine at this size for our shape count
        base = y * CW * 3
        for x in range(max(x0, 0), min(x1 + 1, CW)):
            dx = x - cx
            u = (dx * cr + dy * sr) / rx
            v = (-dx * sr + dy * cr) / ry
            if u * u + v * v <= 1.0:
                i = base + x * 3
                px[i:i + 3] = bytes(c)


def circle(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def poly(points, c):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(max(y0, 0), min(y1 + 1, CH)):
        nodes = []
        for i in range(n):
            x_a, y_a = pts[i]
            x_b, y_b = pts[(i + 1) % n]
            if (y_a <= y < y_b) or (y_b <= y < y_a):
                nodes.append(x_a + (y - y_a) / (y_b - y_a) * (x_b - x_a))
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            xa, xb = int(nodes[k]), int(nodes[k + 1])
            xa, xb = max(xa, 0), min(xb, CW - 1)
            if xb >= xa:
                i = (y * CW + xa) * 3
                px[i:i + (xb - xa + 1) * 3] = bytes(c) * (xb - xa + 1)


def line(x0, y0, x1, y1, width, c):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, c)


def stroke(points, width, c, close=False):
    pts = list(points) + ([points[0]] if close else [])
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], width, c)


def bez(p0, p1, p2, p3, width, c):
    prev = p0
    for i in range(1, 41):
        t = i / 40
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        line(prev[0], prev[1], x, y, width, c)
        prev = (x, y)


def rrect(x0, y0, x1, y1, r, c):
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, c)


def outlined_ellipse(cx, cy, rx, ry, fill, ow=7, rot=0.0):
    ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
    ellipse(cx, cy, rx - ow / 2, ry - ow / 2, fill, rot)


def outlined_poly(points, fill, ow=7):
    poly(points, fill)
    stroke(points, ow, INK, close=True)


def fluff_puff(cx, cy, r, seed=0):
    """One cloud of stuffing: overlapping lobes, ink outline, soft shade."""
    lobes = [(-0.62, 0.18, 0.55), (-0.25, -0.28, 0.62), (0.28, -0.32, 0.66),
             (0.66, 0.10, 0.52), (0.05, 0.28, 0.62), (-0.45, -0.05, 0.5),
             (0.48, 0.34, 0.45)]
    for dx, dy, rr in lobes:
        circle(cx + dx * r, cy + dy * r, rr * r + 4, INK)
    for dx, dy, rr in lobes:
        circle(cx + dx * r, cy + dy * r, rr * r, FLUFF)
    # shade crescents low on a couple of lobes
    ellipse(cx - 0.2 * r, cy + 0.48 * r, 0.36 * r, 0.1 * r, FLUFF_S)
    ellipse(cx + 0.45 * r, cy + 0.44 * r, 0.24 * r, 0.09 * r, FLUFF_S)
    ellipse(cx - 0.28 * r, cy - 0.34 * r, 0.3 * r, 0.14 * r, WHITE)


def feather(cx, cy, ang, s=1.0):
    cr, sr = math.cos(ang), math.sin(ang)
    def tr(x, y):
        return (cx + (x * cr - y * sr) * s, cy + (x * sr + y * cr) * s)
    pts = [tr(-34, 0), tr(-12, -13), tr(20, -10), tr(38, 0), tr(18, 11), tr(-14, 12)]
    outlined_poly(pts, FLUFF, 5)
    a, b = tr(-36, 0), tr(40, 0)
    line(a[0], a[1], b[0], b[1], 4, FLUFF_S)


FONT = {
    'I': ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ' ': ["00000"] * 7,
}


def text(s, cx, cy, scale, c):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 7 * scale / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    rect(x + gx * scale, y + gy * scale,
                         x + (gx + 1) * scale, y + (gy + 1) * scale, c)
        x += 6 * scale


def draw():
    # ---- room ----
    rect(0, 0, 1024, 1024, WALL)
    for i in range(9):  # faint wallpaper stripes
        rect(40 + i * 118, 0, 84 + i * 118, 790, WALL2)
    rect(0, 790, 1024, 1024, FLOOR)
    for i in range(5):
        line(0, 830 + i * 46, 1024, 830 + i * 46, 5, FLOOR2)
    line(0, 790, 1024, 790, 8, INK)
    # crooked picture frame, knocked askew by the "accident"
    frame = [(806, 96), (962, 66), (988, 222), (832, 252)]
    outlined_poly(frame, (146, 94, 52), 7)
    inner = [(828, 116), (944, 92), (962, 204), (846, 228)]
    outlined_poly(inner, (168, 205, 220), 5)
    circle(930, 128, 20, (246, 195, 80))
    poly([(846, 228), (892, 150), (922, 196), (944, 160), (962, 204)], (92, 140, 96))
    # rug
    outlined_ellipse(512, 928, 470, 96, RUG, 8)
    ellipse(512, 928, 392, 68, RUG2)
    ellipse(512, 928, 300, 44, RUG)

    # ---- sofa ----
    rrect(66, 372, 958, 800, 64, INK)
    rrect(76, 382, 948, 790, 56, TEAL)
    # back cushions, left and right of the dog
    rrect(104, 410, 356, 646, 44, TEAL_L)
    stroke([(104, 452), (104, 604)], 6, TEAL_D)
    rrect(668, 410, 920, 646, 44, TEAL_L)
    # tuft buttons
    for bx, by in [(180, 500), (282, 500), (742, 500), (844, 500)]:
        circle(bx, by, 10, TEAL_D)
    # arms
    rrect(52, 540, 196, 806, 58, INK)
    rrect(62, 550, 186, 796, 50, TEAL_D)
    ellipse(124, 580, 52, 34, TEAL_L)
    rrect(828, 540, 972, 806, 58, INK)
    rrect(838, 550, 962, 796, 50, TEAL_D)
    ellipse(900, 580, 52, 34, TEAL_L)
    # seat base
    rrect(150, 700, 874, 812, 34, TEAL_D)
    # sofa feet
    rect(120, 806, 168, 848, INK)
    rect(856, 806, 904, 848, INK)

    # ---- exploded centre cushion: the crater the dog sits in ----
    # dark hollow where the cushion used to be
    outlined_ellipse(512, 742, 300, 112, (8, 52, 60), 8)
    # torn halves flung outward, jagged ripped edges facing the dog,
    # big enough to read at a glance either side of the body
    left_torn = [(168, 596), (368, 556), (322, 618), (392, 646), (316, 692),
                 (386, 730), (306, 776), (352, 824), (180, 824), (150, 700)]
    outlined_poly(left_torn, TEAL_L, 9)
    right_torn = [(856, 596), (656, 556), (702, 618), (632, 646), (708, 692),
                  (638, 730), (718, 776), (672, 824), (844, 824), (874, 700)]
    outlined_poly(right_torn, TEAL_L, 9)
    # pale inner lining + burst stitching along both rips
    stroke([(336, 600), (322, 618), (392, 646), (316, 692), (386, 730),
            (306, 776)], 16, CREAM)
    stroke([(688, 600), (702, 618), (632, 646), (708, 692), (638, 730),
            (718, 776)], 16, CREAM)
    for sx, sy in [(338, 592), (352, 640), (332, 700), (348, 752)]:
        line(sx - 12, sy, sx + 12, sy + 8, 6, INK)
    for sx, sy in [(686, 592), (672, 640), (692, 700), (676, 752)]:
        line(sx + 12, sy, sx - 12, sy + 8, 6, INK)
    # stuffing erupting out of both rips, behind the dog
    fluff_puff(302, 648, 54)
    fluff_puff(722, 648, 54)
    fluff_puff(288, 756, 50)
    fluff_puff(736, 756, 50)

    # ---- tail plume sweeping out to the right ----
    outlined_ellipse(782, 792, 138, 54, GOLD_L, 8, rot=-0.22)
    bez((680, 786), (776, 752), (844, 756), (896, 778), 6, GOLD_D)
    bez((684, 812), (772, 792), (834, 796), (878, 812), 6, GOLD_D)

    # ---- body: sitting upright like a statue in the crater ----
    body = [(512, 470), (632, 540), (676, 700), (664, 846), (360, 846),
            (348, 700), (392, 540)]
    outlined_poly(body, GOLD, 9)
    # haunches
    outlined_ellipse(392, 768, 96, 92, GOLD, 8, rot=0.35)
    outlined_ellipse(632, 768, 96, 92, GOLD, 8, rot=-0.35)
    ellipse(392, 752, 62, 58, GOLD_L, rot=0.35)
    ellipse(632, 752, 62, 58, GOLD_L, rot=-0.35)
    # feathered cream chest, zig-zag bottom edge
    chest = [(512, 520), (592, 580), (578, 700), (548, 668), (522, 716),
             (496, 668), (468, 712), (442, 664), (436, 580)]
    poly(chest, CREAM)
    stroke(chest[1:3] + chest[3:], 5, GOLD_D)
    # front legs: two proud pillars
    for lx in (452, 572):
        rrect(lx - 42, 660, lx + 42, 862, 36, INK)
        rrect(lx - 34, 668, lx + 34, 854, 30, GOLD_L)
    # paws planted in the fluff
    for lx in (452, 572):
        outlined_ellipse(lx, 862, 58, 34, CREAM, 8)
        line(lx - 20, 842, lx - 20, 866, 6, INK)
        line(lx + 20, 842, lx + 20, 866, 6, INK)
    # red collar with a tag: a pet, not a wild animal
    bez((424, 512), (470, 556), (554, 556), (600, 512), 26, RUG)
    circle(512, 560, 21, INK)
    circle(512, 560, 16, (246, 195, 80))
    circle(512, 560, 6, GOLD_D)

    # ---- head ----
    # floppy ears first, behind the skull
    outlined_ellipse(330, 356, 78, 150, GOLD_D, 9, rot=0.28)
    outlined_ellipse(694, 356, 78, 150, GOLD_D, 9, rot=-0.28)
    ellipse(338, 380, 42, 104, GOLD, rot=0.28)
    ellipse(686, 380, 42, 104, GOLD, rot=-0.28)
    bez((316, 268), (292, 360), (306, 452), (344, 500), 6, (160, 94, 38))
    bez((708, 268), (732, 360), (718, 452), (680, 500), 6, (160, 94, 38))
    # skull
    outlined_ellipse(512, 330, 196, 182, GOLD, 9)
    ellipse(512, 268, 140, 92, GOLD_L)
    # cheek feathering: soft scallops, not spikes
    for cx, cy in [(368, 448), (388, 492), (656, 448), (636, 492)]:
        ellipse(cx, cy, 34, 26, GOLD_L, rot=0.4 if cx < 512 else -0.4)
    # muzzle
    outlined_ellipse(512, 442, 118, 84, CREAM, 8)
    ellipse(512, 420, 84, 48, (255, 243, 205))
    # nose
    outlined_ellipse(512, 398, 52, 38, (38, 30, 32), 6)
    ellipse(494, 384, 18, 11, (120, 110, 116), rot=-0.4)
    # mouth: one flat, unbothered line, tiny smug lift at the right end
    line(512, 434, 512, 462, 7, INK)
    bez((512, 462), (482, 472), (452, 470), (436, 460), 7, INK)
    bez((512, 462), (546, 474), (578, 468), (594, 452), 7, INK)
    # eyes: big, pupils slid hard to the side under half-lowered lids --
    # the classic guilty side-eye, far too calm
    for ex in (432, 592):
        outlined_ellipse(ex, 322, 42, 48, WHITE, 7)
        circle(ex - 18, 320, 20, INK)
        circle(ex - 25, 311, 7, WHITE)
        ellipse(ex, 276, 44, 22, GOLD_L)        # lid, matches forehead tone
        bez((ex - 42, 292), (ex - 14, 304), (ex + 16, 304), (ex + 42, 290), 8, INK)
    # raised innocent brows
    bez((388, 254), (422, 230), (462, 230), (484, 250), 11, INK)
    bez((540, 250), (562, 230), (602, 230), (636, 254), 11, INK)
    # forehead worry crease, barely there
    bez((478, 196), (500, 186), (524, 186), (546, 196), 6, GOLD_D)
    # blush of innocence
    ellipse(392, 420, 30, 17, PINK, rot=0.3)
    ellipse(632, 420, 30, 17, PINK, rot=-0.3)

    # ---- fluff everywhere ----
    # halo of floating puffs around the head
    for cx, cy, r in [(238, 210, 44), (786, 196, 50), (168, 392, 40),
                      (856, 404, 44), (300, 96, 36), (724, 88, 40)]:
        fluff_puff(cx, cy, r)
    # a puff perched on top of the head like a guilty hat
    fluff_puff(560, 140, 52)
    # drifts burying the sofa seat and spilling to the floor
    for cx, cy, r in [(226, 848, 80), (798, 848, 80), (360, 912, 74),
                      (664, 912, 74), (512, 944, 82), (142, 932, 58),
                      (882, 932, 58)]:
        fluff_puff(cx, cy, r)
    # paws planted proudly ON TOP of the drift, toes showing
    for lx in (452, 572):
        outlined_ellipse(lx, 856, 60, 36, CREAM, 8)
        line(lx - 21, 834, lx - 21, 862, 6, INK)
        line(lx + 21, 834, lx + 21, 862, 6, INK)
    # stray feathers drifting
    feather(196, 300, 0.5)
    feather(830, 300, -0.4)
    feather(262, 560, 0.9, 0.8)
    feather(770, 560, -0.8, 0.8)
    # the smoking gun: one feather stuck right on the nose
    feather(556, 368, -0.55, 1.25)
    # small bits stuck to ears and chest
    fluff_puff(322, 470, 30)
    fluff_puff(500, 640, 30)

    # ---- speech bubble: the denial itself ----
    bubble = [(44, 44), (462, 44), (462, 182), (306, 182), (396, 262),
              (240, 182), (44, 182)]
    outlined_poly(bubble, WHITE, 9)
    text("IT WAS", 253, 88, 6, INK)
    text("LIKE THAT.", 253, 140, 6, INK)


def write_png(path):
    # box downsample 2x -> 1x
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for ch in range(3):
                raw.append((px[i0 + ch] + px[i0 + 3 + ch] +
                            px[i1 + ch] + px[i1 + 3 + ch] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    draw()
    write_png(out)


if __name__ == "__main__":
    main()
