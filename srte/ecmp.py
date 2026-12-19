import heapq

import numpy as np

from .shortest_paths import ForwardingGraphs, all_distances

EMPTY = (np.zeros(0, dtype=np.int64), np.zeros(0))


class SplitEngine:
    """SP1 + SP2: distance tables per time step and cached ECMP split ratios per segment."""

    def __init__(self, inst):
        self.inst = inst
        self.D = []
        self.fg = []
        self.cache = [dict() for _ in range(inst.h)]
        self.redone = []
        self.head = inst.head.tolist()
        for t in range(inst.h):
            base = self.D[0] if t > 0 and len(inst.down[t]) < inst.m else None
            D, redone = all_distances(inst, t, base)
            self.D.append(D)
            self.redone.append(redone)
            self.fg.append(ForwardingGraphs(inst, t, D))
        self._col = [dict() for _ in range(inst.h)]
        self.unit_cache = [dict() for _ in range(inst.h)]

    def reachable(self, t, u, v):
        return np.isfinite(self.D[t][u, v])

    def split(self, t, u, v):
        """Fraction of one unit sent u -> v that crosses each arc under ECMP in G_t.
        Returns (arcs, fractions) or None if v cannot be reached."""
        key = (u, v)
        hit = self.cache[t].get(key)
        if hit is not None:
            return hit
        if u == v:
            self.cache[t][key] = EMPTY
            return EMPTY
        D = self.D[t]
        if not np.isfinite(D[u, v]):
            return None
        col = self._col[t].get(v)
        if col is None:
            col = D[:, v].tolist()
            self._col[t][v] = col
        indptr, dag = self.fg[t].dag(v)
        head = self.head
        flow = {u: 1.0}
        heap = [(-col[u], u)]
        out_a, out_f = [], []
        while heap:
            _, x = heapq.heappop(heap)
            if x == v:
                continue
            lo, hi = indptr[x], indptr[x + 1]
            share = flow[x] / (hi - lo)
            for a in dag[lo:hi]:
                out_a.append(a)
                out_f.append(share)
                y = head[a]
                if y in flow:
                    flow[y] += share
                else:
                    flow[y] = share
                    heapq.heappush(heap, (-col[y], y))
        res = (np.array(out_a, dtype=np.int64), np.array(out_f))
        self.cache[t][key] = res
        return res

    def path_split(self, t, s, wps, d):
        """Concatenate the segment splits of the segment path s, wps..., d."""
        nodes = (s,) + tuple(wps) + (d,)
        parts_a, parts_f = [], []
        for i in range(len(nodes) - 1):
            r = self.split(t, nodes[i], nodes[i + 1])
            if r is None:
                return None
            parts_a.append(r[0])
            parts_f.append(r[1])
        if len(parts_a) == 1:
            return parts_a[0], parts_f[0]
        return np.concatenate(parts_a), np.concatenate(parts_f)

    def path_unit(self, t, s, wps, d):
        """Aggregated split of a whole segment path: each arc listed once."""
        key = (s, wps, d)
        cache = self.unit_cache[t]
        hit = cache.get(key)
        if hit is not None:
            return hit
        r = self.path_split(t, s, wps, d)
        if r is not None and len(wps) > 0 and len(r[0]):
            u, inv = np.unique(r[0], return_inverse=True)
            r = (u, np.bincount(inv, r[1]))
        if len(cache) > 400000:
            cache.clear()
        cache[key] = r
        return r

    def cache_size(self):
        return sum(len(c) for c in self.cache)
