"""Generate the figures for "Why pure dataflow lost".

Run `python3 assets/why-pure-dataflow-lost/make_figures.py`; it writes the SVGs next to itself:

- dataflow-map.svg: how much of the program runs as a graph, by when the firing order is decided.
- ooo-vs-systolic.svg: an out-of-order core's window next to a weight-stationary systolic array.
"""
import os
from xml.sax.saxutils import escape

FG, DIM, LINE, WHITE, PAPER = "#1f1e1d", "#6b6a66", "#8f8c85", "#ffffff", "#fdfdfc"
HW, HW_BG = "#c25e00", "#fcefe3"
ARCH, ARCH_BG = "#5f5e5a", "#ecebe7"
SW, SW_BG = "#0f7d8c", "#e3f2f4"
BLUE, BLUE_BG = "#2f6fd6", "#eaf1fc"
NICHE = "#9a988f"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
HERE = os.path.dirname(os.path.abspath(__file__))


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def text(self, x, y, s, size=13, weight=400, fill=FG, anchor="middle", italic=False):
        st = ' font-style="italic"' if italic else ""
        self.parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                          f'font-weight="{weight}" fill="{fill}"{st}>{escape(s)}</text>')

    def rect(self, x, y, w, h, fill=WHITE, stroke=LINE, dashed=False, rx=6, sw=1.25):
        d = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def line(self, x1, y1, x2, y2, stroke=LINE, arrow=False, dashed=False, sw=1.25):
        a = ' marker-end="url(#arrow)"' if arrow else ""
        d = ' stroke-dasharray="4 4"' if dashed else ""
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" '
                          f'stroke-width="{sw}"{a}{d}/>')

    def path(self, d, stroke=LINE, arrow=False):
        a = ' marker-end="url(#arrow)"' if arrow else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="1.25"{a}/>')

    def dot(self, x, y, fill, r=7):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{WHITE}" stroke-width="1.5"/>')

    def write(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" font-family="{FONT}">\n'
                '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/>'
                '</marker></defs>\n'
                f'<rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>\n')
        with open(os.path.join(HERE, name), "w") as f:
            f.write(head + "\n".join(self.parts) + "\n</svg>\n")


def legend(s, x, y, items, square=True):
    for label, fill, stroke in items:
        if square:
            s.rect(x, y - 11, 14, 14, fill, stroke, rx=3)
        else:
            s.dot(x + 7, y - 4, fill, 6)
        s.text(x + 22, y, label, 13, anchor="start")
        x += 34 + 7.5 * len(label)


def dataflow_map():
    """Scope of the graph (y) by when the firing order is decided (x)."""
    s = Svg(900, 700)
    x0, x1 = 200, 870
    bands = [("Whole graph", "no program counter", 60, 300),
             ("Window", "inside a core with a PC", 300, 460),
             ("Control flow", "a PC, in order", 460, 610)]
    legend(s, x0, 32, [("Widely used", SW, SW), ("Niche or research", NICHE, NICHE)], square=False)
    for name, sub, top, bottom in bands:
        mid = (top + bottom) / 2
        s.text(16, mid - 4, name, 15, 600, anchor="start")
        s.text(16, mid + 15, sub, 12, fill=DIM, anchor="start")
        if top > 60:
            s.line(x0, top, x1, top, "#d9d7d0", dashed=True)
    s.line(x0, 60, x0, 625)
    s.line(x0, 625, x1, 625, arrow=True)
    s.text(x0, 648, "Static: the compiler or the wiring decides", 12, fill=DIM, anchor="start")
    s.text((x0 + x1) / 2, 648, "Mixed", 12, fill=DIM)
    s.text(x1, 648, "Dynamic: hardware decides at runtime", 12, fill=DIM, anchor="end")
    s.text((x0 + x1) / 2, 676, "When is the firing order decided? \u201cStatic\u201d here means the schedule. "
           "Dennis\u2019s \u201cstatic dataflow\u201d means one token per arc, and still fires at runtime.",
           11, fill=DIM, italic=True)

    points = [  # (x, y, title, sub, widely used, label side)
        (225, 110, "Systolic array, TPU", "1978 idea; TPU deployed 2015", True, "right"),
        (340, 205, "CGRAs", "2000s on; mostly compile-time schedules", False, "right"),
        (560, 125, "Cerebras WSE", "2019; static routes, fires on arrival", False, "right"),
        (835, 195, "Tagged-token dataflow", "1980s: MIT, Manchester", False, "left"),
        (790, 262, "Dennis static dataflow", "1970s", False, "left"),
        (840, 345, "Out-of-order superscalar", "Tomasulo 1967; mainstream in the 1990s", True, "left"),
        (560, 410, "TRIPS / EDGE", "2000s; compiler places, hardware fires", False, "right"),
        (420, 500, "In-order pipeline", "1960s; stalls on hazards", True, "right"),
        (225, 560, "VLIW", "1980s; compiler fills every slot", True, "right"),
        (750, 570, "GPU SIMT", "2006; a scoreboard picks a ready warp", True, "left"),
    ]
    for x, y, title, sub, wide, side in points:
        s.dot(x, y, SW if wide else NICHE)
        tx, anchor = (x + 14, "start") if side == "right" else (x - 14, "end")
        s.text(tx, y + 5, title, 14, 600, anchor=anchor)
        s.text(tx, y + 22, sub, 12, fill=DIM, anchor=anchor)
    s.write("dataflow-map.svg")


