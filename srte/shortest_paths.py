import heapq

import numpy as np

INF = float("inf")


def reverse_adjacency(inst, up):
    radj = [[] for _ in range(inst.n)]
    for a in range(inst.m):
        if up[a]:
            radj[int(inst.head[a])].append((int(inst.tail[a]), inst.weight[a]))
    return radj


def dijkstra_to(radj, n, target):
    dist = [INF] * n
    dist[target] = 0.0
    heap = [(0.0, target)]
    done = [False] * n
    while heap:
        d, u = heapq.heappop(heap)
        if done[u]:
            continue
        done[u] = True
        for x, w in radj[u]:
            nd = d + w
            if nd < dist[x]:
                dist[x] = nd
                heapq.heappush(heap, (nd, x))
    return dist


def all_distances(inst, t, base=None):
    """D[x, v] = shortest distance from x to v in G_t. If base (the distances of
    time 0) is given, only targets whose shortest-path DAG used a down link are redone."""
    up = inst.up[t]
    radj = reverse_adjacency(inst, up)
    n = inst.n
    if base is None:
        D = np.empty((n, n))
        for v in range(n):
            D[:, v] = dijkstra_to(radj, n, v)
        return D, n
    D = base.copy()
    down = np.flatnonzero(~up)
    if len(down) == 0:
        return D, 0
    affected = np.zeros(n, dtype=bool)
    for a in down:
        x, y, w = inst.tail[a], inst.head[a], inst.weight[a]
        affected |= (base[y, :] + w == base[x, :])
    redo = np.flatnonzero(affected)
    for v in redo:
        D[:, v] = dijkstra_to(radj, n, int(v))
    return D, len(redo)


def floyd_warshall(inst, t):
    n = inst.n
    D = np.full((n, n), INF)
    np.fill_diagonal(D, 0.0)
    up = inst.up[t]
    for a in range(inst.m):
        if up[a]:
            x, y = inst.tail[a], inst.head[a]
            D[x, y] = min(D[x, y], inst.weight[a])
    for k in range(n):
        np.minimum(D, D[:, k:k + 1] + D[k:k + 1, :], out=D)
    return D


def bellman_ford_to(inst, t, target):
    up = inst.up[t]
    tail, head, w = inst.tail[up], inst.head[up], inst.weight[up]
    dist = [INF] * inst.n
    dist[target] = 0.0
    for _ in range(inst.n - 1):
        changed = False
        for x, y, c in zip(tail, head, w):
            dy = dist[y]
            if dy + c < dist[x]:
                dist[x] = dy + c
                changed = True
        if not changed:
            break
    return dist


class ForwardingGraphs:
    """Lazy per-target shortest-path DAGs in CSR form (arcs grouped by tail)."""

    def __init__(self, inst, t, D):
        self.inst = inst
        self.t = t
        self.D = D
        self.cache = {}

    def dag(self, v):
        g = self.cache.get(v)
        if g is not None:
            return g
        inst = self.inst
        dv = self.D[:, v]
        on = inst.up[self.t] & np.isfinite(dv[inst.tail]) & (dv[inst.head] + inst.weight == dv[inst.tail])
        arcs = np.flatnonzero(on)
        order = np.argsort(inst.tail[arcs], kind="stable")
        arcs = arcs[order]
        indptr = np.zeros(inst.n + 1, dtype=np.int64)
        np.add.at(indptr, inst.tail[arcs] + 1, 1)
        np.cumsum(indptr, out=indptr)
        g = (indptr, arcs.tolist())
        self.cache[v] = g
        return g
