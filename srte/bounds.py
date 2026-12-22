import time
from itertools import permutations

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from .loads import segments_of


def usable_arcs(inst, eng, t):
    """An arc can carry segment-routed traffic only if it is itself a shortest path between its ends."""
    D = eng.D[t]
    return inst.up[t] & (inst.weight <= D[inst.tail, inst.head] * (1 + 1e-12))


def lp_bound(inst, eng, t, time_limit=600, prune=True):
    """Multi-commodity flow relaxation (traffic may split any way) aggregated by source.
    No segment routing can do better, so the optimum is a lower bound on MLU(t)."""
    start = time.perf_counter()
    ok = usable_arcs(inst, eng, t) if prune else inst.up[t].copy()
    arcs = np.flatnonzero(ok)
    na, n = len(arcs), inst.n
    vols = inst.vol[:, t]
    by_src = len(set(inst.src.tolist())) <= len(set(inst.dst.tolist()))
    key = inst.src if by_src else inst.dst
    comms = sorted(set(key.tolist()))
    cidx = {c: i for i, c in enumerate(comms)}
    nc = len(comms)
    b = np.zeros((nc, n))
    for d in range(inst.k):
        c = cidx[int(key[d])]
        b[c, inst.src[d]] += vols[d]
        b[c, inst.dst[d]] -= vols[d]
    nv = nc * na + 1
    tail, head = inst.tail[arcs], inst.head[arcs]
    rows, cols, vals = [], [], []
    base_col = np.arange(na)
    for c in range(nc):
        col = c * na + base_col
        rows.append(c * n + tail); cols.append(col); vals.append(np.ones(na))
        rows.append(c * n + head); cols.append(col); vals.append(-np.ones(na))
    A_eq = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(nc * n, nv))
    b_eq = b.ravel()
    r2 = np.concatenate([base_col for _ in range(nc)] + [base_col])
    c2 = np.concatenate([c * na + base_col for c in range(nc)] + [np.full(na, nv - 1)])
    v2 = np.concatenate([np.ones(na * nc), -inst.cap[arcs]])
    A_ub = sp.csr_matrix((v2, (r2, c2)), shape=(na, nv))
    cost = np.zeros(nv)
    cost[-1] = 1.0
    res = linprog(cost, A_ub=A_ub, b_ub=np.zeros(na), A_eq=A_eq, b_eq=b_eq, bounds=(0, None),
                  method="highs", options={"time_limit": time_limit, "presolve": True})
    out = {"t": t, "status": int(res.status), "seconds": time.perf_counter() - start,
           "variables": nv, "constraints": nc * n + na, "pruned_arcs": int(inst.up[t].sum() - na)}
    out["bound"] = float(res.fun) if res.status == 0 else None
    return out


def path_options(inst, eng, d, max_wp=2):
    s, e = int(inst.src[d]), int(inst.dst[d])
    others = [w for w in range(inst.n) if w != s and w != e]
    opts = [()]
    opts += [(w,) for w in others]
    if max_wp >= 2:
        opts += list(permutations(others, 2))
    good = []
    for p in opts:
        if all(eng.path_unit(t, s, p, e) is not None for t in range(inst.h)):
            good.append(p)
    return good


