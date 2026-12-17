#!/usr/bin/env python3
"""A sleepy owl barista pours her first latte art.

Pure-stdlib storybook illustration. The picture is painted into a
2x supersampled RGB buffer by small flat helpers (disc, quad, stroke,
band), then a 2x2 box shrink makes the 1024x1024 PNG, encoded with
zlib+struct. One output only: MAKEFUN_OUTPUT_DIR/entry.png.
"""

import math
import os
import struct
import zlib

ZOOM = 2                 # supersampling factor
OUT_W, OUT_H = 1024, 1024
PX_W, PX_H = OUT_W * ZOOM, OUT_H * ZOOM

# warm cafe palette
CREAM_TOP = (248, 233, 203)
CREAM_BOT = (240, 210, 164)
SKY_TOP = (196, 228, 234)
SKY_BOT = (234, 246, 241)
BARK = (156, 107, 63)
BARK_DEEP = (138, 90, 51)
BARK_LITE = (192, 138, 78)
TOP_WOOD = (192, 138, 78)
FRONT_WOOD = (169, 113, 61)
FUR = (138, 90, 53)
FUR_DEEP = (110, 69, 38)
FACE = (156, 107, 65)
CREAM_FUR = (242, 223, 192)
APRON_CLOTH = (251, 243, 226)
APRON_DARK = (240, 226, 200)
LEAF = (122, 155, 109)
LEAF_DEEP = (96, 140, 78)
ORANGE = (236, 150, 58)
ORANGE_DEEP = (178, 100, 30)
METAL = (201, 205, 211)
METAL_DEEP = (154, 160, 168)
METAL_LITE = (232, 235, 239)
MILK_WHITE = (255, 253, 246)
TERRA = (201, 111, 74)
TERRA_DEEP = (178, 90, 56)
ESPRESSO = (74, 46, 30)
FOAM_WHITE = (255, 246, 224)
EYE = (255, 247, 232)
INK = (58, 42, 26)
ROSE = (232, 160, 138)


def new_buffer():
    return [bytearray(PX_W * 3) for _ in range(PX_H)]


def _span(px, y, x0, x1, col):
    if y < 0 or y >= PX_H:
        return
    x0 = max(0, int(x0))
    x1 = min(PX_W, int(x1))
    if x1 <= x0:
        return
    row = px[y]
    row[x0 * 3:x1 * 3] = bytes(col) * (x1 - x0)


def _soft_span(px, y, x0, x1, col, alpha):
    if y < 0 or y >= PX_H:
        return
    x0 = max(0, int(x0))
    x1 = min(PX_W, int(x1))
    if x1 <= x0:
        return
    row = px[y]
    for x in range(x0, x1):
        i = x * 3
        row[i] = int(row[i] + (col[0] - row[i]) * alpha)
        row[i + 1] = int(row[i + 1] + (col[1] - row[i + 1]) * alpha)
        row[i + 2] = int(row[i + 2] + (col[2] - row[i + 2]) * alpha)


def disc(px, cx, cy, rx, ry, col):
    """Filled ellipse, design coordinates."""
    cx, cy, rx, ry = cx * ZOOM, cy * ZOOM, rx * ZOOM, ry * ZOOM
    for y in range(max(0, int(cy - ry)), min(PX_H - 1, int(cy + ry) + 1) + 1):
        t = (y - cy) / ry if ry else 0.0
        if abs(t) > 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        _span(px, y, cx - dx, cx + dx, col)


def soft_disc(px, cx, cy, rx, ry, col, alpha):
    cx, cy, rx, ry = cx * ZOOM, cy * ZOOM, rx * ZOOM, ry * ZOOM
    for y in range(max(0, int(cy - ry)), min(PX_H - 1, int(cy + ry) + 1) + 1):
        t = (y - cy) / ry if ry else 0.0
        if abs(t) > 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        _soft_span(px, y, cx - dx, cx + dx, col, alpha)


