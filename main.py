#!/usr/bin/env python3
"""The Golden Hour Omelette - One Egg, One Legendary Breakfast.

Renders one photorealistic-style studio food photograph of a breakfast built
around a SINGLE egg, to /output/entry.png (1024x1024, pure Python stdlib).

The plate idea: one egg stretched into a whole feast. A tall golden folded
omelette is cut open at the front so a glossy jammy yolk spills out; it sits
on a crispy potato-hash nest made from plain pantry potatoes, with toast
soldiers for dipping, roasted cherry tomatoes, chives and paprika. Warm
morning light, steam, a white plate on a wooden table, a fork and a linen
napkin, and a small kraft tag that reads ONE EGG / A WHOLE FEAST.

Everything is drawn procedurally: layered radial-gradient blobs with wobbly
organic edges, speckle texture, soft shadows and highlights, grain and a
warm grade. No third-party libraries - the grader is a slim Python image
with no Pillow, so the PNG encoder here is hand-rolled (zlib + struct).
"""

import math
import os
import random
import struct
import sys
import time
import zlib

W = H = 1024
OUT = os.environ.get("OUT", "/output/entry.png")

rng = random.Random(20261206)
buf = bytearray(W * H * 3)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp3(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def blend(x, y, r, g, b, a):
    """Blend one pixel. a in 0..1."""
    if a <= 0.0 or x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) * 3
    if a >= 1.0:
        buf[i] = clamp(r)
        buf[i + 1] = clamp(g)
        buf[i + 2] = clamp(b)
        return
    buf[i] = clamp(buf[i] + (r - buf[i]) * a)
    buf[i + 1] = clamp(buf[i + 1] + (g - buf[i + 1]) * a)
    buf[i + 2] = clamp(buf[i + 2] + (b - buf[i + 2]) * a)


def blob(cx, cy, rx, ry, c_in, c_out, alpha=1.0, rot=0.0, feather=0.12,
         wobble=0.0, seed=1, gamma=0.75):
    """Organic radial-gradient blob. Wobbly edge via sine modulation.

    c_in is the centre colour, c_out the edge colour. feather is the fraction
    of the radius over which the alpha falls to zero at the rim.
    """
    r1 = rng.random() * 6.283
    r2 = rng.random() * 6.283
    r3 = rng.random() * 6.283
    w1 = wobble
    w2 = wobble * 0.6
    cosr = math.cos(math.radians(rot))
    sinr = math.sin(math.radians(rot))
    x0 = max(0, int(cx - rx - 4))
    x1 = min(W - 1, int(cx + rx + 4))
    y0 = max(0, int(cy - ry - 4))
    y1 = min(H - 1, int(cy + ry + 4))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            # rotate into blob space
            ux = dx * cosr + dy * sinr
            uy = -dx * sinr + dy * cosr
            d2 = ux * ux + uy * uy
            if d2 >= 1.0:
                continue
            d = math.sqrt(d2)
            ang = math.atan2(uy, ux)
            edge = 1.0 + w1 * math.sin(2 * ang + r1) + w2 * math.sin(3 * ang + r2) \
                + 0.4 * w1 * math.sin(5 * ang + r3)
            dd = d / edge
            if dd >= 1.0:
                continue
            t = dd ** gamma
            cr, cg, cb = lerp3(c_in, c_out, t)
            a = alpha
            if feather > 0 and dd > 1.0 - feather:
                a *= (1.0 - dd) / feather
            blend(x, y, cr, cg, cb, a)


def soft_spot(cx, cy, rx, ry, color, alpha, rot=0.0):
    """Soft gaussian-ish glow/shadow spot (feather = whole radius)."""
    blob(cx, cy, rx, ry, color, color, alpha=alpha, rot=rot, feather=1.0,
         gamma=1.0)


def dot(cx, cy, r, color, alpha=1.0):
    blob(cx, cy, r, r, color, color, alpha=alpha, feather=0.35, gamma=1.0)


def arc_line(cx, cy, rx, ry, a1, a2, w, color, alpha=1.0, rot=0.0):
    """A curved stroke along an ellipse arc (angles in degrees)."""
    cosr = math.cos(math.radians(rot))
    sinr = math.sin(math.radians(rot))
    steps = max(4, int(abs(a2 - a1) / 1.0))
    for i in range(steps + 1):
        a = math.radians(a1 + (a2 - a1) * i / steps)
        ux = rx * math.cos(a)
        uy = ry * math.sin(a)
        x = cx + ux * cosr - uy * sinr
        y = cy + ux * sinr + uy * cosr
        dot(x, y, w / 2.0, color, alpha)