def ilp_exact(inst, eng, time_limit=600, max_wp=2, warm_paths=None, threads=1):
    """Exact model of the problem restricted to at most max_wp waypoints, minimising the MLU over all
    time steps under the budget. Solved with HiGHS branch and bound."""
    try:
        import highspy
    except ImportError:
        highspy = None
    inf = highspy.kHighsInf if highspy else np.inf

    start = time.perf_counter()
    h, k = inst.h, inst.k
    inv_cap = 1.0 / inst.cap
    options = [path_options(inst, eng, d, max_wp) for d in range(k)]
    col_cost, lower, upper, integ = [], [], [], []
    a_cols = []
    xid = {}

    def add_col(cost, lo, hi, is_int, entries):
        col_cost.append(cost); lower.append(lo); upper.append(hi); integ.append(is_int)
        a_cols.append(entries)
        return len(col_cost) - 1

    row_lo, row_hi = [], []

    def add_row(lo, hi):
        row_lo.append(lo); row_hi.append(hi)
        return len(row_lo) - 1

    lam = add_col(1.0, 0.0, inf, False, [])
    assign = {(t, d): add_row(1.0, 1.0) for t in range(h) for d in range(k)}
    arc_row = {(t, a): add_row(-inf, 0.0) for t in range(h) for a in range(inst.m) if inst.up[t, a]}
    for (t, a), r in arc_row.items():
        a_cols[lam].append((r, -1.0))

    seg_rows = {}
    if h > 1:
        budget_rows = {t: add_row(-inf, float(inst.budget[t])) for t in range(1, h)}
        for d in range(k):
            s, e = int(inst.src[d]), int(inst.dst[d])
            segs = set()
            for p in options[d]:
                segs |= segments_of(s, p, e)
            for t in range(1, h):
                for sg in segs:
                    r1 = add_row(-inf, 0.0)
                    r2 = add_row(-inf, 0.0)
                    seg_rows[(t, d, sg)] = (r1, r2)
                    add_col(0.0, 0.0, inf, False, [(r1, -1.0), (r2, -1.0), (budget_rows[t], 1.0)])

    for t in range(h):
        for d in range(k):
            s, e = int(inst.src[d]), int(inst.dst[d])
            vol = inst.vol[d, t]
            for p in options[d]:
                arcs, frac = eng.path_unit(t, s, p, e)
                ent = [(assign[(t, d)], 1.0)]
                ent += [(arc_row[(t, int(a))], float(f * vol * inv_cap[a])) for a, f in zip(arcs, frac)]
                for sg in (segments_of(s, p, e) if h > 1 else ()):
                    if t >= 1:
                        r1, r2 = seg_rows[(t, d, sg)]
                        ent += [(r1, 1.0), (r2, -1.0)]
                    if t + 1 < h:
                        r1, r2 = seg_rows[(t + 1, d, sg)]
                        ent += [(r1, -1.0), (r2, 1.0)]
                xid[(t, d, p)] = add_col(0.0, 0.0, 1.0, True, ent)

    ncol, nrow = len(col_cost), len(row_lo)
    starts, index, value = [0], [], []
    for ent in a_cols:
        ent.sort()
        index.extend(r for r, _ in ent)
        value.extend(v for _, v in ent)
        starts.append(len(index))

    if highspy is None:
        return _milp_fallback(col_cost, lower, upper, integ, starts, index, value, row_lo, row_hi,
                              lam, xid, h, k, time_limit, start, options)

    lp = highspy.HighsLp()
    lp.num_col_ = ncol
    lp.num_row_ = nrow
    lp.col_cost_ = np.array(col_cost)
    lp.col_lower_ = np.array(lower)
    lp.col_upper_ = np.array(upper)
    lp.row_lower_ = np.array(row_lo)
    lp.row_upper_ = np.array(row_hi)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = np.array(starts, dtype=np.int32)
    lp.a_matrix_.index_ = np.array(index, dtype=np.int32)
    lp.a_matrix_.value_ = np.array(value)
    lp.integrality_ = [highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous for i in integ]

    hs = highspy.Highs()
    hs.setOptionValue("output_flag", False)
    hs.setOptionValue("time_limit", float(time_limit))
    hs.setOptionValue("threads", int(threads))
    hs.setOptionValue("mip_rel_gap", 1e-6)
    hs.passModel(lp)
    build = time.perf_counter() - start

    if warm_paths is not None:
        sol = highspy.HighsSolution()
        x = np.zeros(ncol)
        for t in range(h):
            for d in range(k):
                j = xid.get((t, d, tuple(warm_paths[t][d])))
                if j is not None:
                    x[j] = 1.0
        sol.col_value = list(x)
        hs.setSolution(sol)

    hs.run()
    info = hs.getInfo()
    status = hs.modelStatusToString(hs.getModelStatus())
    best_paths = None
    obj = None
    if info.primal_solution_status == 2:
        xv = np.array(hs.getSolution().col_value)
        obj = float(xv[lam])
        best_paths = [[()] * k for _ in range(h)]
        for (t, d, p), j in xid.items():
            if xv[j] > 0.5:
                best_paths[t][d] = p
    return {
        "status": status, "objective": obj, "dual_bound": float(info.mip_dual_bound),
        "gap": float(info.mip_gap), "seconds": time.perf_counter() - start, "build_seconds": build,
        "binaries": int(sum(integ)), "columns": ncol, "rows": nrow, "nonzeros": len(index),
        "options_per_demand": float(np.mean([len(o) for o in options])), "paths": best_paths,
        "solver": "highspy",
    }