def _scan(px, verts, soft, col, alpha):
    ys = [v[1] for v in verts]
    y0 = max(0, int(min(ys)))
    y1 = min(PX_H - 1, int(max(ys)) + 1)
    n = len(verts)
    for y in range(y0, y1 + 1):
        hits = []
        for i in range(n):
            ax, ay = verts[i]
            bx, by = verts[(i + 1) % n]
            if (ay <= y < by) or (by <= y < ay):
                hits.append(ax + (y - ay) * (bx - ax) / (by - ay))
        hits.sort()
        for i in range(0, len(hits) - 1, 2):
            if soft:
                _soft_span(px, y, hits[i], hits[i + 1], col, alpha)
            else:
                _span(px, y, hits[i], hits[i + 1], col)


def quad(px, pts, col):
    verts = [(x * ZOOM, y * ZOOM) for x, y in pts]
    _scan(px, verts, False, col, 0.0)


def soft_quad(px, pts, col, alpha):
    verts = [(x * ZOOM, y * ZOOM) for x, y in pts]
    _scan(px, verts, True, col, alpha)


def bar(px, x0, y0, x1, y1, col):
    for y in range(int(y0 * ZOOM), int(y1 * ZOOM)):
        _span(px, y, x0 * ZOOM, x1 * ZOOM, col)


def band(px, x0, y0, x1, y1, top, bot):
    """Vertical gradient clipped to a rectangle."""
    for y in range(int(y0 * ZOOM), int(y1 * ZOOM)):
        t = (y / ZOOM - y0) / (y1 - y0) if y1 > y0 else 0.0
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        _span(px, y, x0 * ZOOM, x1 * ZOOM, col)


