"""Generate defense-map.svg for "What agents change": prompt-injection defenses placed by when
the plan is fixed (x) and where the guarantee is enforced (y).

Run `python3 assets/what-agents-change/make_figures.py`; it writes the SVG next to itself.
"""
import os
from xml.sax.saxutils import escape

FG, DIM, LINE, PAPER = "#1f1e1d", "#6b6a66", "#8f8c85", "#fdfdfc"
SYSTEM, MODEL, NONE = "#0f7d8c", "#c25e00", "#9a988f"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
W, H = 900, 640
X0, X1, Y0, Y1 = 90, 870, 70, 560

parts = []


def text(x, y, s, size=13, weight=400, fill=FG, anchor="middle", italic=False, rotate=None):
    st = ' font-style="italic"' if italic else ""
    rot = f' transform="rotate({rotate} {x} {y})"' if rotate is not None else ""
    parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                 f'font-weight="{weight}" fill="{fill}"{st}{rot}>{escape(s)}</text>')


def dot(x, y, fill, r=7):
    parts.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="#ffffff" stroke-width="1.5"/>')


# Axes.
parts.append(f'<line x1="{X0}" y1="{Y1}" x2="{X1}" y2="{Y1}" stroke="{LINE}" stroke-width="1.25" marker-end="url(#arrow)"/>')
parts.append(f'<line x1="{X0}" y1="{Y1}" x2="{X0}" y2="{Y0 - 10}" stroke="{LINE}" stroke-width="1.25" marker-end="url(#arrow)"/>')
text(X0, Y1 + 24, "Plan fixed before any untrusted data", 12, fill=DIM, anchor="start")
text(X1, Y1 + 24, "Untrusted data picks each step", 12, fill=DIM, anchor="end")
text((X0 + X1) / 2, Y1 + 50, "When is the plan fixed?", 13, 600)
text(X0 - 50, (Y0 + Y1) / 2, "Where is the guarantee enforced?", 13, 600, rotate=-90)
text(X0 + 12, Y0, "Outside the model: holds even if the model is fooled", 12, fill=DIM, anchor="start")
text(X0 + 12, Y1 - 12, "Inside the model: holds only if the model notices", 12, fill=DIM, anchor="start")

# The open corner.
parts.append(f'<rect x="650" y="{Y0 + 14}" width="210" height="78" rx="8" fill="none" '
             f'stroke="{LINE}" stroke-width="1.25" stroke-dasharray="5 4"/>')
text(755, Y0 + 40, "Open problem", 13, 600, DIM)
text(755, Y0 + 60, "adapts to what it reads, with", 12, fill=DIM)
text(755, Y0 + 77, "a guarantee outside the model", 12, fill=DIM)

points = [  # (x, y, label, color, label side)
    (150, 120, "Action selector", SYSTEM, "right"),
    (205, 170, "Code-then-execute (CaMeL)", SYSTEM, "right"),
    (275, 220, "Dual LLM", SYSTEM, "right"),
    (330, 268, "LLM map-reduce", SYSTEM, "right"),
    (175, 320, "Plan-then-execute", SYSTEM, "right"),
    (560, 205, "FIDES", SYSTEM, "right"),
    (430, 360, "Context minimization", SYSTEM, "right"),
    (560, 420, "Instruction hierarchy, spotlighting", MODEL, "right"),
    (650, 470, "Detectors", MODEL, "right"),
    (800, 520, "ReAct loop", NONE, "left"),
]
for x, y, label, color, side in points:
    dot(x, y, color)
    tx, anchor = (x + 14, "start") if side == "right" else (x - 14, "end")
    text(tx, y + 5, label, 14, anchor=anchor)

lx = X0
for label, color in [("Enforced by the system", SYSTEM), ("Enforced by the model", MODEL), ("No defense", NONE)]:
    dot(lx + 7, 26, color, 6)
    text(lx + 20, 31, label, 13, anchor="start")
    lx += 40 + 7.5 * len(label)

head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="{FONT}">\n'
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>\n'
        f'<rect width="{W}" height="{H}" fill="{PAPER}"/>\n')
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "defense-map.svg"), "w") as f:
    f.write(head + "\n".join(parts) + "\n</svg>\n")
