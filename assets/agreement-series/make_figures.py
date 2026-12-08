"""Draws the consistency-model figures for the isolation/consistency post.

Run: python3 assets/agreement-series/make_figures.py
Writes consistency-grid.svg, consistency-hasse.svg, read-points.svg,
read-states.svg, isolation-families.svg and two-risks.svg next to this file.
"""

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
INK = "#1f1e1d"
MUTED = "#6b6a66"
FAINT = "#b8b5ae"
BAND = "#f7f6f3"
BAND_EDGE = "#e6e4df"

# fill, stroke, text
OP = ("#ece9f8", "#7b4fc9", "#4a2f8a")
TXN = ("#e3eef9", "#2f6fd6", "#1d4f86")
UNAVAILABLE = ("#f8e4e2", "#b23b33", "#7f231d")
STICKY = ("#fdebd8", "#c25e00", "#8a4300")
TOTAL = ("#e3eef9", "#2f6fd6", "#1d4f86")


def text(x, y, s, size=12, weight=400, fill=INK, anchor="middle", italic=False):
    style = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}"{style}>{escape(s)}</text>'
    )


def box(x, y, w, h, label, colors, sub=None, dashed=False):
    fill, stroke, ink = colors
    dash = ' stroke-dasharray="5 3"' if dashed else ""
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.2"{dash}/>'
    ]
    cx = x + w / 2
    if sub:
        out.append(text(cx, y + h / 2 - 2, label, 12.5, 600, ink))
        out.append(text(cx, y + h / 2 + 12, sub, 10.5, 400, ink))
    else:
        out.append(text(cx, y + h / 2 + 4.5, label, 12.5, 600, ink))
    return "\n".join(out)


def svg(width, height, label, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" '
        f'aria-label="{escape(label, {chr(34): "&quot;"})}">\n'
        f'<rect width="100%" height="100%" fill="#ffffff"/>\n{body}\n</svg>\n'
    )


def legend(x, y, items):
    out, cx = [], x
    for label, colors, dashed in items:
        fill, stroke, _ = colors
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        out.append(
            f'<rect x="{cx}" y="{y}" width="22" height="14" rx="3" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.2"{dash}/>'
        )
        out.append(text(cx + 30, y + 11.5, label, 12, 400, MUTED, "start"))
        cx += 30 + 7 * len(label) + 34
    return "\n".join(out)


# ---------------------------------------------------------------- grid