def stroke(px, x0, y0, x1, y1, w, col):
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * w / 2.0, dx / length * w / 2.0
    quad(px, [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
              (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)
    disc(px, x0, y0, w / 2.0, w / 2.0, col)
    disc(px, x1, y1, w / 2.0, w / 2.0, col)


def arc_dots(px, cx, cy, rx, ry, a0, a1, step, w, col):
    pts = []
    k = 0
    while True:
        a = a0 + step * k
        if (step > 0 and a > a1) or (step < 0 and a < a1):
            break
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        k += 1
    for a, b in zip(pts, pts[1:]):
        stroke(px, a[0], a[1], b[0], b[1], w, col)


def wonky_heart(cx, cy, sx, sy, tilt, fat=1.5, thin=0.55):
    """Heart with one fat lobe and one small lobe, leaning sideways."""
    pts = []
    for k in range(64):
        t = 2 * math.pi * k / 64.0
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        x *= fat if x < 0 else thin
        x, y = x * sx, -y * sy
        xr = x * math.cos(tilt) - y * math.sin(tilt)
        yr = x * math.sin(tilt) + y * math.cos(tilt)
        pts.append((cx + xr, cy + yr))
    return pts


# ----------------------------------------------------------------------
# the room
# ----------------------------------------------------------------------

def backdrop(px):
    band(px, 0, 0, 1024, 800, CREAM_TOP, CREAM_BOT)
    soft_disc(px, 150, 140, 260, 200, (255, 244, 200), 0.35)
    soft_disc(px, 150, 140, 150, 115, (255, 248, 214), 0.35)
    # window, wooden frame, sky clipped inside it
    quad(px, [(56, 52), (336, 52), (336, 312), (56, 312)], BARK)
    band(px, 76, 72, 316, 292, SKY_TOP, SKY_BOT)
    soft_disc(px, 140, 130, 48, 48, (255, 240, 190), 0.45)
    disc(px, 140, 130, 34, 34, (255, 233, 168))
    disc(px, 230, 110, 34, 12, (255, 255, 255))
    disc(px, 255, 118, 26, 10, (255, 255, 255))
    disc(px, 120, 220, 40, 13, (255, 255, 255))
    disc(px, 150, 228, 28, 10, (255, 255, 255))
    bar(px, 192, 72, 200, 292, BARK)
    bar(px, 76, 178, 316, 186, BARK)
    # light rays spilling from the window
    soft_quad(px, [(300, 300), (372, 300), (560, 800), (470, 800)],
              (255, 250, 220), 0.10)
    soft_quad(px, [(330, 312), (360, 312), (520, 800), (480, 800)],
              (255, 250, 220), 0.08)
    # shelf with jars, top right
    bar(px, 648, 128, 972, 156, BARK_DEEP)
    bar(px, 648, 128, 972, 136, BARK_LITE)
    quad(px, [(668, 156), (688, 156), (678, 176)], BARK_DEEP)
    quad(px, [(932, 156), (952, 156), (942, 176)], BARK_DEEP)
    disc(px, 700, 96, 26, 32, (217, 154, 43))          # honey
    bar(px, 682, 60, 718, 70, FUR_DEEP)
    disc(px, 692, 92, 7, 18, (240, 200, 110))
    disc(px, 800, 94, 27, 34, (220, 232, 228))         # beans jar
    bar(px, 781, 56, 819, 66, FUR_DEEP)
    disc(px, 792, 88, 8, 11, ESPRESSO)
    disc(px, 808, 102, 8, 11, ESPRESSO)
    disc(px, 800, 78, 7, 10, (58, 36, 22))
    disc(px, 892, 98, 25, 30, (247, 243, 234))         # sugar jar
    bar(px, 874, 64, 910, 74, FUR_DEEP)
    disc(px, 884, 96, 6, 14, (255, 255, 255))
    disc(px, 660, 168, 8, 16, LEAF)                     # trailing plant
    disc(px, 672, 188, 8, 16, LEAF_DEEP)
    disc(px, 652, 190, 7, 14, (122, 165, 100))
    # little framed picture: a heart, echoing the latte
    quad(px, [(716, 268), (836, 268), (836, 368), (716, 368)], BARK)
    quad(px, [(728, 280), (824, 280), (824, 356), (728, 356)], APRON_CLOTH)
    quad(px, wonky_heart(776, 322, 1.15, 0.95, -0.1, 1.15, 0.85), TERRA)


def countertop(px):
    bar(px, 0, 800, 1024, 834, TOP_WOOD)
    bar(px, 0, 800, 1024, 808, (217, 168, 106))
    bar(px, 0, 834, 1024, 1024, FRONT_WOOD)
    for x in range(90, 1024, 110):
        bar(px, x, 834, x + 3, 1024, (150, 98, 48))
    soft_disc(px, 430, 816, 175, 18, (60, 35, 15), 0.14)
    soft_disc(px, 666, 842, 84, 12, (60, 35, 15), 0.14)
    quad(px, [(128, 770), (172, 770), (164, 800), (136, 800)], TERRA)
    disc(px, 150, 742, 10, 30, LEAF)
    disc(px, 128, 750, 9, 24, LEAF_DEEP)
    disc(px, 172, 750, 9, 24, (122, 165, 100))
    disc(px, 556, 872, 11, 8, ESPRESSO)
    stroke(px, 550, 866, 562, 878, 2, (40, 24, 14))
    disc(px, 812, 884, 11, 8, ESPRESSO)
    stroke(px, 806, 878, 818, 890, 2, (40, 24, 14))
    disc(px, 792, 856, 22, 9, METAL)
    stroke(px, 812, 856, 862, 856, 6, METAL_DEEP)


# ----------------------------------------------------------------------
# the owl
# ----------------------------------------------------------------------

def owl(px):
    # ruffled tufts on the body and head
    for (x, y, dx, dy) in [(292, 600, -26, -6), (288, 660, -28, 4),
                           (296, 724, -24, 12), (566, 606, 26, -4),
                           (572, 668, 28, 6), (560, 726, 24, 12),
                           (368, 486, -14, -22), (492, 486, 14, -22)]:
        quad(px, [(x, y), (x + dx, y + dy), (x + 8, y + 14)], FUR_DEEP)
    # taller ear tufts
    quad(px, [(332, 514), (356, 462), (384, 512)], FUR_DEEP)
    quad(px, [(476, 512), (504, 462), (528, 514)], FUR_DEEP)
    # body, belly, facial disc
    disc(px, 430, 635, 148, 168, FUR)
    disc(px, 430, 700, 98, 105, CREAM_FUR)
    disc(px, 430, 555, 118, 92, FACE)
    # eyes: left half-shut, right droopy; small pupils low, gazing down
    # toward the mug
    disc(px, 382, 545, 36, 36, EYE)
    disc(px, 478, 545, 36, 36, EYE)
    disc(px, 386, 564, 9, 9, INK)
    disc(px, 482, 562, 9, 9, INK)
    disc(px, 382, 558, 4, 4, (255, 255, 255))
    disc(px, 478, 556, 4, 4, (255, 255, 255))
    # droopy lids in face colour, with a soft sagging lash line
    disc(px, 382, 514, 42, 42, FACE)
    disc(px, 478, 496, 42, 42, FACE)
    for ex, cy, r in ((382, 514, 42), (478, 496, 42)):
        arc_dots(px, ex, cy, r, r, math.pi * 0.32, math.pi * 0.68,
                 0.06, 3, INK)
    # beak, proud and visible above the apron
    quad(px, [(430, 572), (450, 598), (410, 598)], ORANGE)
    stroke(px, 430, 576, 430, 596, 3, ORANGE_DEEP)
    soft_disc(px, 360, 602, 18, 10, ROSE, 0.5)
    soft_disc(px, 500, 602, 18, 10, ROSE, 0.5)
    # apron: narrower bib, straps from the shoulders, pocket, ties
    quad(px, [(372, 668), (488, 668), (496, 772), (484, 800),
              (376, 800), (364, 772)], APRON_CLOTH)
    stroke(px, 392, 668, 402, 622, 10, APRON_CLOTH)
    stroke(px, 468, 668, 458, 622, 10, APRON_CLOTH)
    quad(px, [(408, 716), (452, 716), (452, 762), (408, 762)], APRON_DARK)
    stroke(px, 408, 716, 452, 716, 3, (200, 180, 150))
    disc(px, 430, 739, 10, 14, (107, 66, 38))
    stroke(px, 430, 727, 430, 751, 3, (60, 36, 20))
    quad(px, [(364, 782), (348, 796), (366, 802)], LEAF)
    quad(px, [(496, 782), (512, 796), (494, 802)], LEAF)
    # folded left wing with feather seams
    quad(px, [(300, 610), (336, 640), (332, 732), (296, 762), (274, 690)],
         FUR_DEEP)
    stroke(px, 306, 650, 296, 730, 3, (90, 54, 28))
    stroke(px, 318, 655, 310, 728, 3, (90, 54, 28))
    # feet peeking under the apron
    disc(px, 392, 812, 22, 10, ORANGE)
    disc(px, 468, 812, 22, 10, ORANGE)
    for fx in (392, 468):
        stroke(px, fx - 8, 818, fx - 12, 826, 3, ORANGE_DEEP)
        stroke(px, fx, 820, fx, 828, 3, ORANGE_DEEP)
        stroke(px, fx + 8, 818, fx + 12, 826, 3, ORANGE_DEEP)


# ----------------------------------------------------------------------
# the pour and the mug
# ----------------------------------------------------------------------

def pouring(px):
    # right wing reaching out to the pitcher
    quad(px, [(516, 618), (592, 592), (610, 650), (550, 684)], FUR_DEEP)
    quad(px, [(592, 592), (612, 604), (600, 626), (584, 612)], FUR_DEEP)
    # bigger steel pitcher, tilted, spout down-left
    quad(px, [(578, 578), (640, 556), (658, 632), (596, 654)], METAL)
    quad(px, [(588, 582), (632, 568), (636, 586), (594, 598)], METAL_LITE)
    quad(px, [(578, 578), (558, 608), (592, 596)], METAL_DEEP)
    disc(px, 609, 566, 24, 8, MILK_WHITE)
    arc_dots(px, 652, 600, 20, 28, math.pi * -0.4, math.pi * 0.4,
             0.12, 8, METAL_DEEP)
    # milk stream: wobbling ribbon from the spout to the coffee
    for k in range(41):
        t = k / 40.0
        x = (1 - t) ** 2 * 560 + 2 * (1 - t) * t * 552 + t * t * 666
        y = (1 - t) ** 2 * 610 + 2 * (1 - t) * t * 688 + t * t * 740
        disc(px, x, y, 9.0 - 3.5 * t, 9.0 - 3.5 * t, MILK_WHITE)
    disc(px, 666, 744, 17, 6, MILK_WHITE)
    # steam curls above the mug
    for base_x, drift in ((642, -14), (694, 12)):
        for k in range(25):
            t = k / 24.0
            x = base_x + drift * t + 7 * math.sin(t * 5.0)
            y = 734 - 72 * t
            soft_disc(px, x, y, 6 - 2 * t, 6 - 2 * t,
                      (255, 255, 255), 0.30)
    # sleepy Z's drifting off the owl
    for (x, y, s) in ((566, 452, 26), (602, 416, 20)):
        stroke(px, x, y, x + s, y, 6, (138, 107, 74))
        stroke(px, x + s, y, x, y + s, 6, (138, 107, 74))
        stroke(px, x, y + s, x + s, y + s, 6, (138, 107, 74))


def mugshot(px):
    # handle behind the body
    arc_dots(px, 738, 790, 32, 36, math.pi * -0.5, math.pi * 0.5,
             0.09, 13, TERRA_DEEP)
    # body with a darker band at the top
    quad(px, [(596, 744), (736, 744), (730, 834), (602, 834)], TERRA)
    quad(px, [(596, 744), (736, 744), (734, 770), (598, 770)], TERRA_DEEP)
    # rim and coffee, seen slightly from above
    disc(px, 666, 744, 72, 19, (247, 235, 211))
    disc(px, 666, 745, 63, 16, ESPRESSO)
    # THE crooked heart, big and proudly lopsided in the foam
    quad(px, wonky_heart(656, 746, 2.0, 1.0, -0.25), FOAM_WHITE)
    disc(px, 700, 752, 4, 6, FOAM_WHITE)
    disc(px, 618, 750, 3, 4, FOAM_WHITE)


def paint(px):
    backdrop(px)
    countertop(px)
    owl(px)
    pouring(px)
    mugshot(px)


# ----------------------------------------------------------------------
# output: 2x2 box shrink + PNG encode
# ----------------------------------------------------------------------

def shrink(px):
    out = []
    for y in range(OUT_H):
        r0 = px[2 * y]
        r1 = px[2 * y + 1]
        row = bytearray(OUT_W * 3)
        for x in range(OUT_W):
            i = x * 6
            row[x * 3] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) >> 2
            row[x * 3 + 1] = (r0[i + 1] + r0[i + 4]
                              + r1[i + 1] + r1[i + 4]) >> 2
            row[x * 3 + 2] = (r0[i + 2] + r0[i + 5]
                              + r1[i + 2] + r1[i + 5]) >> 2
        out.append(row)
    return out


def png_bytes(rows):
    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw += row
    data = zlib.compress(bytes(raw), 9)

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", OUT_W, OUT_H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", data) + chunk(b"IEND", b""))


def main():
    px = new_buffer()
    paint(px)
    blob = png_bytes(shrink(px))
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", ".")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(blob)
    print(f"wrote entry.png: {OUT_W}x{OUT_H}, {len(blob)} bytes")


if __name__ == "__main__":
    main()
