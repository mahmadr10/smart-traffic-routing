"""Stage 1 of the SP4 planner: simulated annealing on the shortlist moves."""
import math
import time

import numpy as np


def _energy(util):
    flat = util.ravel() if util.ndim == 1 else util.ravel()
    top = np.partition(flat, -10)[-10:]
    return float(top.max() + 0.01 * top.mean())


def simulated_annealing(pl, deadline, t_start=0.05, t_end=1e-4, times=None):
    """Annealing over tied moves (same path at every step) or over the given steps only."""
    st, inst = pl.st, pl.inst
    times = times or list(range(inst.h))
    rng = pl.rng
    begin = time.perf_counter()
    span = max(deadline - begin, 1e-6)
    cur_e = _energy(st.util[times])
    best = pl.snapshot(times)
    best_mlu = max(st.mlu(tt) for tt in times)
    steps = accepted = 0
    scale = max(cur_e, 1e-9)
    while True:
        now = time.perf_counter()
        if now >= deadline:
            break
        frac = (now - begin) / span
        temp = scale * t_start * (t_end / t_start) ** frac
        tops = st.top(5, t_only=times[0] if len(times) == 1 else None)
        t, a = rng.choice(tops)
        users = pl.ordered_users(t, a)[:20]
        if not users:
            continue
        d = rng.choice(users)
        moves = pl.moves_for(d, t, a, st.paths[0][d])
        if not moves:
            continue
        wps = rng.choice(moves)
        pl.evals += 1
        status, deltas = st.evaluate(d, {tt: wps for tt in times})
        if deltas is None:
            continue
        saved = []
        for tt, _, _, u, dv in deltas:
            saved.append((tt, u, st.util[tt, u].copy()))
            st.util[tt, u] += dv
        new_e = _energy(st.util[times])
        for tt, u, old in saved:
            st.util[tt, u] = old
        steps += 1
        if new_e <= cur_e or rng.random() < math.exp(-(new_e - cur_e) / temp):
            st.apply(d, deltas)
            cur_e = new_e
            accepted += 1
            m = max(st.mlu(tt) for tt in times)
            if m < best_mlu - 1e-12:
                best_mlu = m
                best = pl.snapshot(times)
    if max(st.mlu(tt) for tt in times) > best_mlu + 1e-12:
        pl.restore(times, best)
    pl.log.append(("annealing", (steps, accepted), time.perf_counter() - begin, st.mlu()))
