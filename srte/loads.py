import heapq

import numpy as np

TOL = 1e-9


def segments_of(s, wps, d):
    nodes = (s,) + tuple(wps) + (d,)
    return {(nodes[i], nodes[i + 1]) for i in range(len(nodes) - 1)}


def change_cost(s, d, p, q):
    """Budget distance between two segment paths of the same demand (symmetric difference of segments)."""
    if p == q:
        return 0
    return len(segments_of(s, p, d) ^ segments_of(s, q, d))


def lex_compare(old, new):
    """Compare the sorted (descending) load vectors of the touched arcs.
    Returns -1 if new is lexicographically smaller (better), 1 if worse, 0 if equal."""
    keep = np.abs(new - old) > TOL
    if not keep.any():
        return 0
    o = np.sort(old[keep])[::-1]
    n = np.sort(new[keep])[::-1]
    diff = n - o
    nz = np.flatnonzero(np.abs(diff) > TOL)
    if len(nz) == 0:
        return 0
    return -1 if diff[nz[0]] < 0 else 1


class LoadState:
    """SP3: link utilisation per time step, kept up to date incrementally.
    paths[t][d] is the tuple of waypoints of demand d at time t."""

    def __init__(self, inst, engine, paths=None):
        self.inst = inst
        self.eng = engine
        h, m, k = inst.h, inst.m, inst.k
        self.util = np.zeros((h, m))
        self.inv_cap = 1.0 / inst.cap
        self.paths = [[()] * k for _ in range(h)] if paths is None else [list(p) for p in paths]
        self.contrib = [[None] * k for _ in range(h)]
        self.users = [dict() for _ in range(h)]
        for t in range(h):
            acc = np.zeros(m)
            for d in range(k):
                c = self._contrib(d, t, self.paths[t][d])
                if c is None:
                    raise ValueError(f"demand {d} cannot be routed at t={t} on {self.paths[t][d]}")
                self.contrib[t][d] = c
                np.add.at(acc, c[0], c[1])
                self._register(t, d, c)
            self.util[t] = acc
        self.moves = 0
        self.record = None
        self._scratch = np.zeros(m)
        self._mark = np.zeros(m, dtype=bool)
        self._rebuild_heap()

    def _contrib(self, d, t, wps):
        inst = self.inst
        r = self.eng.path_unit(t, int(inst.src[d]), wps, int(inst.dst[d]))
        if r is None:
            return None
        arcs, frac = r
        return arcs, frac * (inst.vol[d, t] * self.inv_cap[arcs])

    def _register(self, t, d, c):
        users = self.users[t]
        for a, v in zip(c[0].tolist(), c[1].tolist()):
            users.setdefault(a, {})[d] = v

    def _unregister(self, t, d, c):
        users = self.users[t]
        for a in c[0].tolist():
            users[a].pop(d, None)

    def _rebuild_heap(self):
        h, m = self.util.shape
        self.heap = [(-self.util[t, a], t, a) for t in range(h) for a in range(m)]
        heapq.heapify(self.heap)

    def busiest(self):
        heap = self.heap
        while True:
            negu, t, a = heap[0]
            if -negu == self.util[t, a]:
                return t, a
            heapq.heappop(heap)

    def top(self, count, t_only=None):
        """The `count` busiest (t, arc) pairs, read from the max-heap without losing entries."""
        out, popped, seen = [], [], set()
        heap = self.heap
        while heap and len(out) < count:
            item = heapq.heappop(heap)
            negu, t, a = item
            if -negu != self.util[t, a] or (t, a) in seen:
                continue
            seen.add((t, a))
            popped.append(item)
            if t_only is None or t == t_only:
                out.append((t, a))
        for item in popped:
            heapq.heappush(heap, item)
        return out

    def mlu(self, t=None):
        return float(self.util.max() if t is None else self.util[t].max())

    def evaluate(self, d, new_paths):
        """Effect of giving demand d the paths new_paths {t: waypoints}.
        Returns (status, delta) where status is -1/0/1 from lex_compare, or None if a path is unroutable."""
        parts_t, parts_u, olds, news, deltas = [], [], [], [], []
        for t, wps in new_paths.items():
            new = self._contrib(d, t, wps)
            if new is None:
                return None, None
            old = self.contrib[t][d]
            u, dv = self._merge(old, new)
            cur = self.util[t, u]
            olds.append(cur)
            news.append(cur + dv)
            deltas.append((t, wps, new, u, dv))
        status = lex_compare(np.concatenate(olds), np.concatenate(news))
        return status, deltas

    def _merge(self, old, new):
        oa, na = old[0], new[0]
        mark, scr = self._mark, self._scratch
        mark[oa] = True
        extra = na[~mark[na]]
        mark[oa] = False
        u = np.concatenate((oa, extra)) if len(extra) else oa
        scr[oa] -= old[1]
        scr[na] += new[1]
        dv = scr[u]
        scr[u] = 0.0
        return u, dv

    def peak_after(self, deltas):
        """Exact MLU over all time steps after a tentative move."""
        best = 0.0
        saved = []
        for t, _, _, u, dv in deltas:
            saved.append((t, u, self.util[t, u].copy()))
            self.util[t, u] += dv
        best = float(self.util.max())
        for t, u, old in saved:
            self.util[t, u] = old
        return best

    def apply(self, d, deltas):
        if self.record is not None:
            self.record.append(d)
        for t, wps, new, u, dv in deltas:
            self._unregister(t, d, self.contrib[t][d])
            self.util[t, u] += dv
            self.contrib[t][d] = new
            self.paths[t][d] = tuple(wps)
            self._register(t, d, new)
            for a, val in zip(u.tolist(), self.util[t, u].tolist()):
                heapq.heappush(self.heap, (-val, t, a))
        self.moves += 1
        if len(self.heap) > 8 * self.util.size:
            self._rebuild_heap()

    def set_path(self, d, new_paths):
        status, deltas = self.evaluate(d, new_paths)
        if deltas is None:
            return False
        self.apply(d, deltas)
        return True

    def sorted_loads(self, decimals=None):
        v = np.sort(self.util.ravel())[::-1]
        return np.round(v, decimals) if decimals is not None else v

    def recompute(self):
        """Full recomputation, used to check the incremental bookkeeping."""
        out = np.zeros_like(self.util)
        for t in range(self.inst.h):
            for d in range(self.inst.k):
                c = self._contrib(d, t, self.paths[t][d])
                np.add.at(out[t], c[0], c[1])
        return out

    def budget_used(self, t):
        inst = self.inst
        return sum(change_cost(int(inst.src[d]), int(inst.dst[d]), self.paths[t - 1][d], self.paths[t][d])
                   for d in range(inst.k))


def lex_less(a, b, tol=TOL):
    """True if sorted load vector a is lexicographically smaller than b."""
    diff = a - b
    nz = np.flatnonzero(np.abs(diff) > tol)
    return len(nz) > 0 and diff[nz[0]] < 0