def thick_line(x1, y1, x2, y2, w, color, alpha=1.0):
    """Rounded thick line, drawn as overlapping soft dots."""
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    steps = max(2, int(length / max(2.0, w * 0.35)))
    r = w / 2.0
    for i in range(steps + 1):
        t = i / steps
        dot(x1 + dx * t, y1 + dy * t, r, color, alpha)


def fill_poly(points, color, alpha=1.0):
    """Scanline fill of a convex polygon."""
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        if len(xs) >= 2:
            xs.sort()
            xa = max(0, int(xs[0]))
            xb = min(W - 1, int(xs[-1]))
            for x in range(xa, xb + 1):
                blend(x, y, color[0], color[1], color[2], alpha)


def speckle(cx, cy, rx, ry, n, colors, rmin=1.0, rmax=3.0, alpha=0.8,
            rot=0.0):
    """Random dots inside an ellipse (texture: paprika, crumbs, char)."""
    cosr = math.cos(math.radians(rot))
    sinr = math.sin(math.radians(rot))
    for _ in range(n):
        # uniform in ellipse via sqrt sampling
        rr = math.sqrt(rng.random())
        th = rng.random() * 6.283
        ux = rr * math.cos(th)
        uy = rr * math.sin(th)
        x = cx + (ux * cosr - uy * sinr) * rx
        y = cy + (ux * sinr + uy * cosr) * ry
        c = colors[rng.randrange(len(colors))]
        dot(x, y, rng.uniform(rmin, rmax), c, alpha * rng.uniform(0.5, 1.0))


