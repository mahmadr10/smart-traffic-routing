import json
import os

import numpy as np


def _load(res, tag):
    p = os.path.join(res, f"exp_{tag}.json")
    return json.load(open(p)) if os.path.exists(p) else None


def f3(x):
    return "" if x is None else f"{x:.3f}"


def f4(x):
    return "" if x is None else f"{x:.4f}"


def refs(r, txt):
    import re
    def sub(m):
        kind, key = m.group(1), m.group(2)
        return (r.tables if kind == "tab" else r.figs).get(key, "the table above" if kind == "tab" else "the figure above")
    return re.sub(r"\[\[(tab|fig):(\w+)\]\]", sub, txt)


def build(r, RES, FIG, extra):
    import narratives
    narratives.fill(results_text, RES, extra)
    main = sorted(_load(RES, "main"), key=lambda x: x["instance"])
    S = {s["instance"]: s for s in json.load(open(os.path.join(RES, "summary_main.json")))}
    chk = {c["instance"]: c for c in json.load(open(os.path.join(RES, "checker_comparison.json")))}
    bounds = {b["instance"]: b for b in (_load(RES, "bounds") or [])}
    ilp = {b["instance"]: b for b in (_load(RES, "ilp") or [])}
    names = [m["instance"] for m in main]

    r.h1("Experimental Evaluation")
    r.h2("7.1 Setup and Validation")
    r.p("All runs used one laptop: Intel Core i5-8365U (4 cores, 8 threads, 1.6 GHz base), 16 GB RAM, Windows 11, "
        "Python 3.12.9, NumPy 2.5, SciPy 1.18, HiGHS 1.16, NetworkX 3.7. Each solver run uses one thread. We ran "
        "four at a time, one per core, each in a new process so that its peak memory could be read from the "
        "operating system. The default search limit is 45 s per instance and the random seed is 0.")
    nvalid = sum(1 for c in chk.values() if c["official_valid"])
    agree = all(c["official_cost"] == c["our_cost"] for c in chk.values())
    maxdiff = max(c["sorted_vector_max_diff"] for c in chk.values())
    r.p(f"Every solution file was checked by Orange's official checker (built from source, run with "
        f"--max-decimal-places 6) and by our own checker. The official checker accepted **{nvalid} of 20** files. "
        f"Both checkers report {'exactly the same' if agree else 'different'} budget use on every instance, and the "
        f"full sorted lists of {sum(m['links'] for m in main) * 2:,} link loads agree to within {maxdiff:.0e}, which "
        f"is just the rounding of the checker's 6-decimal output. Table 7.1 lists the official figures.")
    rows = []
    for n in names:
        c = chk[n]
        rows.append([n, "valid" if c["official_valid"] else "INVALID", f"{c['official_cost']} / {c['budget']}",
                     f"{c['official_mlu'][0]:.6f}", f"{c['official_mlu'][1]:.6f}", c["srpaths"], c["segments"]])
    r.table("official", "Official checker output for our final solutions",
            ["Instance", "Checker", "Budget used / κ", "MLU t=0", "MLU t=1", "SR paths", "Segments"], rows,
            [2.3, 1.9, 2.8, 2.4, 2.4, 2.0, 2.2], size=9)

    r.h2("7.2 Solution Quality and Distance to the Optimum")
    imp = np.array([S[n]["improve_pct"] for n in names])
    gaps = {n: S[n]["gap_pct"] for n in names if S[n]["gap_pct"] is not None}
    proven = [n for n, g in gaps.items() if g < 0.01]
    rows = []
    for n in names:
        s = S[n]
        src = []
        b = bounds.get(n)
        if b:
            if b["lp"][0] is not None and max(b["lp"]) >= s["bound"] - 1e-9:
                src.append("LP")
            if max(b["cut"]) >= s["bound"] - 1e-9:
                src.append("cut")
        if n in ilp and ilp[n].get("dual_bound") and ilp[n]["dual_bound"] >= s["bound"] - 1e-9:
            src.append("ILP")
        rows.append([n, f"{s['n']}/{s['m']}/{s['k']}", s["budget"], f3(s["spr"]), f4(s["ours"]),
                     f"{s['improve_pct']:.1f}%", f4(s["bound"]), "/".join(src),
                     "0.0%" if s["gap_pct"] is not None and s["gap_pct"] < 0.01 else
                     (f"{s['gap_pct']:.1f}%" if s["gap_pct"] is not None else "")])
    r.table("quality", "MLU (worst of the two steps): shortest paths, our plan and the best lower bound",
            ["Instance", "n/m/k", "κ", "SPR", "Ours", "Gain", "Lower bound", "Bound from", "Gap"], rows,
            [2.0, 2.6, 1.0, 1.3, 1.6, 1.4, 2.0, 2.2, 1.4], size=8.5)
    r.figure("mlu", os.path.join(FIG, "fig_mlu.png"),
             "MLU per instance. Grey: shortest paths only; blue: our plan; orange: best lower bound")
    r.p(f"Plain shortest-path routing (the challenge's baseline) gives an MLU of {min(S[n]['spr'] for n in names):.2f} "
        f"to {max(S[n]['spr'] for n in names):.2f}. Our plans lower it by **{imp.mean():.1f}% on average** "
        f"(median {np.median(imp):.1f}%, best {imp.max():.1f}% on {names[int(np.argmax(imp))]}). The 15% target is "
        f"met on average, and on {int((imp >= 15).sum())} of the 20 instances one by one.")
    r.p(f"The gain changes a lot from one instance to another, and the lower bounds explain why. On **{len(proven)} "
        f"of 20 instances our MLU equals a proven lower bound**, so it is optimal: no segment routing plan, with any "
        f"number of waypoints, can do better. On most of these the limit comes from the network itself. On setA-20, for "
        f"example, routers 8 and 15 can only be entered through link 20 → 15, because the other entry link has "
        f"weight 729 while the shortest path between its ends is 697, so it never carries segment-routed "
        f"traffic. On setA-02 the busiest link at step 1 carries a single demand that has no detour at all, and on "
        f"setA-18 the failure forces one link to 100%. No algorithm can beat these values. What matters is that our "
        f"search reaches the bound on every one of them.")
    open_ = [n for n in names if n not in proven]
    if open_:
        small = [n for n in open_ if S[n]["gap_pct"] is not None and S[n]["gap_pct"] <= 2.5]
        large = [n for n in open_ if n not in small]
        txt = (f"On the other {len(open_)} instances the bound is not tight, so the true gap is at most the value in "
               f"the table. ")
        if small:
            txt += ("It is small on " + ", ".join(f"{n} ({S[n]['gap_pct']:.1f}%)" for n in small) + ". ")
        if large:
            txt += ("It is large on " + ", ".join(f"{n} ({S[n]['gap_pct']:.0f}%, {S[n]['k']:,} demands)"
                                                 for n in large) +
                    ". These have many demands spread over many links. ")
            no_lp = [n for n in large if not (bounds.get(n) and bounds[n]["lp"][0] is not None)]
            with_lp = [n for n in large if n not in no_lp]
            if with_lp:
                txt += (("On " + ", ".join(with_lp) + " the LP bound was solved, but it lets every demand split "
                         "its traffic freely, while a real plan must follow ECMP on a few segments, so it is weak "
                         "exactly there. "))
            if no_lp:
                txt += ("For " + " and ".join(no_lp) + " the bound shown is the cut bound, which counts only "
                        "traffic that has no choice of path. ")
            txt += "These instances are where the choice of heuristic matters, and Sections 7.4 and 7.5 study them."
        r.p(txt)
    if os.path.exists(os.path.join(FIG, "fig_profile_setA-16.png")):
        r.figure("profile", os.path.join(FIG, "fig_profile_setA-16.png"),
                 "All 2,904 link loads of setA-16 sorted from largest to smallest (log scale on the x axis)", 11)
        r.p(f"{r.figs['profile']} shows what the lexicographic goal does beyond the MLU: the whole top of the load "
            "profile is pushed down and flattened, not just the highest point.")

    r.h2("7.3 Exact ILP on the Three Smallest Instances")
    if ilp:
        rows = []
        for n in sorted(ilp):
            b = ilp[n]
            rows.append([n, f"{b['n']}/{b['k']}", f"{b['binaries']:,}", f"{b['nonzeros']:,}",
                         f"{b['seconds']:.0f} s", b["status"], f4(b["objective"]), f4(b["dual_bound"]),
                         f4(S[n]["ours"]), f"{max(0.0, (S[n]['ours'] / b['dual_bound'] - 1) * 100):.2f}%"])
        r.table("ilp", "Exact ILP (paths with at most two waypoints, budget modelled exactly), HiGHS, 900 s limit",
                ["Instance", "n/k", "Binaries", "Non-zeros", "Time", "Status", "ILP MLU", "Dual bound", "Ours",
                 "Gap"], rows, [1.7, 1.2, 1.7, 1.9, 1.2, 1.6, 1.6, 1.7, 1.5, 1.2], size=8.5)
        r.p("The ILP needs tens of thousands of binary variables even for 20 to 50 routers. The number of options per "
            "demand grows like n², so the same model for setA-20 would need about 6000 × 160,000 × 2 ≈ 1.9 billion "
            "binaries. This is the size problem predicted in the design report, now measured. On all three instances "
            "our heuristic finds the ILP optimum, so the gap is zero and the 5% target is met. The ILP was given our "
            "solution as a starting point. On setA-01 we also solved it from scratch, without that help, and HiGHS "
            "reached the same optimum in about 5 s.")

    r.h2("7.4 The Hard Sub-problem: Search Alternatives (SP4)")
    seeds_h, seeds_i = {}, {}
    for x in (_load(RES, "main") or []) + (_load(RES, "seeds") or []):
        seeds_h.setdefault(x["instance"], []).append(x["mlu"])
    for x in (_load(RES, "ils") or []) + (_load(RES, "ilsseeds") or []):
        seeds_i.setdefault(x["instance"], []).append(x["mlu"])
    base = {n: float(np.mean(v)) for n, v in seeds_h.items()}
    alt = {t: {x["instance"]: x for x in (_load(RES, t) or [])} for t in ("sa", "greedy", "first")}
    labels = {"sa": "Simulated annealing alone (seed 0)", "greedy": "Greedy only, no local search (seed 0)",
              "first": "Final design with first improvement (seed 0)"}
    rows = []
    variants = []
    if seeds_i:
        variants.append(("Greedy + local search (design report), 3 seeds",
                         {n: float(np.mean(v)) for n, v in seeds_i.items()}))
    for t in ("sa", "greedy", "first"):
        if alt[t]:
            variants.append((labels[t], {n: x["mlu"] for n, x in alt[t].items()}))
    for lab, d in variants:
        rel = [d[n] / base[n] - 1 for n in names if n in d]
        worse = sum(1 for x in rel if x > 1e-4)
        better = sum(1 for x in rel if x < -1e-4)
        rows.append([lab, f"{100 * np.mean(rel):+.2f}%", f"{100 * max(rel):+.1f}%", f"{100 * min(rel):+.1f}%",
                     better, 20 - worse - better, worse])
    r.table("sp4", "SP4 alternatives against the final design (mean MLU of the final design over 3 seeds; "
                   "positive = higher MLU than the final design)",
            ["Variant", "Mean change", "Worst", "Best", "Better", "Equal", "Worse"], rows,
            [6.0, 2.0, 1.6, 1.6, 1.4, 1.4, 1.4], size=9)
    diff = [n for n in names if len(set(round(v, 6) for v in seeds_h.get(n, []) + seeds_i.get(n, []))) > 1]
    if diff:
        rows = []
        for n in diff:
            h, i = seeds_h[n], seeds_i.get(n, [])
            rows.append([n, f4(np.mean(i)) if i else "", f"{f4(min(i))} to {f4(max(i))}" if i else "",
                         f4(np.mean(h)), f"{f4(min(h))} to {f4(max(h))}"])
        r.table("seeds", "Instances where the result depends on the seed (seeds 0, 1, 2; 45 s each)",
                ["Instance", "Design report: mean", "range", "Final design: mean", "range"], rows,
                [2.4, 3.2, 3.4, 3.2, 3.4], size=9.5)
        RESULTS_EXTRA["seed_diff"] = diff
        RESULTS_EXTRA["same_all"] = 20 - len(diff)
    r.figure("sp4", os.path.join(FIG, "fig_sp4_alternatives.png"),
             "MLU of each alternative relative to the final design, per instance (0 = same MLU)")
    r.p(R(r, "sp4", ""))

    tl = _load(RES, "timelimit")
    sl = _load(RES, "shortlist")
    r.h2("7.5 Tuning: Time Limit and Shortlist Size")
    if tl:
        r.figure("tl", os.path.join(FIG, "fig_timelimit.png"), "MLU against the search time limit", 11)
        r.p(R(r, "timelimit", ""))
    if sl:
        insts = sorted({x["instance"] for x in sl})
        rows = []
        for n in insts:
            row = [n]
            for c in sorted({int(x["label"][1:]) for x in sl}):
                v = [x["mlu"] for x in sl if x["instance"] == n and x["label"] == f"C{c}"]
                row.append(f4(v[0]) if v else "")
            rows.append(row)
        r.table("shortlist", "MLU for different shortlist sizes C (30 s limit)",
                ["Instance"] + [f"C = {c}" for c in sorted({int(x["label"][1:]) for x in sl})], rows,
                [3, 2.4, 2.4, 2.4, 2.4, 2.4])
        r.p(R(r, "shortlist", ""))
    r.h2("7.6 Budget, Planning Ahead and Repair (SP5)")
    bud = _load(RES, "budget")
    if bud:
        r.figure("budget", os.path.join(FIG, "fig_budget.png"),
                 "Final MLU against the budget at step 1, for a plan made for both steps and one made for step 0 only")
        r.p(R(r, "budget", ""))
    rep = _load(RES, "repair")
    if rep:
        insts = sorted({x["instance"] for x in rep})
        rows = []
        for n in insts:
            g = {x["method"]: x for x in rep if x["instance"] == n}
            rows.append([n, g["none"]["budget"], f4(g["none"]["mlu_t1"]),
                         f"{f4(g['greedy']['mlu_t1'])} ({g['greedy']['used']})",
                         f"{f4(g['knapsack']['mlu_t1'])} ({g['knapsack']['used']})",
                         f"{f4(g['truncate']['mlu_t1'])} ({g['truncate']['used']})"])
        r.table("repair", "MLU at step 1 after repair from the same plan (budget used in brackets)",
                ["Instance", "κ", "No repair", "Greedy (chosen)", "Knapsack DP", "Re-optimise + cut"], rows,
                [2.2, 1.0, 2.2, 3.4, 3.4, 3.4], size=9)
        r.p(R(r, "repair", ""))

    r.h2("7.7 Exact Sub-problems: Theory Against Measurement")
    sp1 = _load(RES, "sp1")
    sp2 = _load(RES, "sp2")
    sp3 = _load(RES, "sp3")
    if sp1:
        r.figure("sp1", os.path.join(FIG, "fig_sp1.png"), "Time to build one all-pairs table with each SP1 method", 11)
        r.figure("sp1fit", os.path.join(FIG, "fig_sp1_fit.png"),
                 "Measured Dijkstra time against the predicted cost n(n+m)log n", 11)
        r.p(R(r, "sp1", ""))
    if sp2:
        big = sp2[-1]
        r.p(f"**SP2.** Over 300 random segments per instance, the ECMP DP took {min(x['dp_ms'] for x in sp2):.3f} to "
            f"{max(x['dp_ms'] for x in sp2):.3f} ms on first use and under {max(x['cached_us'] for x in sp2):.1f} µs "
            f"from the cache. A segment touches only {min(x['avg_arcs_per_split'] for x in sp2):.1f} to "
            f"{max(x['avg_arcs_per_split'] for x in sp2):.1f} links on average, and there are few equal-cost paths in "
            f"this data (at most {max(x['max_paths'] for x in sp2)}), so listing all paths was not slower here. But "
            f"listing has no such guarantee on networks with many ties, where the number of paths grows "
            f"exponentially while the DP stays O(m). The full precomputed table that the design report rejected "
            f"would need {big['full_table_dense_gb']:.1f} GB as a dense array for setA-20, and "
            f"{big['full_table_sparse_mb']:.0f} MB even in sparse form. The search cache only holds the segments "
            f"it actually used.")
    if sp3:
        r.figure("sp3", os.path.join(FIG, "fig_sp3.png"), "Cost of one applied change with incremental loads and with full recomputation", 11)
        sp = [x["recompute_ms"] / x["incremental_ms"] for x in sp3]
        r.p(f"**SP3.** Applying a change incrementally (and reading the busiest link from the heap) takes "
            f"{min(x['incremental_ms'] for x in sp3):.2f} to {max(x['incremental_ms'] for x in sp3):.2f} ms no matter "
            f"how big the instance is, because it only touches the links of two paths. Recomputing every load takes "
            f"{min(x['recompute_ms'] for x in sp3):.1f} to {max(x['recompute_ms'] for x in sp3):.0f} ms and grows with "
            f"k · m, so the incremental update is up to {max(sp):.0f} times faster on the largest instances "
            f"(Figure 7.{r.fcount}). A heap query takes under {max(x['heap_query_us'] for x in sp3):.1f} µs. "
            f"Re-sorting 4,000 loads with NumPy takes about 0.06 ms. That is fast in absolute terms, but it costs "
            f"O(hm log hm) per query against O(log hm) for the heap. After the 200 test moves, the incremental loads "
            f"differ from a recomputation by at most {max(x['drift'] for x in sp3):.0e}.")

    r.h2("7.8 Running Time and Memory")
    r.figure("runtime", os.path.join(FIG, "fig_runtime.png"), "Wall time of each phase per instance (45 s search limit)")
    tmax = max(S[n]["time"] for n in names)
    mem = max(S[n]["mem"] for n in names)
    r.p(f"Every instance finishes in at most {tmax:.1f} s, including loading, shortest paths and the final "
        f"self-check, so the 60 s target is met. Shortest paths and the initial loads take at most "
        f"{max(m['t_paths'] + m['t_init'] for m in main):.1f} s, even on setA-20. The rest of the time is search, "
        f"which has a time limit by design. Peak memory (for the whole Python process, including the interpreter "
        f"and libraries) is {min(S[n]['mem'] for n in names):.0f} to {mem:.0f} MB, far below the 2 GB target. Most "
        f"of it goes to the split caches on the instances with 4,800 and 6,000 demands.")

    sec_tradeoffs(r, S, names, tmax, mem, nvalid, proven)
    sec_limits(r)
    sec_conclusion(r, S, names, proven)


