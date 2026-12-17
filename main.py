#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

One funny picture, drawn from scratch with a tiny pure-Python rasterizer
(standard library only). The gag: the frantic little alarm clock has been
completely disarmed by its own victim -- the impossibly sleepy orange cat
is wearing the clock's two bells as earmuffs and hugging its hammer like a
teddy bear, while the clock, sweating and tiptoeing, tries a giant feather
on the cat's nose and a tipping bucket of water at the same time.
No text, letters or numbers anywhere in the picture.

Writes /output/entry.png (1024x1024, well under 1 MiB).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliased edges
CW, CH = W * SS, H * SS

# ---------------------------------------------------------------- canvas
buf = bytearray(CW * CH * 3)


def _set_span(y, x0, x1, rgb):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(rgb) * (x1 - x0 + 1)


def fill_rect(x, y, w, h, rgb):
    x, y, w, h = int(x * SS), int(y * SS), int(w * SS), int(h * SS)
    for yy in range(y, y + h):
        _set_span(yy, x, x + w - 1, rgb)


def ellipse(cx, cy, rx, ry, rgb, rot=0.0):
    """Filled ellipse, optionally rotated (radians)."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0:
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            _set_span(yy, int(cx - dx), int(cx + dx), rgb)
        return
    c, s = math.cos(rot), math.sin(rot)
    ext = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
    exty = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
    # implicit form: A x^2 + B xy + C y^2 <= 1 in centred coords
    A = (c / rx) ** 2 + (s / ry) ** 2
    B = 2 * c * s * (1 / rx ** 2 - 1 / ry ** 2)
    C = (s / rx) ** 2 + (c / ry) ** 2
    for yy in range(int(cy - exty), int(cy + exty) + 1):
        dy = yy - cy
        # solve A dx^2 + (B dy) dx + (C dy^2 - 1) = 0
        disc = (B * dy) ** 2 - 4 * A * (C * dy * dy - 1)
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        x0 = cx + (-B * dy - sq) / (2 * A)
        x1 = cx + (-B * dy + sq) / (2 * A)
        _set_span(yy, int(x0), int(x1), rgb)


def circle(cx, cy, r, rgb):
    ellipse(cx, cy, r, r, rgb)


def ring(cx, cy, r, width, rgb, a0=0.0, a1=2 * math.pi):
    """Arc band (angles in radians, 0 = +x, growing clockwise in screen space)."""
    steps = max(24, int(abs(a1 - a0) * r))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), width / 2, rgb)


def polygon(points, rgb):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    n = len(pts)
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _set_span(yy, int(nodes[i]), int(nodes[i + 1]), rgb)


def thick_line(points, width, rgb):
    """Polyline with round joints/caps."""
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(length / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, rgb)
    if len(points) == 1:
        circle(points[0][0], points[0][1], width / 2, rgb)


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((
            u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1],
        ))
    return pts


def outlined_ellipse(cx, cy, rx, ry, fill, ink, ow=7, rot=0.0):
    ellipse(cx, cy, rx + ow, ry + ow, ink, rot)
    ellipse(cx, cy, rx, ry, fill, rot)


# ---------------------------------------------------------------- palette
INK = (43, 32, 54)
WALL_TOP = (38, 42, 82)
WALL_BOT = (58, 56, 110)
FLOOR = (74, 54, 84)
FLOOR_LINE = (60, 42, 70)
RUG = (38, 128, 140)
RUG_IN = (52, 152, 160)
CREAM = (255, 243, 214)
RED = (226, 62, 72)
RED_DARK = (178, 38, 52)
GOLD = (250, 190, 60)
GOLD_DARK = (214, 148, 32)
CAT = (247, 158, 64)
CAT_DARK = (222, 116, 40)
CAT_CREAM = (255, 228, 196)
PINK = (248, 150, 160)
TEAL = (64, 178, 188)
BLUE = (74, 128, 214)
WATER = (140, 210, 250)
WHITE = (255, 255, 255)
PURPLE = (122, 92, 178)
PURPLE_DARK = (96, 68, 148)
MOON = (255, 236, 170)
SWEAT = (150, 220, 255)


def star(cx, cy, r, rgb):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], rgb)


def drop(cx, cy, r, rgb):
    circle(cx, cy + r * 0.35, r, rgb)
    polygon([(cx - r * 0.82, cy + r * 0.15), (cx + r * 0.82, cy + r * 0.15),
             (cx, cy - r * 1.5)], rgb)


def draw():
    # ---- room: night wall, floor, rug
    for i in range(48):
        t = i / 47
        col = tuple(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t) for k in range(3))
        fill_rect(0, i * 16, W, 16, col)
    fill_rect(0, 768, W, H - 768, FLOOR)
    for x in range(-200, 1200, 170):
        thick_line([(x, 1024), (x + 90, 768)], 5, FLOOR_LINE)
    thick_line([(0, 768), (1024, 768)], 8, INK)
    ellipse(540, 905, 470, 105, INK)
    ellipse(540, 900, 462, 98, RUG)
    ellipse(540, 900, 380, 72, RUG_IN)
    ellipse(540, 900, 290, 50, RUG)

    # ---- window with moon (top-left), sleepy night
    fill_rect(58, 58, 252, 300, INK)
    fill_rect(72, 72, 224, 272, (30, 34, 74))
    circle(215, 150, 46, MOON)
    circle(238, 138, 40, (30, 34, 74))
    for sx, sy, sr in [(110, 110, 11), (140, 200, 8), (105, 285, 9),
                       (255, 250, 10), (180, 300, 7), (262, 105, 7)]:
        star(sx, sy, sr, (255, 244, 190))
    fill_rect(176, 72, 12, 272, INK)
    fill_rect(72, 200, 224, 12, INK)
    # curtains
    polygon([(58, 58), (128, 58), (104, 250), (128, 358), (58, 358)], PURPLE)
    polygon([(310, 58), (244, 58), (266, 250), (244, 358), (310, 358)], PURPLE)
    thick_line([(88, 70), (84, 340)], 7, PURPLE_DARK)
    thick_line([(282, 70), (286, 340)], 7, PURPLE_DARK)
    fill_rect(46, 44, 276, 16, GOLD_DARK)
    circle(46, 52, 14, GOLD)
    circle(322, 52, 14, GOLD)

    # small wall stars / dots on the right wall
    for sx, sy, sr in [(880, 120, 12), (950, 210, 9), (820, 230, 8), (960, 90, 7)]:
        star(sx, sy, sr, (150, 150, 205))

    # ---- cat's cushion (big, plush)
    outlined_ellipse(660, 795, 330, 92, PURPLE, INK, 8)
    ellipse(660, 778, 300, 66, (140, 108, 196))
    for gx in range(420, 920, 84):
        circle(gx, 800, 9, PURPLE_DARK)

    # ============================================================ THE CAT
    # tail curled around the front, striped, tip flicking lazily
    tail = bezier((905, 700), (985, 790), (880, 885), (735, 862), 48)
    thick_line(tail, 58, INK)
    thick_line(tail, 44, CAT)
    for i in range(6, 46, 9):
        x, y = tail[i]
        circle(x, y, 20, CAT_DARK)
    thick_line(tail, 44, CAT)  # repaint base, stripes as bands below
    for i in range(8, 46, 10):
        x, y = tail[i]
        x2, y2 = tail[min(i + 3, 48)]
        thick_line([(x, y), (x2, y2)], 46, CAT_DARK)
    x, y = tail[47]
    circle(x, y, 23, CAT_CREAM)

    # body: huge, blissfully sprawled
    outlined_ellipse(685, 655, 285, 185, CAT, INK, 8, rot=-0.10)
    # cream belly
    ellipse(700, 720, 190, 105, CAT_CREAM, rot=-0.10)
    # back stripes
    for sx, sy, ln in [(700, 500, 52), (790, 515, 58), (875, 555, 52), (620, 492, 44)]:
        thick_line(bezier((sx, sy), (sx + 6, sy + ln * 0.5), (sx - 4, sy + ln * 0.8),
                          (sx + 2, sy + ln), 16), 17, CAT_DARK)
    # hind paw sticking out, toe beans up
    outlined_ellipse(880, 770, 78, 52, CAT, INK, 7, rot=0.5)
    ellipse(905, 745, 30, 22, PINK, rot=0.5)
    for tx, ty in [(862, 722), (888, 712), (914, 718)]:
        circle(tx, ty, 11, PINK)

    # head, resting sideways, utterly serene
    # ears first (bells will sit on them as earmuffs)
    polygon([(448, 452), (478, 348), (548, 420)], INK)
    polygon([(458, 440), (482, 368), (532, 418)], CAT)
    polygon([(474, 424), (486, 386), (514, 414)], PINK)
    polygon([(596, 414), (668, 340), (682, 452)], INK)
    polygon([(604, 420), (656, 362), (668, 442)], CAT)
    polygon([(620, 418), (650, 382), (656, 428)], PINK)
    outlined_ellipse(565, 545, 168, 148, CAT, INK, 8)
    # forehead stripes
    for sx in (520, 565, 610):
        thick_line([(sx, 408), (sx, 448)], 15, CAT_DARK)
    # cream muzzle
    ellipse(520, 618, 92, 62, CAT_CREAM)
    # closed, contented eyes (happy arcs)
    ring(478, 528, 34, 11, INK, math.radians(15), math.radians(165))
    ring(612, 528, 34, 11, INK, math.radians(15), math.radians(165))
    # little lashes
    thick_line([(446, 540), (432, 550)], 8, INK)
    thick_line([(644, 540), (658, 550)], 8, INK)
    # nose + sleepy smile
    polygon([(498, 592), (542, 592), (520, 618)], PINK)
    thick_line(bezier((520, 618), (520, 638), (492, 646), (472, 632), 20), 8, INK)
    thick_line(bezier((520, 618), (520, 638), (548, 646), (568, 632), 20), 8, INK)
    # blush
    ellipse(438, 600, 30, 17, (250, 170, 150))
    ellipse(660, 600, 30, 17, (250, 170, 150))
    # whiskers, drooping with sleep
    for pts in [[(452, 606), (382, 618)], [(454, 628), (390, 652)],
                [(640, 606), (706, 612)], [(638, 628), (698, 648)]]:
        thick_line(pts, 6, (255, 240, 220))

    # ---- the clock's bells, worn as earmuffs (gold domes + band)
    thick_line(bezier((492, 392), (520, 318), (612, 318), (642, 392), 36), 15, INK)
    thick_line(bezier((492, 392), (520, 318), (612, 318), (642, 392), 36), 8, RED_DARK)
    for bx, by in [(488, 412), (646, 412)]:
        outlined_ellipse(bx, by, 56, 50, GOLD, INK, 7)
        ellipse(bx - 18, by - 18, 20, 13, (255, 226, 150), rot=-0.6)
        circle(bx, by + 46, 13, GOLD_DARK)
        circle(bx, by + 46, 13, INK)
        circle(bx, by + 43, 10, GOLD_DARK)

    # ---- front paws hugging the clock's hammer like a teddy
    # hammer: handle + head, clutched to the chest
    thick_line([(640, 800), (612, 668)], 26, INK)
    thick_line([(640, 800), (612, 668)], 16, (170, 116, 70))
    outlined_ellipse(606, 640, 30, 30, GOLD, INK, 7)
    circle(596, 628, 10, (255, 226, 150))
    # paws wrapped over it
    outlined_ellipse(588, 716, 52, 40, CAT, INK, 7, rot=0.6)
    outlined_ellipse(660, 748, 52, 40, CAT, INK, 7, rot=-0.6)
    for tx, ty in [(566, 700), (584, 692), (668, 728), (686, 738)]:
        thick_line([(tx, ty), (tx + 4, ty + 14)], 6, CAT_DARK)

    # dream bubbles with a tiny fish (no letters, just dreams)
    for bx, by, br in [(742, 408, 17), (792, 352, 26), (862, 282, 52)]:
        circle(bx, by, br + 5, INK)
        circle(bx, by, br, (238, 246, 255))
    ellipse(856, 284, 30, 17, TEAL)
    polygon([(880, 284), (902, 266), (902, 302)], TEAL)
    circle(842, 278, 5, INK)
    ring(856, 284, 18, 5, (40, 140, 152), math.radians(-60), math.radians(60))

    # ============================================================ THE CLOCK
    # vibration / panic arcs around it
    for r, a0, a1 in [(215, 200, 285), (248, 210, 275), (215, 255, 340), (248, 262, 330)]:
        ring(268, 520, r, 11, (255, 214, 120), math.radians(a0), math.radians(a1))

    # legs: tiptoeing, one bent in panic
    thick_line([(215, 668), (196, 780), (188, 852)], 24, INK)
    thick_line([(215, 668), (196, 780), (188, 852)], 14, RED_DARK)
    thick_line([(322, 668), (368, 762), (338, 838)], 24, INK)
    thick_line([(322, 668), (368, 762), (338, 838)], 14, RED_DARK)
    # shoes: one on tiptoe
    outlined_ellipse(196, 866, 46, 22, TEAL, INK, 6, rot=-0.35)
    outlined_ellipse(352, 852, 48, 22, TEAL, INK, 6, rot=0.15)

    # left arm hoisting a tipping bucket of water
    thick_line(bezier((150, 520), (96, 470), (92, 392), (128, 330), 32), 26, INK)
    thick_line(bezier((150, 520), (96, 470), (92, 392), (128, 330), 32), 16, RED)
    # right arm stretched long, feather to the cat's nose
    thick_line(bezier((392, 540), (452, 560), (470, 590), (486, 600), 32), 26, INK)
    thick_line(bezier((392, 540), (452, 560), (470, 590), (486, 600), 32), 16, RED)
    circle(132, 326, 24, INK)
    circle(132, 326, 17, CREAM)
    circle(490, 602, 24, INK)
    circle(490, 602, 17, CREAM)

    # bare bell-stubs on top (its bells are on the cat), springs wobbling
    for sx, lean in [(196, -26), (340, 26)]:
        thick_line(bezier((sx, 372), (sx + lean, 338), (sx - lean, 312),
                          (sx + lean * 0.6, 282), 28), 13, INK)
        thick_line(bezier((sx, 372), (sx + lean, 338), (sx - lean, 312),
                          (sx + lean * 0.6, 282), 28), 7, GOLD_DARK)
        circle(sx + lean * 0.6, 276, 15, INK)
        circle(sx + lean * 0.6, 276, 10, GOLD)

    # body: red rim, cream face, leaning toward the cat
    outlined_ellipse(268, 522, 172, 172, RED, INK, 9)
    ellipse(268, 522, 146, 146, CREAM)
    ellipse(268, 522, 146, 146, CREAM)
    ring(268, 522, 146, 7, RED_DARK)
    # tick marks only -- no numbers
    for k in range(12):
        a = k * math.pi / 6
        r1, r2 = (118, 138) if k % 3 == 0 else (126, 138)
        thick_line([(268 + r1 * math.cos(a), 522 + r1 * math.sin(a)),
                    (268 + r2 * math.cos(a), 522 + r2 * math.sin(a))],
                   10 if k % 3 == 0 else 6, INK)
    # drooping, exhausted hands (both sagging downward)
    thick_line(bezier((268, 522), (250, 566), (238, 596), (230, 632), 24), 15, INK)
    thick_line(bezier((268, 522), (292, 574), (306, 612), (316, 650), 24), 11, RED_DARK)
    circle(268, 522, 17, INK)
    circle(268, 522, 10, GOLD)

    # face: bulging eyes, screaming open mouth
    for ex in (216, 320):
        outlined_ellipse(ex, 452, 34, 40, WHITE, INK, 6)
        circle(ex + 12, 460, 13, INK)          # pupils locked on the cat
        circle(ex + 16, 454, 5, WHITE)
    # raised, desperate brows
    thick_line(bezier((182, 404), (212, 384), (242, 386), (256, 400), 20), 11, INK)
    thick_line(bezier((286, 400), (306, 382), (338, 384), (356, 402), 20), 11, INK)
    # screaming mouth
    outlined_ellipse(268, 618, 40, 52, (120, 34, 48), INK, 7)
    ellipse(268, 648, 26, 18, PINK)
    fill_rect(240, 574, 56, 16, WHITE)
    # sweat flying off
    for dx, dy, dr in [(96, 420, 17), (128, 356, 13), (428, 402, 16),
                       (452, 472, 12), (84, 500, 12)]:
        drop(dx, dy, dr, SWEAT)

    # ---- bucket of water, tipping, one drop about to fall
    polygon([(58, 238), (212, 214), (196, 340), (78, 352)], INK)
    polygon([(68, 246), (202, 224), (188, 332), (86, 342)], BLUE)
    ellipse(135, 235, 68, 17, WATER, rot=-0.17)
    ellipse(118, 230, 30, 8, (200, 238, 255), rot=-0.17)
    thick_line(bezier((76, 248), (110, 180), (176, 172), (200, 226), 28), 10, INK)
    drop(222, 268, 15, WATER)
    drop(238, 330, 10, WATER)

    # ---- giant feather tickling the cat's nose
    feather = bezier((492, 600), (430, 520), (428, 438), (478, 372), 40)
    # vane: layered leaf shapes along the shaft
    for i in range(4, 40, 3):
        x, y = feather[i]
        wdt = 52 * math.sin(math.pi * (i / 44)) + 8
        ellipse(x - wdt * 0.42, y, wdt * 0.55, 15, TEAL, rot=0.85)
        ellipse(x + wdt * 0.42, y, wdt * 0.55, 15, (110, 205, 214), rot=-0.85)
    thick_line(feather, 9, (240, 248, 250))
    thick_line(feather, 4, (170, 200, 205))
    # tickle sparkles at the nose
    for sx, sy in [(470, 566), (452, 610), (486, 640)]:
        star(sx, sy, 13, (255, 224, 130))


def downsample():
    out = bytearray(W * H * 3)
    src = buf
    for y in range(H):
        r0 = (2 * y) * CW * 3
        r1 = r0 + CW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)


def main():
    draw()
    pixels = downsample()
    out_dir = "/output" if os.path.isdir("/output") else "."
    write_png(os.path.join(out_dir, "entry.png"), pixels)


if __name__ == "__main__":
    main()
