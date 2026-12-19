import time

import numpy as np

from .ecmp import SplitEngine
from .loads import LoadState
from .planner import Planner


def solve(inst, time_limit=30.0, seed=0, shortlist=20, pair_list=6, top_arcs=10, max_users=40,
          repair_method="greedy", engine=None, use_local_search=True,
          first_improvement=False, search="hybrid", sa_share=0.75):
    """Full pipeline of Algorithm 6.7. The time limit covers everything after loading."""
    start = time.perf_counter()
    stats = {}
    eng = engine or SplitEngine(inst)
    stats["t_paths"] = time.perf_counter() - start
    stats["targets_redone"] = eng.redone[1:] if inst.h > 1 else []

    t = time.perf_counter()
    st = LoadState(inst, eng)
    stats["t_init"] = time.perf_counter() - t
    stats["mlu_spr"] = st.mlu()
    stats["mlu_spr_per_t"] = [st.mlu(x) for x in range(inst.h)]
    stats["sorted_spr"] = st.sorted_loads()

    pl = Planner(st, shortlist, pair_list, top_arcs, max_users, seed, first_improvement)
    end = start + time_limit
    left = end - time.perf_counter()
    has_repair = inst.h > 1 and max(inst.budget[1:]) >= 3

    t = time.perf_counter()
    if use_local_search:
        g_deadline = t + 0.45 * left
        ls_deadline = t + (0.70 if has_repair else 1.0) * left
    else:
        g_deadline = ls_deadline = t + (0.70 if has_repair else 1.0) * left
    if search == "sa":
        from .annealing import simulated_annealing
        simulated_annealing(pl, ls_deadline)
    elif search == "hybrid":
        from .annealing import simulated_annealing
        simulated_annealing(pl, t + sa_share * (ls_deadline - t))
        pl.robust_plan(t + (sa_share + 0.5 * (1 - sa_share)) * (ls_deadline - t), ls_deadline)
    else:
        pl.robust_plan(g_deadline, ls_deadline if use_local_search else t)
    stats["t_plan"] = time.perf_counter() - t
    stats["mlu_plan"] = st.mlu()

    changed_all = set()
    t = time.perf_counter()
    stats["budget_used"] = []
    for step in range(1, inst.h):
        if repair_method == "greedy":
            changed, used = pl.repair(step, end - 0.1 * (end - time.perf_counter()))
        else:
            from .alternatives import repair_knapsack, repair_truncate
            fn = repair_knapsack if repair_method == "knapsack" else repair_truncate
            changed, used = fn(pl, step, end)
        changed_all |= changed
        stats["budget_used"].append(used)
    stats["t_repair"] = time.perf_counter() - t
    stats["mlu_repair"] = st.mlu()

    t = time.perf_counter()
    if inst.h > 1 and use_local_search and search != "sa":
        pl.polish(changed_all, end)
    stats["t_polish"] = time.perf_counter() - t

    stats["time"] = time.perf_counter() - start
    stats["mlu"] = st.mlu()
    stats["mlu_per_t"] = [st.mlu(x) for x in range(inst.h)]
    stats["evals"] = pl.evals
    stats["moves"] = st.moves
    stats["segments_cached"] = eng.cache_size()
    stats["waypoint_demands"] = sum(1 for d in range(inst.k) if st.paths[0][d])
    stats["two_wp_demands"] = sum(1 for d in range(inst.k) if len(st.paths[0][d]) == 2)
    stats["log"] = pl.log
    drift = float(np.abs(st.recompute() - st.util).max())
    stats["incremental_drift"] = drift
    return st, stats
