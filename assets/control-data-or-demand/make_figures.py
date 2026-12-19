"""Generate the figures for "Control, data or demand".

Run `python3 assets/control-data-or-demand/make_figures.py`; it writes the SVGs next to itself:

- fire-grid.svg: the node view — what picks the next step (control or data) by whether a step
  uses fixed timing or checks readiness, with one example per level.
- handoff-grid.svg: the edge view — what triggers a transfer (data, demand, or control) by
  who drives it (push or pull), showing the natural pairs, both hybrids, and the control row.
"""
import os
from xml.sax.saxutils import escape

FG, DIM, LINE, WHITE, PAPER = "#1f1e1d", "#6b6a66", "#8f8c85", "#ffffff", "#fdfdfc"
PANEL_BG = "#f4f3f0"
HW, HW_BG = "#c25e00", "#fcefe3"
ARCH, ARCH_BG = "#5f5e5a", "#ecebe7"
SW, SW_BG = "#0f7d8c", "#e3f2f4"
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

    def write(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" font-family="{FONT}">\n'
                '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/>'
                '</marker></defs>\n'
                f'<rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>\n')
        with open(os.path.join(HERE, name), "w") as f:
            f.write(head + "\n".join(self.parts) + "\n</svg>\n")


def legend(s, x, y, items):
    for label, fill, stroke in items:
        s.rect(x, y - 11, 14, 14, fill, stroke, rx=3)
        s.text(x + 22, y, label, 13, anchor="start")
        x += 34 + 7.2 * len(label)


def fire_grid():
    """Node view: control or data picks the next step, by fixed timing or readiness checks."""
    s = Svg(900, 640)
    col_x, col_w, gap = [200, 555], 335, 20
    row_y, row_h = [110, 350], 222
    card_w, card_h = col_w - 30, 58

    s.text(col_x[0] + col_w + gap / 2, 28, "When does a step fire?", 16, 600)
    for x, title, sub in [(col_x[0], "Fixed timing", "clock or compiler guarantees readiness"),
                          (col_x[1], "Checks readiness", "stalls, handshakes or backpressure")]:
        s.text(x + col_w / 2, 62, title, 15, 600)
        s.text(x + col_w / 2, 82, sub, 12, fill=DIM)
    s.text(16, 62, "What picks the next step?", 13, 600, DIM, "start")

    rows = [("Control", ["a program counter", "or a schedule"]),
            ("Data", ["the dependencies:", "a step waits for", "its inputs"])]
    for (name, sub), y in zip(rows, row_y):
        cy = y + row_h / 2 - 8 * len(sub)
        s.text(16, cy, name, 15, 600, anchor="start")
        for i, line in enumerate(sub):
            s.text(16, cy + 20 + 17 * i, line, 12, fill=DIM, anchor="start")

    cells = {
        (0, 0): [("Synchronous state machine", "State changes on each clock edge"),
                 ("VLIW, original MIPS", "Compiler times every cycle; no interlocks"),
                 ("Cron, Airflow", "A scheduler starts tasks on time")],
        (0, 1): [("Clockless CPU", "Caltech asynchronous MIPS, AMULET"),
                 ("In-order CPU with interlocks", "Stalls until operands are ready"),
                 ("Durable execution", "Temporal resumes when a result arrives")],
        (1, 0): [("Systolic array", "Values move one cell per clock edge"),
                 ("TPU, static CGRAs", "Compiler fixes the graph schedule"),
                 ("Micro-batch streams", "Spark Streaming, on fixed intervals")],
        (1, 1): [("Ready/valid, micropipelines", "A handshake on every stage"),
                 ("Out-of-order core, dataflow", "Tomasulo, MIT Tagged-Token, Manchester"),
                 ("Stream processing", "Flink, with backpressure")],
    }
    levels = [(HW, HW_BG), (ARCH, ARCH_BG), (SW, SW_BG)]
    for (row, col), entries in cells.items():
        x, y = col_x[col], row_y[row]
        s.rect(x, y, col_w, row_h, PANEL_BG, "#d9d7d0", rx=10)
        for i, ((title, sub), (stroke, fill)) in enumerate(zip(entries, levels)):
            cy = y + 15 + i * (card_h + 10)
            s.rect(x + 15, cy, card_w, card_h, fill, stroke)
            s.text(x + col_w / 2, cy + 24, title, 14, 600)
            s.text(x + col_w / 2, cy + 44, sub, 12, fill=stroke)

    legend(s, col_x[0], 610, [("Hardware", HW_BG, HW), ("Architecture", ARCH_BG, ARCH),
                              ("Software", SW_BG, SW)])
    s.write("fire-grid.svg")


