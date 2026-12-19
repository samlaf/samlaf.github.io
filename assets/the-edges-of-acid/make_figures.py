"""Draws the figures for "The edges of ACID".

Run: python3 assets/the-edges-of-acid/make_figures.py
Writes two-atomicities.svg and triangle.svg next to this file.

Each edge of the triangle has its own color, and the grid's columns reuse the
colors of the edges they belong to, so the two figures read as one picture.
"""

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
INK = "#1f1e1d"
MUTED = "#6b6a66"
LINE = "#9c9993"

# fill, stroke, text
LETTER = ("#ece9f8", "#7b4fc9", "#4a2f8a")
A_I = ("#e3eef9", "#2f6fd6", "#1d4f86")
A_D = ("#fdebd8", "#c25e00", "#8a4300")
I_D = ("#e4f3ec", "#2e8b57", "#1d5e3a")


def text(x, y, s, size=12, weight=400, fill=INK, anchor="middle", italic=False):
    style = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}"{style}>{escape(s)}</text>'
    )


def box(x, y, w, h, label, colors, sub=None):
    fill, stroke, ink = colors
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.2"/>'
    ]
    cx = x + w / 2
    if sub:
        out.append(text(cx, y + h / 2 - 3, label, 13, 600, ink))
        out.append(text(cx, y + h / 2 + 13, sub, 11, 400, ink))
    else:
        out.append(text(cx, y + h / 2 + 4.5, label, 13, 600, ink))
    return "\n".join(out)


def path(points):
    d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(points))
    return f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.2"/>'


def svg(width, height, label, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" '
        f'aria-label="{escape(label, {chr(34): "&quot;"})}">\n'
        f'<rect width="100%" height="100%" fill="#ffffff"/>\n{body}\n</svg>\n'
    )


def two_atomicities():
    col1, col2, cw = 190, 460, 250
    row1, row2, rh = 56, 146, 72
    body = [
        text(col1 + cw / 2, 36, "What the database keeps", 13, 600),
        text(col2 + cw / 2, 36, "What other transactions see", 13, 600),
        text(24, row1 + rh / 2 + 5, "Aborted", 13, 600, anchor="start"),
        text(24, row2 + rh / 2 + 5, "Committed", 13, 600, anchor="start"),
        box(col1, row1, cw, rh, "Rolled back", A_D, "undo log, 2PC abort"),
        box(col1, row2, cw, rh, "Applied everywhere", A_D, "redo log, 2PC commit"),
        box(col2, row1, cw, rh, "Never seen", A_I, "recoverability: no G1a"),
        box(col2, row2, cw, rh, "Seen whole or not at all", A_I, "no fractured reads"),
        text(col1 + cw / 2, 246, "Failure atomicity: ACID's A", 12, 600, MUTED),
        text(col1 + cw / 2, 263, "must survive crashes", 11, 400, MUTED, italic=True),
        text(col2 + cw / 2, 246, "Atomic visibility: Read Atomic", 12, 600, MUTED),
        text(col2 + cw / 2, 263, "an isolation property", 11, 400, MUTED, italic=True),
    ]
    label = (
        "A two-by-two grid. Rows: a transaction that aborted, and one that "
        "committed. Left column, what the database keeps: an aborted transaction "
        "is rolled back by the undo log or a 2PC abort, and a committed one is "
        "applied everywhere by the redo log or a 2PC commit. This column is "
        "failure atomicity, ACID's A, and it must survive crashes. Right column, "
        "what other transactions see: an aborted transaction is never seen, which "
        "is recoverability, and a committed one is seen whole or not at all, which "
        "rules out fractured reads. This column is atomic visibility, Read Atomic "
        "isolation."
    )
    return svg(730, 284, label, "\n".join(body))


def triangle():
    w = 210
    ew = 176
    a = (285, 20, w, 56)
    rec = (20, 150, ew, 56)
    ra = (212, 150, ew, 56)
    sf = (440, 150, 200, 56)
    iso = (65, 280, w, 56)
    dur = (505, 280, w, 56)
    order = (265, 392, 250, 56)

    def top(b, dx=0):
        return (b[0] + b[2] / 2 + dx, b[1])

    def bottom(b, dx=0):
        return (b[0] + b[2] / 2 + dx, b[1] + b[3])

    mid_y = order[1] + order[3] / 2
    body = [
        path([bottom(a, -45), top(rec)]),
        path([bottom(a, -15), top(ra)]),
        path([bottom(a, 45), top(sf)]),
        path([bottom(rec), top(iso, -30)]),
        path([bottom(ra), top(iso, 30)]),
        path([bottom(sf), top(dur)]),
        path([bottom(iso), (bottom(iso)[0], mid_y), (order[0], mid_y)]),
        path([bottom(dur), (bottom(dur)[0], mid_y), (order[0] + order[2], mid_y)]),
        box(*a, "Atomicity", LETTER, "all or nothing"),
        box(*rec, "Recoverability", A_I, "aborts are never seen"),
        box(*ra, "Read Atomic", A_I, "commits are seen whole"),
        box(*sf, "Steal and force", A_D, "undo, redo, 2PC"),
        box(*iso, "Isolation", LETTER, "transactions don't interfere"),
        box(*dur, "Durability", LETTER, "commits survive crashes"),
        box(*order, "Durable order", I_D, "what was seen survives, in order"),
        text(183, 252, "A + I", 11, 600, A_I[2]),
        text(628, 252, "A + D", 11, 600, A_D[2]),
        text(390, 380, "I + D", 11, 600, I_D[2]),
    ]
    label = (
        "ACID as a triangle. Atomicity is at the top, Isolation at the lower "
        "left, Durability at the lower right. Between atomicity and isolation sit "
        "two rules: recoverability, aborts are never seen, and Read Atomic, "
        "commits are seen whole. Between atomicity and durability sit steal and "
        "force: undo, redo, and 2PC. Between isolation and durability sits durable "
        "order: what was seen survives, in order."
    )
    return svg(780, 466, label, "\n".join(body))


if __name__ == "__main__":
    (OUT / "two-atomicities.svg").write_text(two_atomicities())
    (OUT / "triangle.svg").write_text(triangle())
