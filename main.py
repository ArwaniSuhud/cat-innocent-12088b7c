#!/usr/bin/env python3
"""The Fish Moved Out Voluntarily.

One picture, drawn with the Python standard library only: a cat sits
perfectly innocent -- halo, closed eyes, paws pressed together -- inside
the goldfish bowl. Beside it, in a drinking glass, the evicted goldfish
stares back. No caption: the swap is the whole joke.
Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png), 1024x1024.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor, downsampled at the end
SIZE = 1024
W = SIZE * SS

INK = (74, 44, 26)         # warm brown cartoon outline
ORANGE = (243, 146, 55)
ORANGE_DARK = (214, 106, 32)
CREAM = (255, 238, 205)
PINK = (244, 150, 150)
GOLD = (250, 197, 66)
TEAL_DARK = (42, 96, 104)
GLASS_LINE = (110, 175, 190)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _span(self, y, x0, x1, color, alpha=255):
        """Fill one horizontal run on supersampled row y."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            inv = 255 - alpha
            buf = self.px
            for i in range(base, base + n * 3, 3):
                buf[i] = (r * alpha + buf[i] * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            half = rx * math.sqrt(1 - dy * dy)
            self._span(yy, int((cx - half) * SS), int((cx + half) * SS),
                       color, alpha)

    def ring(self, cx, cy, rx, ry, thick, color, alpha=255):
        """Ellipse outline: outer span minus inner span, row by row."""
        irx, iry = rx - thick, ry - thick
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            y = yy / SS
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            half = rx * math.sqrt(1 - dy * dy)
            idy = (y - cy) / iry if iry > 0 else 2
            if abs(idy) <= 1:
                ihalf = irx * math.sqrt(1 - idy * idy)
                self._span(yy, int((cx - half) * SS),
                           int((cx - ihalf) * SS), color, alpha)
                self._span(yy, int((cx + ihalf) * SS),
                           int((cx + half) * SS), color, alpha)
            else:
                self._span(yy, int((cx - half) * SS),
                           int((cx + half) * SS), color, alpha)

    def polygon(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i] * SS), int(nodes[i + 1] * SS),
                           color, alpha)

    def capsule(self, x1, y1, x2, y2, thick, color, alpha=255):
        r = thick / 2
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(int((min(y1, y2) - r) * SS),
                        int((max(y1, y2) + r) * SS) + 1):
            y = yy / SS
            for xx in range(int((min(x1, x2) - r) * SS),
                            int((max(x1, x2) + r) * SS) + 1):
                x = xx / SS
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy)
                                 / length2))
                px, py = x1 + t * dx, y1 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                    self._span(yy, xx, xx, color, alpha)

    def polyline(self, points, thick, color, alpha=255):
        for i in range(len(points) - 1):
            self.capsule(points[i][0], points[i][1],
                         points[i + 1][0], points[i + 1][1],
                         thick, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, thick, color, alpha=255):
        """Elliptical arc as a polyline; angles in degrees, y down."""
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, thick, color, alpha)

    def arc_band(self, cx, cy, rx, ry, thick, a0, a1, color, alpha=255):
        """Thick elliptical band between two angles (degrees, y down)."""
        irx, iry = rx - thick, ry - thick
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            y = yy / SS
            for xx in range(int((cx - rx) * SS), int((cx + rx) * SS) + 1):
                x = xx / SS
                outer = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                inner = ((x - cx) / irx) ** 2 + ((y - cy) / iry) ** 2
                if outer <= 1 and inner >= 1:
                    ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                    if a0 <= ang <= a1:
                        self._span(yy, xx, xx, color, alpha)


def outlined_ellipse(c, cx, cy, rx, ry, fill, grow=7):
    c.ellipse(cx, cy, rx + grow, ry + grow, INK)
    c.ellipse(cx, cy, rx, ry, fill)