def handoff_grid():
    """Edge view: trigger (data, demand, control) by direction (push or pull)."""
    s = Svg(900, 560)
    col_x, col_w, gap = [180, 545], 345, 20
    row_y, row_h = [106, 240, 374], 118

    s.text(col_x[0] + col_w + gap / 2, 28, "Who drives the hand-off?", 16, 600)
    for x, title, sub in [(col_x[0], "Push", "producer drives the transfer"),
                          (col_x[1], "Pull", "consumer drives the transfer")]:
        s.text(x + col_w / 2, 60, title, 15, 600)
        s.text(x + col_w / 2, 79, sub, 12, fill=DIM)
    s.text(16, 60, "What triggers it?", 13, 600, DIM, "start")

    rows = [("Data", ["inputs arrived", "at producer"]),
            ("Demand", ["output needed", "by consumer"]),
            ("Control", ["timer or", "program order"])]
    for (name, sub), y in zip(rows, row_y):
        cy = y + row_h / 2 - 14
        s.text(16, cy, name, 15, 600, anchor="start")
        for i, line in enumerate(sub):
            s.text(16, cy + 19 + 16 * i, line, 12, fill=DIM, anchor="start")

    cells = {
        (0, 0): (SW, SW_BG, "Natural pair", "Producer knows first \u2192 pushes data",
                 "Interrupts, Flink, SAX, Rete",
                 "Webhooks, Ethereum full-tx, write-update"),
        (0, 1): (HW, HW_BG, "Hybrid A: push signal, pull data", "Producer wakes \u2192 consumer pulls payload",
                 "Ethereum hash \u2192 GetPooledTx, epoll",
                 "NAPI, Rust wakers, MESI, Signals"),
        (1, 0): (HW, HW_BG, "Hybrid B: pull credit, push data", "Consumer sends credit \u2192 producer pushes",
                 "Reactive Streams request(n), io_uring",
                 "AXI-Stream ready/valid, TCP window, long poll"),
        (1, 1): (SW, SW_BG, "Natural pair", "Consumer knows first \u2192 pulls data",
                 "Iterators (next), Make, Prolog, StAX",
                 "Volcano, work stealing, origin-pull CDN"),
        (2, 0): (ARCH, ARCH_BG, "Control on producer", "Producer's timer or script pushes",
                 "StatsD flush, Bitcoin inv, Ansible",
                 "Push gossip, Nagle/coalescing, systolic array"),
        (2, 1): (ARCH, ARCH_BG, "Control on consumer", "Consumer's timer or code pulls",
                 "Prometheus scrape, DPDK, read()",
                 "Pull gossip, GitOps sync, DNS TTL"),
    }
    for (row, col), (stroke, fill, title, sub, ex1, ex2) in cells.items():
        x, y = col_x[col], row_y[row]
        s.rect(x, y, col_w, row_h, fill, stroke, rx=10)
        cx = x + col_w / 2
        s.text(cx, y + 26, title, 14, 600)
        s.text(cx, y + 46, sub, 12, fill=stroke)
        s.text(cx, y + 76, ex1, 12, fill="#3c3b38")
        s.text(cx, y + 96, ex2, 12, fill="#3c3b38")

    legend(s, col_x[0], 530, [("Natural pair (driver knows trigger)", SW_BG, SW),
                              ("Hybrid (signal crosses first)", HW_BG, HW),
                              ("Control (either side)", ARCH_BG, ARCH)])
    s.write("handoff-grid.svg")


if __name__ == "__main__":
    fire_grid()
    handoff_grid()
