import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
MAGENTA, GREEN, VIOLET = "#ee7fac", "#008a17", "#6a4ce2"
SERIES = [BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight", "lines.linewidth": 2,
})


def load(tag):
    p = os.path.join(RES, f"exp_{tag}.json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def short(name):
    return name.replace("setA-", "A")


def bars(ax, labels, series, names, colors, width=0.8):
    k = len(series)
    w = width / k
    x = np.arange(len(labels))
    for i, (vals, nm, c) in enumerate(zip(series, names, colors)):
        ax.bar(x - width / 2 + w * (i + 0.5), vals, w * 0.88, color=c, label=nm, linewidth=0)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=0)
    return x


def merge_extra_lp():
    """Folds LP bounds computed separately with a longer time limit (experiments/extra_lp.py) into exp_bounds.json."""
    p = os.path.join(RES, "exp_bounds.json")
    if not os.path.exists(p):
        return
    rows = json.load(open(p))
    changed = False
    for r in rows:
        f = os.path.join(RES, f"lp_extra_{r['instance']}.json")
        if os.path.exists(f):
            x = json.load(open(f))
            if all(v is not None for v in x["lp"]) and r.get("lp") != x["lp"]:
                r["lp"], r["lp_s"], r["lp_long_run"] = x["lp"], x["lp_s"], True
                changed = True
    if changed:
        with open(p, "w") as fh:
            json.dump(rows, fh, indent=1)


def lower_bounds():
    b = load("bounds")
    out = {}
    if not b:
        return out
    for r in b:
        vals = [max(c, l if l is not None else 0) for c, l in zip(r["cut"], r["lp"])]
        out[r["instance"]] = max(vals)
    ilp = load("ilp")
    if ilp:
        for r in ilp:
            if r.get("dual_bound") is not None:
                out[r["instance"]] = max(out.get(r["instance"], 0), r["dual_bound"])
    for r in load("exact") or []:
        ex = r["exact"]
        best = ex["mlu"] if ex["optimal"] else ex["bound"]
        if best is not None:
            out[r["instance"]] = max(out.get(r["instance"], 0), best)
    return out


def fig_mlu(main, lb):
    names = [r["instance"] for r in main]
    ours = [r["mlu"] for r in main]
    spr = [r["mlu_spr"] for r in main]
    bound = [lb.get(n, np.nan) for n in names]
    fig, ax = plt.subplots(figsize=(9, 3.4))
    bars(ax, [short(n) for n in names], [spr, ours, bound],
         ["Shortest paths only (ECMP)", "Our plan", "Lower bound (LP / cut / ILP / exact)"], ["#b9b9b9", BLUE, ORANGE])
    ax.set_ylabel("MLU, worst time step")
    ax.set_ylim(0, 1.08)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    fig.savefig(os.path.join(FIG, "fig_mlu.png"))
    plt.close(fig)


def fig_runtime(main):
    names = [r["instance"] for r in main]
    parts = [("t_paths", "SP1 shortest paths"), ("t_init", "SP2/SP3 initial loads"), ("t_plan", "SP4 planning"),
             ("t_repair", "SP5 repair"), ("t_polish", "Budget-free polish")]
    fig, ax = plt.subplots(figsize=(9, 3.2))
    x = np.arange(len(names))
    bottom = np.zeros(len(names))
    for (key, label), c in zip(parts, SERIES):
        v = np.array([r[key] for r in main])
        ax.bar(x, v, 0.7, bottom=bottom, color=c, label=label, edgecolor="white", linewidth=1)
        bottom += v
    ax.axhline(60, color=INK2, linestyle="--", linewidth=1)
    ax.text(len(names) - 0.5, 61, "60 s target", ha="right", va="bottom", color=INK2)
    ax.set_xticks(x)
    ax.set_xticklabels([short(n) for n in names])
    ax.set_ylabel("Wall time (s)")
    ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(0.5, 1.15))
    fig.savefig(os.path.join(FIG, "fig_runtime.png"))
    plt.close(fig)


def seed_means():
    """Mean MLU over seeds 0, 1, 2 for the final design and for the design-report search."""
    out = {}
    for tag0, tagx, key in (("main", "seeds", "hybrid"), ("ils", "ilsseeds", "ils")):
        rows = (load(tag0) or []) + (load(tagx) or [])
        d = {}
        for r in rows:
            d.setdefault(r["instance"], []).append(r["mlu"])
        out[key] = d
    return out


