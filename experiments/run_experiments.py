import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from srte import solution  # noqa: E402
from srte.annealing import simulated_annealing  # noqa: E402
from srte.alternatives import recompute_all_mlu, resort_mlu, repair_knapsack, repair_truncate  # noqa: E402
from srte.bounds import cut_bound, ilp_exact, lp_bound, volume_bound  # noqa: E402
from srte.ecmp import SplitEngine  # noqa: E402
from srte.exact import colgen_bound, critical_link_search  # noqa: E402
from srte.instance import Instance, find_dataset  # noqa: E402
from srte.loads import LoadState  # noqa: E402
from srte.planner import Planner  # noqa: E402
from srte.shortest_paths import all_distances, bellman_ford_to, floyd_warshall  # noqa: E402
from srte.solve import solve  # noqa: E402

DATA = find_dataset()
OUT = os.path.join(ROOT, "results")
NAMES = [f"setA-{i:02d}" for i in range(1, 21)]


def load(name):
    return Instance.load(os.path.join(DATA, name))


def peak_mb():
    import psutil
    mi = psutil.Process().memory_info()
    return getattr(mi, "peak_wset", mi.rss) / 2**20


def clean(stats):
    out = {}
    for k, v in stats.items():
        if isinstance(v, np.ndarray):
            continue
        if k == "log":
            v = [list(map(lambda x: x if not isinstance(x, (np.floating,)) else float(x), e)) for e in v]
        out[k] = v
    return out


def job_solve(args):
    name, label, kw, save = args
    inst = load(name)
    st, stats = solve(inst, **kw)
    rec = {"instance": name, "label": label, **inst.summary(), **clean(stats)}
    if save:
        os.makedirs(os.path.join(OUT, "solutions"), exist_ok=True)
        f = os.path.join(OUT, "solutions", name + "-srpaths.json")
        solution.write(inst, st.paths, f)
        chk = solution.check(inst, f, engine=st.eng)
        rec["py_check_valid"] = chk["valid"]
        rec["py_check_mlu"] = chk["mlu"]
        rec["py_check_cost"] = chk["total_cost"]
        np.save(os.path.join(OUT, "solutions", name + "-sorted.npy"), st.sorted_loads())
        np.save(os.path.join(OUT, "solutions", name + "-sorted_spr.npy"), stats["sorted_spr"])
    rec["peak_mb"] = peak_mb()
    return rec


def plan_only(inst, seconds, seed=0, myopic=False):
    eng = SplitEngine(inst)
    st = LoadState(inst, eng)
    pl = Planner(st, seed=seed)
    now = time.perf_counter()
    if myopic:
        simulated_annealing(pl, now + 0.75 * seconds, times=[0])
        pl.improve([0], [True] * inst.k, now + 0.875 * seconds)
        pl.local_search([0], [True] * inst.k, now + seconds)
        for d in range(inst.k):
            if st.paths[1][d] != st.paths[0][d]:
                st.set_path(d, {1: st.paths[0][d]})
    else:
        simulated_annealing(pl, now + 0.75 * seconds)
        pl.robust_plan(now + 0.875 * seconds, now + seconds)
    return eng, [list(p) for p in st.paths]


def job_repair(args):
    name, seconds = args
    inst = load(name)
    eng, paths = plan_only(inst, seconds)
    out = []
    for method in ["none", "greedy", "knapsack", "truncate"]:
        st = LoadState(inst, eng, paths)
        pl = Planner(st)
        t0 = time.perf_counter()
        used = 0
        if method == "greedy":
            _, used = pl.repair(1, time.perf_counter() + 60)
        elif method == "knapsack":
            _, used = repair_knapsack(pl, 1, time.perf_counter() + 60)
        elif method == "truncate":
            _, used = repair_truncate(pl, 1, time.perf_counter() + 60)
        out.append({"instance": name, "method": method, "budget": inst.budget[1], "used": used,
                    "mlu_t1": st.mlu(1), "mlu": st.mlu(), "seconds": time.perf_counter() - t0,
                    "evals": pl.evals})
    return out


def job_budget(args):
    name, seconds, budgets = args
    inst = load(name)
    out = []
    for mode in ["robust", "myopic"]:
        eng, paths = plan_only(inst, seconds, myopic=(mode == "myopic"))
        for b in budgets:
            ib = inst.with_budget(b)
            st = LoadState(ib, eng, paths)
            pl = Planner(st)
            _, used = pl.repair(1, time.perf_counter() + 60) if b >= 3 else (None, 0)
            out.append({"instance": name, "mode": mode, "budget": b, "used": used,
                        "mlu_t0": st.mlu(0), "mlu_t1": st.mlu(1), "mlu": st.mlu()})
    return out


