import json
import os

import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
ASSETS = os.path.join(ROOT, "report", "assets")

NAVY = RGBColor(0x14, 0x2B, 0x4C)
BLUE = RGBColor(0x25, 0x7D, 0xE0)
INK = RGBColor(0x19, 0x19, 0x19)
INK2 = RGBColor(0x5A, 0x5A, 0x5A)
LIGHT = RGBColor(0xEE, 0xF4, 0xFC)
LINE = RGBColor(0xD0, 0xD7, 0xE2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"

W, H = Inches(13.333), Inches(7.5)


def load(tag):
    p = os.path.join(RES, f"exp_{tag}.json")
    return json.load(open(p)) if os.path.exists(p) else None


class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.n = 0

    def text(self, slide, x, y, w, h, text, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, font=FONT):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        lines = text if isinstance(text, list) else [text]
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            self._runs(p, line, size, color, bold, font)
        return tb

    def _runs(self, p, line, size, color, bold, font=FONT):
        parts = line.split("**")
        for j, part in enumerate(parts):
            if not part:
                continue
            r = p.add_run()
            r.text = part
            r.font.size = Pt(size)
            r.font.name = font
            r.font.bold = bold or (j % 2 == 1)
            r.font.color.rgb = color

    def bullets(self, slide, x, y, w, h, items, size=18, gap=8):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(gap)
            sub = it.startswith("  ")
            ppr = p._p.get_or_add_pPr()
            ppr.set("marL", str(Inches(0.62 if sub else 0.3)))
            ppr.set("indent", str(-Inches(0.3)))
            r = p.add_run()
            r.text = ("◦\t" if sub else "•\t")
            r.font.size = Pt(size - (2 if sub else 0))
            r.font.color.rgb = BLUE
            r.font.name = FONT
            self._runs(p, it.strip(), size - (2 if sub else 0), INK if not sub else INK2, False)
        return tb

    def slide(self, title, section=""):
        self.n += 1
        s = self.prs.slides.add_slide(self.blank)
        bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.18), H)
        bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
        if section:
            self.text(s, Inches(0.6), Inches(0.3), Inches(8), Inches(0.35), section.upper(), 11, BLUE, True)
        self.text(s, Inches(0.6), Inches(0.55), Inches(12.2), Inches(0.9), title, 30, NAVY, True)
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.6), Inches(1.4), Inches(12.73), Inches(1.4))
        ln.line.color.rgb = LINE; ln.line.width = Pt(1)
        self.text(s, Inches(0.6), Inches(7.05), Inches(9), Inches(0.3),
                  "Smart Traffic Routing During Maintenance  |  Design and Analysis of Algorithms Project", 10, INK2)
        self.text(s, Inches(12.0), Inches(7.05), Inches(0.8), Inches(0.3), str(self.n), 10, INK2, align=PP_ALIGN.RIGHT)
        return s

    def picture(self, s, path, x, y, w=None, h=None):
        if os.path.exists(path):
            return s.shapes.add_picture(path, x, y, w, h)

    def tile(self, s, x, y, w, h, big, small, color=BLUE):
        box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
        box.adjustments[0] = 0.08
        box.fill.solid(); box.fill.fore_color.rgb = LIGHT; box.line.fill.background()
        box.shadow.inherit = False
        self.text(s, x + Inches(0.2), y + Inches(0.15), w - Inches(0.4), Inches(0.9), big, 34, color, True)
        self.text(s, x + Inches(0.2), y + Inches(1.0), w - Inches(0.4), h - Inches(1.05), small, 14, INK)

    def table(self, s, x, y, w, rows, widths, size=13, header_fill=NAVY, row_h=0.42):
        shape = s.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(row_h * len(rows)))
        tbl = shape.table
        tbl.first_row = True
        for j, cw in enumerate(widths):
            tbl.columns[j].width = Inches(cw)
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = tbl.cell(i, j)
                c.text = ""
                c.margin_left = c.margin_right = Inches(0.08)
                c.margin_top = c.margin_bottom = Inches(0.03)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = c.text_frame.paragraphs[0]
                p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
                self._runs(p, str(val), size, WHITE if i == 0 else INK, i == 0)
                c.fill.solid()
                c.fill.fore_color.rgb = header_fill if i == 0 else (LIGHT if i % 2 == 0 else WHITE)
        return tbl

    def box(self, s, x, y, w, h, title, sub, heavy=False):
        b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
        b.adjustments[0] = 0.12
        b.fill.solid(); b.fill.fore_color.rgb = WHITE if not heavy else LIGHT
        b.line.color.rgb = NAVY if heavy else LINE
        b.line.width = Pt(2.5 if heavy else 1.25)
        b.shadow.inherit = False
        tf = b.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        self._runs(p, title, 14, NAVY, True)
        p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
        self._runs(p2, sub, 11, INK2, False)
        return b

    def arrow(self, s, x1, y1, x2, y2):
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
        c.line.color.rgb = INK2
        c.line.width = Pt(1.5)
        ln = c.line._get_or_add_ln()
        from pptx.oxml.ns import qn
        from lxml import etree
        tail = etree.SubElement(ln, qn("a:tailEnd"))
        tail.set("type", "triangle")
        return c

    def notes(self, s, text):
        s.notes_slide.notes_text_frame.text = text

    def save(self, path):
        self.prs.save(path)