def _milp_fallback(col_cost, lower, upper, integ, starts, index, value, row_lo, row_hi, lam, xid, h, k,
                   time_limit, start, options):
    """Same model through SciPy's copy of HiGHS, for machines where the highspy package cannot load."""
    from scipy.optimize import Bounds, LinearConstraint, milp

    A = sp.csc_matrix((value, index, starts), shape=(len(row_lo), len(col_cost)))
    build = time.perf_counter() - start
    res = milp(np.array(col_cost), integrality=np.array(integ, dtype=int), bounds=Bounds(lower, upper),
               constraints=LinearConstraint(A, row_lo, row_hi),
               options={"time_limit": float(time_limit), "mip_rel_gap": 1e-6})
    best_paths, obj = None, None
    if res.x is not None:
        obj = float(res.x[lam])
        best_paths = [[()] * k for _ in range(h)]
        for (t, d, p), j in xid.items():
            if res.x[j] > 0.5:
                best_paths[t][d] = p
    status = "Optimal" if res.status == 0 else res.message
    dual = getattr(res, "mip_dual_bound", None)
    return {
        "status": status, "objective": obj, "dual_bound": float(dual) if dual is not None else obj,
        "gap": float(getattr(res, "mip_gap", 0.0) or 0.0), "seconds": time.perf_counter() - start,
        "build_seconds": build, "binaries": int(sum(integ)), "columns": len(col_cost), "rows": len(row_lo),
        "nonzeros": len(index), "options_per_demand": float(np.mean([len(o) for o in options])),
        "paths": best_paths, "solver": "scipy.milp (HiGHS)",
    }


def volume_bound(inst, eng, t):
    """Every unit of demand d crosses at least hops(s_d, t_d) usable arcs, and the arcs together hold at
    most MLU times their total capacity, so MLU >= sum_d v(d) hops(d) / sum_a c(a)."""
    from scipy.sparse.csgraph import shortest_path

    ok = usable_arcs(inst, eng, t)
    arcs = np.flatnonzero(ok)
    g = sp.csr_matrix((np.ones(len(arcs)), (inst.tail[arcs], inst.head[arcs])), shape=(inst.n, inst.n))
    srcs = np.unique(inst.src)
    hops = shortest_path(g, unweighted=True, indices=srcs)
    row = {int(s): i for i, s in enumerate(srcs)}
    h = np.array([hops[row[int(s)], int(e)] for s, e in zip(inst.src, inst.dst)])
    return float((inst.vol[:, t] * h).sum() / inst.cap[arcs].sum())


def cut_bound(inst, eng, t):
    """Cheap valid bound for big instances. If every usable path of a demand crosses arc a
    (a dominates the destination in the graph of usable arcs), all of its traffic loads a.
    Also, everything leaving a source or entering a destination shares that router's usable arcs."""
    import networkx as nx

    ok = usable_arcs(inst, eng, t)
    arcs = np.flatnonzero(ok)
    n = inst.n
    g = nx.DiGraph()
    for a in arcs:
        g.add_edge(int(inst.tail[a]), n + int(a))
        g.add_edge(n + int(a), int(inst.head[a]))
    forced = np.zeros(inst.m)
    vols = inst.vol[:, t]
    by_src = {}
    for d in range(inst.k):
        by_src.setdefault(int(inst.src[d]), []).append(d)
    for s, ds in by_src.items():
        if s not in g:
            continue
        idom = nx.immediate_dominators(g, s)
        for d in ds:
            v = int(inst.dst[d])
            seen = set()
            while v != s and v in idom and v not in seen:
                seen.add(v)
                v = idom[v]
                if v >= n:
                    forced[v - n] += vols[d]
    best_arc = forced / inst.cap
    out_cap = np.zeros(n)
    in_cap = np.zeros(n)
    np.add.at(out_cap, inst.tail[arcs], inst.cap[arcs])
    np.add.at(in_cap, inst.head[arcs], inst.cap[arcs])
    out_vol = np.zeros(n)
    in_vol = np.zeros(n)
    np.add.at(out_vol, inst.src, vols)
    np.add.at(in_vol, inst.dst, vols)
    with np.errstate(divide="ignore", invalid="ignore"):
        node = np.nan_to_num(np.maximum(out_vol / out_cap, in_vol / in_cap))
    return float(max(best_arc.max(), node.max())), int(np.argmax(best_arc))