# ---------------------------------------------------------------- 5x7 font
FONT = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(text, x, y, color, scale=1):
    """Draw text with the 5x7 font, top-left anchored at (x, y)."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == '1':
                    for sy in range(scale):
                        for sx in range(scale):
                            blend(cx + col * scale + sx, y + row * scale + sy,
                                  color[0], color[1], color[2], 1.0)
        cx += 6 * scale


def text_width(text, scale=1):
    return len(text) * 6 * scale - scale


# ================================================================ background
def _value_noise_grid(cell=16, seed=7):
    """Coarse random grid for smooth, low-entropy texture noise."""
    r = random.Random(seed)
    gw = W // cell + 2
    gh = H // cell + 2
    return [[r.uniform(-1, 1) for _ in range(gw)] for _ in range(gh)]


_NOISE = _value_noise_grid()


def smooth_noise(x, y, cell=16):
    """Bilinearly interpolated value noise in -1..1."""
    gx = x / cell
    gy = y / cell
    x0 = int(gx)
    y0 = int(gy)
    fx = gx - x0
    fy = gy - y0
    g = _NOISE
    v00 = g[y0][x0]
    v10 = g[y0][x0 + 1]
    v01 = g[y0 + 1][x0]
    v11 = g[y0 + 1][x0 + 1]
    return (v00 * (1 - fx) + v10 * fx) * (1 - fy) + \
        (v01 * (1 - fx) + v11 * fx) * fy


def wood_table():
    """Warm wooden table: horizontal planks, grain, seams, soft texture."""
    plank_h = 146
    plank_tone = []
    for p in range(H // plank_h + 2):
        plank_tone.append(rng.uniform(-9, 9))
    for y in range(H):
        p = y // plank_h
        tone = plank_tone[p]
        # plank base: warm brown, slightly darker toward the bottom
        base_r = lerp(132, 100, y / H) + tone
        base_g = lerp(86, 62, y / H) + tone * 0.7
        base_b = lerp(48, 32, y / H) + tone * 0.5
        seam = 0.0
        if y % plank_h < 2:
            seam = 0.32  # soft dark seam line
        for x in range(W):
            g = 9.0 * math.sin(x * 0.006 + p * 2.3 + 2.2 * math.sin(y * 0.021 + p))
            g += 5.0 * math.sin(x * 0.021 + p * 1.1)
            n = 6.0 * smooth_noise(x, y)
            r = base_r + g + n
            gg = base_g + g * 0.8 + n
            b = base_b + g * 0.6 + n
            if seam:
                r *= (1 - seam)
                gg *= (1 - seam)
                b *= (1 - seam)
            i = (y * W + x) * 3
            buf[i] = clamp(r)
            buf[i + 1] = clamp(gg)
            buf[i + 2] = clamp(b)


def warm_light():
    """Morning window light from the top-left, cool shade bottom-right."""
    soft_spot(300, 170, 680, 520, (255, 216, 150), 0.20)
    soft_spot(240, 120, 420, 300, (255, 232, 190), 0.14)
    soft_spot(920, 940, 560, 420, (52, 40, 66), 0.12)


# ================================================================ the plate
def plate():
    # soft drop shadow on the table
    soft_spot(526, 566, 415, 325, (38, 20, 8), 0.34)
    # rim: defined ring with a warm grey edge
    blob(512, 545, 402, 320, (240, 236, 228), (196, 188, 176), alpha=1.0,
         feather=0.03)
    # plate face, brighter toward the light
    blob(512, 538, 372, 292, (255, 255, 252), (228, 224, 216), alpha=1.0,
         feather=0.05)
    # shallow well
    blob(512, 545, 330, 258, (247, 245, 240), (236, 232, 226), alpha=1.0,
         feather=0.10)
    # rim shadow ring (bottom-right inner edge of the rim)
    soft_spot(690, 770, 230, 110, (150, 144, 136), 0.18, rot=-20)
    # rim highlight arc (top-left)
    soft_spot(330, 330, 200, 90, (255, 255, 255), 0.35, rot=-28)
    # faint blue-grey shadow inside the rim, bottom-right
    soft_spot(700, 760, 220, 110, (120, 116, 120), 0.12, rot=-20)


# ================================================================ the food
def hash_nest():
    """Crispy potato-hash nest: a golden ring cradling the omelette."""
    cx, cy, rx, ry = 505, 505, 225, 132
    cols = [(214, 150, 52), (182, 116, 32), (232, 178, 84), (150, 92, 22),
            (198, 134, 44)]
    for _ in range(170):
        rr = 0.78 + 0.22 * math.sqrt(rng.random())
        th = rng.random() * 6.283
        x = cx + rr * math.cos(th) * rx
        y = cy + rr * math.sin(th) * ry
        # skip the front sector where the yolk drip runs
        if 560 < x < 700 and y > 600:
            continue
        c = cols[rng.randrange(len(cols))]
        blob(x, y, rng.uniform(12, 26), rng.uniform(8, 15), c, c,
             alpha=rng.uniform(0.8, 1.0), rot=rng.uniform(0, 180),
             feather=0.25, wobble=0.25, seed=rng.random())
    # charred crisp tips
    speckle(cx, cy, rx, ry, 120, [(120, 66, 16), (90, 48, 12), (160, 100, 30)],
            1.0, 2.6, 0.85)


def omelette():
    """The hero: tall golden folded omelette, glossy and buttery."""
    # contact shadow under the omelette (grounds it on the plate)
    soft_spot(515, 640, 230, 60, (120, 100, 80), 0.28, rot=-4)
    # body: deep toasted gold at the edges
    blob(505, 500, 238, 130, (248, 208, 108), (168, 104, 22), alpha=1.0,
         rot=-6, feather=0.10, wobble=0.055, gamma=0.6)
    # pale buttery top
    blob(490, 468, 175, 88, (253, 226, 142), (238, 192, 88), alpha=0.9,
         rot=-6, feather=0.25, wobble=0.05, gamma=0.7)
    # toasted brown patches (pan-kissed spots)
    for (bx, by, br) in [(360, 540, 34), (620, 440, 28), (560, 560, 22),
                         (420, 580, 26), (660, 520, 20)]:
        blob(bx, by, br, br * 0.6, (206, 138, 44), (178, 108, 28),
             alpha=0.55, rot=rng.uniform(0, 180), feather=0.45, wobble=0.2)
    # golden-brown toasted edge on the lower rim
    blob(520, 585, 200, 52, (214, 148, 52), (172, 106, 28), alpha=0.7,
         rot=-6, feather=0.4, wobble=0.06)
    # fold lines: two soft CURVED seams following the omelette's roll
    arc_line(505, 500, 205, 62, 185, 355, 8, (186, 122, 34), 0.38, rot=-6)
    arc_line(505, 505, 195, 92, 190, 350, 7, (196, 132, 40), 0.32, rot=-6)
    # bright ridge highlight along the top of the fold
    arc_line(505, 496, 200, 58, 195, 345, 10, (255, 238, 180), 0.35, rot=-6)
    # shadow beneath the roll so it lifts off the plate
    arc_line(505, 512, 215, 108, 15, 165, 14, (140, 88, 22), 0.30, rot=-6)
    # gloss: bright sheen arc along the top-left
    soft_spot(430, 430, 150, 55, (255, 240, 190), 0.5, rot=-12)
    soft_spot(560, 455, 90, 34, (255, 244, 200), 0.32, rot=-8)
    # browned speckle texture on the omelette surface
    speckle(505, 495, 220, 115, 130,
            [(196, 128, 40), (222, 164, 66), (170, 104, 26)], 1.0, 2.6, 0.6,
            rot=-6)
    # paprika dust + chives on the omelette
    speckle(505, 495, 225, 118, 110,
            [(198, 74, 28), (214, 96, 40), (176, 58, 20)], 1.0, 2.4, 0.8,
            rot=-6)
    for _ in range(26):
        rr = math.sqrt(rng.random())
        th = rng.random() * 6.283
        x = 505 + rr * math.cos(th) * 205
        y = 500 + rr * math.sin(th) * 108
        ang = rng.uniform(0, 180)
        thick_line(x, y, x + 13 * math.cos(math.radians(ang)),
                   y + 13 * math.sin(math.radians(ang)), 3.5,
                   (58, 122, 52), 0.9)


def jammy_yolk():
    """The cut face: a glossy jammy yolk spilling out of the omelette."""
    # cut face: pale cream crescent of sliced egg white, tucking under the
    # omelette's front edge so the yolk reads as inside the fold
    blob(574, 562, 106, 56, (252, 242, 214), (232, 214, 178), alpha=0.95,
         rot=-12, feather=0.15, wobble=0.06)
    # shadow of the opening
    blob(584, 576, 100, 50, (150, 84, 20), (120, 62, 14), alpha=0.85,
         rot=-12, feather=0.15, wobble=0.08)
    # the yolk itself: a wide molten pool, brightest at the centre
    blob(590, 582, 92, 44, (255, 178, 28), (238, 126, 8), alpha=1.0,
         rot=-12, feather=0.10, wobble=0.05, gamma=0.55)
    blob(576, 568, 56, 27, (255, 208, 74), (255, 172, 22), alpha=0.9,
         rot=-12, feather=0.2, gamma=0.6)
    # specular gloss on the yolk
    dot(552, 552, 14, (255, 242, 182), 0.9)
    dot(604, 592, 8, (255, 228, 142), 0.7)
    # the drip: one smooth tapered ribbon running down the front
    thick_line(606, 604, 634, 662, 38, (244, 140, 10), 0.95)
    thick_line(616, 626, 642, 682, 27, (244, 140, 10), 0.95)
    thick_line(628, 654, 648, 704, 17, (244, 140, 10), 0.95)
    thick_line(638, 684, 650, 714, 10, (244, 140, 10), 0.95)
    # gloss stripe along the drip
    thick_line(604, 608, 630, 666, 10, (255, 192, 66), 0.55)
    dot(650, 718, 7, (244, 140, 10), 0.9)


def tomatoes():
    """Three blistered roasted cherry tomatoes."""
    for (cx, cy, r) in [(318, 655, 40), (745, 610, 36), (712, 415, 32)]:
        blob(cx, cy, r * 1.14, r * 0.94, (236, 84, 36), (168, 40, 14),
             alpha=1.0, feather=0.08, wobble=0.07, gamma=0.6)
        # blistered darker patch
        blob(cx + r * 0.3, cy - r * 0.25, r * 0.45, r * 0.35,
             (150, 40, 16), (120, 28, 10), alpha=0.5, feather=0.3)
        # specular highlight
        dot(cx - r * 0.35, cy - r * 0.4, r * 0.26, (255, 225, 195), 0.95)
        dot(cx + r * 0.15, cy + r * 0.3, r * 0.12, (255, 195, 155), 0.5)
        # char specks
        speckle(cx, cy, r * 0.8, r * 0.75, 14,
                [(70, 20, 8), (110, 34, 12)], 1.0, 2.0, 0.7)
        # tiny green stem star
        for a in range(5):
            ang = math.radians(a * 72 + 20)
            thick_line(cx, cy - r * 0.82,
                       cx + 7 * math.cos(ang), cy - r * 0.82 + 7 * math.sin(ang),
                       2.5, (74, 128, 58), 0.9)


def toast_soldiers():
    """Two golden toast soldiers, one dipped in the yolk."""
    # soldier A: leaning on the omelette, upper right
    thick_line(688, 468, 806, 622, 54, (118, 70, 26), 1.0)
    thick_line(688, 468, 806, 622, 43, (228, 174, 82), 1.0)
    thick_line(700, 486, 794, 604, 30, (238, 192, 106), 0.9)
    speckle(747, 545, 60, 80, 55,
            [(190, 138, 58), (238, 196, 110), (160, 110, 40)], 1.0, 2.4, 0.8,
            rot=52)
    # soldier B: top end dipped in the yolk drip, resting half off the plate
    thick_line(652, 712, 762, 848, 54, (118, 70, 26), 1.0)
    thick_line(652, 712, 762, 848, 43, (226, 170, 78), 1.0)
    thick_line(664, 730, 750, 830, 30, (236, 190, 104), 0.9)
    speckle(707, 780, 55, 70, 50,
            [(190, 138, 58), (238, 196, 110), (160, 110, 40)], 1.0, 2.4, 0.8,
            rot=55)
    # yolk smear where B's tip meets the drip
    dot(652, 714, 13, (244, 148, 14), 0.9)
    dot(660, 724, 8, (255, 192, 64), 0.85)
    # crisped edges: darker toasted tips
    dot(806, 622, 16, (150, 96, 34), 0.5)
    dot(762, 848, 16, (150, 96, 34), 0.5)


def rocket():
    """A small tuft of peppery rocket leaves filling the top of the plate."""
    for (lx, ly, ang, ln) in [(596, 386, -40, 26), (632, 374, -5, 28),
                              (662, 392, 30, 24), (606, 406, -70, 22),
                              (646, 410, 55, 24)]:
        blob(lx, ly, ln, ln * 0.42, (62, 120, 56), (38, 84, 38),
             alpha=0.95, rot=ang, feather=0.2, wobble=0.22)
    thick_line(596, 392, 662, 398, 3, (52, 100, 48), 0.8)


def butter_and_herbs():
    """Melting butter pat + parsley sprig on the omelette."""
    # butter: a melting pat, sinking into the hot omelette
    soft_spot(466, 436, 46, 28, (255, 228, 132), 0.6, rot=-8)
    blob(466, 432, 26, 15, (255, 238, 168), (246, 214, 120), alpha=0.95,
         rot=-8, feather=0.25, wobble=0.15)
    dot(458, 426, 6, (255, 255, 230), 0.85)
    # parsley sprig near the top of the plate
    for (lx, ly, ang) in [(392, 420, -30), (408, 408, 10), (424, 424, 55)]:
        blob(lx, ly, 13, 8, (52, 122, 52), (34, 88, 38), alpha=0.95,
             rot=ang, feather=0.2, wobble=0.2)
    thick_line(392, 430, 424, 424, 3, (52, 110, 48), 0.9)
    # a few loose chives on the plate
    for _ in range(10):
        x = rng.uniform(280, 760)
        y = rng.uniform(380, 760)
        ang = rng.uniform(0, 180)
        thick_line(x, y, x + 12 * math.cos(math.radians(ang)),
                   y + 12 * math.sin(math.radians(ang)), 3,
                   (62, 128, 54), 0.85)


def steam():
    """Rising steam above the hot omelette: soft wavy translucent columns."""
    for (bx, amp, ph) in [(450, 22, 0.0), (520, 26, 1.4), (590, 20, 2.6),
                          (380, 16, 3.6), (660, 15, 4.6)]:
        y = 460
        while y > 175:
            wob = amp * math.sin((460 - y) * 0.03 + ph)
            fade = (y - 160) / 300.0  # thinner as it rises and cools
            a = (0.09 + 0.04 * math.sin((460 - y) * 0.05 + ph)) * fade
            dot(bx + wob, y, 26, (255, 255, 255), a)
            dot(bx + wob + 9, y, 15, (255, 250, 240), a * 0.8)
            y -= 18


# ================================================================ table props
def napkin():
    """Folded sage linen napkin, bottom-left, partly out of frame."""
    pts = [(-30, 880), (300, 830), (360, 1010), (60, 1060)]
    soft_spot(150, 950, 220, 110, (30, 18, 8), 0.25, rot=8)
    fill_poly(pts, (168, 180, 158), 1.0)
    # fold line + woven stripe
    thick_line(20, 905, 315, 862, 3, (140, 154, 132), 0.8)
    thick_line(60, 940, 330, 898, 2, (150, 162, 142), 0.7)
    # fold shadow along the top edge
    thick_line(10, 892, 306, 848, 8, (120, 134, 114), 0.45)
    speckle(160, 940, 170, 70, 60,
            [(152, 164, 142), (182, 192, 172)], 1.0, 2.0, 0.5, rot=8)


def fork():
    """Steel fork at the right edge, handle cropped by the frame."""
    thick_line(928, 1010, 978, 712, 17, (150, 152, 156), 1.0)
    thick_line(924, 1010, 972, 714, 9, (205, 207, 210), 0.9)
    thick_line(934, 1000, 982, 720, 4, (235, 236, 238), 0.7)
    # neck flares into the head
    blob(982, 700, 30, 15, (168, 170, 174), (140, 142, 146), alpha=1.0,
         feather=0.2)
    # four tines
    for i, dx in enumerate([-18, -6, 6, 18]):
        thick_line(982 + dx, 692, 986 + dx * 1.15, 606, 6,
                   (176, 178, 182), 1.0)
        thick_line(980 + dx, 692, 984 + dx * 1.15, 610, 2.5,
                   (228, 230, 232), 0.7)


def tag():
    """Small kraft tag on the table: ONE EGG / A WHOLE FEAST."""
    cx, cy = 845, 892
    rot = -8
    # soft shadow
    soft_spot(cx + 6, cy + 8, 105, 42, (30, 18, 8), 0.28, rot=rot)
    # tag body (rotated rectangle via polygon)
    w, h = 92, 36
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)

    def rp(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    pts = [rp(-w, -h), rp(w, -h), rp(w, h), rp(-w, h)]
    fill_poly(pts, (232, 220, 195), 1.0)
    pts2 = [rp(-w + 5, -h + 5), rp(w - 5, -h + 5), rp(w - 5, h - 5),
            rp(-w + 5, h - 5)]
    fill_poly(pts2, (238, 228, 204), 1.0)
    # text, centred on the tag (drawn unrotated: small enough to read clean)
    t1 = "ONE EGG"
    t2 = "A WHOLE FEAST"
    draw_text(t1, cx - text_width(t1, 2) // 2, cy - 26, (90, 58, 30), 2)
    draw_text(t2, cx - text_width(t2, 1) // 2, cy + 2, (120, 88, 52), 1)


# ================================================================ finishing
def vignette_and_grade():
    """Warm grade + gentle vignette so the plate stays the bright centre."""
    for y in range(H):
        dy = (y - H / 2) / (H / 2)
        for x in range(W):
            dx = (x - W / 2) / (W / 2)
            d2 = dx * dx + dy * dy
            if d2 > 0.55:
                f = 1.0 - 0.11 * min(1.0, (d2 - 0.55) / 0.45)
            else:
                f = 1.0
            i = (y * W + x) * 3
            buf[i] = clamp(buf[i] * 1.03 * f)
            buf[i + 1] = clamp(buf[i + 1] * 1.01 * f)
            buf[i + 2] = clamp(buf[i + 2] * 0.96 * f)


def write_png(path, width, height, data):
    """Minimal PNG encoder: 8-bit RGB, Sub filter per scanline, zlib 9."""
    def chunk(typ, payload):
        c = struct.pack(">I", len(payload)) + typ + payload
        c += struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF)
        return c

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(1)  # Sub filter
        row = data[y * stride:(y + 1) * stride]
        prev = 0
        for i, b in enumerate(row):
            if i < 3:
                raw.append(b)
            else:
                raw.append((b - row[i - 3]) & 0xFF)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    t0 = time.time()
    wood_table()
    warm_light()
    napkin()
    fork()
    plate()
    hash_nest()
    omelette()
    jammy_yolk()
    tomatoes()
    toast_soldiers()
    butter_and_herbs()
    rocket()
    steam()
    tag()
    vignette_and_grade()
    n = write_png(OUT, W, H, buf)
    dt = time.time() - t0
    print("rendered %s (%dx%d, %d bytes) in %.1fs" % (OUT, W, H, n, dt))
    return 0


if __name__ == "__main__":
    sys.exit(main())