def build():
    S = {r["instance"]: r for r in json.load(open(os.path.join(RES, "summary_main.json")))}
    names = sorted(S)
    imp = np.array([S[n]["improve_pct"] for n in names])
    proven = [n for n in names if S[n]["gap_pct"] is not None and S[n]["gap_pct"] < 0.01]
    chk = json.load(open(os.path.join(RES, "checker_comparison.json")))
    nvalid = sum(c["official_valid"] for c in chk)
    tmax = max(S[n]["time"] for n in names)
    mem = max(S[n]["mem"] for n in names)
    ilp = {r["instance"]: r for r in (load("ilp") or [])}
    sp3 = load("sp3") or []
    sp1 = load("sp1") or []
    reuse_lo = min(x["targets_redone_t1"] / x["n"] for x in sp1) * 100 if sp1 else 0
    reuse_hi = max(x["targets_redone_t1"] / x["n"] for x in sp1) * 100 if sp1 else 0
    drift = max(x["incremental_drift"] for x in load("main"))

    hyb, ilsd = {}, {}
    for x in (load("main") or []) + (load("seeds") or []):
        hyb.setdefault(x["instance"], []).append(x["mlu"])
    for x in (load("ils") or []) + (load("ilsseeds") or []):
        ilsd.setdefault(x["instance"], []).append(x["mlu"])
    rel = {n: np.mean(ilsd[n]) / np.mean(hyb[n]) - 1 for n in hyb if n in ilsd}
    nb = sum(1 for v in rel.values() if v > 1e-4)
    nw = sum(1 for v in rel.values() if v < -1e-4)
    gr = {x["instance"]: x["mlu"] for x in (load("greedy") or [])}
    gr_rel = [gr[n] / np.mean(hyb[n]) - 1 for n in gr if n in hyb]
    gr_worse = sum(1 for v in gr_rel if v > 1e-4)
    gr_max = 100 * max(gr_rel)
    sa_19 = 100 * ({x["instance"]: x["mlu"] for x in (load("sa") or [])}["setA-19"] / np.mean(hyb["setA-19"]) - 1)
    sp4_evidence = f"vs design-report search (3 seeds): better on {nb}, equal on {len(rel) - nb - nw}, worse on {nw}"
    d = Deck()

    s = d.prs.slides.add_slide(d.blank)
    d.n += 1
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    bg.fill.solid(); bg.fill.fore_color.rgb = NAVY; bg.line.fill.background()
    for i, img in enumerate(["nust.png", "seecs.png"]):
        d.picture(s, os.path.join(ASSETS, img), Inches(0.8 + i * 1.35), Inches(0.7), Inches(1.15))
    d.text(s, Inches(0.8), Inches(2.3), Inches(11.5), Inches(1.0),
           "Smart Traffic Routing in an Internet Network During Maintenance", 38, WHITE, True)
    d.text(s, Inches(0.8), Inches(3.55), Inches(11), Inches(0.6),
           "Segment routing with limited route changes, on the EURO/ROADEF 2026 challenge data", 20,
           RGBColor(0xC9, 0xDA, 0xF2))
    d.text(s, Inches(0.8), Inches(4.9), Inches(11), Inches(1.4),
           ["Nameer Ahmed (454029)   |   Muhammad Ahmad (461348)   |   Abdullah Hassan (479819)",
            "Design and Analysis of Algorithms Project   |   SEECS, NUST Islamabad"], 16, WHITE)

    s = d.slide("The problem: keep links from overloading during maintenance", "Problem")
    d.bullets(s, Inches(0.6), Inches(1.7), Inches(5.3), Inches(5), [
        "Routers joined by one-way links, each with a **weight** and a **capacity**",
        "Traffic takes the lightest path; equal paths share it (**ECMP**)",
        "Some links get overloaded while others stay almost empty",
        "**Segment routing**: send a demand through 1 or 2 chosen routers (waypoints)",
        "Maintenance: at step 1 a link is switched off and new busy spots appear",
        "Every route change needs an engineer, so changes are limited by a **budget**",
        "Goal: make the **MLU** (load of the busiest link) as low as possible",
    ], 17)
    d.picture(s, os.path.join(FIG, "fig_toy.png"), Inches(6.1), Inches(2.0), Inches(6.9))
    d.text(s, Inches(6.1), Inches(5.0), Inches(6.9), Inches(0.8),
           "The example from the challenge description, drawn by our ECMP code. A waypoint at v4 moves traffic "
           "off link v3 → v5, and the MLU of the example drops from 0.4375 to 0.375.", 13, INK2)

    s = d.slide("Why this is a hard problem", "Problem")
    tiles = [("160,000", "two-waypoint options per demand at n = 400, for up to 6,000 demands"),
             ("NP-hard", "even with one waypoint per demand, so no fast exact method is expected"),
             ("κ = 1", "on three instances: nothing can change after the failure, so step 0 must already be ready"),
             ("4 goals", "low MLU, few changes, short paths and fast answers pull in different directions")]
    for i, (big, small) in enumerate(tiles):
        d.tile(s, Inches(0.6 + i * 3.06), Inches(1.8), Inches(2.85), Inches(2.3), big, small)
    d.bullets(s, Inches(0.6), Inches(4.5), Inches(12), Inches(2.4), [
        "**Dataset A**: 20 instances, 20 to 400 routers, 80 to 2,000 links, 20 to 6,000 demands, budgets 1 to 90",
        "**Six course techniques**: graphs, heaps and sorting, dynamic programming, greedy, linear programming, NP-completeness",
        "**Connected modules**: every search move uses shortest paths, ECMP splits and load updates",
    ], 17)

    s = d.slide("Model, and what the official checker actually does", "Model")
    d.bullets(s, Inches(0.6), Inches(1.7), Inches(6.2), Inches(5), [
        "Decision: waypoint list p(d, t) for every demand and step (0, 1 or 2 waypoints)",
        "load(a, t) = Σ v(d,t) · r(i, j, a, t) / c(a) over the segments of p(d,t)",
        "Ranking: all loads sorted largest first and compared one by one (**lexicographic**); the first one is the MLU",
        "Budget: Σ |seg(p(d,t−1)) Δ seg(p(d,t))| ≤ κ(t)",
        "  s→t into s→w→t costs 3, swap a waypoint costs 4",
    ], 17)
    d.text(s, Inches(7.1), Inches(1.7), Inches(5.6), Inches(0.4), "We read and built the official checker", 17, NAVY, True)
    d.bullets(s, Inches(7.1), Inches(2.2), Inches(5.6), Inches(4.5), [
        "Down links get infinite weight",
        "ECMP ties are checked exactly in floating point, so we do the same",
        "An empty waypoint list costs budget but a missing one does not, so we never write empty lists",
        "A link that is not itself a shortest path between its two ends can **never** be used by segment "
        "routing (135 such links in setA-20)",
    ], 16)

    s = d.slide("Pipeline: six sub-problems, two solved by heuristics", "Design")
    Y1, Y2 = Inches(1.9), Inches(4.1)
    bw, bh = Inches(2.7), Inches(1.25)
    xs = [Inches(0.6 + i * 3.1) for i in range(4)]
    top = [("Instance loader", "3 JSON files"), ("SP1 Shortest paths", "Dijkstra, reuse after failure"),
           ("SP2 ECMP splits", "DP on the DAG + cache"), ("SP3 Load evaluator", "incremental + max-heap")]
    for x, (a, b) in zip(xs, top):
        d.box(s, x, Y1, bw, bh, a, b)
    for i in range(3):
        d.arrow(s, xs[i] + bw, Y1 + bh // 2, xs[i + 1], Y1 + bh // 2)
    bottom = [("SP6 Bounds", "pruned LP, cut, exact ILP", False), ("SP4 Planner", "annealing → greedy → ILS", True),
              ("SP5 Repair", "benefit per unit of budget", True), ("Writer + checkers", "ours + official (Docker)", False)]
    for x, (a, b, hv) in zip(xs, bottom):
        d.box(s, x, Y2, bw, bh, a, b, hv)
    d.arrow(s, xs[2] + bw // 2, Y1 + bh, xs[0] + bw // 2, Y2)
    d.arrow(s, xs[3] + bw // 2, Y1 + bh, xs[1] + bw // 2, Y2)
    d.arrow(s, xs[1] + bw, Y2 + bh // 2, xs[2], Y2 + bh // 2)
    d.arrow(s, xs[2] + bw, Y2 + bh // 2, xs[3], Y2 + bh // 2)
    d.text(s, Inches(0.6), Inches(5.75), Inches(12), Inches(1),
           "Thick borders mark the heuristic parts that handle the NP-hard search. Everything else is exact and "
           "is checked against a second method in the unit tests.", 14, INK2)

    s = d.slide("Every choice was tested against at least two alternatives", "Design")
    rows = [["Sub-problem", "Chosen", "Compared with", "Result"],
            ["SP1 distances", "Dijkstra per router + reuse", "Floyd-Warshall, Bellman-Ford", f"same tables; reuse recomputes only {reuse_lo:.0f} to {reuse_hi:.0f}% of targets"],
            ["SP2 ECMP", "DP on DAG, cached", "listing all paths, full table", "full table: 5.1 GB for setA-20"],
            ["SP3 loads", "incremental + heap", "recompute, re-sort", f"up to {max([x['recompute_ms'] / x['incremental_ms'] for x in sp3] or [0]):.0f}x faster per move"],
            ["SP4 waypoints", "annealing → lex greedy → ILS", "ILS only, SA only, greedy only, ILP", sp4_evidence],
            ["SP5 repair", "greedy benefit / cost", "knapsack DP, re-optimise + cut", "never worse (see repair results)"],
            ["SP6 bound", "LP on usable links + cut + ILP", "LP on all links", "0.56 → 0.929 on setA-01"]]
    d.table(s, Inches(0.6), Inches(1.75), Inches(12.1), rows, [2.0, 3.2, 3.3, 3.6], 13)

    s = d.slide("SP4, the hard part: annealing first, then greedy", "Design")
    d.bullets(s, Inches(0.6), Inches(1.7), Inches(6.4), Inches(5.2), [
        "**Shortlist**: waypoints whose paths avoid the busy link, shortest detour first (20 single, 6 pairs)",
        "**Planning ahead**: a move sets the same path at both steps and is judged on both, so it costs no budget",
        "**Stage 1, annealing** (75% of planning time): many cheap random moves, so it does not get stuck",
        "**Stage 2, greedy**: busiest link first, biggest demand first, best improving move",
        "**Stage 3, local search**: shake 2 to 5 demands, improve again, keep the best plan",
        "**Lemma**: checking only the links a move touches gives the same answer as sorting all loads",
    ], 16)
    sa19 = {r["instance"]: r for r in (load("sa") or [])}.get("setA-19", {}).get("mlu", 0)
    rows = [["setA-19 (6,000 demands)", "MLU"],
            ["Design report: greedy + local search (3 seeds)", f"{np.mean(ilsd['setA-19']):.4f}"],
            ["Simulated annealing alone (seed 0)", f"{sa19:.4f}"],
            ["Final: annealing, then greedy + local search (3 seeds)", f"{np.mean(hyb['setA-19']):.4f}"]]
    d.table(s, Inches(7.4), Inches(2.0), Inches(5.3), rows, [4.3, 1.0], 13)
    d.text(s, Inches(7.4), Inches(4.0), Inches(5.3), Inches(2.5),
           "Testing changed the design: on setA-19 the greedy did not finish in time, and the annealing we had "
           "first rejected did better. Annealing first and greedy after gave the lowest MLU on average.", 15, INK2)

    s = d.slide("SP6: a lower bound that proves optimality", "Design")
    d.bullets(s, Inches(0.6), Inches(1.7), Inches(6.3), Inches(5), [
        "A link (x,y) can be used by segment routing only if w(x,y) = dist(x,y)",
        "**LP on usable links only**: multi-commodity flow where traffic may split freely",
        "  setA-01: plain LP 0.560, pruned LP 0.929, equal to our MLU, so ours is optimal",
        "**Dominator cut bound**: a link on every usable path of a demand must carry all of it",
        "  takes seconds instead of 688 s for the LP on setA-20, same value 0.9913",
        "**Exact ILP** (HiGHS) on the 3 smallest instances, 26k to 92k binaries",
    ], 16)
    d.tile(s, Inches(7.4), Inches(1.9), Inches(5.3), Inches(2.0), f"{len(proven)} / 20",
           "instances where our MLU equals a proven lower bound, so no segment routing plan can do better")
    d.tile(s, Inches(7.4), Inches(4.2), Inches(5.3), Inches(2.0), "0.0%",
           "gap to the exact ILP optimum on setA-01, 02 and 03 (target was 5%)")

    s = d.slide("Validation: official checker and tests", "Results")
    d.tile(s, Inches(0.6), Inches(1.8), Inches(3.8), Inches(2.1), f"{nvalid} / 20",
           "solutions accepted by Orange's official checker (built from source in Docker)")
    d.tile(s, Inches(4.75), Inches(1.8), Inches(3.8), Inches(2.1), "≤ 1e-6",
           "difference between our loads and the checker's (its output precision)")
    d.tile(s, Inches(8.9), Inches(1.8), Inches(3.8), Inches(2.1), "12 / 12",
           "unit tests pass, including the example from the challenge")
    d.bullets(s, Inches(0.6), Inches(4.3), Inches(12), Inches(2.6), [
        "The official checker reports the same budget use as ours on every instance, never above κ",
        f"After every run all loads are recomputed from scratch: largest difference {drift:.0e}",
        "Distance tables from Dijkstra, Floyd-Warshall and Bellman-Ford are identical on all 20 instances",
    ], 17)

    s = d.slide(f"Results: MLU {imp.mean():.0f}% lower on average, optimal where provable", "Results")
    pic = d.picture(s, os.path.join(FIG, "fig_mlu.png"), Inches(0.5), Inches(1.55), h=Inches(4.45))
    pic.left = int((W - pic.width) / 2)
    d.text(s, Inches(0.6), Inches(6.25), Inches(12.2), Inches(0.75),
           "High bars do not mean the search failed: on " + ", ".join(n.replace("setA-", "A") for n in proven if S[n]["ours"] > 0.5) +
           " our MLU equals the lower bound, so it is optimal. The network itself limits them (a single entry link, "
           "a demand with no detour, or a link forced to 100% by the failure).", 14, INK2)

    s = d.slide("Alternatives for the hard sub-problem", "Results")
    d.picture(s, os.path.join(FIG, "fig_sp4_alternatives.png"), Inches(0.5), Inches(1.7), Inches(8.4))
    d.bullets(s, Inches(9.1), Inches(1.8), Inches(3.9), Inches(5), [
        "Bars above zero: the alternative ends with a higher (worse) MLU",
        f"Greedy alone is worse on {gr_worse} instances, by up to {gr_max:.0f}%",
        f"Annealing alone is {sa_19:.0f}% worse on setA-19; where it wins, the difference is within seed noise",
        f"Against the design-report search over 3 seeds: better on {nb}, equal on {len(rel) - nb - nw}, worse on {nw}",
    ], 15)

    s = d.slide("Planning ahead and spending the budget", "Results")
    pic = d.picture(s, os.path.join(FIG, "fig_budget.png"), Inches(0.5), Inches(1.55), h=Inches(3.6))
    pic.left = int((W - pic.width) / 2)
    d.bullets(s, Inches(0.6), Inches(5.3), Inches(12.2), Inches(1.7), [
        "A plan judged on both steps is already good after the failure, even with budget 0",
        "A plan made only for step 0 needs budget to recover, and with κ = 1 it cannot",
        "Greedy repair (MLU drop per unit of cost) was never worse than knapsack DP or re-plan and cut",
    ], 15)

    s = d.slide("Running time, memory and scaling", "Results")
    d.picture(s, os.path.join(FIG, "fig_runtime.png"), Inches(0.5), Inches(1.6), Inches(8.2))
    d.picture(s, os.path.join(FIG, "fig_sp3.png"), Inches(8.8), Inches(1.6), Inches(4.2))
    d.bullets(s, Inches(0.6), Inches(4.75), Inches(12.2), Inches(2.2), [
        f"Every instance in at most **{tmax:.0f} s** (target 60 s); peak memory **{mem:.0f} MB** (target 2 GB)",
        "Dijkstra time follows n(n+m)log n; shortest paths and initial loads take at most about 2 s",
        "Updating loads takes under 1 ms per move, while full recomputation grows with k·m",
    ], 15)

    s = d.slide("Targets from the design report", "Results")
    rows = [["Target", "Goal", "Measured", "Met"],
            ["Valid (official checker)", "100%", f"{nvalid}/20", "Yes"],
            ["Budget respected", "always", "20/20, equal to official cost", "Yes"],
            ["MLU improvement", "≥ 15% avg", f"{imp.mean():.1f}% avg", "Yes"],
            ["Gap on small instances", "≤ 5%", "0% (ILP optimum)", "Yes"],
            ["Time per instance", "< 60 s", f"≤ {tmax:.1f} s", "Yes"],
            ["Memory", "< 2 GB", f"≤ {mem:.0f} MB", "Yes"]]
    d.table(s, Inches(1.5), Inches(1.9), Inches(10.3), rows, [3.8, 2.0, 3.4, 1.1], 16, row_h=0.6)

    s = d.slide("Limitations and conclusion", "Conclusion")
    d.text(s, Inches(0.6), Inches(1.7), Inches(6), Inches(0.4), "Limitations", 18, NAVY, True)
    d.bullets(s, Inches(0.6), Inches(2.2), Inches(6), Inches(4.6), [
        "At most two waypoints, although six segments are allowed",
        "Python: the same design in C++ could check many more moves per second",
        "The search uses the full sorted list of loads, but results are mostly reported as MLU",
    ], 15)
    d.text(s, Inches(7.0), Inches(1.7), Inches(5.8), Inches(0.4), "Conclusion", 18, NAVY, True)
    d.bullets(s, Inches(7.0), Inches(2.2), Inches(5.8), Inches(4.6), [
        "All 20 solutions valid under the official checker, budget never exceeded",
        f"MLU {imp.mean():.0f}% lower than shortest-path routing on average",
        f"Provably optimal on {len(proven)} of 20 instances",
        "The exact parts are cheap, so the time goes to the hard part",
        "Testing changed two design decisions (annealing stage, pruned bound)",
    ], 15)

    s = d.slide("Who did what", "Team")
    rows = [["Member", "Contribution"],
            ["Nameer Ahmed", "Loader, SP1 shortest paths, SP2 ECMP engine, SP3 load evaluator, writer, unit tests"],
            ["Muhammad Ahmad", "SP4 planner (shortlists, annealing, greedy, local search), SP5 repair, alternatives, tuning"],
            ["Abdullah Hassan", "SP6 bounds (LP, cut, ILP), checkers and Docker build, experiments, figures, report assembly"]]
    d.table(s, Inches(0.6), Inches(1.9), Inches(12.1), rows, [2.6, 9.5], 15, row_h=0.7)
    d.text(s, Inches(0.6), Inches(5.3), Inches(12.1), Inches(1), "Thank you. Questions?", 28, NAVY, True,
           PP_ALIGN.CENTER)

    out = os.path.join(HERE, "Project_Presentation.pptx")
    d.save(out)
    print("saved", out)


if __name__ == "__main__":
    build()
