"""Exact search on critical links (SP6). Used offline on the instances whose gap stayed open.

Minimising the MLU over a subset L of links is a relaxation, so its optimum is a lower bound on the
real MLU. Paths that put the same load on every link of L are interchangeable in that relaxation, so
each demand keeps only one path per load pattern and the integer program stays small. If the optimal
assignment is also optimal on all links, it is an exact optimum; otherwise the most loaded link
outside L is added and the search is repeated."""
import time

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from .loads import LoadState, segments_of


def segment_costs(inst, eng, t, price):
    """W[x, v]: cost of one unit sent from x to v under ECMP when link a costs price[a]."""
    n = inst.n
    D = eng.D[t]
    W = np.full((n, n), np.inf)
    for v in range(n):
        indptr, dag = eng.fg[t].dag(v)
        dv = D[:, v]
        Wv = W[:, v]
        Wv[v] = 0.0
        for x in np.argsort(dv):
            if x == v or not np.isfinite(dv[x]):
                continue
            arcs = dag[indptr[x]:indptr[x + 1]]
            if len(arcs):
                Wv[x] = float(np.mean(price[arcs] + Wv[inst.head[arcs]]))
    return W


def _cheapest_paths(inst, W, max_seg):
    n = inst.n
    Wn = W.copy()
    np.fill_diagonal(Wn, np.inf)
    out = {}
    by_src = {}
    for d in range(inst.k):
        by_src.setdefault(int(inst.src[d]), []).append(d)
    for s, ds in by_src.items():
        cost, arg, cur = [W[s].copy()], [None], W[s].copy()
        for _ in range(max_seg - 1):
            cand = cur[:, None] + Wn
            cand[s, :] = np.inf
            a = np.argmin(cand, axis=0)
            cur = cand[a, np.arange(n)]
            cost.append(cur.copy())
            arg.append(a)
        for d in ds:
            e = int(inst.dst[d])
            best = min(range(max_seg), key=lambda L: cost[L][e])
            wps, node = [], e
            for L in range(best, 0, -1):
                node = int(arg[L][node])
                wps.append(node)
            wps = tuple(reversed(wps))
            if any(w in (s, e) for w in wps) or any(a == b for a, b in zip(wps, wps[1:])):
                wps = None
            out[d] = (cost[best][e], wps)
    return out


def colgen_bound(inst, eng, t, start_paths, time_limit=600):
    """LP relaxation over every path with up to max_segments segments, by column generation.
    Returns the best Lagrangian bound, which is valid for any plan even if stopped early."""
    t0 = time.perf_counter()
    up = np.flatnonzero(inst.up[t])
    row_of = np.full(inst.m, -1)
    row_of[up] = np.arange(len(up))
    vol = inst.vol[:, t]
    cols, seen = [], set()

    def add(d, wps):
        key = (d, tuple(wps))
        r = None if key in seen else eng.path_unit(t, int(inst.src[d]), tuple(wps), int(inst.dst[d]))
        if r is None:
            return False
        seen.add(key)
        cols.append((d, row_of[r[0]], r[1] * vol[d] / inst.cap[r[0]]))
        return True

    for d in range(inst.k):
        add(d, ())
        add(d, tuple(start_paths[d]))
    best, lp, rounds, tight = 0.0, None, 0, []
    while time.perf_counter() - t0 < time_limit:
        rounds += 1
        nc = len(cols)
        ri = [c[1] for c in cols] + [np.arange(len(up))]
        ci = [np.full(len(c[1]), j) for j, c in enumerate(cols)] + [np.full(len(up), nc)]
        vv = [c[2] for c in cols] + [-np.ones(len(up))]
        A_ub = sp.csr_matrix((np.concatenate(vv), (np.concatenate(ri), np.concatenate(ci))), shape=(len(up), nc + 1))
        A_eq = sp.csr_matrix((np.ones(nc), ([c[0] for c in cols], np.arange(nc))), shape=(inst.k, nc + 1))
        cost = np.zeros(nc + 1)
        cost[-1] = 1.0
        res = linprog(cost, A_ub=A_ub, b_ub=np.zeros(len(up)), A_eq=A_eq, b_eq=np.ones(inst.k),
                      bounds=(0, None), method="highs")
        lp = res.fun
        pi = np.maximum(-res.ineqlin.marginals, 0)
        mu = res.eqlin.marginals
        tight = [int(a) for a in up[pi > 1e-9]]
        price = np.zeros(inst.m)
        price[up] = pi / inst.cap[up]
        found = _cheapest_paths(inst, segment_costs(inst, eng, t, price), inst.max_segments)
        best = max(best, float(sum(vol[d] * found[d][0] for d in range(inst.k))) / max(pi.sum(), 1e-12))
        added = sum(add(d, w) for d, (c, w) in found.items()
                    if w is not None and vol[d] * c - mu[d] < -1e-9 * max(1.0, lp))
        if added == 0:
            if all(w is not None for _, w in found.values()):
                best = max(best, lp)
            break
    return {"t": t, "bound": best, "lp": lp, "rounds": rounds, "columns": len(cols),
            "seconds": time.perf_counter() - t0, "tight_links": tight}


