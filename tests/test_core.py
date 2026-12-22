import json
import os
import random
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from srte import solution  # noqa: E402
from srte.bounds import cut_bound, ilp_exact, lp_bound, usable_arcs, volume_bound  # noqa: E402
from srte.ecmp import SplitEngine  # noqa: E402
from srte.exact import colgen_bound, critical_link_search  # noqa: E402
from srte.instance import Instance  # noqa: E402
from srte.loads import LoadState, change_cost, lex_compare, lex_less  # noqa: E402
from srte.planner import Planner  # noqa: E402
from srte.shortest_paths import bellman_ford_to, floyd_warshall  # noqa: E402
from srte.solve import solve  # noqa: E402

LINKS = [(0, 1, 100, 400), (0, 2, 200, 300), (1, 3, 200, 200), (1, 4, 100, 200), (2, 4, 100, 400),
         (2, 6, 300, 200), (3, 5, 100, 200), (3, 4, 100, 200), (4, 5, 300, 200), (4, 6, 100, 200),
         (5, 6, 100, 200), (1, 0, 100, 400), (2, 0, 200, 300), (3, 1, 200, 200), (4, 1, 100, 200),
         (4, 2, 100, 400), (6, 2, 300, 200), (5, 3, 100, 200), (4, 3, 100, 200), (5, 4, 300, 200),
         (6, 4, 100, 200), (6, 5, 100, 200)]


def toy():
    """The 'toy' instance of the challenge subject (Section 4)."""
    net = {"directed": True, "multigraph": False,
           "nodes": [{"name": c, "id": i} for i, c in enumerate("ABCDEFG")],
           "links": [{"id": i, "from": a, "to": b, "metric": w, "capacity": c} for i, (a, b, w, c) in enumerate(LINKS)]}
    tm = {"num_time_slots": 2, "demands": [{"v": [50.0, 100.0], "s": 0, "t": 5}, {"v": [100.0, 50.0], "s": 2, "t": 5}]}
    sc = {"max_segments": 4, "budget": [{"t": 1, "value": 20}], "interventions": [{"t": 1, "links": [2, 3]}]}
    return Instance("toy", net, tm, sc)


class ToyInstance(unittest.TestCase):
    def setUp(self):
        self.inst = toy()
        self.eng = SplitEngine(self.inst)

    def ratio(self, u, v, a, b):
        arcs, frac = self.eng.split(0, u, v)
        target = self.inst.arc_of[(a, b)]
        return float(frac[arcs == target].sum())

    def test_split_coefficients_table2(self):
        expected0 = {(0, 1): 1, (0, 2): 0, (1, 3): .5, (1, 4): .5, (2, 4): 0, (3, 5): .75, (4, 3): .25,
                     (4, 6): .25, (6, 5): .25, (4, 5): 0}
        expected1 = {(0, 1): 0, (2, 4): 1, (3, 5): .5, (4, 3): .5, (4, 6): .5, (6, 5): .5, (4, 5): 0}
        for (a, b), r in expected0.items():
            self.assertAlmostEqual(self.ratio(0, 5, a, b), r)
        for (a, b), r in expected1.items():
            self.assertAlmostEqual(self.ratio(2, 5, a, b), r)

    def test_split_conserves_flow(self):
        inst = self.inst
        for u in range(inst.n):
            for v in range(inst.n):
                if u == v:
                    continue
                arcs, frac = self.eng.split(0, u, v)
                into_v = frac[inst.head[arcs] == v].sum()
                out_u = frac[inst.tail[arcs] == u].sum()
                self.assertAlmostEqual(into_v, 1.0)
                self.assertAlmostEqual(out_u, 1.0)

    def test_load_example(self):
        st = LoadState(self.inst, self.eng)
        a = self.inst.arc_of[(4, 6)]
        self.assertAlmostEqual(st.util[0, a], 0.3125)
        self.assertAlmostEqual(st.mlu(), 0.4375)

    def test_waypoint_example(self):
        st = LoadState(self.inst, self.eng)
        st.set_path(0, {0: (4,)})
        self.assertAlmostEqual(st.mlu(), 0.375)

    def test_down_links_carry_nothing(self):
        st = LoadState(self.inst, self.eng)
        for a in self.inst.down[1]:
            self.assertEqual(st.util[1, a], 0.0)

    def test_budget_distance_table1(self):
        s, t = 0, 9
        self.assertEqual(change_cost(s, t, (5,), ()), 3)
        self.assertEqual(change_cost(s, t, (1, 2), (1,)), 3)
        self.assertEqual(change_cost(s, t, (1, 2), (2, 1)), 6)
        self.assertEqual(change_cost(s, t, (1,), (2,)), 4)
        self.assertEqual(change_cost(s, t, (1,), (1,)), 0)

    def test_distances_agree(self):
        from srte.shortest_paths import all_distances
        for t in range(2):
            D, _ = all_distances(self.inst, t)
            self.assertTrue(np.allclose(D, floyd_warshall(self.inst, t)))
            B = np.column_stack([bellman_ford_to(self.inst, t, v) for v in range(self.inst.n)])
            self.assertTrue(np.allclose(D, B))

    def test_solver_and_checker(self):
        st, stats = solve(self.inst, time_limit=2)
        self.assertLessEqual(stats["mlu"], 0.4375 + 1e-12)
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "toy-srpaths.json")
            solution.write(self.inst, st.paths, f)
            chk = solution.check(self.inst, f)
        self.assertTrue(chk["valid"])
        self.assertAlmostEqual(max(chk["mlu"]), stats["mlu"])
        self.assertLessEqual(chk["total_cost"], 20)


