#!/usr/bin/env python3
"""Sum up Friday 4 December 2026's world news in one image.

A program that draws a 1024x1024 newspaper front page with the Python
standard library only (zlib/struct PNG encoder written by hand, no
third-party packages, no network). It writes /output/entry.png and is
fully deterministic: the same bytes on every run.

Stories drawn (all reported on 4 December 2026):
  * US Senate grills Nvidia chief Jensen Huang over AI chips smuggled
    to China
  * Russian strikes hit a Kyiv shopping centre; Rubio warns the war
    risks spilling over
  * UN: the strongest El Nino ever recorded peaks in December-January
  * India passes the women's reservation bills in Parliament
  * Canada's Carney abandons the 2030 climate target
  * Also today: UAE quits the Sudan Quad, Gukesh draws game 7,
    Nepal flood toll 5,366, a 5.5 quake in Turkey, a Myanmar bus
    crash kills 24, Eisenkot in talks after Bennett's veto bid
"""

import os
import struct
import zlib

W = 1024
H = 1024

# Palette: warm newsprint, navy ink, red accents.
PAPER = (247, 243, 234)
INK = (17, 20, 24)
NAVY = (20, 38, 77)
NAVY_LT = (38, 62, 110)
RED = (179, 38, 30)
GOLD = (201, 162, 39)
TEAL = (14, 107, 107)
GREY = (105, 105, 100)
LIGHT = (232, 226, 214)
WHITE = (255, 255, 255)
SKY = (168, 200, 225)
CHIP = (30, 46, 74)

# 5x7 bitmap font, uppercase only (newspaper style). Each glyph is 7 rows
# of 5 characters; '#' is ink, '.' is blank.
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
}


def _chunk(ctype, data):
    """One PNG chunk: length, type, data, CRC32."""
    out = struct.pack(">I", len(data)) + ctype + data
    out += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
    return out


