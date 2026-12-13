"""Generate coroutine-axes.svg: Moura and Ierusalimschy's three coroutine questions as one grid.

Run `python3 assets/reifying-control-flow/gen_coroutine_axes.py`; it writes the SVG next to itself.
"""
import os
from xml.sax.saxutils import escape, quoteattr

FG, DIM, LINE, WHITE, GRAY_BG = "#1f1e1d", "#6b6a66", "#8f8c85", "#ffffff", "#f4f3f0"
BLUE, BLUE_BG = "#2f6fd6", "#eaf1fc"
ORANGE, ORANGE_BG = "#c25e00", "#fcefe3"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"

W = 800
LABEL_W = 130
COL_X = [LABEL_W + 20, LABEL_W + 20 + 300]
COL_W = 290
ROW_Y = [70, 310]
ROW_H = [228, 122]
LINE_H = 25

parts = []


def text(x, y, s, size=13, weight=400, fill=FG, anchor="middle", italic=False):
    st = ' font-style="italic"' if italic else ""
    parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                 f'font-weight="{weight}" fill="{fill}"{st}>{escape(s)}</text>')


def rect(x, y, w, h, fill=WHITE, stroke=LINE, dashed=False, rx=6):
    d = ' stroke-dasharray="5 4"' if dashed else ""
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="1.25"{d}/>')


def tag(x, y, s):
    w = 12 + 8 * len(s)
    rect(x - w, y - 13, w, 18, WHITE, LINE, rx=9)
    text(x - w / 2, y, s, 11, 600, DIM)


def cell(col, row, title, sub, entries, fill, stroke, dashed=False):
    x, y, h = COL_X[col], ROW_Y[row], ROW_H[row]
    rect(x, y, COL_W, h, fill, stroke, dashed)
    text(x + 14, y + 24, title, 15, 600, anchor="start")
    text(x + 14, y + 42, sub, 12, fill=stroke if stroke != LINE else DIM, anchor="start")
    for i, (name, sym) in enumerate(entries):
        ly = y + 70 + i * LINE_H
        text(x + 14, ly, name, 13, anchor="start")
        if sym:
            tag(x + COL_W - 12, ly, sym)


# Axis headers.
text(COL_X[0] + COL_W / 2, 30, "Stackless", 14, 600)
text(COL_X[0] + COL_W / 2, 48, "yields only from its own frame", 12, fill=DIM)
text(COL_X[1] + COL_W / 2, 30, "Stackful", 14, 600)
text(COL_X[1] + COL_W / 2, 48, "yields from any depth", 12, fill=DIM)
for row, (name, l1, l2) in enumerate([("First-class", "a value you hold", "and resume"),
                                      ("Constrained", "tied to one", "construct")]):
    cy = ROW_Y[row] + ROW_H[row] / 2
    text(LABEL_W + 4, cy - 10, name, 14, 600, anchor="end")
    text(LABEL_W + 4, cy + 8, l1, 12, fill=DIM, anchor="end")
    text(LABEL_W + 4, cy + 24, l2, 12, fill=DIM, anchor="end")

cell(0, 0, "Semicoroutines", "generators and async functions", [
    ("Python and JS generators", "A"),
    ("async/await: JS, Python, Rust, C#", "A"),
    ("Kotlin suspend functions", "A"),
    ("C++20 coroutines", "A, S"),
    ("Effect-TS's Effect.gen", "A"),
], BLUE_BG, BLUE)
cell(1, 0, "Full coroutines", "as powerful as one-shot continuations", [
    ("Lua coroutines", "A"),
    ("Ruby fibers", "A, S"),
    ("OCaml 5 effect handlers", "A"),
    ("Go's iter.Pull, on runtime coroutines", "A"),
    ("Python greenlet", "S"),
    ("Simula, Modula-2", "S"),
], ORANGE_BG, ORANGE)
cell(0, 1, "Iterators", "run only inside a for loop", [
    ("CLU iterators", "A"),
    ("Sather iterators", "A"),
], GRAY_BG, LINE)
cell(1, 1, "Threads you don't hold", "the scheduler resumes them", [
    ("Go goroutines", ""),
    ("Java virtual threads", ""),
], WHITE, LINE, dashed=True)