class Properties(unittest.TestCase):
    def test_lex_compare_on_touched_arcs_matches_full_vector(self):
        rng = np.random.default_rng(3)
        for _ in range(500):
            u = rng.random(30)
            idx = rng.choice(30, 5, replace=False)
            new = u.copy()
            new[idx] = rng.random(5)
            full_better = lex_less(np.sort(new)[::-1], np.sort(u)[::-1])
            self.assertEqual(lex_compare(u[idx], new[idx]) == -1, full_better)

    def test_incremental_loads_equal_recompute(self):
        inst = toy()
        st = LoadState(inst, SplitEngine(inst))
        rng = random.Random(5)
        nodes = list(range(inst.n))
        for _ in range(200):
            d = rng.randrange(inst.k)
            s, e = int(inst.src[d]), int(inst.dst[d])
            pool = [w for w in nodes if w not in (s, e)]
            k = rng.randrange(3)
            wps = tuple(rng.sample(pool, k))
            st.set_path(d, {t: wps for t in range(inst.h)})
            self.assertTrue(np.allclose(st.recompute(), st.util, atol=1e-12))
            t, a = st.busiest()
            self.assertAlmostEqual(st.util[t, a], st.util.max())

    def test_repair_respects_budget(self):
        inst = toy()
        for b in [0, 3, 4, 7, 20]:
            ib = inst.with_budget(b)
            st = LoadState(ib, SplitEngine(ib))
            pl = Planner(st)
            import time
            pl.robust_plan(time.perf_counter() + 0.5, time.perf_counter() + 1)
            pl.repair(1, time.perf_counter() + 5)
            self.assertLessEqual(st.budget_used(1), b)

    def test_written_file_format(self):
        inst = toy()
        paths = [[(4,), ()], [(4,), ()]]
        doc = solution.to_json(inst, paths)
        self.assertEqual(doc, {"srpaths": [{"d": 0, "t": 0, "w": [4]}, {"d": 0, "t": 1, "w": [4]}]})
        json.dumps(doc)


def random_plans(inst, count, seed):
    rng = random.Random(seed)
    for _ in range(count):
        paths = []
        for d in range(inst.k):
            s, e = int(inst.src[d]), int(inst.dst[d])
            pool = [w for w in range(inst.n) if w not in (s, e)]
            paths.append(tuple(rng.sample(pool, rng.randrange(3))))
        yield paths