def _best_time(fn, reps):
    best, out = None, None
    for _ in range(reps):
        t0 = time.perf_counter()
        out = fn()
        dt = time.perf_counter() - t0
        best = dt if best is None else min(best, dt)
    return best, out


def job_sp1(name, reps=5):
    """Timings are the minimum over repeated runs, which removes warm-up and scheduler noise."""
    inst = load(name)
    rec = {"instance": name, "n": inst.n, "m": inst.m}
    rec["dijkstra_s"], (D0, _) = _best_time(lambda: all_distances(inst, 0), reps)
    rec["dijkstra_incremental_t1_s"], (D1, redone) = _best_time(lambda: all_distances(inst, 1, D0), reps)
    rec["targets_redone_t1"] = redone
    rec["dijkstra_full_t1_s"], (D1f, _) = _best_time(lambda: all_distances(inst, 1), reps)
    rec["incremental_matches_full"] = bool(np.array_equal(D1, D1f))
    rec["floyd_numpy_s"], F = _best_time(lambda: floyd_warshall(inst, 0), reps)
    rec["floyd_matches"] = bool(np.allclose(F, D0, rtol=1e-12))
    rec["bellman_ford_s"], B = _best_time(
        lambda: np.column_stack([bellman_ford_to(inst, 0, v) for v in range(inst.n)]), 2)
    rec["bellman_matches"] = bool(np.allclose(B, D0, rtol=1e-12))
    n, m = inst.n, inst.m
    rec["ops_dijkstra"] = n * (n + m) * np.log2(n)
    rec["ops_floyd"] = float(n) ** 3
    rec["ops_bellman"] = float(n) * n * m
    return rec


def count_paths(eng, t, u, v):
    inst = eng.inst
    D = eng.D[t]
    indptr, dag = eng.fg[t].dag(v)
    order = sorted([x for x in range(inst.n) if np.isfinite(D[x, v])], key=lambda x: D[x, v])
    cnt = {v: 1}
    for x in order:
        if x == v:
            continue
        cnt[x] = sum(cnt.get(int(inst.head[a]), 0) for a in dag[indptr[x]:indptr[x + 1]])
    return cnt.get(u, 0)


def enumerate_split(eng, t, u, v, limit=200000):
    inst = eng.inst
    indptr, dag = eng.fg[t].dag(v)
    arcs_count = {}
    stack = [(u, [])]
    paths = 0
    while stack:
        x, acc = stack.pop()
        if x == v:
            paths += 1
            for a in acc:
                arcs_count[a] = arcs_count.get(a, 0) + 1
            if paths > limit:
                return None, paths
            continue
        for a in dag[indptr[x]:indptr[x + 1]]:
            stack.append((int(inst.head[a]), acc + [a]))
    return arcs_count, paths


def job_sp2(name, samples=300):
    inst = load(name)
    eng = SplitEngine(inst)
    rng = random.Random(1)
    pairs = [(rng.randrange(inst.n), rng.randrange(inst.n)) for _ in range(samples)]
    pairs = [(u, v) for u, v in pairs if u != v]
    t0 = time.perf_counter()
    nnz = []
    for u, v in pairs:
        r = eng.split(0, u, v)
        nnz.append(len(r[0]))
    dp_s = time.perf_counter() - t0
    counts = [count_paths(eng, 0, u, v) for u, v in pairs]
    t0 = time.perf_counter()
    for u, v in pairs:
        enumerate_split(eng, 0, u, v)
    en_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    for u, v in pairs:
        eng.split(0, u, v)
    hit_s = time.perf_counter() - t0
    n = inst.n
    return {"instance": name, "n": n, "m": inst.m, "pairs": len(pairs), "dp_ms": 1000 * dp_s / len(pairs),
            "cached_us": 1e6 * hit_s / len(pairs), "enum_ms": 1000 * en_s / len(pairs),
            "avg_paths": float(np.mean(counts)), "max_paths": int(max(counts)),
            "avg_arcs_per_split": float(np.mean(nnz)),
            "full_table_dense_gb": n * n * inst.m * 8 / 1e9 * inst.h,
            "full_table_sparse_mb": n * n * float(np.mean(nnz)) * 12 / 1e6 * inst.h}


