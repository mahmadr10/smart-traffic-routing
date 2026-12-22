import argparse
import json
import os
import sys
import time

from srte import solution
from srte.instance import Instance, find_dataset
from srte.solve import solve

HERE = os.path.dirname(os.path.abspath(__file__))


def run_one(inst, out_file, args):
    st, stats = solve(inst, time_limit=args.time, seed=args.seed, shortlist=args.shortlist)
    solution.write(inst, st.paths, out_file)
    chk = solution.check(inst, out_file, engine=st.eng)
    print(f"{inst.name}: routers={inst.n} links={inst.m} demands={inst.k} budget={inst.budget[1:]}")
    print(f"  MLU shortest paths {stats['mlu_spr']:.6f} -> ours {stats['mlu']:.6f} "
          f"(per step {[round(x, 6) for x in stats['mlu_per_t']]})")
    print(f"  budget used {stats['budget_used']}, demands with waypoints {stats['waypoint_demands']}, "
          f"time {stats['time']:.1f}s, valid={chk['valid']}")
    if not chk["valid"]:
        print("  problems:", chk["errors"])
    return chk["valid"]


def main():
    ap = argparse.ArgumentParser(description="Segment routing planner for maintenance windows (ROADEF 2026 format)")
    ap.add_argument("--net")
    ap.add_argument("--tm")
    ap.add_argument("--scenario")
    ap.add_argument("--out", help="output srpaths file (with --net/--tm/--scenario)")
    ap.add_argument("--instance", nargs="*", help="instance names such as setA-04, or 'all'")
    ap.add_argument("--data", help="folder holding the instance files (found automatically if left out)")
    ap.add_argument("--out-dir", default=os.path.join(HERE, "output"),
                    help="where solutions go (default output/, the submitted ones in results/solutions/ are kept)")
    ap.add_argument("--time", type=float, default=45.0, help="search time limit in seconds")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--shortlist", type=int, default=20)
    args = ap.parse_args()

    if args.net:
        if not (args.tm and args.scenario):
            ap.error("--net needs --tm and --scenario as well")
        if not args.out:
            base = os.path.basename(args.net)
            base = base[:-9] if base.endswith("-net.json") else os.path.splitext(base)[0]
            os.makedirs(args.out_dir, exist_ok=True)
            args.out = os.path.join(args.out_dir, base + "-srpaths.json")
        inst = Instance.from_files(args.net, args.tm, args.scenario, name=os.path.basename(args.out))
        ok = run_one(inst, args.out, args)
        sys.exit(0 if ok else 1)

    if args.data is None:
        args.data = find_dataset()
        if args.data is None:
            ap.error("dataset not found; pass --data <folder with setA-01-net.json ...> or set SRTE_DATA")
    names = args.instance or ["all"]
    if names == ["all"]:
        names = sorted({f[:-9] for f in os.listdir(args.data) if f.endswith("-net.json")})
    os.makedirs(args.out_dir, exist_ok=True)
    all_ok = True
    for name in names:
        inst = Instance.load(os.path.join(args.data, name))
        all_ok &= run_one(inst, os.path.join(args.out_dir, name + "-srpaths.json"), args)
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
