"""Generate figures 01b, 02, 03, 04, 05b, 07, and 09 through 13 for the "Carving a database at its joints" post.

Run `python3 assets/db-cuts/gen_figs.py`; it writes the SVGs next to itself.
The other SVGs in this folder are drawn by hand or elsewhere.
"""
import os
import sys
from xml.sax.saxutils import escape, quoteattr

FG, DIM, LINE, STORE = "#1f1e1d", "#6b6a66", "#b8b5ae", "#ecebe7"
BLUE, ORANGE, WHITE = "#2f6fd6", "#c25e00", "#ffffff"
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"


class Svg:
    def __init__(self, w, h, aria):
        self.w, self.h, self.aria, self.parts = w, h, aria, []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=11, weight=400, fill=FG, anchor="middle"):
        self.add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                 f'font-weight="{weight}" fill="{fill}">{escape(s)}</text>')

    def rect(self, x, y, w, h, fill=WHITE, stroke=LINE, rx=4, extra="", sw=1.25):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{s}{extra}/>')

    def line(self, x1, y, x2, color, dashed):
        d = ' stroke-dasharray="5 3"' if dashed else ""
        self.add(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="2.5"{d}/>')

    def header(self, title, subs):
        self.text(20, 28, title, 15, 600, anchor="start")
        for i, s in enumerate(subs):
            self.text(20, 47 + 17 * i, s, 11.5, fill=DIM, anchor="start")

    def render(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'font-family="{FONT}" viewBox="0 0 {self.w} {self.h}" role="img" '
                f'aria-label={quoteattr(self.aria)} font-size="13">'
                f'<rect width="100%" height="100%" fill="{WHITE}"/>' + "".join(self.parts) + "</svg>\n")


def joints_map():
    layers = [("Application", False), ("SQL", False), ("Access methods", False),
              ("Buffer pool + log", False), ("Disk", True)]
    joints = [
        ("Shared nothing", "Vitess/Citus, Calvin", "Command log", "Calvin, NAM-DB"),
        ("Shared key-value store", "CockroachDB/Spanner, DSQL", "Logical log", "Vitess, CockroachDB/Spanner, DSQL"),
        ("Shared buffer pool", "FaRM, NAM-DB", "Object log", "FaRM"),
        ("Shared disk", "Oracle RAC, Aurora", "Physical log or blocks", "Citus, Oracle RAC, Aurora"),
    ]
    x0, x1, top, rh, bh = 255, 505, 44, 66, 32
    mid = (x0 + x1) / 2
    h = top + (len(layers) - 1) * rh + bh + 24
    svg = Svg(760, h, "One engine stack: application, SQL, access methods, buffer pool and log, disk. "
              "Any of the four joints between layers can be a split joint or a replication joint. On the left, the family "
              "that splits the data at that joint: shared nothing above SQL, shared key-value store below SQL, "
              "shared buffer pool below the access methods, shared disk below the buffer pool and log. On the right, "
              "what a design ships when it replicates at that joint: a command log, a logical log, "
              "an object log, or a physical log or blocks. Each design on the left also appears on the right.")
    svg.text(x0 - 15, top - 14, "Split joint", 12, 600, BLUE, "end")
    svg.text(x1 + 15, top - 14, "Replication joint", 12, 600, ORANGE, "start")
    for i, (name, store) in enumerate(layers):
        y = top + i * rh
        svg.rect(x0, y, x1 - x0, bh, STORE if store else WHITE)
        svg.text((x0 + x1) / 2, y + 20, name, 11.5)
    for j, (fam, fam_ex, log, log_ex) in enumerate(joints):
        y = top + j * rh + bh + (rh - bh) / 2
        svg.line(x0 - 8, y, mid, BLUE, False)
        svg.line(mid, y, x1 + 8, ORANGE, True)
        svg.text(x0 - 15, y - 3, fam, 12, 600, anchor="end")
        svg.text(x0 - 15, y + 12, fam_ex, 10.5, fill=DIM, anchor="end")
        svg.text(x1 + 15, y - 3, log, 12, 600, anchor="start")
        svg.text(x1 + 15, y + 12, log_ex, 10.5, fill=DIM, anchor="start")
    return svg.render()


def three_choices():
    c = [200, 560]
    bw = 280
    bx = [x - bw / 2 for x in c]
    y_mech, y_buys, y_risk, y_keep = 92, 140, 246, 354
    svg = Svg(760, 462,
              "Two columns. Replicate copies the data. It buys durability, availability, and read scaling, and it "
              "puts consistency at risk, because a copy can be stale. Consistency is kept by read routes: ask the "
              "node that decides writes, or wait for the copy to catch up. Read routes sit at no joint, so they "
              "are outside this post. Split shards the data. It buys write scaling and data size, and a failure "
              "stays in one slice. It puts isolation at risk, because a transaction can span slices. Isolation is "
              "kept by validation, which checks each item's conflicts in one place. Where that place sits decides "
              "whether splitting still scales writes.")
    svg.header("What each choice buys, and what it puts at risk",
               ["Replication and splitting each buy something, and each puts a promise to the application at risk.",
                "Validation keeps one of those promises. Read routes keep the other, at no joint."])
    svg.add('<defs><marker id="ar-dim" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{DIM}"/></marker></defs>')

    def arrow(d, dashed=False):
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        svg.add(f'<path d="{d}" fill="none" stroke="{DIM}" stroke-width="1.5"{dash} marker-end="url(#ar-dim)"/>')

    def titled(x, y, h, title, lines, stroke=FG, dashed=False, title_fill=FG, last_dim=False):
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        svg.rect(x, y, bw, h, WHITE, stroke, 6, dash)
        svg.text(x + bw / 2, y + 21, title, 13.5, 600, title_fill)
        for i, ln in enumerate(lines):
            dim = last_dim and i == len(lines) - 1
            svg.text(x + bw / 2, y + 39 + 15 * i, ln, 11, 400, DIM if dim else FG)

    mechs = [("Replicate", "copies the data", ["Buys durability, availability,", "and read scaling"]),
             ("Split", "shards the data", ["Buys write scaling and data size;", "a failure stays in one slice"])]
    for x, (title, sub, buys) in zip(bx, mechs):
        svg.rect(x, y_buys - 6, bw, 52, STORE, None, 6)
        svg.rect(x, y_mech, bw, 48, WHITE, FG, 6)
        svg.text(x + bw / 2, y_mech + 21, title, 13.5, 600)
        svg.text(x + bw / 2, y_mech + 38, sub, 11, fill=DIM)
        for i, ln in enumerate(buys):
            svg.text(x + bw / 2, y_buys + 18 + 15 * i, ln, 11)

    risks = [("Consistency", ["a copy can be stale"]), ("Isolation", ["a transaction can span slices"])]
    for x, xc, (title, lines) in zip(bx, c, risks):
        arrow(f"M{xc} {y_buys + 46}V{y_risk - 2}")
        svg.text(xc + 8, (y_buys + 46 + y_risk) / 2 + 4, "puts at risk", 10.5, fill=DIM, anchor="start")
        titled(x, y_risk, 52, title, lines)
        arrow(f"M{xc} {y_keep}V{y_risk + 54}")
        svg.text(xc + 8, (y_risk + 52 + y_keep) / 2 + 4, "kept by", 10.5, fill=DIM, anchor="start")

    titled(bx[0], y_keep, 82, "Read routes",
           ["ask the node that decides writes,", "or wait for the copy to catch up", "no joint: outside this post"],
           stroke=LINE, dashed=True, title_fill=DIM, last_dim=True)
    titled(bx[1], y_keep, 82, "Validate",
           ["checks each item's conflicts", "in one place", "at the validation joint"], last_dim=True)

    # Validation feeds back into what splitting buys: write scaling holds only if no one node checks every conflict.
    right, rail = bx[1] + bw, bx[1] + bw + 28
    arrow(f"M{right} {y_keep + 41}H{rail}V{y_buys + 20}H{right + 2}", dashed=True)
    ty = (y_keep + 41 + y_buys + 20) / 2
    svg.add(f'<text x="{rail + 14}" y="{ty}" text-anchor="middle" font-size="10.5" font-weight="400" '
            f'fill="{DIM}" transform="rotate(90 {rail + 14} {ty})">sets whether splitting scales writes</text>')
    return svg.render()


def seg(svg, x1, y1, x2, y2, color, width=2, dashed=False, dash="4 3"):
    d = f' stroke-dasharray="{dash}"' if dashed else ""
    svg.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{d}/>')


def node(svg, cx, y, w, h, label, decides=False, fill=WHITE, stack=False, size=11.5):
    """A box centered on cx. A dark outline marks the node that decides; a stack marks a replica group."""
    x = cx - w / 2
    if stack:
        for off in (8, 4):
            svg.rect(x + off, y + off, w, h, fill)
    if decides:
        svg.rect(x, y, w, h, fill, FG, sw=2.25)
    else:
        svg.rect(x, y, w, h, fill)
    svg.text(cx, y + h / 2 + 4, label, size, 600 if decides else 400)


def two_sequences():
    # Each panel is a tree: blue edges split by key, orange edges copy.
    # Which color branches first is the whole point of the figure.
    svg = Svg(800, 320,
              "Two trees. Left, Vitess splits, then replicates: a router branches by key into two shards, a to m "
              "and n to z; each shard decides what commits for its keys, and copies its changes to a stack of "
              "replicas. Right, Calvin orders, replicates, then splits: one sequencer decides the order for every "
              "key, and copies it to three replicas; each replica then branches by key into two partitions, so "
              "every replica runs every transaction.")
    r1, r2, r3, h = 70, 150, 230, 36

    def gutter(px, y, label, color):
        svg.text(px, y + 4, label, 11.5, 600, color, "start")

    # Left: split, then replicate.
    px, cx = 20, 20 + 70 + 150
    svg.text(px, 28, "Vitess: split, then replicate", 13, 600, anchor="start")
    svg.text(px, 46, "Each shard decides for its keys. Its replicas apply its changes.", 11, fill=DIM, anchor="start")
    node(svg, cx, r1, 150, h, "Router")
    gutter(px, (r1 + h + r2) / 2, "split", BLUE)
    gutter(px, (r2 + h + r3) / 2, "replicate", ORANGE)
    for dx, key in [(-75, "a–m"), (75, "n–z")]:
        seg(svg, cx + dx / 3, r1 + h, cx + dx, r2, BLUE)
        node(svg, cx + dx, r2, 120, h, f"Shard {key}", decides=True)
        seg(svg, cx + dx, r2 + h, cx + dx, r3, ORANGE)
        node(svg, cx + dx, r3, 120, h, "Replicas", fill=STORE, stack=True)

    # Right: order, replicate, then split.
    px, cx = 410, 410 + 70 + 150
    svg.text(px, 28, "Calvin: order, replicate, then split", 13, 600, anchor="start")
    svg.text(px, 46, "One order decides. Every replica runs every transaction.", 11, fill=DIM, anchor="start")
    node(svg, cx, r1, 150, h, "Sequencer", decides=True)
    gutter(px, (r1 + h + r2) / 2, "replicate", ORANGE)
    gutter(px, (r2 + h + r3) / 2, "split", BLUE)
    for n, dx in enumerate([-100, 0, 100], 1):
        seg(svg, cx + dx / 3, r1 + h, cx + dx, r2, ORANGE)
        node(svg, cx + dx, r2, 88, h, f"Replica {n}")
        for kdx, key in [(-23, "a–m"), (23, "n–z")]:
            seg(svg, cx + dx + kdx / 2, r2 + h, cx + dx + kdx, r3, BLUE)
            node(svg, cx + dx + kdx, r3, 42, h, key, fill=STORE, size=10.5)
    svg.rect(20, 293, 22, 14, WHITE, FG, 3, sw=2.25)
    svg.text(50, 304, "decides what commits", 10.5, fill=DIM, anchor="start")
    return svg.render()


def replication_paths():
    rows = ["SQL", "Access methods", "Buffer pool + log", "Disk"]
    row_y = {"Write request": 120, "SQL": 200, "Access methods": 280, "Buffer pool + log": 360, "Disk": 440}
    cw, ch, step = 120, 30, 145
    # (first row the replica repeats, line label, log name, examples), lowest replication joint first.
    copies = [
        ("Disk", "page changes", "Physical log", "Postgres WAL, Aurora redo"),
        ("Buffer pool + log", "new object values", "Object log", "FaRM"),
        ("Access methods", "row and key changes", "Logical log", "Vitess, CockroachDB, DSQL"),
        ("SQL", "transactions and their inputs", "Command log", "Calvin, VoltDB"),
    ]
    svg = Svg(760, 536, "A write runs down the primary's stack: SQL, access methods, buffer pool and log, disk. "
              "Orange arrows show where it leaves for the replicas at four heights. A physical log leaves "
              "below the buffer pool and log, so each replica only writes its disk. An object log leaves below the "
              "access methods, so each replica updates its memory and disk. A logical log leaves below SQL, "
              "so each replica runs its access methods, buffer pool and log, and disk. A command log leaves above SQL, "
              "so each replica runs the whole stack.")
    svg.add('<defs>' + "".join(
        f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
        f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
        for i, c in [("ar", LINE), ("ar-ink", FG), ("ar-or", ORANGE)]) + '</defs>')
    svg.header("Where each write leaves for the replicas",
               ["A write runs down the primary's stack. At the replication joint, it leaves as a log and continues down each replica.",
                "Shaded: the layers every replica runs for every write. The higher the replication joint, the more of the stack each replica repeats.",
                "Replicas may also run the upper layers, but only to serve reads, so the figure leaves them out."])

    def column(x, names, arrow):
        prev = None
        for n in names:
            y = row_y[n]
            svg.rect(x, y, cw, ch, STORE if n == "Disk" else WHITE)
            svg.text(x + cw / 2, y + 19, n)
            if prev is not None:
                svg.add(f'<line x1="{x + cw / 2}" y1="{prev + ch}" x2="{x + cw / 2}" y2="{y - 2}" '
                        f'stroke="{FG if arrow == "ar-ink" else LINE}" stroke-width="1.25" marker-end="url(#{arrow})"/>')
            prev = y

    def footer(x, name, ex):
        svg.text(x + cw / 2, 500, name, 12, 600)
        svg.text(x + cw / 2, 516, ex, 11, fill=DIM)

    column(30, ["Write request"] + rows, "ar-ink")
    footer(30, "Primary", "where the write enters")
    for k, (first, label, name, ex) in enumerate(copies, 1):
        x = 30 + k * step
        top = row_y[first]
        svg.rect(x - 10, top - 10, cw + 20, 480 - (top - 10), ORANGE, None, 6, ' fill-opacity="0.07"')
        column(x, rows[rows.index(first):], "ar")
        ly = top - 25
        svg.line(22, ly, 158, ORANGE, True)
        svg.add(f'<path d="M158 {ly}H{x + cw / 2}V{top - 2}" fill="none" stroke="{ORANGE}" '
                f'stroke-width="1.5" marker-end="url(#ar-or)"/>')
        svg.text(164, ly - 6, label, 11, fill=ORANGE, anchor="start")
        footer(x, name, ex)
    return svg.render()


def split_families():
    rows = ["SQL", "Access methods", "Buffer pool + log", "Disk"]
    app_y, row_y = 104, {"SQL": 162, "Access methods": 220, "Buffer pool + log": 278, "Disk": 336}
    x0, cw, gap, lw, bh = 20, 124, 25, 32, 26
    lane_gap = (cw - 3 * lw) / 2
    # (family, top layer of each slice, what crosses the split joint, owner-decider, separate-decider).
    # None: no split, and shared memory's column holds the row labels instead.
    families = [
        ("Shared memory", None, "Postgres, MySQL", "Owner-decider", "Separate-decider"),
        ("Shared nothing", "SQL", "SQL queries", "Vitess, Citus", "Calvin"),
        ("Shared key-value store", "Access methods", "key-value reads, writes", "CockroachDB, Spanner", "DSQL, FoundationDB"),
        ("Shared buffer pool", "Buffer pool + log", "remote memory reads", "FaRM", "NAM-DB"),
        ("Shared disk", "Disk", "pages and log records", "Aurora Multi-Master", "Oracle RAC"),
    ]
    svg = Svg(760, 494, "Five columns, one per family, each a stack of SQL, access methods, buffer pool and log, "
              "and disk under the application. Shared memory is one machine that runs the whole stack. In the "
              "other four, a blue line marks the split joint. Above it, three nodes each run the upper layers over "
              "the whole database; below it, the data is split into three slices, each with one owner that runs "
              "the lower layers. Arrows from the nodes cross the line to slices they do not sit above. Shared nothing "
              "splits above SQL, and SQL queries cross. Shared key-value store splits below SQL, and key-value reads "
              "and writes cross. Shared buffer pool splits below the access methods, and remote memory reads cross. "
              "Shared disk splits below the buffer pool and log, and pages and log records cross. The lower the "
              "split joint, the more layers each node runs over the whole database. Two rows below name each family's "
              "designs by who decides. Owner-decider: Vitess and Citus, CockroachDB and Spanner, FaRM, and Aurora "
              "Multi-Master. Separate-decider: Calvin, DSQL and FoundationDB, NAM-DB, and Oracle RAC.")
    svg.add(f'<defs><marker id="ar-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
            f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker></defs>')
    svg.header("Where the data divides into slices",
               ["Above the split joint, every node runs its layers over the whole database. Below it, each slice has one owner.",
                "Shaded: the layers split into slices. The lower the split joint, the more of the stack each node runs over all the data.",
                "Arrows: any node reaches any slice, through the interface named under each column."])

    def lane(x, names):
        prev = None
        for n in names:
            y = row_y[n]
            svg.rect(x, y, lw, bh, STORE if n == "Disk" else WHITE)
            if prev is not None:
                seg(svg, x + lw / 2, prev + bh, x + lw / 2, y, LINE, 1.25)
            prev = y

    for y in (428, 458):
        seg(svg, x0, y, x0 + 5 * cw + 4 * gap, y, STORE, 1)
    for k, (fam, first, crosses, owner, separate) in enumerate(families):
        x = x0 + k * (cw + gap)
        svg.rect(x, app_y, cw, bh, WHITE)
        svg.text(x + cw / 2, app_y + 17, "App + router" if first == "SQL" else "Application", 11, fill=DIM)
        if first is None:
            for n in rows:
                svg.rect(x, row_y[n], cw, bh, STORE if n == "Disk" else WHITE)
                svg.text(x + cw / 2, row_y[n] + 17, n, 11)
        else:
            cut = rows.index(first)
            top = row_y[first]
            above_bottom = (row_y[rows[cut - 1]] if cut else app_y) + bh
            joint_y = (above_bottom + top) / 2
            svg.rect(x - 4, top - 8, cw + 8, row_y["Disk"] + bh + 8 - (top - 8), BLUE, None, 6, ' fill-opacity="0.09"')
            lanes = [x + i * (lw + lane_gap) for i in range(3)]
            for lx in lanes:
                if cut:
                    lane(lx, rows[:cut])
                lane(lx, rows[cut:])
            svg.line(x - 6, joint_y, x + cw + 6, BLUE, False)
            # Two crossings that skip the slice directly below show that every node reaches every slice.
            for src, dst in [(0, 1), (2, 0)]:
                svg.add(f'<line x1="{lanes[src] + lw / 2}" y1="{above_bottom}" x2="{lanes[dst] + lw / 2}" '
                        f'y2="{top - 2}" stroke="{BLUE}" stroke-width="1.5" marker-end="url(#ar-blue)"/>')
        svg.text(x + cw / 2, 398, fam, 12, 600)
        svg.text(x + cw / 2, 414, crosses, 10.5, fill=BLUE if first else DIM)
        if first is None:
            svg.text(x, 447, owner, 11, 600, anchor="start")
            svg.text(x, 477, separate, 11, 600, anchor="start")
        else:
            svg.text(x + cw / 2, 447, owner, 10.5, fill=DIM)
            svg.text(x + cw / 2, 477, separate, 10.5, fill=DIM)
    return svg.render()


def decider_diagram(svg, kind, cx, top):
    """One leaf's picture: the access layer on top, the data at the bottom.
    Only which box decides, and how the edges branch, changes from leaf to leaf."""
    r1, r2, r3, h = top, top + 50, top + 100, 30
    if kind == "none":
        node(svg, cx, r1, 130, h, "Access layer")
        for dx in (-56, 0, 56):
            seg(svg, cx + dx / 3, r1 + h, cx + dx, r3, ORANGE)
            node(svg, cx + dx, r3, 44, h, "peer", fill=STORE, size=10.5)
    elif kind == "single":
        node(svg, cx, r1, 130, h, "Writer", decides=True)
        for dx in (-52, 0, 52):
            seg(svg, cx + dx / 3, r1 + h, cx + dx, r3, BLUE)
            node(svg, cx + dx, r3, 40, h, "slice", fill=STORE, stack=True, size=10)
    elif kind == "owner":
        # The coordinator is the access layer itself: Vitess's VTGate, CockroachDB's gateway.
        svg.rect(cx - 65, r1, 130, h)
        svg.text(cx, r1 + 13, "Access layer", 11.5)
        svg.text(cx, r1 + 25, "coordinates 2PC", 9.5, fill=DIM)
        for dx, key in [(-42, "a–m"), (42, "n–z")]:
            seg(svg, cx + dx / 3, r1 + h, cx + dx, r3, BLUE)
            node(svg, cx + dx, r3, 64, h, key, decides=True, fill=STORE, stack=True, size=10.5)
    else:
        node(svg, cx, r1, 130, h, "Access layer")
        seg(svg, cx, r1 + h, cx, r2, DIM)
        node(svg, cx, r2, 100, h, "Decider(s)", decides=True)
        for dx, key in [(-42, "a–m"), (42, "n–z")]:
            seg(svg, cx + dx / 3, r2 + h, cx + dx, r3, BLUE)
            node(svg, cx + dx, r3, 64, h, key, fill=STORE, stack=True, size=10.5)


def decision_tree():
    # The leaves adapt Brooker's picture of a sharded database to all four answers.
    lw, lh, gap = 174, 286, 8
    lx = [20 + k * (lw + gap) for k in range(4)]
    lc = [x + lw / 2 for x in lx]
    q3c = (lc[2] + lc[3]) / 2
    q2c = (lc[1] + q3c) / 2
    q1c = (lc[0] + q2c) / 2
    y1 = 92
    y2 = y1 + 74
    ly = y2 + 210
    legend_y = ly + lh + 30
    svg = Svg(760, legend_y + 20,
              "A decision tree with three questions and four answers, each drawn as a small picture with an "
              "access layer on top and the data below. First: must anyone decide? If not, no node decides "
              "(no-decider), as in Cassandra, Riak, and CRDTs: the access layer sends each write to every peer, "
              "no box decides, and the peers merge writes later, which is safe only if merging breaks no rule the "
              "data must keep. If so: how many nodes may write? With one writer (single-decider), as in Aurora "
              "and read replicas, the writer decides inside itself, at no joint, and storage splits below it into "
              "replicated slices; its locks, cache, and log stay private, and the slices stay hidden. With many "
              "writers, the locks, cache, and log must be split or kept coherent. Then: which nodes decide? If "
              "the data owners decide (owner-decider), as in Vitess, CockroachDB, and FaRM, the access layer "
              "branches by key to two owners, each decides for its keys at the split, and the access layer "
              "coordinates 2PC, which only collects their votes; the shards show to whoever coordinates commits. "
              "If something else decides (separate-decider), as in Calvin, DSQL, and Oracle RAC, the access layer "
              "sends commits to a separate decider, possibly sharded, which branches by key to data nodes that "
              "never veto a commit; the decider sits at the split on other nodes, or above it, and the data "
              "shards stay hidden.")
    svg.header("Who decides what commits?",
               ["Three questions sort every design into one of four answers. Most of the design follows from",
                "the answer."])

    def wire(d):
        svg.add(f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.5"/>')

    def question(cx, y, label, w=210):
        svg.rect(cx - w / 2, y, w, 32, WHITE, FG)
        svg.text(cx, y + 20.5, label, 12, 600)

    def branch(x, y, label):
        svg.text(x + 6, y, label, 10.5, fill=DIM, anchor="start")

    question(q1c, y1, "Must anyone decide?", 180)
    wire(f"M{q1c} {y1 + 32}V{y1 + 50}H{lc[0]}V{ly}")
    wire(f"M{q1c} {y1 + 50}H{q2c}V{y2}")
    branch(lc[0], y1 + 66, "no: writes merge")
    branch(q2c, y1 + 66, "yes")

    question(q2c, y2, "How many nodes may write?")
    wire(f"M{q2c} {y2 + 32}V{y2 + 50}H{lc[1]}V{ly}")
    wire(f"M{q2c} {y2 + 50}H{q3c}V{y2 + 74}")
    branch(lc[1], y2 + 70, "one")
    branch(q3c, y2 + 66, "many")
    svg.rect(q3c - 125, y2 + 74, 250, 38, STORE, None)
    svg.text(q3c, y2 + 89, "Split the locks, cache, and log,", 10.5, fill=DIM)
    svg.text(q3c, y2 + 103, "or keep them coherent across nodes", 10.5, fill=DIM)
    wire(f"M{q3c} {y2 + 112}V{y2 + 126}")
    question(q3c, y2 + 126, "Which nodes decide?", 180)
    wire(f"M{q3c} {y2 + 158}V{y2 + 174}H{lc[2]}V{ly}")
    wire(f"M{q3c} {y2 + 174}H{lc[3]}V{ly}")
    branch(lc[2], y2 + 192, "the data owners")
    branch(lc[3], y2 + 192, "something else")

    leaves = [
        ("No-decider", "Cassandra, Riak, CRDTs", "none",
         ["No validation joint. Peers", "merge writes later. Safe", "only if merging breaks no",
          "rule the data must keep."]),
        ("Single-decider", "Aurora, read replicas", "single",
         ["Validates in the writer, at", "no joint. Locks, cache, and", "log stay private. Storage",
          "splits below it, hidden."]),
        ("Owner-decider", "Vitess, CockroachDB, FaRM", "owner",
         ["Validates at the split, in", "each slice. 2PC only collects", "votes. Shards show to",
          "whoever coordinates", "commits: app or engine."]),
        ("Separate-decider", "Calvin, DSQL, Oracle RAC", "separate",
         ["Decides at the split on", "other nodes, or above it.", "The locks still split. Data",
          "nodes never veto, and their", "shards stay hidden."]),
    ]
    for x, cx, (title, examples, kind, facts) in zip(lx, lc, leaves):
        svg.rect(x, ly, lw, lh, WHITE, LINE, 6)
        svg.text(x + 12, ly + 22, title, 12.5, 600, anchor="start")
        svg.text(x + 12, ly + 39, examples, 10.5, fill=DIM, anchor="start")
        decider_diagram(svg, kind, cx, ly + 58)
        for i, f in enumerate(facts):
            svg.text(x + 12, ly + 218 + 14 * i, f, 10.5, fill=DIM, anchor="start")

    svg.rect(20, legend_y - 11, 22, 14, WHITE, FG, 3, sw=2.25)
    svg.text(50, legend_y, "decides what commits", 10.5, fill=DIM, anchor="start")
    seg(svg, 200, legend_y - 4, 222, legend_y - 4, BLUE)
    svg.text(230, legend_y, "split into slices", 10.5, fill=DIM, anchor="start")
    seg(svg, 345, legend_y - 4, 367, legend_y - 4, ORANGE)
    svg.text(375, legend_y, "every peer takes the write", 10.5, fill=DIM, anchor="start")
    for off in (6, 3, 0):
        svg.rect(538 + off, legend_y - 12 + off, 18, 11, STORE, rx=2)
    svg.text(572, legend_y, "replicas of one order", 10.5, fill=DIM, anchor="start")
    return svg.render()


# Places a step can happen, top to bottom; a design's markers sit on these tracks.
PLACES = ["in a node", "above SQL", "below SQL", "below access methods", "below the buffer pool"]
N, TOP, SQL, AM, BP = range(5)
EXEC_FILL = "#e6f0e1"
PURPLE = "#7b4fc9"
# Column heads: who decides.
DECIDERS = [("Owner-decider", "the data owners decide"), ("Separate-decider", "other nodes decide"),
            ("Single-decider", "the one writer decides"), ("No-decider", "replicas merge later")]


def space_time_grid(rows, n_cols, aria, title):
    """Draw one small grid per design, one row per family and one column per decider.

    Each row is (family, owner-decider, separate-decider, single-decider, no-decider), with None for an
    empty cell.
    Each design is (name, steps, execute span, order). A step is (kind, place, column), plus True when
    it is only an alternative. Kinds: S split, V validate, R replicate. The execute span, when given, is
    the (first, last) column the transaction runs in. Ordering has no place, so it is a vertical strip at
    the column where the commit version is fixed; a half column means between two steps. A (start, end)
    order also shades the stretch where validation narrows the version before ordering fixes it.
    """
    pw, rh, head_h, title_h, gap = 144, 13, 20, 18, 12
    gh = rh * len(PLACES)
    cw = pw / n_cols
    cols = [128 + k * (pw + gap) for k in range(len(DECIDERS))]
    row_h = head_h + title_h + gh + 16
    lg = 81  # top of the legend
    hy = lg + 128  # top of the column heads
    y0 = hy + 42
    svg = Svg(760, y0 + row_h * len(rows) + 10, aria)
    svg.header(title, ["Rows: where each step happens. Columns: in what order. Lines join the steps in sequence.",
                       "Purple shading: validation narrows the commit version before ordering fixes it."])
    fills = {"S": BLUE, "R": ORANGE}

    def marker(cx, cy, kind, hollow):
        if kind == "V":
            svg.rect(cx - 8, cy - 6, 16, 12, STORE, DIM, 3, ' stroke-dasharray="3 2"')
            svg.text(cx, cy + 3.5, "V", 9, 600)
        elif hollow:
            svg.rect(cx - 8, cy - 6, 16, 12, WHITE, fills[kind], 6, ' stroke-dasharray="3 2"')
            svg.text(cx, cy + 3.5, kind, 9, 600, fills[kind])
        else:
            svg.rect(cx - 8, cy - 6, 16, 12, fills[kind], None, 6)
            svg.text(cx, cy + 3.5, kind, 9, 600, WHITE)

    def strip(sx, top, h):
        svg.rect(sx - 2, top, 4, h, PURPLE, None, 2)

    def panel(x, y, name, steps, span, order=None):
        svg.add('<g>')
        svg.text(x + 2, y + 13, name, 11, 600, anchor="start")
        gy = y + title_h
        if steps is None:
            svg.rect(x, gy, pw, gh, STORE, None, 4)
            svg.text(x + pw / 2, gy + gh / 2 - 2, "no replicas: a log", 10.5, fill=DIM)
            svg.text(x + pw / 2, gy + gh / 2 + 12, "for recovery only", 10.5, fill=DIM)
            svg.add("</g>")
            return
        svg.rect(x, gy, pw, gh, WHITE, LINE, 4)
        if span:
            first, last = span
            svg.rect(x + first * cw + 3, gy + 2, (last - first + 1) * cw - 6, gh - 4, EXEC_FILL, None, 3)
        for k in range(1, len(PLACES)):
            svg.add(f'<line x1="{x}" y1="{gy + k * rh}" x2="{x + pw}" y2="{gy + k * rh}" stroke="{STORE}" stroke-width="1"/>')
        pos = lambda pl, i: (x + (i + 0.5) * cw, gy + (pl + 0.5) * rh)
        if order is not None:
            start, end = order if isinstance(order, tuple) else (order, order)
            if start != end:
                svg.rect(pos(0, start)[0], gy + 2, (end - start) * cw, gh - 4, PURPLE, None, 0,
                         ' fill-opacity="0.16"')
            strip(pos(0, end)[0], gy + 2, gh - 4)
        main =sorted([st for st in steps if len(st) == 3], key=lambda st: st[2])
        path = " ".join(f"{'M' if k == 0 else 'L'}{pos(pl, i)[0]} {pos(pl, i)[1]}" for k, (_, pl, i) in enumerate(main))
        svg.add(f'<path d="{path}" fill="none" stroke="{DIM}" stroke-width="1.25"/>')
        for kind, pl, i, *alt in steps:
            if alt:
                prev = [st for st in main if st[2] < i][-1]
                ax, ay = pos(prev[1], prev[2])
                bx, by = pos(pl, i)
                svg.add(f'<path d="M{ax} {ay}L{bx} {by}" fill="none" stroke="{DIM}" stroke-width="1" stroke-dasharray="2 2"/>')
        for kind, pl, i, *alt in steps:
            marker(*pos(pl, i), kind, bool(alt))
        svg.add("</g>")

    def legend_item(x, y, draw, name, desc):
        draw(x + 10, y + 6)
        svg.text(x + 28, y + 10, name, 11, 600, anchor="start")
        svg.text(x + 28, y + 24, desc, 10.5, fill=DIM, anchor="start")

    def swatch(cx, cy):
        svg.rect(cx - 10, cy - 7, 20, 14, EXEC_FILL, None, 3)

    svg.rect(20, lg, 720, 100, WHITE, STORE, 6)
    items = [
        [(lambda x, y: marker(x, y, "S", False), "Split joint", "requests reach the owner of each slice"),
         (lambda x, y: marker(x, y, "V", False), "Validation joint, or in a node", "conflicts are checked"),
         (lambda x, y: marker(x, y, "R", False), "Replication joint", "copies leave for the replicas")],
        [(lambda x, y: strip(x, y - 7, 14), "Ordering", "the commit version is fixed"),
         (swatch, "Execution", "the transaction runs: no fixed place"),
         (lambda x, y: marker(x, y, "R", True), "Alternative", "Postgres's WAL, not MySQL's binlog")],
    ]
    for r, row in enumerate(items):
        for k, item in enumerate(row):
            legend_item(34 + 240 * k, lg + 14 + 42 * r, *item)

    for x, (t, sub) in zip(cols, DECIDERS):
        svg.text(x, hy, t, 12, 600, DIM, "start")
        svg.text(x, hy + 16, sub, 10.5, fill=DIM, anchor="start")
    for c in cols:
        for k in range(n_cols):
            svg.text(c + (k + 0.5) * cw, hy + 34, ["1st", "2nd", "3rd", "4th"][k], 10, fill=DIM)

    for r, (fam, *designs) in enumerate(rows):
        svg.add(f'<line x1="20" y1="{y0 + r * row_h}" x2="740" y2="{y0 + r * row_h}" stroke="{STORE}" stroke-width="1.5"/>')
        svg.text(20, y0 + r * row_h + 15, fam, 12, 600, FG, "start")
        y = y0 + r * row_h + head_h
        for k, pl in enumerate(PLACES):
            svg.text(cols[0] - 8, y + title_h + (k + 0.5) * rh + 3, pl, 8.5, fill=DIM, anchor="end")
        for design, x in zip(designs, cols):
            if design:
                panel(x, y, *design)
    return svg.render()


def space_time():
    # The commit path of one write. V is where conflicts are checked: inside the execute band for
    # lock-based designs, after it for commit-time checks. Lock-based designs fix the commit version
    # once their locks are held; DSQL, FoundationDB, and Calvin fix it before they validate.
    rows = [
        ("Shared memory, no split", None, None,
         ("Read replicas", [("V", N, 1), ("R", SQL, 2), ("R", BP, 2, True)], (0, 1), 1.5),
         ("cr-sqlite", [("R", SQL, 1)], (0, 0))),
        ("Shared nothing",
         ("Vitess, Citus", [("S", TOP, 0), ("V", TOP, 2), ("R", SQL, 3), ("R", BP, 3, True)], (1, 2), 2.5),
         ("Calvin", [("R", TOP, 1), ("S", TOP, 2), ("V", TOP, 3)], (3, 3), 0), None, None),
        ("Shared key-value store",
         ("CockroachDB, Spanner", [("S", SQL, 1), ("V", SQL, 2), ("R", SQL, 3)], (0, 3), (2, 2.5)),
         ("DSQL, FoundationDB", [("V", SQL, 1), ("R", SQL, 2), ("S", SQL, 3)], (0, 0), 0.5), None,
         ("Cassandra, Riak", [("S", SQL, 1), ("R", SQL, 2)], (0, 0))),
        ("Shared buffer pool",
         ("FaRM", [("S", AM, 1), ("V", AM, 2), ("R", AM, 3)], (0, 0), 2.5),
         ("NAM-DB", None, None), None, None),
        ("Shared disk",
         ("Aurora Multi-Master", [("S", BP, 1), ("V", BP, 2), ("R", BP, 3)], (0, 3), 2.5),
         ("Oracle RAC", [("V", AM, 1), ("S", BP, 2), ("R", BP, 3)], (0, 1), 1.5),
         ("Aurora, Neon", [("V", N, 1), ("S", BP, 2), ("R", BP, 3)], (0, 3), 1.5), None),
    ]
    return space_time_grid(
        rows, 4,
        "Every design placed in space and time. Each panel is one design, in four columns by who decides: "
        "owner-decider, separate-decider, single-decider, and no-decider. Its rows are places: in a node, above "
        "SQL, below SQL, below the access methods, below the buffer pool. Its columns are four steps in sequence. "
        "S is the split joint, V the validation joint, R the replication joint, and a green band marks when the "
        "transaction executes, which has no fixed place. A purple strip marks when the commit version is fixed, "
        "which has no fixed place either. Owner-deciders split first, then validate and replicate; they fix the "
        "version after they validate, and in CockroachDB and Spanner validation first narrows it. "
        "Separate-deciders decide first: Calvin orders before it executes, then validates as it runs; DSQL "
        "orders after it executes, then validates; Oracle RAC validates while it runs, then orders. "
        "Single-deciders validate in the one writer while it executes, then order. No-deciders never validate "
        "or order: Cassandra and "
        "Riak split and replicate below their query language, and cr-sqlite replicates with no split. Below "
        "the key-value store, the no-decider column is empty.",
        "Every design in space and time")


def badge(svg, cx, cy, n, dim=False):
    """A numbered step. Dim marks background work that no one waits for."""
    svg.add(f'<circle cx="{cx}" cy="{cy}" r="8" fill="{DIM if dim else FG}" fill-opacity="{0.55 if dim else 1}"/>')
    svg.text(cx, cy + 3.5, str(n), 9.5, 700, WHITE)


def step(svg, x, y, n, label, dim=False):
    badge(svg, x + 8, y - 4, n, dim)
    svg.text(x + 21, y, label, 10.5, fill=DIM if dim else FG, anchor="start")


def bracket(svg, x1, y1, x2, y2, color):
    """An open bracket from (x1, y1) to (x2, y2), its ticks pointing up or left at the ends."""
    if y1 == y2:
        d = f"M{x1} {y1 - 8}V{y1}H{x2}V{y2 - 8}"
    else:
        d = f"M{x1 - 8} {y1}H{x1}V{y2}H{x2 - 8}"
    svg.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>')


def joint(svg, x, y, head, color, detail, anchor="middle"):
    """A joint's label: its family, in the joint's colour, then what crosses it, dim, on the same line."""
    svg.add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="11" xml:space="preserve">'
            f'<tspan fill="{color}">{escape(head)}</tspan><tspan fill="{DIM}"> · {escape(detail)}</tspan></text>')


def card(svg, cx, y, w, h, title, sub=None, decides=False, fill=WHITE, stack=False):
    """A machine or fleet, centered on cx. A dark outline marks the decider; a stack marks many of them."""
    x = cx - w / 2
    if stack:
        for off in (8, 4):
            svg.rect(x + off, y + off, w, h, fill)
    svg.rect(x, y, w, h, fill, FG if decides else LINE, sw=2.25 if decides else 1.25)
    if sub:
        svg.text(cx, y + h / 2 - 2, title, 11.5, 600 if decides else 400)
        svg.text(cx, y + h / 2 + 13, sub, 10, fill=DIM)
    else:
        svg.text(cx, y + h / 2 + 4, title, 11.5, 600 if decides else 400)


def bar(svg, x, y, w, h, title, sub, steps, decides=False, stack=False):
    """A wide box for a layer that spans every shard: its title and steps read left to right."""
    if stack:
        for off in (8, 4):
            svg.rect(x + off, y + off, w, h)
    svg.rect(x, y, w, h, WHITE, FG if decides else LINE, sw=2.25 if decides else 1.25)
    svg.text(x + 14, y + 22, title, 13, 600, anchor="start")
    svg.text(x + 14, y + 39, sub, 10.5, fill=DIM, anchor="start")
    for sx, n, label, *dim in steps:
        step(svg, x + sx, y + 61, n, label, bool(dim))


# Each design figure draws machines, not layers: a box is a node or a fleet, the brackets are the split and
# replication joints, and numbered badges give the order of the steps.

def aurora():
    svg = Svg(820, 345,
              "Aurora's machines and the order of its steps. One writer, the decider, holds SQL, locks, and the "
              "buffer pool. It runs the transaction (step 1) and assigns LSNs (step 2). It sends each redo record "
              "to the storage segment that holds its page (step 3): storage splits one shared volume into 10 GB "
              "segments by page, and the transaction commits once 4 of the segment's 6 copies acknowledge (step 4). "
              "In the background, the same redo stream reaches the read replicas, which apply it to their cached "
              "pages once it is durable (step 5), and each storage copy builds pages from the redo (step 6). The "
              "writer and the replicas both fetch pages from storage on a miss.")
    svg.add(f'<defs><marker id="topo-grey" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" '
            f'markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="{LINE}"/></marker></defs>')
    svg.header("Aurora runs the transaction on one writer, then persists its redo in storage", [])
    svg.rect(40, 60, 290, 72, WHITE, FG, sw=2.25)
    svg.text(54, 82, "Writer / decider", 13, 600, anchor="start")
    svg.text(54, 99, "SQL, locks, buffer pool; exactly one", 10.5, fill=DIM, anchor="start")
    step(svg, 54, 121, 1, "run, take locks")
    step(svg, 180, 121, 2, "assign LSNs")
    card(svg, 600, 60, 210, 64, "Read replicas", "apply redo to cached pages only", stack=True)
    svg.add(f'<path d="M330 92H491" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="4 3" '
            f'marker-end="url(#topo-grey)"/>')
    step(svg, 340, 84, 5, "same redo, once durable", dim=True)

    svg.rect(40, 200, 600, 102, WHITE, STORE, 6, sw=1.5)
    svg.text(52, 295, "Storage service: one shared volume", 10.5, fill=DIM, anchor="start")
    segs = [170, 340, 510]
    for k, cx in enumerate(segs):
        seg(svg, 155 + 30 * k, 132, cx, 225, BLUE)
    seg(svg, 600, 132, 600, 200, BLUE, width=1.5)
    for k, cx in enumerate(segs):
        card(svg, cx, 225, 140, 44, f"segment {k + 1}", "redo and pages", fill=STORE, stack=True)
    step(svg, 345, 160, 3, "redo, to its page's segment")
    svg.text(366, 176, "pages back up on a miss", 10.5, fill=DIM, anchor="start")
    svg.text(608, 168, "pages on a miss", 10.5, fill=DIM, anchor="start")

    bracket(svg, 100, 312, 580, 312, BLUE)
    joint(svg, 340, 330, "split: shared disk", BLUE, "10 GB segments, by page")
    bracket(svg, 658, 225, 658, 277, ORANGE)
    svg.text(668, 222, "replicate: physical log", 11, fill=ORANGE, anchor="start")
    svg.text(668, 238, "redo; 6 copies, 3 AZs", 10.5, fill=DIM, anchor="start")
    step(svg, 668, 258, 4, "4 of 6 ack: commit")
    step(svg, 668, 280, 6, "build pages", dim=True)
    return svg.render()


def cockroachdb():
    svg = Svg(800, 350,
              "CockroachDB's machines and the order of its steps. A gateway, which can be any node, runs the SQL "
              "(step 1) and sends key-value reads and writes to the leaseholder of each key's range. Each "
              "leaseholder, the decider for its range, checks locks and writes intents (step 2), and Raft "
              "replicates each intent to the range's followers as it is written (step 3). The gateway fixes the "
              "commit timestamp (step 4), and the transaction commits once a majority of replicas acknowledge its "
              "record (step 5). In the background, intents become ordinary values (step 6).")
    svg.header("CockroachDB validates and replicates each write at its range while the transaction runs", [])
    bar(svg, 40, 60, 560, 72, "Gateway", "SQL on any node; coordinates the transaction; every node also holds ranges",
        [(14, 1, "run the SQL"), (160, 4, "fix the commit timestamp")])
    ranges = [(130, "keys a–h"), (320, "keys i–p"), (510, "keys q–z")]
    for cx, keys in ranges:
        seg(svg, cx, 132, cx, 180, BLUE)
        seg(svg, cx, 224, cx, 262, DIM, width=1.5)
        card(svg, cx, 180, 150, 44, "Leaseholder / decider", keys, decides=True)
        card(svg, cx, 262, 130, 38, "followers", fill=STORE, stack=True)
    step(svg, 142, 160, 2, "check locks, write intents")
    bracket(svg, 55, 322, 585, 322, BLUE)
    joint(svg, 320, 340, "split: shared key-value store", BLUE, "key-value reads and writes, by range")
    bracket(svg, 620, 180, 620, 308, ORANGE)
    svg.text(630, 192, "replicate: logical log", 11, fill=ORANGE, anchor="start")
    svg.text(630, 208, "Raft, 3 copies by default", 10.5, fill=DIM, anchor="start")
    step(svg, 630, 232, 3, "replicate each intent")
    step(svg, 630, 256, 5, "majority ack: commit")
    step(svg, 630, 280, 6, "resolve intents", dim=True)
    return svg.render()


def dsql():
    svg = Svg(800, 425,
              "DSQL's machines and the order of its steps. Stateless query processors run the transaction, reading "
              "rows straight from storage as of its start and buffering its writes (step 1), then pick a commit "
              "time (step 2). At commit, they send the write set to the adjudicators, the deciders, one per key "
              "range, which check whether another transaction wrote the same keys since the start (step 3). "
              "Appending to the journal, a log across AZs, is the commit (step 4). In the background, each storage "
              "replica applies the write sets (step 5).")
    svg.header("DSQL runs the transaction first, then validates it, then journals it", [])
    bar(svg, 40, 60, 560, 72, "Query processors", "SQL; many, stateless; no data cache",
        [(14, 1, "run, buffer writes"), (170, 2, "pick a commit time")], stack=True)
    cols = [(200, "keys a–m"), (440, "keys n–z")]
    for cx, keys in cols:
        seg(svg, cx, 132, cx, 180, BLUE)
        seg(svg, cx, 224, cx, 255, DIM, width=1.5)
        seg(svg, cx, 295, cx, 325, DIM, width=1.5)
        card(svg, cx, 180, 150, 44, "Adjudicator / decider", keys, decides=True)
        card(svg, cx, 325, 150, 44, "Storage", f"rows by timestamp, {keys}", fill=STORE, stack=True)
    step(svg, 212, 156, 3, "check keys since start")
    svg.text(233, 172, "write sets, at commit", 10.5, fill=DIM, anchor="start")
    svg.rect(100, 255, 440, 40, WHITE)
    svg.text(114, 280, "Journal", 13, 600, anchor="start")
    svg.text(176, 280, "the log, across AZs", 10.5, fill=DIM, anchor="start")
    step(svg, 360, 280, 4, "append: the commit")
    # Reads skip the adjudicators: this route is why DSQL stops at snapshot isolation.
    svg.add(f'<path d="M125 347H62V132" fill="none" stroke="{BLUE}" stroke-width="1.5"/>')
    svg.add(f'<text x="0" y="0" font-size="10.5" fill="{DIM}" text-anchor="middle" '
            f'transform="translate(54 240) rotate(-90)">row reads, as of the start</text>')
    bracket(svg, 125, 395, 515, 395, BLUE)
    joint(svg, 320, 413, "split: shared key-value store", BLUE, "adjudicators and storage, by key range")
    bracket(svg, 540, 325, 540, 377, ORANGE)
    svg.text(550, 337, "replicate: logical log", 11, fill=ORANGE, anchor="start")
    svg.text(550, 353, "write sets, from the journal", 10.5, fill=DIM, anchor="start")
    step(svg, 550, 375, 5, "each replica applies them", dim=True)
    return svg.render()


def calvin():
    svg = Svg(800, 380,
              "Calvin's machines and the order of its steps. The sequencer, the decider, batches transaction "
              "requests into 10 ms epochs (step 1) and replicates each batch, which is the commit (step 2). Every "
              "replica receives the same batches and splits them among its partitions. Each partition locks in log "
              "order (step 3), then runs the transaction, with reads crossing partitions (step 4).")
    svg.header("Calvin orders and persists a transaction before it runs", [])
    bar(svg, 40, 60, 600, 72, "Sequencer / decider", "the input log; 10 ms epochs",
        [(14, 1, "batch into an epoch"), (180, 2, "replicate the batch: commit")], decides=True)
    for r, x in enumerate([40, 360]):
        cx = x + 140
        seg(svg, cx, 132, cx, 180, ORANGE)
        svg.rect(x, 180, 280, 140, WHITE, STORE, 6, sw=1.5)
        svg.text(x + 12, 197, f"Replica {r + 1}", 10.5, 600, DIM, "start")
        for k, (dx, keys) in enumerate([(-72, "a–m"), (72, "n–z")]):
            seg(svg, cx, 180, cx + dx, 215, BLUE)
            card(svg, cx + dx, 215, 120, 50, f"partition {keys}", "scheduler to storage", fill=STORE)
        bracket(svg, x + 20, 285, x + 260, 285, BLUE)
        joint(svg, cx, 303, "split: shared nothing", BLUE, "partitions")
    bracket(svg, 40, 345, 640, 345, ORANGE)
    joint(svg, 340, 363, "replicate: command log", ORANGE, "transaction inputs; every replica runs every transaction")
    step(svg, 660, 222, 3, "lock in log order")
    step(svg, 660, 246, 4, "run the transaction")
    svg.text(681, 262, "reads cross partitions", 10.5, fill=DIM, anchor="start")
    return svg.render()

out = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
for name, fig in [("01b-three-choices", three_choices), ("02-two-sequences", two_sequences), ("03-joints-map", joints_map),
                  ("04-replication-paths", replication_paths), ("05b-split-families", split_families),
                  ("07-decision-tree", decision_tree),
                  ("09-aurora", aurora), ("10-cockroachdb", cockroachdb), ("11-dsql", dsql),
                  ("12-calvin", calvin), ("13-space-time", space_time)]:
    open(f"{out}/{name}.svg", "w").write(fig())