def fig_sp4(main, alts):
    sm = seed_means()
    base = {n: float(np.mean(v)) for n, v in sm["hybrid"].items()}
    names = [r["instance"] for r in main]
    fig, ax = plt.subplots(figsize=(9, 3.2))
    series, labels = [], []
    ils = {n: float(np.mean(v)) for n, v in sm["ils"].items()}
    if ils:
        series.append([100 * (ils[n] / base[n] - 1) for n in names])
        labels.append("Greedy + local search (design report), mean of 3 seeds")
    for tag, label in alts:
        rows = load(tag)
        if not rows:
            continue
        m = {r["instance"]: r["mlu"] for r in rows}
        series.append([100 * (m[n] / base[n] - 1) if n in m else np.nan for n in names])
        labels.append(label)
    bars(ax, [short(n) for n in names], series, labels, SERIES[1:1 + len(series)])
    ax.axhline(0, color=INK, linewidth=0.8)
    ax.set_ylabel("MLU vs final design (%)\nabove 0 = worse")
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.25), fontsize=8)
    fig.savefig(os.path.join(FIG, "fig_sp4_alternatives.png"))
    plt.close(fig)


def fig_budget(rows):
    insts = sorted({r["instance"] for r in rows})
    fig, axes = plt.subplots(1, len(insts), figsize=(10, 2.8), sharey=False)
    fig.subplots_adjust(wspace=0.42)
    for ax, n in zip(np.atleast_1d(axes), insts):
        for mode, c, lab in [("robust", BLUE, "Planned for both steps"), ("myopic", ORANGE, "Planned for step 0 only")]:
            rr = sorted([r for r in rows if r["instance"] == n and r["mode"] == mode], key=lambda r: r["budget"])
            ax.plot([r["budget"] for r in rr], [r["mlu"] for r in rr], color=c, marker="o", markersize=4, label=lab)
        ax.set_title(n, fontsize=9, color=INK)
        ax.set_xlabel("Budget at step 1")
        ax.set_xticks([0, 50, 100, 150])
    np.atleast_1d(axes)[0].set_ylabel("MLU, worst step")
    np.atleast_1d(axes)[0].legend(loc="upper center", bbox_to_anchor=(2.45, 1.32), ncol=2)
    fig.savefig(os.path.join(FIG, "fig_budget.png"))
    plt.close(fig)


def fig_timelimit(rows):
    insts = sorted({r["instance"] for r in rows})
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    for n, c in zip(insts, SERIES):
        rr = sorted([r for r in rows if r["instance"] == n], key=lambda r: float(r["label"][1:]))
        xs = [float(r["label"][1:]) for r in rr]
        ys = [r["mlu"] for r in rr]
        ax.plot(xs, ys, color=c, marker="o", markersize=4)
        ax.text(xs[-1] + 2, ys[-1], n, color=INK, va="center", fontsize=8)
    ax.set_xlabel("Search time limit (s)")
    ax.set_ylabel("MLU, worst step")
    ax.set_xlim(0, 110)
    fig.savefig(os.path.join(FIG, "fig_timelimit.png"))
    plt.close(fig)


def fig_sp1(rows):
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    ops = np.array([r["ops_dijkstra"] for r in rows])
    for key, label, c in [("dijkstra_s", "Dijkstra from every router (Python)", BLUE),
                          ("bellman_ford_s", "Bellman-Ford from every router (Python)", ORANGE),
                          ("floyd_numpy_s", "Floyd-Warshall (vectorised NumPy)", AQUA)]:
        ax.scatter([r["n"] for r in rows], [r[key] for r in rows], s=22, color=c, label=label, edgecolor="white", linewidth=0.6)
    ax.set_yscale("log")
    ax.set_xlabel("Routers n")
    ax.set_ylabel("Time for one all-pairs table (s)")
    ax.legend(loc="lower right", fontsize=7.5)
    fig.savefig(os.path.join(FIG, "fig_sp1.png"))
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    t = np.array([r["dijkstra_s"] for r in rows])
    coef = float((ops @ t) / (ops @ ops))
    pred = coef * ops
    r2 = 1 - ((t - pred) ** 2).sum() / ((t - t.mean()) ** 2).sum()
    ax.scatter(ops / 1e6, t, s=22, color=BLUE, edgecolor="white", linewidth=0.6)
    xs = np.linspace(0, ops.max(), 50)
    ax.plot(xs / 1e6, coef * xs, color=INK2, linewidth=1.2, linestyle="--")
    ax.text(0.03, 0.92, f"fit t = c * n(n+m)log2 n,  R^2 = {r2:.3f}", transform=ax.transAxes, color=INK)
    ax.set_xlabel("n(n+m)log2 n  (millions)")
    ax.set_ylabel("Measured Dijkstra time (s)")
    fig.savefig(os.path.join(FIG, "fig_sp1_fit.png"))
    plt.close(fig)
    return r2, coef