def grid():
    left, top = 20, 92
    label_w, col_w, gap = 140, 196, 10
    box_h, box_gap, pad = 36, 8, 14
    header_h = 46

    columns = [
        ("One total order", "every operation at one point"),
        ("Writes ordered, reads float", "reads placed apart from writes"),
        ("One order per object", "objects need not agree"),
        ("One order per observer", "tied by causality or program order"),
        ("No agreed order", "at most atomic visibility"),
    ]
    rows = [
        ("Real time", "real-time order"),
        ("Session order", "each client's order"),
        ("No constraint", "any prefix"),
    ]
    # Each cell: list of (label, kind, sub, dashed), or a string note, or None.
    cells = [
        [
            [("Linearizable", OP, None, False), ("Strict serializable", TXN, None, False)],
            [("Regular register", OP, None, True), ("Strong SI", TXN, None, True)],
            "collapses into one total order:|linearizability is local",
            [("Real-time causal", OP, None, True)],
            None,
        ],
        [
            [("Sequential", OP, None, False), ("Strong session serializable", TXN, None, False)],
            [("x86-TSO", OP, "loose analogy", True), ("Strong session SI", TXN, None, True)],
            [("Coherence", OP, None, True)],
            [("Causal", OP, None, False), ("PRAM", OP, None, False),
             ("PSI, transactional causal", TXN, None, True)],
            [("MR · MW", OP, None, False), ("RYW · WFR", OP, None, False)],
        ],
        [
            [("Serializable", TXN, None, False),
             ("Repeatable read", TXN, "items, not predicates", False)],
            [("Snapshot isolation", TXN, None, False)],
            [("Cursor stability", TXN, "roughly", False)],
            None,
            [("Eventual", OP, "convergence only", True),
             ("Monotonic atomic view", TXN, None, False),
             ("Read committed", TXN, None, False), ("Read uncommitted", TXN, None, False)],
        ],
    ]

    width = left * 2 + label_w + 5 * col_w + 4 * gap
    body = [
        text(left, 32, "Consistency models on two axes", 17, 600, INK, "start"),
        text(left, 54, "Rows: which ordering constraint the order respects. Columns: how much of "
             "one total order you get.", 12, 400, MUTED, "start"),
        text(left, 71, "Up and left is stronger, with exceptions: repeatable read and snapshot "
             "isolation are incomparable.", 12, 400, MUTED, "start"),
    ]

    col_x = [left + label_w + i * (col_w + gap) for i in range(5)]
    for (title, sub), x in zip(columns, col_x):
        body.append(text(x + col_w / 2, top + 16, title, 13, 600))
        body.append(text(x + col_w / 2, top + 33, sub, 11, 400, MUTED))

    y = top + header_h
    for (title, sub), row in zip(rows, cells):
        n = max(len(c) if isinstance(c, list) else 2 for c in row)
        row_h = 2 * pad + n * box_h + (n - 1) * box_gap
        body.append(
            f'<rect x="{left}" y="{y}" width="{width - 2 * left}" height="{row_h}" rx="8" '
            f'fill="{BAND}" stroke="{BAND_EDGE}"/>'
        )
        body.append(text(left + 14, y + pad + 16, title, 13, 600, INK, "start"))
        body.append(text(left + 14, y + pad + 33, sub, 11, 400, MUTED, "start"))
        for cell, x in zip(row, col_x):
            if cell is None:
                body.append(text(x + col_w / 2, y + row_h / 2 + 4, "—", 14, 400, FAINT))
            elif isinstance(cell, str):
                lines = cell.split("|")
                for i, line in enumerate(lines):
                    body.append(text(x + col_w / 2, y + pad + 20 + 15 * i, line, 11, 400,
                                     MUTED, italic=True))
            else:
                for i, (label, kind, bsub, dashed) in enumerate(cell):
                    by = y + pad + i * (box_h + box_gap)
                    body.append(box(x, by, col_w, box_h, label, kind, bsub, dashed))
        y += row_h + 10

    body.append(legend(left, y + 10, [
        ("Single operation", OP, False),
        ("Transaction", TXN, False),
        ("Not in the Hasse diagram", ("#ffffff", MUTED, MUTED), True),
    ]))
    height = y + 44
    label = ("A grid of consistency models. Rows: real time, session order, no constraint. "
             "Columns: one total order, writes ordered with reads floating, one order per object, "
             "one order per observer, no agreed order.")
    return svg(width, height, label, "\n".join(body))


# ---------------------------------------------------------------- hasse

