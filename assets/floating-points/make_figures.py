"""Generate the figures for "Where the exponent lives".

Run `python3 assets/floating-points/make_figures.py`; it writes the SVGs next to itself:

- per-value-formats.svg: the bits of FP32, BF16, FP16, FP8 and FP4, one square per bit.
- block-formats.svg: MSFP12, MXFP4 and NVFP4, where one scale serves a block of values.

Both figures draw a bit at the same size, so widths compare across rows and across figures.
"""
import os
from xml.sax.saxutils import escape

FG, DIM, EDGE, PAPER = "#1f1e1d", "#6b6a66", "#1f1e1d", "#fdfdfc"
SIGN, EXP, MANT = "#e8457f", "#8fd14f", "#5bb8f5"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
HERE = os.path.dirname(os.path.abspath(__file__))

BIT = 18          # side of one bit's square
LABEL_RIGHT = 200  # right edge of the label column
CELLS_X = 220      # where the bit squares start


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def text(self, x, y, s, size=13, weight=400, fill=FG, anchor="middle"):
        self.parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                          f'font-weight="{weight}" fill="{fill}">{escape(s)}</text>')

    def rect(self, x, y, w, h, fill, stroke=EDGE, sw=1.25):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="{sw}"/>')

    def bits(self, x, y, fields):
        """Draw fields such as [(SIGN, 1), (EXP, 8)] as squares; return the x after the last one."""
        for color, n in fields:
            for _ in range(n):
                self.rect(x, y, BIT, BIT, color)
                x += BIT
        return x

    def write(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" font-family="{FONT}">\n'
                f'<rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>\n')
        with open(os.path.join(HERE, name), "w") as f:
            f.write(head + "\n".join(self.parts) + "\n</svg>\n")


def legend(s, y):
    x = CELLS_X
    for label, color in [("Sign", SIGN), ("Exponent", EXP), ("Fraction", MANT)]:
        s.rect(x, y - 12, 14, 14, color)
        s.text(x + 22, y, label, anchor="start")
        x += 30 + 9 * len(label)


def float_fields(e, m):
    return [(SIGN, 1), (EXP, e), (MANT, m)]


def per_value():
    rows = [
        ("FP32", "1 + 8 + 23", float_fields(8, 23)),
        ("BF16", "1 + 8 + 7", float_fields(8, 7)),
        ("FP16", "1 + 5 + 10", float_fields(5, 10)),
        ("FP8 E5M2", "1 + 5 + 2", float_fields(5, 2)),
        ("FP8 E4M3", "1 + 4 + 3", float_fields(4, 3)),
        ("FP4 E2M1", "1 + 2 + 1", float_fields(2, 1)),
    ]
    row_h = 46
    s = Svg(860, 90 + row_h * len(rows))
    s.text(20, 34, "One exponent per value", size=16, weight=600, anchor="start")
    legend(s, 64)
    y = 90
    for name, split, fields in rows:
        s.text(LABEL_RIGHT, y + 13, name, size=14, weight=600, anchor="end")
        s.text(LABEL_RIGHT, y + 29, split, size=11, fill=DIM, anchor="end")
        s.bits(CELLS_X, y, fields)
        y += row_h
    s.write("per-value-formats.svg")


def block():
    per_row, gap = 8, 8
    elem_w = 4 * BIT
    blocks = [
        ("MSFP12", "16 values share one", "8-bit exponent", [(EXP, 8)],
         "4.5 bits per value", 16, [(SIGN, 1), (MANT, 3)]),
        ("MXFP4", "32 values share one", "E8M0 scale", [(EXP, 8)],
         "4.25 bits per value", 32, float_fields(2, 1)),
        ("NVFP4", "16 values share one", "E4M3 scale", float_fields(4, 3),
         "4.5 bits per value, plus one FP32 scale per tensor", 16, float_fields(2, 1)),
    ]
    heights = [max(96, (n // per_row) * (BIT + gap) + 26) for *_, n, _ in blocks]
    s = Svg(860, 80 + sum(heights) + 24 * (len(blocks) - 1))
    s.text(20, 34, "One exponent per block", size=16, weight=600, anchor="start")
    legend(s, 64)
    y = 90
    for (name, share, scale_name, scale, cost, n, elem), h in zip(blocks, heights):
        s.text(20, y + 13, name, size=14, weight=600, anchor="start")
        s.text(20, y + 31, share, size=11, fill=DIM, anchor="start")
        s.text(20, y + 45, scale_name, size=11, fill=DIM, anchor="start")
        s.bits(20, y + 56, scale)
        for i in range(n):
            ex = CELLS_X + (i % per_row) * (elem_w + gap)
            ey = y + (i // per_row) * (BIT + gap)
            s.bits(ex, ey, elem)
        s.text(CELLS_X, y + (n // per_row) * (BIT + gap) + 10, cost, size=11, fill=DIM, anchor="start")
        y += h + 24
    s.write("block-formats.svg")


if __name__ == "__main__":
    per_value()
    block()