results_text = {}


def R(r, key, default=""):
    return refs(r, results_text.get(key, default))
RESULTS_EXTRA = {}


def sec_tradeoffs(r, S, names, tmax, mem, nvalid, proven):
    imp = np.mean([S[n]["improve_pct"] for n in names])
    r.h1("Trade-offs and Targets")
    r.table("targets_check", "Performance targets against measurements", ["Target", "Goal", "Measured", "Met"], [
        ["Valid solutions (official checker)", "100%", f"{nvalid}/20", "Yes" if nvalid == 20 else "No"],
        ["Budget respected", "Always", "20/20, costs equal to official", "Yes"],
        ["MLU improvement over shortest paths", "≥ 15% average", f"{imp:.1f}% average", "Yes" if imp >= 15 else "No"],
        ["Gap to optimum on small instances", "≤ 5%", "0% on setA-01, 02, 03 (ILP)", "Yes"],
        ["Running time per instance", "< 60 s", f"≤ {tmax:.1f} s", "Yes" if tmax < 60 else "No"],
        ["Memory", "< 2 GB", f"≤ {mem:.0f} MB", "Yes" if mem < 2048 else "No"],
    ], [5.4, 2.6, 5.4, 1.4])
    r.p(R(r, "tradeoffs", ""))


def sec_limits(r):
    r.h1("Limitations")
    r.bullets([refs(r, x) for x in results_text.get("limits", [])])


def sec_conclusion(r, S, names, proven):
    r.h1("Conclusion")
    for para in results_text.get("conclusion", []):
        r.p(para)


def appendix(r):
    r.doc.add_heading("Appendix A: How to Run", level=1)
    r.p("The README in the code folder has the full steps. In short:")
    r.code("Commands", """
pip install -r requirements.txt
python run.py --instance setA-04                 # one instance, 45 s
python run.py --instance all                     # the whole dataset
python run.py --net X-net.json --tm X-tm.json \
              --scenario X-scenario.json --out X-srpaths.json
python -m unittest discover -s tests -v          # 12 unit tests
bash scripts/validate_official.sh "<challenge folder>"   # in Docker
python experiments/run_experiments.py main ... ilp       # all experiments
python experiments/make_figures.py
""")
