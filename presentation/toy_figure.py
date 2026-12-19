import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_core import toy  # noqa: E402
from srte.ecmp import SplitEngine  # noqa: E402

POS = {0: (1.0, 3.0), 1: (3.0, 3.0), 2: (0.0, 1.5), 3: (5.0, 1.8), 4: (2.6, 1.6), 5: (3.6, 0.0), 6: (1.4, 0.2)}
BLUE, INK, GREY = "#257de0", "#191919", "#c8c8c8"


def panel(ax, inst, eng, wps, title):
    s, t = 0, 5
    flow = {}
    nodes = (s,) + wps + (t,)
    for i in range(len(nodes) - 1):
        arcs, frac = eng.split(0, nodes[i], nodes[i + 1])
        for a, f in zip(arcs.tolist(), frac.tolist()):
            flow[a] = flow.get(a, 0) + f
    drawn = set()
    for a in range(inst.m):
        x, y = int(inst.tail[a]), int(inst.head[a])
        if (y, x) in drawn or (x, y) in drawn:
            continue
        drawn.add((x, y))
        ax.plot([POS[x][0], POS[y][0]], [POS[x][1], POS[y][1]], color=GREY, linewidth=1.2, zorder=1)
    for a, f in flow.items():
        x, y = int(inst.tail[a]), int(inst.head[a])
        arr = FancyArrowPatch(POS[x], POS[y], arrowstyle="-|>", mutation_scale=14, color=BLUE,
                              linewidth=1 + 4 * f, shrinkA=13, shrinkB=13, zorder=2)
        ax.add_patch(arr)
        mx, my = (POS[x][0] + POS[y][0]) / 2, (POS[x][1] + POS[y][1]) / 2
        label = {1.0: "1", 0.5: "1/2", 0.25: "1/4", 0.75: "3/4"}.get(round(f, 2), f"{f:.2f}")
        ax.text(mx, my + 0.18, label, color=INK, fontsize=9, ha="center", zorder=4,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"))
    for v, (x, y) in POS.items():
        hl = v in (s, t) or v in wps
        ax.scatter([x], [y], s=430, color="white" if not hl else BLUE, edgecolor=BLUE, linewidth=1.6, zorder=3)
        ax.text(x, y, f"v{v}", ha="center", va="center", fontsize=9, color="white" if hl else INK, zorder=5)
    ax.set_title(title, fontsize=11, color=INK)
    ax.set_xlim(-0.6, 5.6)
    ax.set_ylim(-0.6, 3.6)
    ax.axis("off")


def main(out):
    inst = toy()
    eng = SplitEngine(inst)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), dpi=200)
    panel(axes[0], inst, eng, (), "Shortest paths with ECMP: v0 → v5")
    panel(axes[1], inst, eng, (4,), "One waypoint: v0 → v4 → v5")
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results", "figures", "fig_toy.png"))