def job_sp3(name, moves=200):
    inst = load(name)
    eng = SplitEngine(inst)
    st = LoadState(inst, eng)
    pl = Planner(st)
    rng = random.Random(2)
    cand = []
    for _ in range(moves * 3):
        t, a = rng.choice(st.top(20))
        users = pl.ordered_users(t, a)
        if not users:
            continue
        d = rng.choice(users)
        mv = pl.moves_for(d, t, a, st.paths[0][d])
        if mv:
            cand.append((d, rng.choice(mv)))
        if len(cand) >= moves:
            break
    t0 = time.perf_counter()
    for d, wps in cand:
        st.set_path(d, {0: wps, 1: wps})
        st.busiest()
    inc = (time.perf_counter() - t0) / len(cand)
    reps = min(len(cand), 10)
    t0 = time.perf_counter()
    for _ in range(reps):
        recompute_all_mlu(st)
    full = (time.perf_counter() - t0) / reps
    t0 = time.perf_counter()
    for _ in range(len(cand)):
        resort_mlu(st)
    srt = (time.perf_counter() - t0) / len(cand)
    t0 = time.perf_counter()
    for _ in range(len(cand)):
        st.busiest()
    heap_q = (time.perf_counter() - t0) / len(cand)
    drift = float(np.abs(st.recompute() - st.util).max())
    return {"instance": name, "n": inst.n, "m": inst.m, "k": inst.k, "moves": len(cand),
            "incremental_ms": 1000 * inc, "recompute_ms": 1000 * full, "resort_ms": 1000 * srt,
            "heap_query_us": 1e6 * heap_q, "drift": drift}


def job_bounds(args):
    name, lp_limit, lp_max_vars = args
    inst = load(name)
    eng = SplitEngine(inst)
    rec = {"instance": name}
    t0 = time.perf_counter()
    rec["cut"] = [cut_bound(inst, eng, t)[0] for t in range(inst.h)]
    rec["cut_s"] = time.perf_counter() - t0
    srcs = len(set(inst.src.tolist()))
    dsts = len(set(inst.dst.tolist()))
    est = min(srcs, dsts) * inst.m
    rec["lp_vars_est"] = est
    rec["lp"] = [None] * inst.h
    rec["lp_plain"] = [None] * inst.h
    rec["lp_s"] = None
    if est <= lp_max_vars:
        t0 = time.perf_counter()
        rec["lp"] = [lp_bound(inst, eng, t, lp_limit)["bound"] for t in range(inst.h)]
        rec["lp_s"] = time.perf_counter() - t0
        if est <= 100000:
            rec["lp_plain"] = [lp_bound(inst, eng, t, lp_limit, prune=False)["bound"] for t in range(inst.h)]
    return rec


def job_ilp(args):
    name, limit = args[:2]
    cold = len(args) > 2 and args[2]
    inst = load(name)
    eng = SplitEngine(inst)
    warm = None
    f = os.path.join(OUT, "solutions", name + "-srpaths.json")
    if os.path.exists(f) and not cold:
        warm, _ = solution.read(inst, f)
    r = ilp_exact(inst, eng, time_limit=limit, warm_paths=warm, threads=2)
    r.pop("paths")
    r["instance"] = name
    r["warm_start"] = warm is not None
    r["n"], r["k"] = inst.n, inst.k
    return r


def job_exact(args):
    """Closes the gap of an instance whose bound did not meet the plan: column generation bound,
    then exact search on critical links; if a better plan exists, one that fits the budget."""
    name, limit = args
    inst = load(name)
    eng = SplitEngine(inst)
    paths, _ = solution.read(inst, os.path.join(OUT, "solutions", name + "-srpaths.json"))
    st = LoadState(inst, eng, [list(p) for p in paths])
    t = int(np.argmax([st.mlu(x) for x in range(inst.h)]))
    rec = {"instance": name, "t": t, "ours": st.mlu()}
    rec["colgen"] = colgen_bound(inst, eng, t, paths[t], 600)
    seed = rec["colgen"]["tight_links"]
    ex = critical_link_search(inst, eng, t, paths, time_limit=limit, seed_links=seed)
    ex.pop("plan", None)
    rec["exact"] = ex
    if ex["optimal"] and ex["mlu"] < rec["ours"] * (1 - 1e-9) and t > 0:
        bud = critical_link_search(inst, eng, t, paths, base_paths=paths[t - 1], time_limit=limit, seed_links=seed)
        plan = bud.pop("plan", None)
        rec["budgeted"] = bud
        if plan is not None:
            os.makedirs(os.path.join(OUT, "solutions_exact"), exist_ok=True)
            f = os.path.join(OUT, "solutions_exact", name + "-srpaths.json")
            solution.write(inst, plan, f)
            chk = solution.check(inst, f, engine=eng)
            rec["improved"] = {"valid": chk["valid"], "mlu": chk["mlu"], "cost": chk["total_cost"]}
    return rec


def job_volume(name):
    inst = load(name)
    eng = SplitEngine(inst)
    t0 = time.perf_counter()
    vb = [volume_bound(inst, eng, t) for t in range(inst.h)]
    return {"instance": name, "volume": vb, "volume_s": time.perf_counter() - t0}


