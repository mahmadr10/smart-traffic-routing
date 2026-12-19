import random
import time

import numpy as np

from .loads import change_cost, lex_less


class Planner:
    """SP4 (robust plan for time 0, scored on every time step) and SP5 (budgeted repair)."""

    def __init__(self, state, shortlist=20, pair_list=6, top_arcs=10, max_users=40, seed=0, first_improvement=False):
        self.st = state
        self.inst = state.inst
        self.eng = state.eng
        self.C = shortlist
        self.C2 = pair_list
        self.top_arcs = top_arcs
        self.max_users = max_users
        self.rng = random.Random(seed)
        self.evals = 0
        self.log = []
        self.cand_cache = {}
        self.first = first_improvement

    def candidates(self, d, t, a):
        key = (d, t, a)
        hit = self.cand_cache.get(key)
        if hit is None:
            hit = self._candidates(d, t, a)
            if len(self.cand_cache) > 200000:
                self.cand_cache.clear()
            self.cand_cache[key] = hit
        return hit

    def _candidates(self, d, t, a):
        inst = self.inst
        D = self.eng.D[t]
        s, e = int(inst.src[d]), int(inst.dst[d])
        x, y, wa = int(inst.tail[a]), int(inst.head[a]), inst.weight[a]
        Ds = D[s, :]
        De = D[:, e]
        with np.errstate(invalid="ignore"):
            on_sw = np.abs(D[s, x] + wa + D[y, :] - Ds) <= 1e-12 * Ds
            on_we = np.abs(D[:, x] + wa + D[y, e] - De) <= 1e-12 * De
        fin = np.isfinite(Ds) & np.isfinite(De)
        fin[s] = fin[e] = False
        length = Ds + De
        out = []
        ok = np.flatnonzero(fin & ~on_sw & ~on_we)
        if len(ok):
            best = ok[np.argsort(length[ok], kind="stable")[: self.C]]
            out.extend((int(w),) for w in best)
        if self.C2 > 0:
            A = np.flatnonzero(fin & ~on_sw)
            B = np.flatnonzero(fin & ~on_we)
            A = A[np.argsort(length[A], kind="stable")[: self.C2]]
            B = B[np.argsort(length[B], kind="stable")[: self.C2]]
            pairs = []
            for w1 in A.tolist():
                for w2 in B.tolist():
                    if w1 == w2:
                        continue
                    mid = D[w1, w2]
                    if not np.isfinite(mid):
                        continue
                    if abs(D[w1, x] + wa + D[y, w2] - mid) <= 1e-12 * mid:
                        continue
                    pairs.append((Ds[w1] + mid + De[w2], (w1, w2)))
            pairs.sort()
            out.extend(p for _, p in pairs[: self.C2])
        return out

    def moves_for(self, d, t, a, cur):
        cands = self.candidates(d, t, a)
        moves = []
        if cur:
            moves.append(())
        moves.extend(cands)
        if len(cur) == 1:
            w0 = cur[0]
            for (w,) in [c for c in cands if len(c) == 1][:4]:
                if w != w0:
                    moves.append((w, w0))
                    moves.append((w0, w))
        seen, uniq = set(), []
        for mv in moves:
            if mv != cur and mv not in seen:
                seen.add(mv)
                uniq.append(mv)
        return uniq

    def ordered_users(self, t, a):
        users = self.st.users[t].get(a)
        if not users:
            return []
        return sorted(users, key=users.get, reverse=True)[: self.max_users]

    def best_move(self, d, times, t, a, budget_left=None, base=None):
        st = self.st
        cur = st.paths[times[0]][d]
        best = None
        for wps in self.moves_for(d, t, a, cur):
            cost = 0
            if budget_left is not None:
                s, e = int(self.inst.src[d]), int(self.inst.dst[d])
                cost = change_cost(s, e, base[d], wps)
                if cost == 0 or cost > budget_left:
                    continue
            self.evals += 1
            status, deltas = st.evaluate(d, {tt: wps for tt in times})
            if status != -1:
                continue
            key = max(float((st.util[tt, u] + dv).max()) for tt, _, _, u, dv in deltas)
            if best is None or key < best[0]:
                best = (key, wps, deltas, cost)
                if self.first:
                    break
        return best

    def improve(self, times, allowed, deadline, arc_time=None):
        """Greedy phase: take the busiest arcs in turn and move the largest demand on them
        to the best improving shortlist path. Restart from the top after every move."""
        st = self.st
        applied = 0
        while time.perf_counter() < deadline:
            moved = False
            for t, a in st.top(self.top_arcs, t_only=arc_time):
                for d in self.ordered_users(t, a):
                    if not allowed[d]:
                        continue
                    best = self.best_move(d, times, t, a)
                    if best is not None:
                        st.apply(d, best[2])
                        applied += 1
                        moved = True
                        break
                    if time.perf_counter() >= deadline:
                        return applied
                if moved:
                    break
            if not moved:
                break
        return applied

    def snapshot(self, times):
        return [list(self.st.paths[t]) for t in times], self.st.sorted_loads()

    def restore(self, times, snap):
        paths, _ = snap
        st = self.st
        for d in range(self.inst.k):
            if any(st.paths[t][d] != paths[i][d] for i, t in enumerate(times)):
                st.set_path(d, {t: paths[i][d] for i, t in enumerate(times)})

    def kick(self, times, allowed, strength):
        st = self.st
        tops = st.top(3)
        pool = []
        for t, a in tops:
            pool.extend((d, t, a) for d in self.ordered_users(t, a)[:15] if allowed[d])
        if not pool:
            return 0
        done = 0
        for d, t, a in self.rng.sample(pool, min(strength, len(pool))):
            moves = self.moves_for(d, t, a, st.paths[times[0]][d])
            if not moves:
                continue
            wps = self.rng.choice(moves)
            if st.set_path(d, {tt: wps for tt in times}):
                done += 1
        return done

    def local_search(self, times, allowed, deadline, arc_time=None):
        """Iterated local search: perturb a few demands on the hottest arcs, re-run the greedy
        descent and keep the result only if the whole sorted load vector got smaller."""
        best = self.snapshot(times)
        restarts = accepted = 0
        while time.perf_counter() < deadline:
            self.kick(times, allowed, self.rng.randint(2, 5))
            self.improve(times, allowed, deadline, arc_time)
            restarts += 1
            cur = self.st.sorted_loads()
            if lex_less(cur, best[1]):
                best = self.snapshot(times)
                accepted += 1
            else:
                self.restore(times, best)
        return restarts, accepted

    def robust_plan(self, deadline_greedy, deadline_ls):
        times = list(range(self.inst.h))
        allowed = [True] * self.inst.k
        t0 = time.perf_counter()
        g = self.improve(times, allowed, deadline_greedy)
        t1 = time.perf_counter()
        self.log.append(("greedy", g, t1 - t0, self.st.mlu()))
        r, acc = self.local_search(times, allowed, deadline_ls)
        self.log.append(("local_search", (r, acc), time.perf_counter() - t1, self.st.mlu()))

    def carry_forward(self, t):
        st = self.st
        for d in range(self.inst.k):
            if st.paths[t][d] != st.paths[t - 1][d]:
                st.set_path(d, {t: st.paths[t - 1][d]})

    def repair(self, t, deadline):
        """SP5: spend the budget of time t on the changes with the best MLU drop per unit of cost."""
        st, inst = self.st, self.inst
        self.carry_forward(t)
        budget = inst.budget[t]
        base = list(st.paths[t - 1])
        used = 0
        changed = set()
        while used + 3 <= budget and time.perf_counter() < deadline:
            mlu_t = st.mlu(t)
            options = []
            for tt, a in st.top(3, t_only=t):
                for d in self.ordered_users(t, a):
                    if d in changed:
                        continue
                    cur = st.paths[t][d]
                    s, e = int(inst.src[d]), int(inst.dst[d])
                    for wps in self.moves_for(d, t, a, cur):
                        cost = change_cost(s, e, base[d], wps)
                        if cost == 0 or used + cost > budget:
                            continue
                        self.evals += 1
                        status, deltas = st.evaluate(d, {t: wps})
                        if status != -1:
                            continue
                        _, _, _, u, dv = deltas[0]
                        old = st.util[t, u]
                        new = old + dv
                        saved = old.copy()
                        st.util[t, u] = new
                        after = float(st.util[t].max())
                        st.util[t, u] = saved
                        gain = (mlu_t - after, float(old.max() - new.max()))
                        options.append((gain[0] / cost, gain[1] / cost, -cost, d, wps, deltas, cost))
            if not options:
                break
            options.sort(key=lambda o: (o[0], o[1], o[2]), reverse=True)
            _, _, _, d, wps, deltas, cost = options[0]
            st.apply(d, deltas)
            used += cost
            changed.add(d)
        self.log.append(("repair", t, used, budget, len(changed), st.mlu()))
        return changed, used

    def polish(self, changed_any, deadline):
        """Budget-neutral moves: a demand whose path is the same at every time step can be
        moved at every step together without spending any budget."""
        times = list(range(self.inst.h))
        allowed = [d not in changed_any for d in range(self.inst.k)]
        t0 = time.perf_counter()
        n = self.improve(times, allowed, deadline)
        r, acc = self.local_search(times, allowed, deadline)
        self.log.append(("polish", n, (r, acc), time.perf_counter() - t0, self.st.mlu()))