def hasse():
    """Implication diagram, banded by which ordering constraint a total order respects."""
    h = 38
    left, right = 40, 1100
    bands = [
        ("Total order + real time", 96, 100),
        ("Total order + session order", 206, 100),
        ("Total order only", 316, 100),
        ("No single agreed total order", 426, 316),
    ]
    band_y = {b[0]: b[1] for b in bands}

    def row(band, i=0):
        return band_y[band] + 32 + i * 70

    # Name -> (x0, x1, top y, colors, sub, dashed)
    rt, ss, to, na = (b[0] for b in bands)
    nodes = {
        "Linearizable": (left, 380, row(rt), UNAVAILABLE, None, False),
        "Sequential": (left, 380, row(ss), UNAVAILABLE, None, False),
        "Causal": (left, 380, row(na, 0), STICKY, None, False),
        "PRAM": (left, 270, row(na, 1), STICKY, None, False),
        "MR · MW": (left, 150, row(na, 2), TOTAL, None, False),
        "RYW": (160, 270, row(na, 2), STICKY, None, False),
        "WFR": (290, 380, row(na, 2), TOTAL, None, False),
        "Strict serializable": (500, 780, row(rt), UNAVAILABLE, None, False),
        "Strong session serializable": (500, 780, row(ss), UNAVAILABLE, None, False),
        "Serializable": (500, 780, row(to), UNAVAILABLE, None, False),
        "Repeatable read": (840, right, row(to), UNAVAILABLE, "items, not predicates", False),
        "Snapshot isolation": (500, 780, row(na, 0), UNAVAILABLE, None, False),
        "Monotonic atomic view": (500, 780, row(na, 1), TOTAL, None, False),
        "Cursor stability": (840, right, row(na, 1), UNAVAILABLE, None, False),
        "Read committed": (500, 780, row(na, 2), TOTAL, None, False),
        "Read uncommitted": (500, 780, row(na, 3), TOTAL, None, False),
    }
    # (weaker, stronger): the arrow points to the model that implies the other.
    edges = [
        ("Linearizable", "Strict serializable"),
        ("Sequential", "Strong session serializable"),
        ("Sequential", "Linearizable"),
        ("Causal", "Sequential"),
        ("PRAM", "Causal"),
        ("WFR", "Causal"),
        ("MR · MW", "PRAM"),
        ("RYW", "PRAM"),
        ("Strong session serializable", "Strict serializable"),
        ("Serializable", "Strong session serializable"),
        ("Repeatable read", "Serializable"),
        ("Snapshot isolation", "Serializable"),
        ("Monotonic atomic view", "Snapshot isolation"),
        ("Monotonic atomic view", "Repeatable read"),
        ("Cursor stability", "Repeatable read"),
        ("Read committed", "Monotonic atomic view"),
        ("Read committed", "Cursor stability"),
        ("Read uncommitted", "Read committed"),
    ]

    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    width = right + 40
    body = [
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{MUTED}"/></marker></defs>',
        text(20, 32, "Consistency models as implications", 17, 600, INK, "start"),
        text(20, 54, "An arrow points to the stronger model. Bands give the ordering constraint "
             "on a total order. Colors show availability under partition.", 12, 400, MUTED,
             "start"),
        text(210, 84, "Single operation", 14, 600),
        text(800, 84, "Transactions", 14, 600),
    ]
    for label, y, bh in bands:
        body.append(
            f'<rect x="20" y="{y}" width="{width - 40}" height="{bh}" rx="8" fill="none" '
            f'stroke="{FAINT}" stroke-dasharray="4 4"/>'
        )
        body.append(text(32, y + 18, label, 12, 400, MUTED, "start"))
    body.append(text(270, row(to) + 24, "(rarely named)", 12, 400, MUTED))

    for weak, strong in edges:
        wx0, wx1, wy, *_ = nodes[weak]
        sx0, sx1, sy, *_ = nodes[strong]
        if wy == sy:
            if wx1 < sx0:
                x1, x2 = wx1 + 2, sx0 - 4
            else:
                x1, x2 = wx0 - 2, sx1 + 4
            y1 = y2 = wy + h / 2
        elif sx0 > wx1:
            # Leave from the side so the line clears boxes stacked above the source.
            x1, y1 = wx1 + 2, wy + h / 2
            x2, y2 = sx0 + 40, sy + h + 4
        else:
            x1 = clamp((sx0 + sx1) / 2, wx0 + 40, wx1 - 40)
            x2 = clamp(x1, sx0 + 40, sx1 - 40)
            y1, y2 = wy - 2, sy + h + 4
        body.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" '
            f'stroke-width="1.3" marker-end="url(#arr)"/>'
        )
    for name, (x0, x1, y, colors, sub, dashed) in nodes.items():
        body.append(box(x0, y, x1 - x0, h, name, colors, sub, dashed))

    ly = bands[-1][1] + bands[-1][2] + 22
    body.append(legend(20, ly, [
        ("Unavailable under partition", UNAVAILABLE, False),
        ("Sticky available", STICKY, False),
        ("Totally available", TOTAL, False),
    ]))
    height = ly + 34
    label = ("Implication diagram of consistency models in four bands. Linearizable implies "
             "strict serializable's single-operation case; sequential pairs with strong session "
             "serializable. Serializable and repeatable read sit in the total-order-only band. "
             "Causal, PRAM, session guarantees, snapshot isolation, monotonic atomic view, "
             "cursor stability, read committed and read uncommitted sit in the band with no "
             "single agreed total order.")
    return svg(width, height, label, "\n".join(body))


# ---------------------------------------------------------------- read points

READ = ("#e3eef9", "#2f6fd6", "#1d4f86")
COMMIT = ("#ece9f8", "#7b4fc9", "#4a2f8a")
PASS = ("#e3eef9", "#2f6fd6", "#1d4f86")
FAIL = ("#f8e4e2", "#b23b33", "#7f231d")


def dot(x, y, colors, dashed=False):
    fill, stroke, _ = colors
    dash = ' stroke-dasharray="3 2"' if dashed else ""
    if dashed:
        fill = "#ffffff"
    return (f'<circle cx="{x}" cy="{y}" r="8" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="1.6"{dash}/>')