def draw(c):
    # ---- room: cream wall, mint halo backdrop, wooden table ----
    for y in range(0, 1024, 4):
        t = y / 1024
        col = (int(250 - 26 * t), int(231 - 34 * t), int(196 - 30 * t))
        c.rect(0, y, 1024, y + 4, col)
    c.ellipse(405, 470, 375, 375, (191, 227, 208))       # backdrop disc
    c.rect(0, 800, 1024, 1024, (138, 90, 51))             # table
    c.rect(0, 800, 1024, 826, (168, 112, 64))
    c.rect(0, 826, 1024, 834, (110, 68, 38))
    for x in (170, 430, 700, 920):                        # plank seams
        c.capsule(x, 840, x - 26, 1024, 5, (116, 72, 40))
    c.ellipse(405, 828, 300, 34, (90, 56, 30), alpha=120)  # shadows
    c.ellipse(820, 828, 105, 22, (90, 56, 30), alpha=120)
    c.ellipse(430, 848, 170, 18, (120, 190, 220), alpha=70)  # puddle

    # ---- the cat, squeezed into the goldfish bowl ----
    # tail curling up inside the bowl, striped, cream tip
    c.polyline([(545, 742), (602, 700), (612, 618), (598, 548)],
               56, INK)
    c.polyline([(545, 742), (602, 700), (612, 618), (598, 548)],
               42, ORANGE)
    for (x1, y1, x2, y2) in [(578, 724, 622, 700), (592, 650, 634, 642),
                             (582, 584, 622, 580)]:
        c.capsule(x1, y1, x2, y2, 14, ORANGE_DARK)
    c.ellipse(598, 542, 23, 23, CREAM)

    # body and belly
    outlined_ellipse(c, 405, 592, 186, 216, ORANGE)
    c.ellipse(405, 652, 112, 142, CREAM)
    for (x1, y1, x2, y2) in [(238, 560, 282, 578), (232, 640, 278, 650),
                             (572, 560, 528, 578), (578, 640, 532, 650)]:
        c.capsule(x1, y1, x2, y2, 16, ORANGE_DARK)

    # arms folded in, paws pressed together in perfect innocence
    c.capsule(292, 548, 378, 506, 66, INK)
    c.capsule(518, 548, 432, 506, 66, INK)
    c.capsule(292, 548, 378, 506, 52, ORANGE)
    c.capsule(518, 548, 432, 506, 52, ORANGE)
    outlined_ellipse(c, 380, 488, 31, 64, CREAM, grow=6)
    outlined_ellipse(c, 430, 488, 31, 64, CREAM, grow=6)
    for x in (380, 430):
        c.capsule(x, 444, x, 472, 6, INK)

    # (head is drawn after the glass: it pokes out of the bowl)

    # ---- water and glass over the body ----
    wave = []
    for i in range(41):
        x = 132 + i * (546 / 40)
        wave.append((x, 566 + 9 * math.sin(i / 40 * math.pi * 5)))
    bowl_bottom = []
    for i in range(25):
        a = math.radians(18 + i * (144 / 24))
        bowl_bottom.append((405 + 286 * math.cos(a),
                            548 + 272 * math.sin(a)))
    c.polygon(wave + bowl_bottom, (92, 178, 222), alpha=105)
    for (x, y, r) in [(300, 640, 13), (330, 700, 9), (500, 668, 11),
                      (472, 724, 8), (405, 760, 10), (268, 724, 7)]:
        c.ring(x, y, r, r, 4, (255, 255, 255), alpha=170)  # bubbles
    c.ellipse(405, 548, 290, 275, (175, 222, 238), alpha=42)  # glass tint
    c.ring(405, 548, 294, 279, 9, TEAL_DARK)              # bowl outline
    c.ring(405, 548, 290, 275, 6, GLASS_LINE)
    c.arc_band(405, 548, 272, 257, 20, 148, 208, (255, 255, 255),
               alpha=95)
    c.ellipse(238, 372, 16, 26, (255, 255, 255), alpha=120)

    # ---- head poking out of the bowl, halo and all ----
    for pts in [[(282, 222), (314, 84), (392, 168)],
                [(528, 222), (496, 84), (418, 168)]]:
        cx = sum(p[0] for p in pts) / 3
        cy = sum(p[1] for p in pts) / 3
        big = [(cx + (x - cx) * 1.14, cy + (y - cy) * 1.14)
               for x, y in pts]
        c.polygon(big, INK)
        c.polygon(pts, ORANGE)
        inner = [(cx + (x - cx) * 0.52, cy + (y - cy) * 0.52 + 8)
                 for x, y in pts]
        c.polygon(inner, PINK)
    outlined_ellipse(c, 405, 288, 158, 138, ORANGE)
    c.ellipse(405, 352, 92, 62, CREAM)                    # muzzle
    for x in (362, 405, 448):                             # forehead stripes
        c.capsule(x, 168, x, 206, 15, ORANGE_DARK)
    c.ring(405, 66, 102, 27, 17, INK)                     # halo
    c.ring(405, 66, 99, 25, 12, GOLD)
    # the face: eyes shut, brows up, tiny satisfied smile
    c.arc(326, 292, 36, 27, 195, 345, 11, INK)            # closed eyes
    c.arc(484, 292, 36, 27, 195, 345, 11, INK)
    c.arc(326, 248, 30, 18, 205, 335, 8, INK)             # raised brows
    c.arc(484, 248, 30, 18, 205, 335, 8, INK)
    c.ellipse(405, 332, 17, 12, (226, 106, 120))          # nose
    c.arc(386, 344, 20, 16, 15, 150, 8, INK)              # mouth, two lobes
    c.arc(424, 344, 20, 16, 30, 165, 8, INK)
    c.ellipse(292, 348, 34, 20, PINK, alpha=130)          # cheeks
    c.ellipse(518, 348, 34, 20, PINK, alpha=130)
    for (x1, y1, x2, y2) in [(318, 336, 196, 316), (316, 356, 198, 362),
                             (492, 336, 614, 316), (494, 356, 612, 362)]:
        c.capsule(x1, y1, x2, y2, 6, INK)                 # whiskers

    # ---- the evicted goldfish, in a drinking glass ----
    glass = [(722, 492), (918, 492), (894, 818), (746, 818)]
    c.polygon(glass, (190, 228, 240), alpha=70)
    c.polygon([(736, 544), (904, 544), (888, 806), (752, 806)],
              (92, 178, 222), alpha=130)
    # fish, facing the cat, deeply unimpressed
    c.polygon([(856, 664), (900, 620), (900, 710)], INK)
    c.polygon([(854, 664), (893, 628), (893, 702)], (255, 110, 80))
    outlined_ellipse(c, 806, 664, 62, 46, (255, 122, 84), grow=6)
    c.arc(830, 664, 28, 40, 250, 470, 10, (226, 82, 56))  # gill curve
    c.ellipse(812, 692, 23, 13, (255, 170, 120))         # fin
    c.ellipse(772, 648, 15, 15, (255, 255, 255))         # eye, aimed left
    c.ellipse(764, 648, 8, 8, INK)
    c.capsule(748, 682, 772, 682, 7, INK)                 # flat mouth
    c.arc(772, 622, 20, 12, 200, 340, 7, INK)             # raised brow
    for (x, y, r) in [(766, 596, 8), (788, 572, 6), (852, 592, 7)]:
        c.ring(x, y, r, r, 4, (255, 255, 255), alpha=180)
    c.polyline([(722, 492), (746, 818), (894, 818), (918, 492)],
               9, TEAL_DARK)
    c.polyline([(722, 492), (746, 818), (894, 818), (918, 492)],
               5, GLASS_LINE)
    c.ring(820, 492, 100, 18, 8, TEAL_DARK)               # glass rim
    c.ring(820, 492, 98, 17, 5, GLASS_LINE)
    c.capsule(758, 560, 770, 760, 14, (255, 255, 255), alpha=100)

    # stray droplets on the table: the only other evidence
    for (x, y, r) in [(706, 852, 12), (742, 876, 8), (150, 866, 9)]:
        c.ellipse(x, y, r, r * 0.55, (120, 190, 220), alpha=160)


def downsample(c):
    """Average each 2x2 supersampled block into one output pixel."""
    src, out = c.px, bytearray(SIZE * SIZE * 3)
    row = W * 3
    for y in range(SIZE):
        s0 = (2 * y) * row
        s1 = s0 + row
        d = y * SIZE * 3
        for x in range(SIZE):
            i = s0 + x * 6
            j = s1 + x * 6
            out[d] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
            out[d + 1] = (src[i + 1] + src[i + 4] + src[j + 1]
                          + src[j + 4]) >> 2
            out[d + 2] = (src[i + 2] + src[i + 5] + src[j + 2]
                          + src[j + 5]) >> 2
            d += 3
    return out


def write_png(path, pixels):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2,
                                        0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)


def main():
    canvas = Canvas()
    draw(canvas)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample(canvas))


if __name__ == "__main__":
    main()