def ooo_vs_systolic():
    s = Svg(900, 800)

    # Out-of-order core.
    s.rect(20, 20, 860, 300, WHITE, "#c9c7c0", dashed=True, rx=12)
    s.text(44, 52, "Out-of-order core: dynamic dataflow in a window", 16, 600, anchor="start")
    s.text(44, 74, "The hardware finds the graph at runtime, a few hundred instructions at a time",
           12, fill=DIM, anchor="start")
    legend(s, 640, 74, [("Ready", SW_BG, SW), ("Waiting", ARCH_BG, ARCH)])
    s.text(44, 104, "Instruction window", 12, 600, DIM, "start")
    instrs = [("mul r1, r2, r3", "", True), ("add r4, r1, r5", "waits for r1", False),
              ("ld r6, [r7]", "", True), ("sub r8, r4, r6", "waits for r4, r6", False)]
    for i, (ins, note, ready) in enumerate(instrs):
        y = 114 + i * 46
        stroke, fill = (SW, SW_BG) if ready else (ARCH, ARCH_BG)
        s.rect(44, y, 300, 36, fill, stroke)
        s.text(60, y + 23, ins, 14, 500, anchor="start")
        if note:
            s.text(330, y + 23, note, 11, fill=DIM, anchor="end", italic=True)
    s.rect(420, 150, 180, 64, BLUE_BG, BLUE, rx=8)
    s.text(510, 177, "Scheduler", 15, 600)
    s.text(510, 197, "issues what is ready", 12, fill=BLUE)
    s.rect(670, 150, 180, 64, BLUE_BG, BLUE, rx=8)
    s.text(760, 177, "Execution units", 15, 600)
    s.text(760, 197, "finish in any order", 12, fill=BLUE)
    s.line(344, 132, 418, 172, arrow=True)
    s.line(344, 224, 418, 194, arrow=True)
    s.line(600, 182, 668, 182, arrow=True)
    s.path("M760,214 L760,270 L346,270", arrow=True)
    s.text(560, 262, "Results wake waiting instructions", 12, fill=DIM)
    s.text(44, 304, "A reorder buffer retires results in program order, so the program still looks sequential.",
           12, fill=DIM, anchor="start", italic=True)

    # Systolic array.
    s.rect(20, 340, 860, 440, WHITE, "#c9c7c0", dashed=True, rx=12)
    s.text(44, 372, "Systolic array: static dataflow in the wiring", 16, 600, anchor="start")
    s.text(44, 394, "The compiler and the wiring fix where each value is on each clock",
           12, fill=DIM, anchor="start")
    cx0, cy0, cw, ch, step_x, step_y = 190, 430, 84, 60, 130, 92
    for i in range(3):
        y = cy0 + i * step_y
        s.text(cx0 - 58, y + ch / 2 + 5, f"x{i + 1}", 15, 500)
        s.line(cx0 - 44, y + ch / 2, cx0 - 4, y + ch / 2, arrow=True)
        for j in range(3):
            x = cx0 + j * step_x
            s.rect(x, y, cw, ch, HW_BG, HW)
            s.text(x + cw / 2, y + ch / 2 + 5, f"w{i + 1}{j + 1}", 15, 500)
            if j < 2:
                s.line(x + cw + 2, y + ch / 2, x + step_x - 4, y + ch / 2, arrow=True)
            s.line(x + cw / 2, y + ch + 2, x + cw / 2, y + step_y - 4, arrow=True)
    for j in range(3):
        x = cx0 + j * step_x + cw / 2
        s.text(x, cy0 + 3 * step_y + 14, f"y{j + 1}", 15, 500)
    s.text(cx0 + step_x + cw / 2, cy0 + 3 * step_y + 42,
           "column j adds up x1·w1j + x2·w2j + x3·w3j", 12, fill=DIM)
    notes = ["Inputs step right", "Partial sums step down", "Weights stay put",
             "Each row starts one clock later", "One step per clock", "No readiness checks"]
    for i, n in enumerate(notes):
        s.text(640, 470 + i * 34, n, 14, anchor="start")
    s.write("ooo-vs-systolic.svg")


if __name__ == "__main__":
    dataflow_map()
    ooo_vs_systolic()