def square(x, y, colors):
    fill, stroke, _ = colors
    return (f'<rect x="{x - 8}" y="{y - 8}" width="16" height="16" rx="3" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.6"/>')


def read_points():
    """Crooks et al.'s levels as read points on one timeline of commits."""
    left, label_w, step = 20, 250, 120
    x0 = left + label_w
    xs = [x0 + i * step for i in range(6)]
    commit_x = xs[3] + step / 2
    top = 96
    row_h = 80
    rows = [
        ("Serializable", "1 point", [(xs[3], False)], False),
        ("Snapshot isolation", "2 points", [(xs[1], False)], True),
        ("Read committed", "n + 1 points", [(xs[0], False), (xs[2], False), (xs[3], False)],
         False),
        ("Read uncommitted", "unconstrained", [(xs[1] + step / 2, True),
                                               (xs[2] + step / 2, True)], False),
    ]
    width = xs[-1] + 80
    bottom = top + 30 + len(rows) * row_h
    body = [
        '<defs><marker id="tl" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/>'
        '</marker></defs>',
        text(left, 32, "Where a transaction's reads may come from", 17, 600, INK, "start"),
        text(left, 54, "One total order of commits. Each commit moves the store to the next "
             "state. Every transaction here commits between S3 and S4.", 12, 400, MUTED,
             "start"),
        text(left, top + 4, "Commit order", 12, 400, MUTED, "start"),
        f'<line x1="{xs[0] - 20}" y1="{top}" x2="{xs[-1] + 50}" y2="{top}" stroke="{MUTED}" '
        f'stroke-width="1.3" marker-end="url(#tl)"/>',
    ]
    for i, x in enumerate(xs):
        body.append(text(x, top - 12, f"S{i}", 13, 600))
        body.append(f'<line x1="{x}" y1="{top + 8}" x2="{x}" y2="{bottom}" stroke="{FAINT}" '
                    f'stroke-dasharray="4 4"/>')
    for i, (title, sub, reads, gap_band) in enumerate(rows):
        y = top + 50 + i * row_h
        body.append(text(left, y - 2, title, 14, 600, INK, "start"))
        body.append(text(left, y + 16, sub, 12, 400, MUTED, "start"))
        if gap_band:
            body.append(f'<rect x="{reads[0][0]}" y="{y - 15}" width="{commit_x - reads[0][0]}" '
                        f'height="30" rx="6" fill="{COMMIT[0]}" opacity="0.6"/>')
        first = min(x for x, _ in reads)
        body.append(f'<line x1="{first}" y1="{y}" x2="{commit_x}" y2="{y}" stroke="{MUTED}" '
                    f'stroke-width="1.2"/>')
        for x, dashed in reads:
            body.append(dot(x, y, READ, dashed))
        body.append(square(commit_x, y, COMMIT))

    ly = bottom + 30
    items = [
        (dot(left + 8, ly, READ), "read point"),
        (square(left + 8, ly, COMMIT), "commit"),
        (f'<rect x="{left - 4}" y="{ly - 9}" width="24" height="18" rx="4" fill="{COMMIT[0]}" '
         f'opacity="0.6"/>', "no commit that writes the same objects"),
        (dot(left + 8, ly, READ, True), "read of a write that may never commit"),
    ]
    cx = 0
    for shape, label in items:
        body.append(f'<g transform="translate({cx} 0)">{shape}</g>')
        body.append(text(left + cx + 28, ly + 4, label, 12, 400, MUTED, "start"))
        cx += 28 + 7 * len(label) + 40
    label = ("Four isolation levels as points on one timeline of commits S0 to S5. Each "
             "transaction commits between S3 and S4. Serializable reads at S3, just before its "
             "commit. Snapshot isolation reads at S1, with no conflicting commit between S1 and "
             "its commit. Read committed reads at S0, S2 and S3. Read uncommitted reads values "
             "between states, from writes that may never commit.")
    return svg(width, ly + 26, label, "\n".join(body))


# ---------------------------------------------------------------- read states