def encode_png(width, height, rgb):
    """Encode raw RGB bytes as a PNG. Deterministic: fixed filter (none)
    on every row and a fixed zlib level, so identical input gives
    identical output bytes on every run and machine."""
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type 0 (none)
        raw += rgb[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    return sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


class Canvas:
    """A flat RGB canvas with simple vector drawing helpers."""

    def __init__(self, width, height, bg):
        self.w = width
        self.h = height
        self.px = bytearray(bg * (width * height))

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = color

    def rect(self, x, y, w, h, color):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x0, x1):
                i = base + (xx - x0) * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = color

    def hline(self, x, y, w, color, t=1):
        self.rect(x, y, w, t, color)

    def vline(self, x, y, h, color, t=1):
        self.rect(x, y, t, h, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        """Bresenham line with a square brush of thickness t."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.rect(x0 - t // 2, y0 - t // 2, t, t, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, color, fill=True):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d2 = (xx - cx) ** 2 + (yy - cy) ** 2
                if fill:
                    if d2 <= r * r:
                        self.set(xx, yy, color)
                else:
                    if r * r - 2 * r <= d2 <= r * r:
                        self.set(xx, yy, color)

    def poly(self, points, color):
        """Scanline fill of a simple polygon."""
        if not points:
            return
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            xs = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                for x in range(int(xs[j]), int(xs[j + 1]) + 1):
                    self.set(x, y, color)

    def star(self, cx, cy, r, color):
        """Five-pointed star, for flags and markers."""
        import math
        pts = []
        for k in range(10):
            ang = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((cx + int(rr * math.cos(ang)),
                        cy + int(rr * math.sin(ang))))
        self.poly(pts, color)

FONT.update({
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    '3': ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    '4': ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ',': ("00000", "00000", "00000", "00000", "01100", "00100", "01000"),
    ':': ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    ';': ("00000", "01100", "01100", "00000", "01100", "00100", "01000"),
    '!': ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    '?': ("01110", "10001", "00001", "00110", "00100", "00000", "00100"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    '"': ("01010", "01010", "00000", "00000", "00000", "00000", "00000"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    '(': ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ')': ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    '/': ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    '&': ("01100", "10010", "10100", "01000", "10101", "10010", "01101"),
    '%': ("11001", "11010", "00010", "00100", "01000", "01011", "10011"),
    '$': ("00100", "01111", "10100", "01110", "00101", "11110", "00100"),
    '#': ("01010", "01010", "11111", "01010", "11111", "01010", "01010"),
    '*': ("00000", "00100", "10101", "01110", "10101", "00100", "00000"),
    '+': ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    '=': ("00000", "00000", "11111", "00000", "11111", "00000", "00000"),
    '<': ("00010", "00100", "01000", "10000", "01000", "00100", "00010"),
    '>': ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    '@': ("01110", "10001", "10111", "10101", "10110", "10000", "01110"),
    '_': ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    '•': ("00000", "00000", "01100", "01100", "01100", "00000", "00000"),
    '—': ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
})


def text_width(text, scale):
    """Pixel width of text at a scale (5 px glyph + 1 px gap)."""
    return len(text) * 6 * scale - scale


def draw_text(cv, x, y, text, scale, color, bold=False):
    """Draw uppercase text; returns the x just past the last glyph."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == '1':
                    cv.rect(cx + col * scale, y + row * scale,
                            scale, scale, color)
                    if bold:
                        cv.rect(cx + col * scale + 1, y + row * scale,
                                scale, scale, color)
        cx += 6 * scale
    return cx


def draw_text_centered(cv, cx, y, text, scale, color, bold=False):
    draw_text(cv, cx - text_width(text, scale) // 2, y,
              text, scale, color, bold)


def wrap_text(text, scale, max_width):
    """Greedy word wrap; returns a list of lines that fit max_width."""
    words = text.split(' ')
    lines, cur = [], ''
    for word in words:
        trial = word if not cur else cur + ' ' + word
        if text_width(trial, scale) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            # A single word too wide: split it by characters.
            while text_width(word, scale) > max_width:
                n = max_width // (6 * scale)
                lines.append(word[:n])
                word = word[n:]
            cur = word
    if cur:
        lines.append(cur)
    return lines


def headline(cv, x, y, text, scale, max_width, color=INK, leading=None):
    """Wrapped headline; returns the y below the last line."""
    leading = leading if leading is not None else int(9 * scale)
    for line in wrap_text(text, scale, max_width):
        draw_text(cv, x, y, line, scale, color, bold=True)
        y += leading
    return y


def kicker(cv, x, y, text, scale=2, color=RED):
    """Small red section label with a rule beneath it."""
    draw_text(cv, x, y, text, scale, color, bold=True)
    return y + 7 * scale + 4


def deck(cv, x, y, text, scale, max_width, color=INK, leading=None):
    """Wrapped body copy; returns the y below the last line."""
    leading = leading if leading is not None else int(9 * scale)
    for line in wrap_text(text, scale, max_width):
        draw_text(cv, x, y, line, scale, color)
        y += leading
    return y


def rule(cv, x, y, w, color=INK, t=2):
    cv.hline(x, y, w, color, t)

def draw_chip(cv, x, y, size):
    """A microchip: dark body, gold pins, an 'AI' die in the middle."""
    pin = size // 12
    gap = size // 6
    # Pins on all four sides.
    for i in range(4):
        off = gap + i * (size - 2 * gap) // 3
        cv.rect(x + off - pin // 2, y - pin, pin, pin, GOLD)
        cv.rect(x + off - pin // 2, y + size, pin, pin, GOLD)
        cv.rect(x - pin, y + off - pin // 2, pin, pin, GOLD)
        cv.rect(x + size, y + off - pin // 2, pin, pin, GOLD)
    cv.rect(x, y, size, size, CHIP)
    cv.rect(x + 3, y + 3, size - 6, size - 6, NAVY_LT)
    inner = size // 2
    cv.rect(x + (size - inner) // 2, y + (size - inner) // 2,
            inner, inner, PAPER)
    draw_text_centered(cv, x + size // 2, y + (size - inner) // 2 + 8,
                       "AI", 4, NAVY, bold=True)
    cv.rect(x + (size - inner) // 2, y + (size - inner) // 2 + 44,
            inner, 4, RED)


def draw_thermometer(cv, x, y, w, h, fill_frac):
    """A thermometer with the mercury filled to fill_frac."""
    cv.rect(x, y, w, h, WHITE)
    cv.rect(x, y, w, h, INK)  # border via outline below
    cv.rect(x + 2, y + 2, w - 4, h - 4, WHITE)
    bulb_r = w
    bx, by = x + w // 2, y + h + bulb_r // 2
    fill_h = int((h - 6) * fill_frac)
    cv.rect(x + 4, y + h - 4 - fill_h, w - 8, fill_h, RED)
    cv.circle(bx, by, bulb_r, INK)
    cv.circle(bx, by, bulb_r - 3, RED)
    cv.rect(x + w // 2 - 2, y + h - 6, 5, bulb_r, RED)


def draw_burst(cv, cx, cy, r, color=RED):
    """An explosion burst: two overlapping stars."""
    cv.star(cx, cy, r, color)
    cv.star(cx, cy, int(r * 0.55), GOLD)


def draw_bars(cv, x, y, w, h, values, color=RED):
    """A tiny rising bar chart (values 0..1) with a baseline."""
    n = len(values)
    bw = w // (n * 2)
    for i, v in enumerate(values):
        bh = int(h * v)
        bx = x + i * 2 * bw + bw // 2
        cv.rect(bx, y + h - bh, bw, bh, color)
    cv.hline(x, y + h, w, INK, 2)


# The day's stories, in the order the page shows them. Every line is
# written for this page from the wire reports of 4 December 2026.
LEAD = {
    "kicker": "WASHINGTON  •  TECHNOLOGY",
    "headline": "SENATE GRILLS NVIDIA CHIEF",
    "deck": ("HUANG ADMITS AI CHIPS WERE SMUGGLED INTO CHINA DESPITE "
             "U.S. CONTROLS, AS SENATORS PRESS HIM ON A CUSTOMER "
             "LINKED TO BEIJING."),
}

ROW2 = [
    {
        "kicker": "KYIV  •  WAR IN UKRAINE",
        "headline": "SHOPPING CENTRE HIT AS STRIKES POUND KYIV",
        "deck": ("RUBIO WARNS AT NATO THAT THE WAR RISKS SPILLING "
                 "BEYOND UKRAINE'S BORDERS."),
    },
    {
        "kicker": "CLIMATE  •  RECORD HEAT",
        "headline": "STRONGEST EL NINO ON RECORD",
        "deck": ("THE U.N. SAYS THE EVENT PEAKS IN DECEMBER-JANUARY, "
                 "PUSHING GLOBAL TEMPERATURES TO NEW HIGHS."),
    },
]

ROW3 = [
    {
        "kicker": "NEW DELHI  •  INDIA",
        "headline": "PARLIAMENT PASSES WOMEN'S RESERVATION BILLS",
        "deck": ("BOTH HOUSES BACK THE PACKAGE, INCLUDING THE "
                 "DELIMITATION BILL, IN A SPECIAL SESSION."),
    },
    {
        "kicker": "OTTAWA  •  CANADA",
        "headline": "CARNEY DROPS 2030 CLIMATE TARGET",
        "deck": ("THE PRIME MINISTER'S MAJOR PROJECTS BILL ADVANCES "
                 "AS THE TARGET IS ABANDONED."),
    },
]

TICKER = [
    "UAE QUITS THE SUDAN PEACE QUAD",
    "GUKESH DRAWS GAME 7 IN GENEVA",
    "NEPAL FLOOD TOLL RISES TO 5,366",
    "5.5 QUAKE HITS TURKEY'S CORUM",
    "MYANMAR BUS CRASH KILLS 24",
    "EISENKOT IN TALKS AFTER BENNETT VETO",
]

def build_page():
    """Draw the whole front page and return the canvas."""
    cv = Canvas(W, H, PAPER)
    # Outer frame.
    cv.rect(12, 12, 1000, 3, INK)
    cv.rect(12, 1009, 1000, 3, INK)
    cv.rect(12, 12, 3, 1000, INK)
    cv.rect(1009, 12, 3, 1000, INK)

    # Masthead.
    cv.rect(20, 20, 984, 104, NAVY)
    draw_text_centered(cv, W // 2, 30, "THE WORLD", 8, WHITE, bold=True)
    cv.hline(60, 96, 904, GOLD, 2)
    draw_text_centered(cv, W // 2, 102, "FRIDAY 4 DECEMBER 2026",
                       3, GOLD, bold=True)

    # Lead story: the Senate hearing.
    y = kicker(cv, 28, 140, LEAD["kicker"])
    y = headline(cv, 28, y + 6, LEAD["headline"], 5, 600)
    y = deck(cv, 28, y + 10, LEAD["deck"], 2, 600)
    deck(cv, 28, y + 14,
         "NVIDIA SAYS IT WILL ADD LOCATION CHECKS AT OVERSEAS AI CLOUDS.",
         2, 600, color=GREY)
    draw_chip(cv, 690, 150, 240)
    cy = 418
    for line in wrap_text("THE CHIP AT THE CENTRE OF THE HEARING",
                          2, 300):
        draw_text_centered(cv, 810, cy, line, 2, GREY)
        cy += 18

    rule(cv, 20, 470, 984)

    # Row 2: Kyiv and El Nino, side by side.
    col_w = 468
    y2 = 486
    for i, story in enumerate(ROW2):
        x = 28 if i == 0 else 528
        kicker(cv, x, y2, story["kicker"])
        hy = headline(cv, x, y2 + 26, story["headline"], 4, col_w)
        if i == 0:
            draw_burst(cv, 478, y2 + 10, 13)
            deck(cv, x, hy + 8, story["deck"], 2, col_w)
        else:
            deck(cv, x, hy + 8, story["deck"], 2, 300)
            draw_thermometer(cv, 890, y2 + 62, 26, 92, 0.85)
    cv.vline(512, 486, 186, GREY, 1)
    rule(cv, 20, 688, 984)

    # Row 3: India and Canada, side by side.
    y3 = 704
    for i, story in enumerate(ROW3):
        x = 28 if i == 0 else 528
        kicker(cv, x, y3, story["kicker"])
        hy = headline(cv, x, y3 + 26, story["headline"], 4, col_w)
        deck(cv, x, hy + 8, story["deck"], 2, col_w)
    cv.vline(512, 704, 178, GREY, 1)
    rule(cv, 20, 896, 984)

    # Ticker: the rest of the day.
    draw_text(cv, 28, 912, "ALSO TODAY", 3, RED, bold=True)
    draw_text(cv, 862, 914, "WIRE REPORTS", 2, GREY)
    for i, item in enumerate(TICKER):
        x = 28 if i % 2 == 0 else 528
        yy = 940 + (i // 2) * 22
        cv.rect(x, yy + 3, 8, 8, RED)
        draw_text(cv, x + 16, yy, item, 2, INK)

    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = build_page()
    data = encode_png(W, H, bytes(cv.px))
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    print("wrote %s (%d bytes, %dx%d)" % (path, len(data), W, H))


if __name__ == "__main__":
    main()