def critical_link_search(inst, eng, t, start_paths, base_paths=None, time_limit=1800, first_links=5, seed_links=()):
    """Exact minimum of MLU(t) over paths with at most two waypoints. With base_paths, the paths of
    step t-1 are fixed and the change budget of step t is enforced."""
    start = time.perf_counter()
    n, k = inst.n, inst.k
    vol = inst.vol[:, t]
    ok = np.isfinite(eng.D[t])
    st = LoadState(inst, eng, [list(p) for p in start_paths])
    ub = st.mlu(t)
    L = sorted(set(int(a) for a in np.argsort(-st.util[t])[:first_links]) | set(int(a) for a in seed_links))
    frac = {}
    rounds = []
    out = {"t": t, "budgeted": base_paths is not None}
    while True:
        for a in L:
            if a not in frac:
                price = np.zeros(inst.m)
                price[a] = 1.0
                frac[a] = segment_costs(inst, eng, t, price)
        mats = np.stack([frac[a] for a in L])
        cap = inst.cap[L]
        cols, costs = [], []
        for d in range(k):
            s, e = int(inst.src[d]), int(inst.dst[d])
            m1 = ok[s] & ok[:, e]
            m1[[s, e]] = False
            w1 = np.flatnonzero(m1)
            m2 = ok[s][:, None] & ok & ok[:, e][None, :]
            m2[[s, e], :] = False
            m2[:, [s, e]] = False
            np.fill_diagonal(m2, False)
            a1, a2 = np.nonzero(m2)
            parts = [mats[:, s, w1] + mats[:, w1, e], mats[:, s, a1] + mats[:, a1, a2] + mats[:, a2, e]]
            wps = [(int(w),) for w in w1] + list(zip(a1.tolist(), a2.tolist()))
            if ok[s, e]:
                parts.insert(0, mats[:, s, e][:, None])
                wps.insert(0, ())
            loads = np.hstack(parts).T * (vol[d] / cap)[None, :]
            key = np.round(loads, 12)
            if base_paths is not None:
                p0 = tuple(base_paths[d])
                seg0 = segments_of(s, p0, e)
                M0 = np.zeros((n, n), dtype=int)
                for x, y in seg0:
                    M0[x, y] = 1
                cc = np.r_[[len(seg0) + 1 - 2 * M0[s, e]] if ok[s, e] else [],
                           len(seg0) + 2 - 2 * (M0[s, w1] + M0[w1, e]),
                           len(seg0) + 3 - 2 * (M0[s, a1] + M0[a1, a2] + M0[a2, e])].astype(int)
                cc[[i for i, w in enumerate(wps) if w == p0]] = 0
                order = np.lexsort((cc,) + tuple(key[:, i] for i in range(key.shape[1] - 1, -1, -1)))
                ks = key[order]
                idx = order[np.r_[True, np.any(ks[1:] != ks[:-1], axis=1)]]
            else:
                _, idx = np.unique(key, axis=0, return_index=True)
            for i in idx:
                cols.append((d, wps[i], loads[i]))
                costs.append(int(cc[i]) if base_paths is not None else 0)
        nc = len(cols)
        rows = [np.flatnonzero(c[2] > 0) for c in cols] + [np.arange(len(L))]
        cidx = [np.full(len(r), j) for j, r in enumerate(rows[:-1])] + [np.full(len(L), nc)]
        vals = [c[2][r] for c, r in zip(cols, rows[:-1])] + [-np.ones(len(L))]
        A1 = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cidx))), shape=(len(L), nc + 1))
        A2 = sp.csr_matrix((np.ones(nc), ([c[0] for c in cols], np.arange(nc))), shape=(k, nc + 1))
        cons = [LinearConstraint(A1, -np.inf, 0), LinearConstraint(A2, 1, 1)]
        if base_paths is not None:
            cons.append(LinearConstraint(sp.csr_matrix(np.r_[costs, 0.0][None, :]), -np.inf, float(inst.budget[t])))
        obj = np.zeros(nc + 1)
        obj[-1] = 1.0
        left = max(60.0, time_limit - (time.perf_counter() - start))
        res = milp(obj, integrality=np.r_[np.ones(nc), 0], bounds=Bounds(np.zeros(nc + 1), np.r_[np.ones(nc), np.inf]),
                   constraints=cons, options={"time_limit": left, "mip_rel_gap": 1e-9})
        dual = getattr(res, "mip_dual_bound", None)
        bound = float(dual) if dual is not None and np.isfinite(dual) else (float(res.fun) if res.status == 0 else None)
        rec = {"links": len(L), "columns": nc, "status": int(res.status), "bound": bound,
               "seconds": time.perf_counter() - start}
        rounds.append(rec)
        if bound is not None and bound >= ub * (1 - 1e-9) and base_paths is None:
            out.update(optimal=True, mlu=ub, plan=[list(p) for p in start_paths], start_is_optimal=True)
            break
        if res.x is None:
            break
        chosen = [None] * k
        for j, (d, w, _) in enumerate(cols):
            if res.x[j] > 0.5:
                chosen[d] = tuple(w)
        steps = [list(p) for p in start_paths]
        if base_paths is not None:
            steps[t - 1] = [tuple(p) for p in base_paths]
            steps[t] = chosen
        else:
            steps = [chosen for _ in range(inst.h)]
        full = LoadState(inst, eng, steps).util[t]
        rec["full_mlu"] = float(full.max())
        if res.status == 0 and full.max() <= res.fun * (1 + 1e-9) + 1e-12:
            out.update(optimal=True, mlu=float(full.max()), plan=steps)
            break
        if time.perf_counter() - start > time_limit:
            break
        L += [int(a) for a in np.argsort(-full)[:3] if full[a] > res.fun + 1e-12 and int(a) not in L]
    out["rounds"] = rounds
    out["bound"] = max((r["bound"] for r in rounds if r["bound"] is not None), default=None)
    out.setdefault("optimal", False)
    out["seconds"] = time.perf_counter() - start
    return out
