"""LP bound with a long time limit for instances above the default size cap; merges into exp_bounds.json."""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))

from run_experiments import load  # noqa: E402
from srte.bounds import lp_bound  # noqa: E402
from srte.ecmp import SplitEngine  # noqa: E402


def main(name, limit):
    inst = load(name)
    eng = SplitEngine(inst)
    t0 = time.perf_counter()
    lp = [lp_bound(inst, eng, t, limit)["bound"] for t in range(inst.h)]
    out = {"instance": name, "lp": lp, "lp_s": time.perf_counter() - t0}
    with open(os.path.join(ROOT, "results", f"lp_extra_{name}.json"), "w") as f:
        json.dump(out, f)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
