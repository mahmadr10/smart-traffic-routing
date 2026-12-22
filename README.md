# Smart Traffic Routing During Maintenance

Segment routing with limited route changes, on the EURO/ROADEF 2026 challenge data (dataset A).
Design and Analysis of Algorithms Project, NUST SEECS.

Group: Nameer Ahmed (454029), Muhammad Ahmad (461348), Abdullah Hassan (479819).

Code repository: https://github.com/mahmadr10/smart-traffic-routing

## What it does

Given a network, a traffic matrix and a maintenance scenario, the solver picks up to two waypoints
for every demand at every time step so that the most loaded link (MLU) is as low as possible, while the
number of route changes between steps stays within the budget. It writes a solution file in the
official `srpaths` format.

The pipeline follows the design report:

| Part | File | Method |
|---|---|---|
| SP1 shortest distances | `srte/shortest_paths.py` | Dijkstra from every router, only affected destinations redone after a failure |
| SP2 ECMP split | `srte/ecmp.py` | DP over the shortest-path DAG, cached per segment and per path |
| SP3 load tracking | `srte/loads.py` | Incremental loads, lazy max-heap, lexicographic move test on touched links |
| SP4 waypoints | `srte/planner.py`, `srte/alternatives.py` | Simulated annealing, then busiest-link-first greedy and iterated local search on a detour-sorted shortlist |
| SP5 budgeted repair | `srte/planner.py` | Greedy by MLU drop per unit of budget |
| SP6 quality bounds | `srte/bounds.py`, `srte/exact.py` | LP on usable links, dominator cut bound, exact ILP (HiGHS), column generation and exact search on critical links; volume bound as an alternative |
| Alternatives | `srte/alternatives.py` | Simulated annealing, knapsack DP repair, re-optimise and truncate |

## Results on dataset A (45 s per instance, seed 0)

- All 20 solutions are accepted by the official checker; the budget is never exceeded.
- MLU is 42.6% lower than plain shortest-path routing on average.
- 16 of the 20 plans are proven optimal. On 12 of them the MLU equals the LP or dominator cut bound,
  which holds for any segment routing plan. On setA-02 and setA-03 it equals the exact ILP optimum, and on
  setA-13 and setA-14 the exact search on critical links proves it, both over plans with at most two
  waypoints (the limit the solver uses).
- On setA-04 the exact search found the optimum (MLU 0.581237, 0.3% below the solver's plan) within the
  budget. That plan is in `results/solutions_exact/` and is accepted by the official checker, so 17 of the
  20 instances have a proven optimal plan.
- Every instance runs in under 46 s and under 200 MB.

Per-instance numbers are in `results/summary_main.csv`; the report explains every experiment.

## Requirements

Python 3.10 or newer and the packages in `requirements.txt`:

```
pip install -r requirements.txt
```

The 60 files of dataset A (`setA-XX-net.json`, `-tm.json`, `-scenario.json`) are found automatically if
they are in `data/setA/` inside this folder (where the submission puts them), or in the challenge folder
`challenge-roadef-2026-v1.1.0 (1)/challenge-roadef-2026-v1.1.0/setA/` next to this folder or one level
above it. Otherwise pass `--data <folder>` or set the `SRTE_DATA` environment variable. The dataset is
only read, never written.

## Running

Solve one instance (the solution goes to `output/`; the submitted solutions in `results/solutions/` are
never overwritten):

```
python run.py --instance setA-04
```

Solve all 20 instances of set A with a 45 s search limit each:

```
python run.py --instance all --time 45
```

Use the challenge's own command format:

```
python run.py --net X-net.json --tm X-tm.json --scenario X-scenario.json --out X-srpaths.json
```

Without `--out` the file is written to `output/X-srpaths.json`.

Options: `--time` search limit in seconds (default 45), `--seed` (default 0), `--shortlist` waypoints
tried per demand (default 20).

## Tests

```
python -m unittest discover -s tests -v
```

The 16 tests include the worked example of the challenge subject (split ratios of its Table 2, the load
0.3125, the MLU drop from 0.4375 to 0.375 with waypoint v4, and the budget distances of its Table 1),
and checks of the LP, cut, volume, ILP and critical-link bounds against random plans, the solver and each other.

## Validation with the official checker

`srte/solution.py` contains a Python re-implementation of the checker rules, and every run checks its
own output with it. To run Orange's official C++ checker as well (needs Docker and git):

```
bash scripts/validate_official.sh "../challenge-roadef-2026-v1.1.0 (1)/challenge-roadef-2026-v1.1.0"
```

The script builds the checker from the sources shipped with the dataset inside a Debian container
(g++ 12) and writes one JSON result per instance to `results/official_checker.jsonl`.
`python experiments/compare_checkers.py` then compares the official numbers with ours.

## Reproducing the experiments

```
python experiments/run_experiments.py main ils ilsseeds seeds sa greedy first sashare timelimit shortlist repair budget sp1 sp2 sp3 bounds volume ilp exact --workers 4
python experiments/extra_lp.py setA-16 1500     # optional: LP bound beyond the default size cap
python experiments/make_figures.py
```

The full set takes about 2.5 hours on a 4-core laptop. `main` rewrites `results/solutions/`; every other
job only writes its own `results/exp_<job>.json`. Raw results are written to
`results/exp_*.json`, figures to `results/figures/` and a per-instance table to
`results/summary_main.csv`.

## Layout

```
run.py                  command line entry point
data/setA/              dataset A (in the submitted zip)
srte/                   solver package
experiments/            experiment harness, figures, checker comparison
tests/                  unit tests
scripts/                official checker build and validation
results/                solutions, raw results, figures, tables
results/solutions_exact/  the setA-04 plan found by the exact search
report/                 the final report (Word and PDF)
presentation/           the slides (PowerPoint and PDF)
```