def pool_map(fn, items, workers):
    """Runs items in fresh worker processes. If the pool breaks (it can on Windows), the items
    that did not finish are run again in a new pool."""
    from concurrent.futures.process import BrokenProcessPool
    done = {}
    todo = list(range(len(items)))
    for _ in range(8):
        if not todo:
            break
        try:
            with ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1) as ex:
                futs = {i: ex.submit(fn, items[i]) for i in todo}
                for i, f in futs.items():
                    try:
                        done[i] = f.result()
                    except BrokenProcessPool:
                        raise
                    r = done[i]
                    print(json.dumps(r if not isinstance(r, list) else r[-1], default=str)[:220], flush=True)
        except BrokenProcessPool:
            print("pool broke, retrying unfinished items", flush=True)
        todo = [i for i in range(len(items)) if i not in done]
    res = []
    for i in sorted(done):
        res.extend(done[i] if isinstance(done[i], list) else [done[i]])
    return res


def save(tag, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"exp_{tag}.json"), "w") as f:
        json.dump(rows, f, indent=1, default=float)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("which", nargs="+")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--time", type=float, default=45.0)
    a = ap.parse_args()
    W, T = a.workers, a.time
    for which in a.which:
        start = time.time()
        if which == "main":
            save("main", pool_map(job_solve, [(n, "hybrid", {"time_limit": T}, True) for n in NAMES], W))
        elif which == "ils":
            save("ils", pool_map(job_solve, [(n, "ils", {"time_limit": T, "search": "ils"}, False) for n in NAMES], W))
        elif which == "ilsseeds":
            items = [(n, f"ils_seed{s}", {"time_limit": T, "search": "ils", "seed": s}, False) for s in (1, 2) for n in NAMES]
            save("ilsseeds", pool_map(job_solve, items, W))
        elif which == "seeds":
            items = [(n, f"seed{s}", {"time_limit": T, "seed": s}, False) for s in (1, 2) for n in NAMES]
            save("seeds", pool_map(job_solve, items, W))
        elif which == "sa":
            save("sa", pool_map(job_solve, [(n, "sa", {"time_limit": T, "search": "sa"}, False) for n in NAMES], W))
        elif which == "greedy":
            items = [(n, "greedy_only", {"time_limit": T, "use_local_search": False, "search": "ils"}, False) for n in NAMES]
            save("greedy", pool_map(job_solve, items, W))
        elif which == "first":
            items = [(n, "first_improvement", {"time_limit": T, "first_improvement": True}, False) for n in NAMES]
            save("first", pool_map(job_solve, items, W))
        elif which == "timelimit":
            items = [(n, f"T{x}", {"time_limit": x}, False) for n in ["setA-06", "setA-13", "setA-16", "setA-19"]
                     for x in (5, 15, 30, 60, 90)]
            save("timelimit", pool_map(job_solve, items, W))
        elif which == "shortlist":
            items = [(n, f"C{c}", {"time_limit": 30, "shortlist": c}, False)
                     for n in ["setA-06", "setA-13", "setA-16", "setA-19"] for c in (4, 8, 12, 20, 30)]
            save("shortlist", pool_map(job_solve, items, W))
        elif which == "repair":
            names = [n for n in NAMES if load(n).budget[1] >= 3]
            save("repair", pool_map(job_repair, [(n, 20.0) for n in names], W))
        elif which == "budget":
            items = [(n, 20.0, [0, 3, 6, 13, 30, 60, 90, 150]) for n in ["setA-04", "setA-09", "setA-13", "setA-16"]]
            save("budget", pool_map(job_budget, items, W))
        elif which == "sp1":
            save("sp1", [job_sp1(n) for n in NAMES])
        elif which == "sp2":
            save("sp2", [job_sp2(n) for n in NAMES])
        elif which == "sp3":
            save("sp3", [job_sp3(n) for n in NAMES])
        elif which == "bounds":
            save("bounds", pool_map(job_bounds, [(n, 300, 250000) for n in NAMES], W))
        elif which == "ilp":
            save("ilp", pool_map(job_ilp, [(n, 900) for n in ["setA-01", "setA-02", "setA-03"]], 3))
        elif which == "sashare":
            items = [(n, f"share{x}_seed{s}", {"time_limit": T, "sa_share": x, "seed": s}, False)
                     for n in ["setA-06", "setA-10", "setA-13", "setA-16", "setA-19"]
                     for x in (0.25, 0.5, 0.75, 1.0) for s in (0, 1, 2)]
            save("sashare", pool_map(job_solve, items, W))
        elif which == "exact":
            save("exact", pool_map(job_exact, [(n, 1800) for n in ["setA-04", "setA-13", "setA-14"]], 3))
        elif which == "volume":
            save("volume", [job_volume(n) for n in NAMES])
        print(f"== {which} done in {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
