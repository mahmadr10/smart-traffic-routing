import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from srte import solution  # noqa: E402
from srte.instance import Instance  # noqa: E402

DATA = os.path.join(ROOT, "..", "challenge-roadef-2026-v1.1.0 (1)", "challenge-roadef-2026-v1.1.0", "setA")


def main():
    src = os.path.join(ROOT, "results", "official_checker.jsonl")
    rows = []
    for line in open(src):
        rec = json.loads(line)
        name, off = rec["instance"], rec["result"]
        inst = Instance.load(os.path.join(DATA, name))
        mine = solution.check(inst, os.path.join(ROOT, "results", "solutions", name + "-srpaths.json"))
        off_mlu = [o["mlu"] for o in off.get("objectives", [])]
        off_sorted = np.array([s["sat"] for s in off.get("saturations", [])])
        my_sorted = np.round(mine["sorted"], 6)
        rows.append({
            "instance": name, "official_valid": off["valid"], "our_valid": mine["valid"],
            "official_cost": off.get("total_cost"), "our_cost": mine["total_cost"], "budget": inst.budget[1],
            "official_mlu": off_mlu, "our_mlu": [round(x, 6) for x in mine["mlu"]],
            "segments": off.get("total_segments"), "srpaths": off.get("total_srpaths"),
            "sorted_vector_max_diff": float(np.abs(off_sorted - my_sorted).max()) if len(off_sorted) else None,
        })
        print(rows[-1])
    with open(os.path.join(ROOT, "results", "checker_comparison.json"), "w") as f:
        json.dump(rows, f, indent=1)
    ok = all(r["official_valid"] and r["our_valid"] and r["official_cost"] == r["our_cost"] for r in rows)
    print("all valid and costs agree:", ok)


if __name__ == "__main__":
    main()