# Past coroutines: multi-shot continuations.
BY = ROW_Y[1] + ROW_H[1] + 28
bx, bw, bh = COL_X[1], COL_W, 70
rx_ = bx + bw + 24
fy = ROW_Y[0] + ROW_H[0] / 2
parts.append(f'<path d="M{bx + bw} {fy} L{rx_} {fy} L{rx_} {BY + bh / 2} L{bx + bw + 4} {BY + bh / 2}" '
             f'stroke="{ORANGE}" stroke-width="1.5" stroke-dasharray="4 3" fill="none" marker-end="url(#head)"/>')
my = (fy + BY + bh / 2) / 2
parts.append(f'<text x="{rx_ + 16}" y="{my}" text-anchor="middle" font-size="12" font-style="italic" '
             f'fill="{ORANGE}" transform="rotate(90 {rx_ + 16} {my})">copy the stack</text>')
rect(bx, BY, bw, bh, WHITE, ORANGE)
text(bx + 14, BY + 24, "Multi-shot continuations", 15, 600, anchor="start")
text(bx + 14, BY + 42, "resume the same point twice", 12, fill=ORANGE, anchor="start")
text(bx + 14, BY + 60, "Scheme call/cc, Koka, Unison, OCaml multicont", 12, anchor="start")
text(COL_X[0] + COL_W - 10, BY + 24, "Past coroutines:", 13, 600, anchor="end")
text(COL_X[0] + COL_W - 10, BY + 42, "a coroutine resumes each pause", 12, fill=DIM, anchor="end")
text(COL_X[0] + COL_W - 10, BY + 58, "once; a continuation may not", 12, fill=DIM, anchor="end")

# Legend for the third axis.
LY = BY + bh + 36
tag(COL_X[0] + 20, LY, "A")
text(COL_X[0] + 28, LY, "asymmetric: yields back to whoever resumed it", 12, fill=DIM, anchor="start")
tag(COL_X[0] + 20, LY + 24, "S")
text(COL_X[0] + 28, LY + 24, "symmetric: hands control to a coroutine it names. Both have the same power.", 12,
     fill=DIM, anchor="start")
H = LY + 40

ARIA = ("A grid of coroutine designs on two axes, stackless or stackful and first-class or constrained. "
        "First-class and stackless: semicoroutines, such as Python and JS generators, async/await in JS, Python, "
        "Rust and C#, Kotlin suspend functions, C++20 coroutines and Effect-TS's Effect.gen. "
        "First-class and stackful: full coroutines, as powerful as one-shot continuations, such as Lua coroutines, "
        "Ruby fibers, OCaml 5 effect handlers, Go's iter.Pull, Python greenlet, Simula and Modula-2. "
        "Constrained and stackless: iterators that run only inside a for loop, such as CLU and Sather iterators. "
        "Constrained and stackful: threads you don't hold, which the scheduler resumes, such as Go goroutines and "
        "Java virtual threads. Copying the stack of a full coroutine gives multi-shot continuations, which can "
        "resume the same point twice: Scheme call/cc, Koka, Unison and OCaml multicont. A tag on each entry marks "
        "the third axis: asymmetric coroutines yield back to whoever resumed them, symmetric ones hand control to a "
        "coroutine they name, and both have the same power.")

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
       f'font-family="{FONT}" role="img" aria-label={quoteattr(ARIA)}>'
       f'<defs><marker id="head" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" '
       f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{ORANGE}"/></marker></defs>'
       f'<rect width="100%" height="100%" fill="{WHITE}"/>' + "".join(parts) + "</svg>\n")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coroutine-axes.svg"), "w") as f:
    f.write(svg)