def read_states():
    """Crooks et al.'s commit tests, worked for one transaction."""
    left, label_w, col_w, gap = 20, 250, 150, 14
    xs = [left + label_w + i * (col_w + gap) for i in range(5)]
    states = [
        ("S0", ["x = 0", "y = 0", "z = 0"]),
        ("S1", ["x = 1", "y = 0", "z = 0"]),
        ("S2", ["x = 1", "y = 1", "z = 0"]),
        ("S3", ["x = 2", "y = 1", "z = 0"]),
        ("S4", ["x = 2", "y = 1", "z = 1 (by T)"]),
    ]
    width = xs[-1] + col_w + left
    body = [
        text(left, 32, "Testing one transaction from the values it saw", 17, 600, INK, "start"),
        text(left, 54, "T reads x = 1, reads y = 0, and writes z = 1. It commits after S3, "
             "creating S4.", 12, 400, MUTED, "start"),
    ]
    top = 76
    for i, ((name, vals), x) in enumerate(zip(states, xs)):
        colors = COMMIT if i == 4 else ("#ffffff", BAND_EDGE, INK)
        fill, stroke, ink = colors
        body.append(f'<rect x="{x}" y="{top}" width="{col_w}" height="96" rx="8" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
        body.append(text(x + col_w / 2, top + 24, name, 14, 600, ink))
        for j, v in enumerate(vals):
            body.append(text(x + col_w / 2, top + 48 + 17 * j, v, 12.5, 400, ink))

    def span(a, b):
        return xs[a], xs[b] + col_w

    rows = [
        ("1. Read states of r(x) = 1", span(1, 2), READ, "states that hold x = 1"),
        ("1. Read states of r(y) = 0", span(0, 1), READ, "states that hold y = 0"),
        ("2. Complete state", span(1, 1), READ, "holds both values"),
        ("3. Parent state", span(3, 3), COMMIT, "T's commit applies here"),
    ]
    y = top + 120
    for label, (x1, x2), colors, note in rows:
        fill, stroke, ink = colors
        body.append(text(left, y + 19, label, 13, 400, INK, "start"))
        body.append(f'<rect x="{x1}" y="{y}" width="{x2 - x1}" height="28" rx="6" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
        body.append(text((x1 + x2) / 2, y + 18.5, note, 11.5, 400, ink))
        y += 42

    # Δ(S1, S3): the objects that change on the way from the complete state to the parent.
    x1, x2 = xs[1] + col_w / 2, xs[3] + col_w / 2
    body.append(text(left, y + 19, "4. Changed from S1 to S3", 13, 400, INK, "start"))
    body.append(f'<rect x="{x1}" y="{y}" width="{x2 - x1}" height="28" rx="6" fill="{BAND}" '
                f'stroke="{BAND_EDGE}" stroke-width="1.2"/>')
    body.append(text((x1 + x2) / 2, y + 18.5, "x and y change; T writes only z", 11.5, 400,
                     INK))
    y += 60

    verdicts = [
        ("Serializable: fails", "the parent S3 has x = 2, but T read x = 1", FAIL),
        ("Snapshot isolation: passes", "S1 is complete, and nothing T writes changes after it",
         PASS),
        ("Read committed: passes", "each read has some read state", PASS),
    ]
    vw = (width - 2 * left - 2 * 16) / 3
    for i, (title, sub, (fill, stroke, ink)) in enumerate(verdicts):
        vx = left + i * (vw + 16)
        body.append(f'<rect x="{vx}" y="{y}" width="{vw}" height="60" rx="8" fill="{fill}" '
                    f'stroke="{stroke}" stroke-width="1.2"/>')
        body.append(text(vx + vw / 2, y + 25, title, 14, 600, ink))
        body.append(text(vx + vw / 2, y + 44, sub, 11.5, 400, ink))
    label = ("A worked commit test. States S0 to S4; T reads x = 1, reads y = 0, writes z = 1, "
             "and creates S4. x = 1 holds in S1 and S2; y = 0 holds in S0 and S1; so S1 is the "
             "complete state. The parent state is S3. From S1 to S3 only x and y change. "
             "Serializable fails because S3 has x = 2. Snapshot isolation passes because T "
             "writes only z. Read committed passes because each read has a read state.")
    return svg(width, y + 80, label, "\n".join(body))


# ---------------------------------------------------------------- two families

ADYA = ("none", "#7b4fc9", "#4a2f8a")
LOCK = ("none", "#2e8b57", "#1f6b41")
SI = ("none", "#c25e00", "#8a4300")
ANOMALY = "#b23b33"
LOCK_BANNED = "#2f6fd6"
NOT_SI = "#8a8781"


def halo_text(x, y, s, size=12, weight=400, fill=INK, anchor="start"):
    """Text with a white outline, so it stays legible where it crosses a box edge."""
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
        f'text-anchor="{anchor}" stroke="#ffffff" stroke-width="4" stroke-linejoin="round" '
        f'paint-order="stroke">{escape(s)}</text>'
    )


def region(x0, y0, x1, y1, colors, dashed=False, width=1.4):
    _, stroke, _ = colors
    dash = ' stroke-dasharray="7 4"' if dashed else ""
    return (f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="8" '
            f'fill="none" stroke="{stroke}" stroke-width="{width}"{dash}/>')


def families():
    """Berenson et al.'s locking levels inside Adya's levels, with snapshot isolation across.

    The picture is one-dimensional along x. Each locking band k starts inside Adya box k
    and to the left of box k + 1, so it sits inside its own box and sticks out of the next
    stronger one. The bands end at staggered right edges inside PL-3, which leaves room for
    serializable histories that each band bans. Snapshot isolation splits each column by y:
    the dots it allows sit low, inside its box, and the rest sit high.
    """
    W, frame_top, frame_bottom = 1196, 72, 852
    # Adya boxes: left edges, tops, bottoms, right edges.
    adya = [
        ("PL-1", "no G0", 36, 112, 836, 1164),
        ("PL-2 (read committed)", "no G1", 210, 152, 826, 1154),
        ("PL-2.99 (repeatable read)", "no G1, G2-item", 420, 192, 816, 1144),
        ("PL-3 (serializable)", "no G1, G2 · conflict serializable", 586, 232, 806, 1134),
    ]
    # Locking bands: left, right, top, bottom.
    lock = [
        ("no P0", "locking read uncommitted", 52, 996, 272, 790),
        ("no P0, P1", "locking read committed; strict", 226, 896, 284, 758),
        ("no P0–P2", "locking repeatable read; rigorous", 436, 756, 296, 726),
        ("no P0–P3", "locking serializable", 600, 740, 308, 694),
    ]
    si_box = (238, 480, 950, 646)

    body = [
        text(20, 32, "Two families of isolation levels", 17, 600, INK, "start"),
        text(20, 54, "Green bands ban patterns in the order of events (Berenson et al.). "
             "Purple boxes ban cycles of dependencies (Adya). Each band sits inside its box.",
             12, 400, MUTED, "start"),
        f'<rect x="16" y="{frame_top}" width="{W - 32}" height="{frame_bottom - frame_top}" '
        f'rx="10" fill="none" stroke="{BAND_EDGE}" stroke-width="1.2"/>',
        text(W - 28, frame_top + 22, "all histories", 12, 400, MUTED, "end"),
    ]
    for name, rule, x0, y0, y1, x1 in adya:
        body.append(region(x0, y0, x1, y1, ADYA))
    for name, sub, x0, x1, y0, y1 in lock:
        body.append(region(x0, y0, x1, y1, LOCK))
    body.append(region(*si_box, SI, dashed=True, width=1.6))

    for name, rule, x0, y0, _, _ in adya:
        body.append(halo_text(x0 + 12, y0 + 22, name, 12.5, 600, ADYA[2]))
        body.append(halo_text(x0 + 12 + 6.9 * len(name) + 10, y0 + 22, rule, 12, 400,
                              ADYA[2]))
    for i, (name, sub, x0, _, _, y1) in enumerate(lock):
        if i == len(lock) - 1:
            # The innermost band is too narrow for one line.
            body.append(halo_text(x0 + 12, y1 - 28, name, 11.5, 400, LOCK[2]))
            body.append(halo_text(x0 + 12, y1 - 12, sub, 11.5, 400, LOCK[2]))
        else:
            body.append(halo_text(x0 + 12, y1 - 12, f"{name} · {sub}", 11.5, 400, LOCK[2]))
    sx0, sy0, sx1, sy1 = si_box
    body.append(halo_text(sx1 - 12, sy0 + 20, "snapshot isolation (PL-SI)", 12.5, 600,
                          SI[2], "end"))
    body.append(halo_text(sx1 - 12, sy0 + 36, "no G1, G-SI", 12, 400, SI[2], "end"))

    def mark(x, y, color, label, sub=None):
        out = [f'<circle cx="{x}" cy="{y}" r="5" fill="{color}"/>',
               halo_text(x + 11, y + 4.5, label, 12.5, 400, INK)]
        if sub:
            out.append(halo_text(x + 11, y + 20, sub, 11, 400, MUTED))
        return "\n".join(out)

    marks = [
        (36, 92, ANOMALY, "dirty write · G0, P0", None),
        (64, 350, ANOMALY, "aborted read", "G1a, P1"),
        (64, 400, ANOMALY, "intermediate read", "G1b, P1"),
        (250, 340, ANOMALY, "lost update", "G2-item, P4"),
        (250, 385, ANOMALY, "fuzzy read", "G2-item, P2"),
        (250, 430, ANOMALY, "read skew", "G2-item, A5A"),
        (448, 350, ANOMALY, "phantom", "G2, P3"),
        (250, 520, ANOMALY, "write skew", "G2-item, A5B"),
        (250, 575, ANOMALY, "read-only", "anomaly, G2-item"),
        (612, 350, NOT_SI, "fresh read", "G-SIa"),
        (906, 350, LOCK_BANNED, "H1′", "dirty read, P1"),
        (764, 540, LOCK_BANNED, "H2′", "fuzzy read, P2"),
        (1010, 350, LOCK_BANNED, "concurrent", "blind writes, P0"),
    ]
    for x, y, color, label, sub in marks:
        body.append(mark(x, y, color, label, sub))

    # The serial histories: inside every band, every box, and snapshot isolation.
    body.append(f'<rect x="612" y="518" width="116" height="36" rx="6" fill="{BAND}" '
                f'stroke="{MUTED}" stroke-width="1.2"/>')
    body.append(text(670, 541, "serial", 13, 600, INK))

    ly = frame_bottom + 30
    items = [
        (f'<line x1="20" y1="{ly}" x2="44" y2="{ly}" stroke="{ADYA[1]}" stroke-width="2"/>',
         "Adya: no dependency cycles of a kind"),
        (f'<line x1="20" y1="{ly}" x2="44" y2="{ly}" stroke="{LOCK[1]}" stroke-width="2"/>',
         "locking: no event pattern of a kind"),
        (f'<line x1="20" y1="{ly}" x2="44" y2="{ly}" stroke="{SI[1]}" stroke-width="2" '
         'stroke-dasharray="7 4"/>', "snapshot isolation"),
    ]
    cx = 0
    for shape, label in items:
        body.append(f'<g transform="translate({cx} 0)">{shape}</g>')
        body.append(text(54 + cx, ly + 4, label, 12, 400, MUTED, "start"))
        cx += 54 + 6.6 * len(label) + 36
    ly2 = ly + 26
    dots = [(ANOMALY, "anomaly"), (LOCK_BANNED, "serializable, but banned by a locking level"),
            (NOT_SI, "serializable, but not snapshot isolation")]
    cx = 0
    for color, label in dots:
        body.append(f'<circle cx="{32 + cx}" cy="{ly2}" r="5" fill="{color}"/>')
        body.append(text(54 + cx, ly2 + 4, label, 12, 400, MUTED, "start"))
        cx += 54 + 6.6 * len(label) + 36

    label = (
        "Two nested families of isolation levels. Adya's levels, drawn as purple boxes: PL-1 "
        "bans G0, PL-2 bans G1, PL-2.99 also bans G2-item, PL-3 also bans G2. Berenson et "
        "al.'s locking levels, drawn as green bands: no P0, then no P0 and P1, then no P0 to "
        "P2, then no P0 to P3. The second band is BHG's strict, the third is rigorous, and PL-3 "
        "is conflict serializable. Each band sits inside the Adya box of the same name and sticks "
        "out of the next stronger box. Dirty write lies outside both families. Aborted and "
        "intermediate reads lie in the first band, outside PL-2. Lost update, fuzzy read and "
        "read skew lie in the second band, outside PL-2.99 and outside snapshot isolation. "
        "Phantom lies in the third band, outside PL-3. Snapshot isolation, a dashed box, lies "
        "inside PL-2 and crosses PL-2.99 and PL-3: it contains write skew, the read-only "
        "anomaly, H2′ and the serial histories, but not fresh read. Inside PL-3 but outside "
        "the bands: H1′, outside the second band; H2′, outside the third; concurrent blind "
        "writes, outside every band."
    )
    return svg(W, ly2 + 22, label, "\n".join(body))


# ---------------------------------------------------------------- two risks


def two_risks():
    """Replication and splitting each put one axis at risk, and something else keeps it."""
    c, bw = [200, 560], 280
    bx = [x - bw / 2 for x in c]
    y_mech, y_buys, y_risk, y_keep = 20, 62, 168, 276
    body = [
        '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{MUTED}"/>'
        "</marker></defs>"
    ]

    def arrow(d, dashed=False):
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        body.append(f'<path d="{d}" fill="none" stroke="{MUTED}" stroke-width="1.5"{dash} '
                    'marker-end="url(#ar)"/>')

    def titled(x, y, title, line, stroke=INK, dashed=False, title_fill=INK):
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        body.append(f'<rect x="{x}" y="{y}" width="{bw}" height="52" rx="6" fill="#ffffff" '
                    f'stroke="{stroke}" stroke-width="1.25"{dash}/>')
        body.append(text(x + bw / 2, y + 21, title, 13.5, 600, title_fill))
        body.append(text(x + bw / 2, y + 39, line, 11, 400, MUTED))

    mechs = [("Replicate", ["durability, availability,", "read scaling"]),
             ("Split", ["write scaling, data size,", "contained failures"])]
    for x, (title, buys) in zip(bx, mechs):
        body.append(f'<rect x="{x}" y="{y_buys - 6}" width="{bw}" height="52" rx="6" fill="#ecebe7"/>')
        body.append(f'<rect x="{x}" y="{y_mech}" width="{bw}" height="36" rx="6" fill="#ffffff" '
                    f'stroke="{INK}" stroke-width="1.25"/>')
        body.append(text(x + bw / 2, y_mech + 23, title, 13.5, 600))
        for i, ln in enumerate(buys):
            body.append(text(x + bw / 2, y_buys + 18 + 15 * i, ln, 11))

    risks = [("Consistency", "a copy can be stale"), ("Isolation", "no slice sees every conflict")]
    for x, xc, (title, line) in zip(bx, c, risks):
        arrow(f"M{xc} {y_buys + 46}V{y_risk - 2}")
        body.append(text(xc + 8, (y_buys + 46 + y_risk) / 2 + 4, "puts at risk", 10.5, 400, MUTED, "start"))
        titled(x, y_risk, title, line)
        arrow(f"M{xc} {y_keep}V{y_risk + 54}")
        body.append(text(xc + 8, (y_risk + 52 + y_keep) / 2 + 4, "kept by", 10.5, 400, MUTED, "start"))

    titled(bx[0], y_keep, "Fresh reads", "overlap the copies a write reached")
    titled(bx[1], y_keep, "Validation", "checks each item's conflicts in one place")

    # Validation feeds back into what splitting buys: write scaling holds only if no one node checks every conflict.
    right, rail = bx[1] + bw, bx[1] + bw + 28
    arrow(f"M{right} {y_keep + 26}H{rail}V{y_buys + 20}H{right + 2}", dashed=True)
    ty = (y_keep + 26 + y_buys + 20) / 2
    body.append(f'<text x="{rail + 14}" y="{ty}" text-anchor="middle" font-size="10.5" '
                f'fill="{MUTED}" transform="rotate(90 {rail + 14} {ty})">'
                "sets whether splitting scales writes</text>")

    label = (
        "Two columns. Replicate buys durability, availability, and read scaling, and puts "
        "consistency at risk, because a copy can be stale. Fresh reads keep consistency: they "
        "overlap the copies a write reached. Split buys write scaling, data size, and contained "
        "failures, and puts isolation at risk, because no slice sees every conflict. Validation "
        "keeps isolation by checking each item's conflicts in one place, and where that place "
        "sits sets whether splitting still scales writes."
    )
    return svg(760, 340, label, "\n".join(body))


if __name__ == "__main__":
    (OUT / "consistency-grid.svg").write_text(grid())
    (OUT / "consistency-hasse.svg").write_text(hasse())
    (OUT / "read-points.svg").write_text(read_points())
    (OUT / "read-states.svg").write_text(read_states())
    (OUT / "isolation-families.svg").write_text(families())
    (OUT / "two-risks.svg").write_text(two_risks())