def fig_sp3(rows):
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    x = [r["k"] * r["m"] for r in rows]
    for key, label, c in [("incremental_ms", "Incremental update + heap", BLUE),
                          ("recompute_ms", "Recompute every load", ORANGE)]:
        ax.scatter(x, [r[key] for r in rows], s=22, color=c, label=label, edgecolor="white", linewidth=0.6)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("demands x links")
    ax.set_ylabel("Time per applied change (ms)")
    ax.legend(loc="upper left")
    fig.savefig(os.path.join(FIG, "fig_sp3.png"))
    plt.close(fig)


def fig_repair(rows):
    insts = sorted({r["instance"] for r in rows})
    methods = [("none", "No repair", "#b9b9b9"), ("greedy", "Greedy by benefit per cost", BLUE),
               ("knapsack", "Knapsack DP", ORANGE), ("truncate", "Re-optimise and cut down", AQUA)]
    fig, ax = plt.subplots(figsize=(9, 3.2))
    series = []
    for m, _, _ in methods:
        d = {r["instance"]: r["mlu_t1"] for r in rows if r["method"] == m}
        series.append([d[n] for n in insts])
    bars(ax, [short(n) for n in insts], series, [m[1] for m in methods], [m[2] for m in methods])
    ax.set_ylabel("MLU at time step 1")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.15))
    fig.savefig(os.path.join(FIG, "fig_repair.png"))
    plt.close(fig)


def fig_profile(name):
    a = os.path.join(RES, "solutions", f"{name}-sorted.npy")
    b = os.path.join(RES, "solutions", f"{name}-sorted_spr.npy")
    if not (os.path.exists(a) and os.path.exists(b)):
        return
    ours, spr = np.load(a), np.load(b)
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    ax.plot(np.arange(1, len(spr) + 1), spr, color="#9a9a9a", label="Shortest paths only")
    ax.plot(np.arange(1, len(ours) + 1), ours, color=BLUE, label="Our plan")
    ax.set_xscale("log")
    ax.set_xlabel("Rank of (link, time step) by load")
    ax.set_ylabel("Link utilisation")
    ax.set_title(f"{name}: all loads sorted, largest first", fontsize=9, color=INK)
    ax.legend()
    fig.savefig(os.path.join(FIG, f"fig_profile_{name}.png"))
    plt.close(fig)


def summary(main, lb):
    rows = []
    for r in main:
        n = r["instance"]
        bound = lb.get(n)
        gap = (r["mlu"] / bound - 1) * 100 if bound else None
        rows.append({"instance": n, "n": r["routers"], "m": r["links"], "k": r["demands"], "budget": r["budget"][0],
                     "spr": r["mlu_spr"], "ours": r["mlu"], "t0": r["mlu_per_t"][0], "t1": r["mlu_per_t"][1],
                     "improve_pct": (1 - r["mlu"] / r["mlu_spr"]) * 100, "bound": bound, "gap_pct": gap,
                     "used": r["budget_used"][0], "time": r["time"], "mem": r["peak_mb"],
                     "wp": r["waypoint_demands"], "wp2": r["two_wp_demands"], "valid": r["py_check_valid"]})
    with open(os.path.join(RES, "summary_main.json"), "w") as f:
        json.dump(rows, f, indent=1)
    with open(os.path.join(RES, "summary_main.csv"), "w") as f:
        keys = list(rows[0])
        f.write(",".join(keys) + "\n")
        for r in rows:
            f.write(",".join("" if r[k] is None else (f"{r[k]:.6f}" if isinstance(r[k], float) else str(r[k])) for k in keys) + "\n")
    return rows


def main():
    os.makedirs(FIG, exist_ok=True)
    merge_extra_lp()
    main_rows = load("main")
    lb = lower_bounds()
    extra = {}
    if main_rows:
        main_rows.sort(key=lambda r: r["instance"])
        fig_mlu(main_rows, lb)
        fig_runtime(main_rows)
        fig_sp4(main_rows, [("sa", "Simulated annealing alone (seed 0)"), ("greedy", "Greedy only (seed 0)"),
                            ("first", "Final design with first improvement (seed 0)")])
        summary(main_rows, lb)
        for n in ["setA-13", "setA-16"]:
            fig_profile(n)
    if load("budget"):
        fig_budget(load("budget"))
    if load("timelimit"):
        fig_timelimit(load("timelimit"))
    if load("sp1"):
        extra["sp1_r2"], extra["sp1_coef"] = fig_sp1(load("sp1"))
    if load("sp3"):
        fig_sp3(load("sp3"))
    if load("repair"):
        fig_repair(load("repair"))
    with open(os.path.join(RES, "summary_extra.json"), "w") as f:
        json.dump(extra, f, indent=1)
    print("figures in", FIG)


if __name__ == "__main__":
    main()
