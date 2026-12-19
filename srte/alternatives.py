"""Rejected alternatives, kept so the experiments can compare them with the chosen design."""
import time

import numpy as np

from .loads import change_cost


def _repair_options(pl, t, budget_left, base):
    st, inst = pl.st, pl.inst
    mlu_t = st.mlu(t)
    hot = 0.9 * mlu_t
    groups = {}
    for _, a in st.top(3, t_only=t):
        for d in pl.ordered_users(t, a):
            if d in groups:
                continue
            s, e = int(inst.src[d]), int(inst.dst[d])
            opts = []
            for wps in pl.moves_for(d, t, a, st.paths[t][d]):
                cost = change_cost(s, e, base[d], wps)
                if cost == 0 or cost > budget_left:
                    continue
                pl.evals += 1
                status, deltas = st.evaluate(d, {t: wps})
                if status != -1:
                    continue
                _, _, _, u, dv = deltas[0]
                old = st.util[t, u]
                value = float(np.clip(-dv[old >= hot], 0, None).sum())
                if value > 0:
                    opts.append((value, cost, wps))
            if opts:
                groups[d] = opts
    return groups


def repair_knapsack(pl, t, deadline):
    """SP5 alternative: multiple-choice knapsack DP that assumes the benefits of changes add up."""
    st, inst = pl.st, pl.inst
    pl.carry_forward(t)
    base = list(st.paths[t - 1])
    B = inst.budget[t]
    groups = _repair_options(pl, t, B, base)
    keys = list(groups)
    dp = [0.0] * (B + 1)
    choice = []
    for d in keys:
        new = dp[:]
        pick = [None] * (B + 1)
        for b in range(B + 1):
            for idx, (value, cost, _) in enumerate(groups[d]):
                if cost <= b and dp[b - cost] + value > new[b]:
                    new[b] = dp[b - cost] + value
                    pick[b] = idx
        choice.append(pick)
        dp = new
    b = int(np.argmax(dp))
    chosen = []
    for gi in range(len(keys) - 1, -1, -1):
        idx = choice[gi][b]
        if idx is not None:
            value, cost, wps = groups[keys[gi]][idx]
            chosen.append((keys[gi], wps, cost))
            b -= cost
    used = 0
    changed = set()
    for d, wps, cost in chosen:
        st.set_path(d, {t: wps})
        used += cost
        changed.add(d)
    pl.log.append(("repair_knapsack", t, used, B, len(changed), st.mlu()))
    return changed, used


def repair_truncate(pl, t, deadline):
    """SP5 alternative: re-optimise time t with no budget, then keep changes in order until the budget runs out."""
    st, inst = pl.st, pl.inst
    pl.carry_forward(t)
    base = list(st.paths[t - 1])
    B = inst.budget[t]
    st.record = []
    pl.improve([t], [True] * inst.k, min(deadline, time.perf_counter() + 0.5 * (deadline - time.perf_counter())), arc_time=t)
    order = list(dict.fromkeys(st.record))
    st.record = None
    final = list(st.paths[t])
    for d in order:
        if st.paths[t][d] != base[d]:
            st.set_path(d, {t: base[d]})
    used = 0
    changed = set()
    for d in order:
        s, e = int(inst.src[d]), int(inst.dst[d])
        cost = change_cost(s, e, base[d], final[d])
        if cost and used + cost <= B:
            st.set_path(d, {t: final[d]})
            used += cost
            changed.add(d)
    pl.log.append(("repair_truncate", t, used, B, len(changed), st.mlu()))
    return changed, used


def recompute_all_mlu(state):
    """SP3 alternative: rebuild every link load from scratch."""
    return float(state.recompute().max())


def resort_mlu(state):
    """SP3 alternative: keep loads but sort them again to find the busiest link."""
    return float(np.sort(state.util.ravel())[-1])
