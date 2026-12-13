"""Generate effects-map.svg: the monad road and the continuation road to effect handlers.

Run `python3 assets/reifying-control-flow/gen_effects_map.py`; it writes the SVG next to itself.
"""
import os
from xml.sax.saxutils import escape, quoteattr

FG, DIM, LINE, WHITE = "#1f1e1d", "#6b6a66", "#8f8c85", "#ffffff"
BLUE, BLUE_BG = "#2f6fd6", "#eaf1fc"
ORANGE, ORANGE_BG = "#c25e00", "#fcefe3"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"

W, H = 760, 612
LX, RX, COL_W = 30, 430, 300
BOX_H = 56

parts = []


def text(x, y, s, size=13, weight=400, fill=FG, anchor="middle"):
    parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                 f'font-weight="{weight}" fill="{fill}">{escape(s)}</text>')


def rect(x, y, w, h, fill=WHITE, stroke=LINE, dashed=False):
    d = ' stroke-dasharray="5 4"' if dashed else ""
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="1.25"{d}/>')


def box(x, y, w, h, title, sub, kind="neutral", dashed=False, title_size=15):
    fill, stroke, sub_fill = {
        "monad": (BLUE_BG, BLUE, BLUE),
        "cont": (ORANGE_BG, ORANGE, ORANGE),
        "neutral": (WHITE, LINE, DIM),
    }[kind]
    rect(x, y, w, h, fill, stroke, dashed)
    cx = x + w / 2
    text(cx, y + h / 2 - 3, title, title_size, 600)
    text(cx, y + h / 2 + 15, sub, 12, fill=sub_fill)


def arrow(*points):
    d = "M" + " L".join(f"{x} {y}" for x, y in points)
    parts.append(f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.5" marker-end="url(#head)"/>')


lc, rc = LX + COL_W / 2, RX + COL_W / 2

# The two roads.
box(LX, 20, COL_W, BOX_H, "Monads", "Moggi: an effect as a type T A", "monad")
box(RX, 20, COL_W, BOX_H, "Continuations", "the rest of the program", "cont")
arrow((RX, 48), (LX + COL_W + 4, 48))
text((LX + COL_W + RX) / 2, 40, "Filinski", 12, fill=DIM)

box(LX, 120, COL_W, BOX_H, "Algebraic effects", "operations plus laws; a subset of monads", "monad")
box(RX, 120, COL_W, BOX_H, "Delimited continuations", "captured up to a prompt", "cont")
arrow((lc, 76), (lc, 116))
arrow((rc, 76), (rc, 116))

# Left: the effects the algebraic road covers.
GX, GY, GW, GH = LX, 220, COL_W, 222
rect(GX, GY, GW, GH, dashed=True)
text(GX + 16, GY + 22, "Algebraic examples", 12.5, fill=DIM, anchor="start")
examples = [("State", "get, put"), ("Reader", "ask"), ("Writer", "tell"),
            ("Exceptions", "raise"), ("Nondeterminism", "choose, fail"), ("Probability", "flip p")]
for i, (name, ops) in enumerate(examples):
    box(GX + 16 + (i % 2) * 140, GY + 36 + (i // 2) * 60, 128, 50, name, ops, "monad", title_size=13)
arrow((lc, 176), (lc, GY - 4))

# Right: where the two roads meet.
HY = 220
box(RX, HY, COL_W, BOX_H, "Effect handlers", "interpret operations, resume k")
arrow((rc, 176), (rc, HY - 4))
arrow((LX + COL_W, 148), (380, 148), (380, HY + 28), (RX - 4, HY + 28))
box(480, 330, 230, BOX_H, "Not algebraic", "callCC, catch, local", dashed=True)

# Bottom: implementations.
IY, IW = 490, 140
impls = [(LX, "Free monads", "polysemy, freer"), (LX + 160, "Effect-TS", "one fused monad"),
         (RX, "Unison, Koka", "multi-shot"), (RX + 160, "OCaml 5", "one-shot")]
for x, name, sub in impls:
    box(x, IY, IW, BOX_H, name, sub)
arrow((LX + IW / 2, GY + GH), (LX + IW / 2, IY - 4))
arrow((LX + 160 + IW / 2, GY + GH), (LX + 160 + IW / 2, IY - 4))
arrow((RX + 30, HY + BOX_H), (RX + 30, IY - 4))
arrow((RX + COL_W, HY + 28), (W - 12, HY + 28), (W - 12, IY - 24),
      (RX + 160 + IW / 2, IY - 24), (RX + 160 + IW / 2, IY - 4))

# Legend.
LY = 582
for x, fill, stroke, label in [(LX, BLUE_BG, BLUE, "Monad road"), (250, ORANGE_BG, ORANGE, "Continuation road"),
                               (490, WHITE, LINE, "Where they meet, and implementations")]:
    parts.append(f'<rect x="{x}" y="{LY - 11}" width="14" height="14" rx="3" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="1.25"/>')
    text(x + 22, LY, label, 12, fill=DIM, anchor="start")

ARIA = ("Two roads lead to effect handlers. On the monad road, Moggi models an effect as a type T A. "
        "Algebraic effects are the monads given by operations and laws: State (get, put), Reader (ask), "
        "Writer (tell), Exceptions (raise), Nondeterminism (choose, fail) and Probability (flip p). "
        "Free monads (polysemy, freer) and Effect-TS (one fused monad) implement them as monads. "
        "On the continuation road, continuations are the rest of the program, and delimited continuations "
        "are captured up to a prompt. Filinski showed that continuations can express any monad. "
        "Both roads meet at effect handlers, which interpret operations and resume the continuation k. "
        "Unison and Koka implement multi-shot handlers; OCaml 5 implements one-shot handlers. "
        "callCC, catch and local are not algebraic.")

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
       f'font-family="{FONT}" role="img" aria-label={quoteattr(ARIA)}>'
       f'<defs><marker id="head" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" '
       f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{LINE}"/></marker></defs>'
       f'<rect width="100%" height="100%" fill="{WHITE}"/>' + "".join(parts) + "</svg>\n")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "effects-map.svg"), "w") as f:
    f.write(svg)
