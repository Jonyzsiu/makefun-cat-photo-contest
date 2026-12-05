#!/usr/bin/env python3
"""Cutest Cat Photo Contest -- make.fun entry.

Draws one picture of a cat (procedural vector art, pure stdlib: no
network, no external files, no third-party packages) and writes it
to /output/entry.png. The rules allow a photo, a drawing or an
illustration of the entrant's own cat; this one is drawn with code.

Scene: a tiny blue-grey kitten sitting in a woven basket by a sunny
window, big round amber eyes looking straight at the viewer, one paw
draped over the basket's edge, a yarn ball on the floor and a
butterfly drifting past the window.

Deterministic: the same PNG bytes on every run.
"""

import math
import os
import struct
import zlib

W = H = 768
OUT = "/output/entry.png"

# ---------------------------------------------------------------- pixels

buf = bytearray(W * H * 3)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def set_px(x, y, rgb, alpha=1.0):
    if 0 <= x < W and 0 <= y < H and alpha > 0.0:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            buf[i] = rgb[0]
            buf[i + 1] = rgb[1]
            buf[i + 2] = rgb[2]
        else:
            a = alpha
            buf[i] = int(buf[i] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[i + 1] = int(buf[i + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[i + 2] = int(buf[i + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def hspan(y, x0, x1, rgb, alpha=1.0):
    """Fill integer pixels x0..x1 inclusive on row y (clipped)."""
    if y < 0 or y >= H or alpha <= 0.0:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes(rgb) * n
    else:
        a = alpha
        for k in range(n):
            j = i + k * 3
            buf[j] = int(buf[j] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[j + 1] = int(buf[j + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[j + 2] = int(buf[j + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def ellipse(cx, cy, rx, ry, rgb, alpha=1.0):
    """Filled ellipse with antialiased edges."""
    y0 = max(0, int(cy - ry) - 1)
    y1 = min(H - 1, int(cy + ry) + 1)
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        xl, xr = cx - dx, cx + dx
        li = int(math.floor(xl))
        ri = int(math.floor(xr))
        hspan(y, li + 1, ri - 1, rgb, alpha)
        set_px(li, y, rgb, alpha * _clamp(li + 1 - xl, 0.0, 1.0))
        if ri != li:
            set_px(ri, y, rgb, alpha * _clamp(xr - ri, 0.0, 1.0))


def circle(cx, cy, r, rgb, alpha=1.0):
    ellipse(cx, cy, r, r, rgb, alpha)


def polygon(points, rgb, alpha=1.0):
    """Filled polygon (scanline, no AA)."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            hspan(y, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), rgb, alpha)


def rrect(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Filled rounded rectangle."""
    r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    for y in range(int(y0 + r), int(y1 - r) + 1):
        hspan(y, x0, x1, rgb, alpha)
    for y in range(int(y0), int(y0 + r) + 1):
        dy = (y + 0.5 - (y0 + r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)
    for y in range(int(y1 - r), int(y1) + 1):
        dy = (y + 0.5 - (y1 - r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)


def thick_line(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Line drawn as a chain of filled circles (round caps)."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(0.6, r * 0.7)) + 1)
    for s in range(steps + 1):
        t = s / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb, alpha)


def arc(cx, cy, r, a0, a1, w, rgb, alpha=1.0):
    """Thick arc (angles in radians)."""
    span = abs(a1 - a0)
    steps = max(2, int(span * r / max(0.8, w * 0.6)) + 1)
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), w, rgb, alpha)


def bezier(points, r, rgb, alpha=1.0, steps=60):
    """Quadratic/cubic bezier as a chain of circles."""
    prev = None
    for s in range(steps + 1):
        t = s / steps
        pts = list(points)
        while len(pts) > 1:
            pts = [(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
                   for i in range(len(pts) - 1)]
        if prev is not None:
            thick_line(prev[0], prev[1], pts[0][0], pts[0][1], r, rgb, alpha)
        prev = pts[0]


def sparkle(cx, cy, r, rgb, alpha=1.0):
    """Small 4-point star."""
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], rgb, alpha)


# ---------------------------------------------------------------- palette

SKY_T = (186, 222, 246)
SKY_B = (226, 242, 250)
WALL = (255, 240, 216)
FLOOR = (235, 199, 150)
FLOOR_D = (222, 178, 124)
FRAME = (250, 248, 242)
SUN = (255, 214, 110)
CLOUD = (255, 255, 255)
GREY = (168, 178, 190)      # blue-grey fur
GREY_D = (140, 151, 165)
GREY_L = (190, 199, 209)
WHITE = (255, 255, 255)
CREAM = (250, 244, 232)
PINK = (245, 165, 170)
PINK_D = (230, 115, 130)
DARK = (58, 44, 40)
AMBER = (214, 138, 48)
AMBER_D = (150, 92, 30)
BASKET = (196, 148, 92)
BASKET_D = (170, 122, 68)
BASKET_L = (216, 172, 116)
YARN = (226, 92, 92)
YARN_D = (190, 60, 60)
WING = (255, 176, 66)
WING_D = (240, 130, 40)

# ---------------------------------------------------------------- scene


def draw():
    # 1. Wall background (warm cream gradient).
    top = (255, 242, 220)
    bot = (255, 228, 190)
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t + 0.5) for i in range(3))
        hspan(y, 0, W - 1, c)

    # 2. Sunny window behind the kitten.
    for y in range(48, 560):
        t = (y - 48) / (560 - 48)
        c = tuple(int(SKY_T[i] + (SKY_B[i] - SKY_T[i]) * t + 0.5)
                  for i in range(3))
        hspan(y, 96, 672, c)
    # sun + clouds inside the window
    circle(588, 150, 44, SUN)
    circle(588, 150, 60, SUN, 0.25)
    ellipse(200, 150, 62, 22, CLOUD, 0.95)
    ellipse(240, 138, 48, 20, CLOUD, 0.95)
    ellipse(470, 230, 56, 20, CLOUD, 0.9)
    ellipse(505, 220, 40, 17, CLOUD, 0.9)
    # window frame
    for x0, x1 in [(88, 104), (664, 680)]:
        for y in range(40, 568):
            hspan(y, x0, x1, FRAME)
    for y0, y1 in [(40, 56), (552, 568)]:
        for y in range(y0, y1):
            hspan(y, 88, 680, FRAME)
    for y in range(56, 552):
        hspan(y, 378, 390, FRAME)
    for y in (300, 301, 302, 303):
        hspan(y, 104, 664, FRAME)

    # 3. Wooden floor band.
    for y in range(560, H):
        t = (y - 560) / (H - 1 - 560)
        c = tuple(int(FLOOR[i] + (FLOOR_D[i] - FLOOR[i]) * t + 0.5)
                  for i in range(3))
        hspan(y, 0, W - 1, c)
    for y in (620, 690):
        hspan(y, 0, W - 1, (205, 160, 106), 0.5)
    ellipse(384, 700, 270, 24, (178, 128, 74), 0.30)

    # 4. Butterfly drifting past the window (left pane, clear sky).
    ellipse(158, 348, 16, 24, WING)
    ellipse(186, 348, 16, 24, WING)
    ellipse(158, 348, 9, 15, WING_D, 0.55)
    ellipse(186, 348, 9, 15, WING_D, 0.55)
    ellipse(172, 350, 5, 18, DARK)
    arc(166, 332, 8, math.radians(200), math.radians(300), 1.6, DARK, 0.9)
    arc(178, 332, 8, math.radians(240), math.radians(340), 1.6, DARK, 0.9)

    # 5. Yarn ball on the floor (left of the basket).
    bezier([(150, 668), (210, 640), (260, 610), (300, 585)],
           3.0, YARN_D, 0.9, steps=36)
    circle(132, 682, 44, YARN)
    arc(132, 682, 32, math.radians(200), math.radians(340), 4, YARN_D, 0.8)
    arc(132, 682, 20, math.radians(20), math.radians(160), 4, YARN_D, 0.8)
    arc(132, 682, 40, math.radians(250), math.radians(300), 3,
        (255, 170, 170), 0.7)

    # 6. Woven basket (front, centre).
    ellipse(384, 600, 218, 108, BASKET_D)          # rim shadow
    ellipse(384, 592, 218, 100, BASKET)            # basket body
    # weave: horizontal bands
    for yy, rr in [(560, 200), (592, 216), (624, 208), (656, 186)]:
        hspan(yy, 384 - rr, 384 + rr, BASKET_L, 0.35)
    # weave: vertical strands
    for xx in range(200, 570, 34):
        dx = (xx - 384) / 218.0
        half = 100 * math.sqrt(max(0.0, 1.0 - dx * dx))
        thick_line(xx, 592 - half, xx, 592 + half, 4, BASKET_D, 0.35)
    ellipse(384, 592, 218, 100, BASKET, 0.0)  # no-op keeps order clear
    # rim
    ellipse(384, 560, 218, 34, BASKET_L)
    ellipse(384, 560, 196, 24, (120, 82, 44))

    # 7. Kitten head (sitting in the basket, popping above the rim).
    #    ears (behind head)
    polygon([(268, 300), (306, 168), (392, 262)], GREY)
    polygon([(500, 300), (462, 168), (376, 262)], GREY)
    polygon([(292, 282), (318, 196), (372, 258)], PINK)
    polygon([(476, 282), (450, 196), (396, 258)], PINK)
    #    head
    circle(384, 386, 152, GREY)
    #    forehead stripes
    ellipse(344, 262, 9, 22, GREY_D, 0.9)
    ellipse(384, 254, 9, 24, GREY_D, 0.9)
    ellipse(424, 262, 9, 22, GREY_D, 0.9)
    #    cheek patches + white muzzle
    ellipse(272, 440, 28, 17, GREY_L, 0.5)
    ellipse(496, 440, 28, 17, GREY_L, 0.5)
    ellipse(384, 452, 62, 42, CREAM, 0.95)
    #    big round amber eyes, looking straight out
    for cx in (320, 448):
        circle(cx, 372, 36, WHITE)
        circle(cx, 372, 29, AMBER)
        circle(cx, 372, 14, DARK)
        circle(cx - 10, 360, 8, WHITE)
        circle(cx + 8, 382, 4, WHITE, 0.9)
    #    pink nose
    polygon([(372, 424), (396, 424), (384, 440)], PINK_D)
    #    mouth: tiny w-shape
    arc(372, 448, 12, math.radians(20), math.radians(160), 3, DARK, 0.9)
    arc(396, 448, 12, math.radians(20), math.radians(160), 3, DARK, 0.9)
    #    whiskers
    for (x0, y0, x1, y1) in [(300, 436, 206, 412), (302, 452, 212, 448),
                             (304, 466, 220, 486), (468, 436, 562, 412),
                             (466, 452, 556, 448), (464, 466, 548, 486)]:
        thick_line(x0, y0, x1, y1, 1.8, DARK, 0.55)

    # 8. Front paws draped over the basket rim.
    ellipse(306, 566, 56, 30, GREY)
    ellipse(462, 566, 56, 30, GREY)
    ellipse(306, 566, 56, 30, GREY_L, 0.18)
    ellipse(462, 566, 56, 30, GREY_L, 0.18)
    for cx in (306, 462):
        thick_line(cx - 16, 556, cx - 16, 580, 1.6, (120, 128, 138), 0.9)
        thick_line(cx + 16, 556, cx + 16, 580, 1.6, (120, 128, 138), 0.9)
        circle(cx - 12, 584, 4, PINK, 0.9)
        circle(cx + 12, 584, 4, PINK, 0.9)
        circle(cx, 586, 4.5, PINK, 0.9)

    # 9. Sparkles in the sunlight + a little heart on the basket.
    sparkle(150, 210, 15, (255, 214, 120), 0.95)
    sparkle(648, 330, 12, (255, 214, 120), 0.95)
    sparkle(120, 470, 10, (255, 224, 150), 0.9)
    circle(374, 648, 6, PINK_D)
    circle(394, 648, 6, PINK_D)
    polygon([(368, 646), (400, 646), (384, 664)], PINK_D)

    # 10. Gentle vignette.
    for y in range(H):
        dy = (y + 0.5 - H / 2) / (H / 2)
        for x in range(W):
            dx = (x + 0.5 - W / 2) / (W / 2)
            d2 = dx * dx + dy * dy
            if d2 > 0.72:
                f = 1.0 - 0.10 * min(1.0, (d2 - 0.72) / 0.5)
                i = (y * W + x) * 3
                buf[i] = int(buf[i] * f + 0.5)
                buf[i + 1] = int(buf[i + 1] * f + 0.5)
                buf[i + 2] = int(buf[i + 2] * f + 0.5)


# ------------------------------------------------------------------- PNG


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: None
        raw += buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, data):
        out = struct.pack(">I", len(data)) + ctype + data
        out += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    size = write_png(OUT)
    print(f"wrote {OUT} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