class Bounds(unittest.TestCase):
    """A lower bound is valid only if no routable plan goes below it, so every bound is checked
    against random plans, against the solver, and against the exact ILP."""

    def setUp(self):
        self.inst = toy()
        self.eng = SplitEngine(self.inst)

    def plan_loads(self, paths):
        st = LoadState(self.inst, self.eng)
        for d, p in enumerate(paths):
            if any(self.eng.path_unit(t, int(self.inst.src[d]), p, int(self.inst.dst[d])) is None
                   for t in range(self.inst.h)):
                return None
            st.set_path(d, {t: p for t in range(self.inst.h)})
        return st.util

    def test_unusable_arcs_never_loaded(self):
        for paths in random_plans(self.inst, 100, 7):
            util = self.plan_loads(paths)
            if util is None:
                continue
            for t in range(self.inst.h):
                self.assertTrue(np.all(util[t, ~usable_arcs(self.inst, self.eng, t)] == 0))

    def test_bounds_below_every_plan(self):
        b = {t: (lp_bound(self.inst, self.eng, t)["bound"], cut_bound(self.inst, self.eng, t)[0],
                 volume_bound(self.inst, self.eng, t)) for t in range(self.inst.h)}
        seen = 0
        for paths in random_plans(self.inst, 300, 11):
            util = self.plan_loads(paths)
            if util is None:
                continue
            seen += 1
            for t in range(self.inst.h):
                for v in b[t]:
                    self.assertLessEqual(v, util[t].max() + 1e-9)
        self.assertGreater(seen, 50)
        for t in range(self.inst.h):
            self.assertLessEqual(b[t][2], b[t][0] + 1e-9)

    def test_ilp_between_bounds_and_solver(self):
        r = ilp_exact(self.inst, self.eng, time_limit=60)
        self.assertEqual(r["status"], "Optimal")
        st, stats = solve(self.inst, time_limit=2)
        self.assertLessEqual(r["objective"], stats["mlu"] + 1e-9)
        for t in range(self.inst.h):
            self.assertLessEqual(lp_bound(self.inst, self.eng, t)["bound"], r["objective"] + 1e-9)
            self.assertLessEqual(cut_bound(self.inst, self.eng, t)[0], r["objective"] + 1e-9)
        util = self.plan_loads([r["paths"][0][d] for d in range(self.inst.k)])
        if r["paths"][0] == r["paths"][1]:
            self.assertAlmostEqual(util.max(), r["objective"])
        chk_paths = [[tuple(p) for p in r["paths"][t]] for t in range(self.inst.h)]
        cost = sum(change_cost(int(self.inst.src[d]), int(self.inst.dst[d]), chk_paths[0][d], chk_paths[1][d])
                   for d in range(self.inst.k))
        self.assertLessEqual(cost, self.inst.budget[1])

    def test_exact_search_matches_ilp(self):
        r = ilp_exact(self.inst, self.eng, time_limit=60)
        st, _ = solve(self.inst, time_limit=2)
        paths = [list(p) for p in st.paths]
        ex = critical_link_search(self.inst, self.eng, 1, paths, time_limit=60, first_links=1)
        self.assertTrue(ex["optimal"])
        self.assertLessEqual(ex["mlu"], r["objective"] + 1e-9)
        self.assertLessEqual(lp_bound(self.inst, self.eng, 1)["bound"], ex["mlu"] + 1e-9)
        cg = colgen_bound(self.inst, self.eng, 1, paths[1], 60)
        self.assertLessEqual(cg["bound"], ex["mlu"] + 1e-9)
        self.assertGreaterEqual(cg["bound"], lp_bound(self.inst, self.eng, 1)["bound"] - 1e-9)
        bud = critical_link_search(self.inst, self.eng, 1, paths, base_paths=paths[0], time_limit=60, first_links=1)
        self.assertTrue(bud["optimal"])
        plan = bud["plan"]
        used = sum(change_cost(int(self.inst.src[d]), int(self.inst.dst[d]), tuple(plan[0][d]), tuple(plan[1][d]))
                   for d in range(self.inst.k))
        self.assertLessEqual(used, self.inst.budget[1])


if __name__ == "__main__":
    unittest.main()
