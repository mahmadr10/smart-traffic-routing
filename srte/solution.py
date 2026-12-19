import json
import subprocess

import numpy as np

from .ecmp import SplitEngine


def to_json(inst, paths):
    """Only demands with waypoints are written. The official checker treats a missing entry and an
    explicit empty list differently when counting budget, so empty lists are never written."""
    rows = []
    for t in range(inst.h):
        for d in range(inst.k):
            wps = paths[t][d]
            if wps:
                rows.append({"d": d, "t": t, "w": [inst.node_ids[w] for w in wps]})
    return {"srpaths": rows}


def write(inst, paths, out_file):
    with open(out_file, "w") as f:
        json.dump(to_json(inst, paths), f)


def read(inst, sol_file):
    with open(sol_file) as f:
        doc = json.load(f)
    paths = [[()] * inst.k for _ in range(inst.h)]
    present = [[False] * inst.k for _ in range(inst.h)]
    for r in doc["srpaths"]:
        paths[r["t"]][r["d"]] = tuple(inst.node_index[w] for w in r["w"])
        present[r["t"]][r["d"]] = True
    return paths, present


def _official_dist(s, e, p, pres_p, q, pres_q):
    def nodes(w):
        return len(w) + 2

    def segs(w):
        seq = (s,) + w + (e,)
        return {(seq[i], seq[i + 1]) for i in range(len(seq) - 1)}

    if not pres_p:
        return nodes(q) if pres_q else 0
    if not pres_q:
        return nodes(p)
    return len(segs(p) ^ segs(q))


def check(inst, sol_file, engine=None):
    """Independent re-implementation of the official checker's validation and scoring."""
    paths, present = read(inst, sol_file)
    errors = []
    for t in range(inst.h):
        for d in range(inst.k):
            if len(paths[t][d]) + 1 > inst.max_segments:
                errors.append(f"too many segments d={d} t={t}")
    total_cost = 0
    costs = []
    for t in range(1, inst.h):
        c = sum(_official_dist(int(inst.src[d]), int(inst.dst[d]), paths[t - 1][d], present[t - 1][d],
                               paths[t][d], present[t][d]) for d in range(inst.k))
        costs.append(c)
        total_cost += c
        if c > inst.budget[t]:
            errors.append(f"budget exceeded at t={t}: {c} > {inst.budget[t]}")
    eng = engine or SplitEngine(inst)
    flow = np.zeros((inst.h, inst.m))
    for t in range(inst.h):
        for d in range(inst.k):
            r = eng.path_split(t, int(inst.src[d]), paths[t][d], int(inst.dst[d]))
            if r is None:
                errors.append(f"demand {d} not routable at t={t}")
                continue
            np.add.at(flow[t], r[0], r[1] * inst.vol[d, t])
    sat = flow / inst.cap
    return {
        "valid": not errors,
        "errors": errors[:10],
        "total_cost": total_cost,
        "cost_per_step": costs,
        "mlu": [float(sat[t].max()) for t in range(inst.h)],
        "sorted": np.sort(sat.ravel())[::-1],
    }


def official_check(checker_exe, prefix, sol_file):
    cmd = [checker_exe, "--net", prefix + "-net.json", "--tm", prefix + "-tm.json",
           "--scenario", prefix + "-scenario.json", "--srpaths", sol_file, "--max-decimal-places", "6"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    txt = out.stdout.replace("Infinity", "1e308")
    doc = json.loads(txt)
    res = {"valid": bool(doc.get("valid")), "total_cost": doc.get("total_cost")}
    if res["valid"]:
        res["mlu"] = [o["mlu"] for o in doc["objectives"]]
        res["sorted"] = np.array([s["sat"] for s in doc["saturations"]])
    return res
