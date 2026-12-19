import json
import os
import sys

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
sys.path.insert(0, HERE)

from docxkit import Report, _set_font  # noqa: E402

import results_section  # noqa: E402


def loc(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def title_page(r):
    d = r.doc
    for _ in range(3):
        d.add_paragraph()
    tbl = d.add_table(rows=1, cols=2)
    tbl.alignment = 1
    for cell, img in zip(tbl.rows[0].cells, ["nust.png", "seecs.png"]):
        par = cell.paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.add_run().add_picture(os.path.join(HERE, "assets", img), width=Cm(3.3))
    d.add_paragraph()
    r.p("School of Electrical Engineering and Computer Science", "center", 12, 0)
    r.p("National University of Sciences & Technology (NUST), Islamabad", "center", 12, 18)
    r.p("**FINAL PROJECT REPORT**", "center", 16, 0)
    r.p("Design and Analysis of Algorithms Project", "center", 11, 18)
    r.p("**Smart Traffic Routing in an Internet Network During Maintenance**", "center", 15, 0)
    r.p("**Segment Routing with Limited Route Changes**", "center", 12, 18)
    r.p("Design and Analysis of Algorithms (BSDS, Semester 7)", "center", 12, 40)
    r.p("Submitted by:", "center", 14, 4)
    for name in ["1. Nameer Ahmed (454029)", "2. Muhammad Ahmad (461348)", "3. Abdullah Hassan (479819)"]:
        r.p(f"**{name}**", "center", 14, 0)
    r.page_break()


def sec_problem(r):
    r.h1("Problem Statement")
    r.h2("1.1 Background")
    r.p("An Internet provider runs a network of routers connected by one-way links. Every link has a capacity "
        "and a weight set by the operator. Traffic normally takes the path with the smallest total weight. If two "
        "or more paths have the same weight, the traffic is split equally between them. This is called ECMP "
        "(Equal-Cost Multi-Path). The rule is simple, but it does not look at how busy a link is. So a few links "
        "end up carrying most of the traffic while others stay almost empty. It gets worse when some links are "
        "switched off for maintenance.")
    r.p("Segment routing is a cheap fix. We can tell a demand to pass through one or more chosen routers, called "
        "waypoints, on its way (for example s → w → t). Each part of the trip, called a segment, still follows "
        "shortest paths with ECMP, so no router weights have to change. Our job is to pick the waypoints for every "
        "demand at every time step of a maintenance plan, so that the busiest link is as empty as possible. At the "
        "same time, only a limited number of routes may change from one step to the next.")
    r.p("The problem and the data come from the EURO/ROADEF 2026 Challenge by Orange Research [1]. We use "
        "dataset A, as planned in our design report. The design report (Assignment 03) covered Modules 1 and 2. "
        "This report adds the implementation, the analysis, the experiments and the conclusions (Modules 3 to 5). "
        "It also explains two parts of the design that we changed after testing (Sections 3.3 and 3.4).")

    r.h2("1.2 Inputs and Outputs")
    r.table("io", "Inputs and outputs", ["Item", "Content"], [
        ["Network file", "Routers and one-way links. Each link has an id, a weight (metric) and a capacity."],
        ["Traffic file", "Demands (source, destination) with one traffic amount for each time step."],
        ["Scenario file", "Links that are down at each time step, the change budget κ(t) of each step and the "
                          "largest number of segments allowed per path (6 in dataset A)."],
        ["Output", "An srpaths JSON file: the list of waypoints for each demand and time step "
                   "(an empty list means the normal shortest path)."],
        ["Reported", "Link loads, MLU per time step, budget used, running time and peak memory."],
    ], [3.5, 12.5])

    r.h2("1.3 Constraints")
    r.bullets([
        "Every path starts at the source of its demand and ends at its destination. Each demand uses exactly one "
        "path per time step.",
        "A path may have at most max_segments segments. We use at most two waypoints (three segments), so this "
        "always holds.",
        "A link that is down at time t carries no traffic at time t.",
        "The number of segment changes between step t-1 and step t must not go over κ(t).",
    ])

    r.h2("1.4 Stakeholders and Conflicting Goals")
    r.table("stake", "Stakeholders and the trade-offs they cause", ["Stakeholder", "Wants", "Conflicts with"], [
        ["Network operator", "Lowest MLU at every step", "Lowering MLU after a failure needs route changes"],
        ["Field engineers", "Few reconfigurations", "A small budget leaves some congestion after the failure"],
        ["Customers", "Short paths, low delay", "Waypoints make paths longer"],
        ["Planning team", "Answers in under a minute", "Proving the best answer takes much longer (Section 7.3)"],
    ], [3.4, 5.2, 7.4])
    r.p("We handle these conflicts in a simple way. MLU comes first, because the operator and the challenge both "
        "rank on it. The budget is a hard limit and is never broken. Path length is kept in check because waypoints "
        "are always taken from a list sorted by detour, so short paths are tried first. Running time is capped by a "
        "time limit, and we measure how much each extra second helps (Section 7.5).")

    r.h2("1.5 Performance Targets")
    r.p("These targets were set in the design report. Section 8 checks each one against our measurements.")
    r.table("targets", "Performance targets", ["Target", "Value"], [
        ["Valid solutions (official checker)", "100% of dataset A"],
        ["Budget respected", "Always"],
        ["MLU improvement over shortest-path routing", "At least 15% on average"],
        ["Gap to best possible answer on small instances", "Within 5%"],
        ["Running time per instance", "Under 60 seconds"],
        ["Memory", "Under 2 GB"],
    ], [9, 7])

    r.h2("1.6 Why the Problem is Hard")
    r.bullets([
        "**Too many choices.** With n = 400 routers, each demand has about 400 one-waypoint paths and 160,000 "
        "two-waypoint paths, and dataset A has up to 6,000 demands.",
        "**NP-hard.** Even choosing one waypoint per demand to lower the busiest link is NP-hard, so we do not "
        "expect a fast exact method.",
        "**Everything is connected.** Moving one demand changes the load on many links. The goal is a maximum, so "
        "the effect of one move depends on all the others.",
        "**Linked time steps.** The plan for step 0 is carried into the maintenance step. Three instances have a "
        "budget of 1, so nothing can change after the failure and step 0 must already work for both steps.",
    ])


def sec_model(r):
    r.h1("Formal Model")
    r.h2("2.1 Notation")
    r.table("notation", "Notation", ["Symbol", "Meaning"], [
        ["G = (V, A)", "Directed network; n = |V| routers, m = |A| links"],
        ["w(a), c(a)", "Weight and capacity of link a"],
        ["T = {0, ..., h-1}", "Time steps (h = 2 in dataset A); step 0 has no failure"],
        ["q(t), G_t", "Links down at step t, and the network without them"],
        ["D, k = |D|", "Demands d = (s_d, t_d) with traffic amount v(d, t)"],
        ["dist_t(u, v)", "Shortest distance from u to v in G_t"],
        ["r(u, v, a, t)", "Share of one unit of flow u → v that crosses link a in G_t under ECMP"],
        ["p(d, t)", "Waypoint list of demand d at step t"],
        ["κ(t)", "Change budget of step t"],
    ], [4, 12])

    r.h2("2.2 Decisions, Loads and Objective")
    r.p("For each demand and step we choose p(d, t). It is one of three kinds: no waypoint (s → t), one waypoint "
        "(s → w → t) or two waypoints (s → w1 → w2 → t). The segments are the consecutive pairs in this list. The "
        "load of link a at step t is")
    r.equation("load(a, t) = (1 / c(a)) · Σ_d Σ_(i,j) ∈ seg(p(d,t)) v(d, t) · r(i, j, a, t)")
    r.p("and MLU(t) is the largest load at step t. The challenge ranks solutions by taking all loads load(a, t), "
        "for every link and every step, sorting them from largest to smallest and comparing these lists one entry "
        "at a time (lexicographic order) [1]. The first entry is the overall MLU, which is our main measure. The "
        "other entries break ties, and our search uses them too (Section 3.3).")

    r.h2("2.3 Budget Rule")
    r.p("The cost of changing a demand from path p to path q is the number of segments that are in one path but "
        "not in the other: |seg(p) Δ seg(q)|. Changing s → t into s → w → t costs 3, swapping one waypoint for "
        "another costs 4, and reversing two waypoints costs 6. For every step t ≥ 1, the total cost over all "
        "demands must be at most κ(t).")

    r.h2("2.4 Details Checked Against the Official Checker")
    r.p("We read the source code of the official checker and of the networktools library it uses, compiled it, "
        "and made our model match it. Four details matter in practice:")
    r.bullets([
        "**Down links.** The checker gives a down link an infinite weight, so Dijkstra just skips it. We remove it "
        "from G_t, which has the same effect.",
        "**Exact ties.** ECMP next hops are the links (x, y) with dist(y, v) + w(x, y) = dist(x, v), compared "
        "exactly in floating point. Four instances have decimal weights, so we use the same exact test (no "
        "tolerance). This way our loads match the checker exactly.",
        "**Missing entries.** In the solution file, a demand with no entry and a demand with an empty list both "
        "mean shortest-path routing. But the checker charges budget differently for them (an empty entry next to a "
        "missing one costs 2). So we never write empty lists, and the checker's cost then equals "
        "|seg(p) Δ seg(q)| exactly.",
        "**Usable links.** A link (x, y) can carry segment-routed traffic only if it is itself a shortest path from "
        "x to y, that is w(x, y) = dist_t(x, y). If not, it lies on no shortest path between any two routers. In "
        "setA-20, 135 of the 2,000 links can never be used for this reason. This fact turned out to be the key to "
        "strong lower bounds (Section 3.4).",
    ])
    r.p("We also assume, as the data allows, that all weights are positive, that every destination can still be "
        "reached after the failure, and that the traffic for all steps is known in advance.")

    r.h2("2.5 Dataset")
    r.p("Dataset A has 20 instances. All have h = 2 and exactly one link down at step 1. Sizes range from 20 "
        "routers, 80 links and 40 demands up to 400 routers, 2,000 links and 6,000 demands. Budgets at step 1 range "
        "from 1 (setA-05, 10 and 17, where no change is possible) to 90. In every instance the capacities are "
        "scaled so that plain shortest-path routing gives an MLU of exactly 1.0. So the MLU of a plan can be read "
        "directly as the share of the original peak that is left.")


def sec_design(r):
    r.h1("Algorithm Selection and Justification")
    r.h2("3.1 Techniques Used")
    r.table("tech", "Course techniques and where they are used", ["Technique", "Use in the solution"], [
        ["Graph algorithms", "Dijkstra from every router, reused after a failure (SP1); shortest-path DAGs; "
                             "dominator trees for the cut bound (SP6)"],
        ["Sorting and data structures", "Binary heaps inside Dijkstra and ECMP; lazy max-heap of link loads (SP3); "
                                        "candidate lists sorted by detour (SP4); hash-map caches"],
        ["Dynamic programming", "ECMP split ratios over the DAG in topological order (SP2); multiple-choice "
                                "knapsack as an alternative for SP5"],
        ["Greedy methods", "Busiest-link-first improvement (SP4); best benefit per unit of budget (SP5)"],
        ["Local search", "Simulated annealing and iterated local search on the same set of moves (SP4)"],
        ["Linear programming", "Multi-commodity flow lower bound (SP6); exact ILP on the three smallest instances"],
        ["NP-completeness", "Explains why SP4 uses a heuristic, with an exact method only where it is affordable"],
    ], [4.2, 11.8])

    r.h2("3.2 Final Design for Each Sub-problem")
    r.p("Each sub-problem keeps the algorithm chosen in the design report, unless our measurements showed a "
        "better option. We also coded the rejected alternatives, so that every choice is backed by measurements "
        "and not only by argument. Section 7 gives the numbers.")
    r.table("choices", "Chosen algorithm and the alternatives it was compared with",
            ["Sub-problem", "Chosen", "Alternatives coded and compared"], [
        ["SP1 Shortest distances", "Dijkstra from every router on the reversed graph; after a failure only the "
                                   "targets whose DAG used the failed link are recomputed",
         "Floyd-Warshall (vectorised), Bellman-Ford"],
        ["SP2 ECMP split", "DP over the shortest-path DAG in decreasing distance, cached per segment",
         "Listing all shortest paths; full precomputed table (memory estimate)"],
        ["SP3 Load tracking", "Update only the links a move touches; lazy max-heap for the busiest link",
         "Recomputing every load; re-sorting all loads"],
        ["SP4 Waypoints (hard part)", "Two stages on the same moves: simulated annealing (75% of the planning "
                                      "time), then busiest-link-first greedy and iterated local search with "
                                      "lexicographic acceptance; every move is scored on both steps",
         "Greedy + local search without annealing (design report version); annealing alone; greedy only; "
         "first-improvement greedy; plan scored on step 0 only; exact ILP (small instances)"],
        ["SP5 Budgeted repair", "Greedy by MLU drop per unit of budget, one change per demand",
         "Multiple-choice knapsack DP; re-optimise and cut down"],
        ["SP6 Quality bound", "LP on usable links only, plus a dominator cut bound, plus exact ILP on 3 instances",
         "LP on all links (as in the design report)"],
    ], [3.3, 6.6, 6.1], size=9.5)

    r.h2("3.3 What Changed in SP4 After Testing")
    r.p("The design report planned a greedy phase that would \"keep the first waypoint that lowers the busiest "
        "link\", followed by local search with random restarts. It rejected simulated annealing as the main "
        "method. Testing led to three changes.")
    r.bullets([
        "**Lexicographic acceptance.** If we only score the MLU, the search gets stuck as soon as the busiest link "
        "is one that no waypoint can help. This happens often in this data (Section 7.2). So we now accept a move "
        "when it makes the whole sorted list of loads smaller. This is the official ranking rule, and it lets the "
        "search keep working on the second, third and later links. Lemma 2 in Section 5 shows that this test only "
        "needs the links the move touches, so it is cheap.",
        "**Best of the shortlist instead of the first.** We tried both. Taking the best improving candidate was as "
        "good or better (Section 7.4), so it is the default. First improvement is still available as an option.",
        "**An annealing stage before the greedy.** On setA-19, one of the two instances with 6,000 demands, the "
        "greedy did not finish within the time limit. Plain simulated annealing, which we had rejected, found a "
        "lower MLU in the first runs (0.082 against 0.093). Annealing makes many cheap random moves and can get "
        "past flat regions where a strictly improving search stops. The greedy, on the other hand, is better at "
        "finishing: it pushes the whole sorted load list down and never ends worse than it started. So we combined "
        "them. Annealing uses the first 75% of the planning time and the lexicographic greedy and local search use "
        "the rest, with the same moves. A short test of the share (0.25, 0.5, 0.75 and 1.0) on the large instances "
        "favoured 0.75. We also tried the reverse order (greedy, then low-temperature annealing, then greedy "
        "again); it was worse on setA-19 and no better elsewhere. Single runs of a time-limited search change with "
        "the random seed, so Section 7.4 compares the old and new designs over three seeds.",
    ])

    r.h2("3.4 What Changed in SP6 After Testing")
    r.p("The design report planned a multi-commodity LP over all links as the lower bound. On setA-01 that LP gives "
        "0.56 while our plan reaches 0.929, which looks like a 66% gap. But the gap is not real. Some links can "
        "never carry segment-routed traffic (Section 2.4). Once they are removed, the same LP gives 0.929, which "
        "proves our plan is optimal. So we solve the LP on usable links only. The LP was also too slow on the "
        "largest instance (688 s for setA-20), so we added a second bound that takes only seconds. For each source "
        "we build the dominator tree of the usable graph. Any link that dominates a destination must carry the full "
        "traffic of that demand. For each instance we report the best of the LP, the cut bound and the ILP dual "
        "bound.")


PSEUDO_PLAN = """
PLAN(deadline):
   every demand starts on its shortest path (no waypoint)
   ANNEAL(both steps, until 75% of the planning time)    # random shortlist moves
   GREEDY(both steps, all demands, until 87.5%)
   best = current plan
   while time < deadline:                          # iterated local search
      KICK: 2 to 5 random demands on the 3 hottest links get a random move
      GREEDY(both steps, all demands, deadline)
      if sorted load vector < best's: best = current plan
      else: restore best

GREEDY(steps, allowed, deadline):
   repeat until no move is found or time is up:
      for (t, a) in the 10 busiest (step, link) pairs from the max-heap:
         for d in demands on a at t, largest share first (at most 40):
            for p in MOVES(d, t, a):
               if LEX_BETTER(d, p on every step in steps):
                  keep the one with the lowest new peak
            if one was kept: apply it and restart from the busiest link
"""

PSEUDO_REPAIR = """
REPAIR(t):
   copy the plan of step t-1 into step t; used = 0; changed = {}
   while used + 3 <= budget(t):
      options = []
      for (t, a) in the 3 busiest links of step t:
         for d on a, not in changed:
            for p in MOVES(d, t, a):
               c = |seg(p) Δ seg(p(d, t-1))|
               if c > 0 and used + c <= budget(t) and LEX_BETTER(d, p at t):
                  gain = (MLU(t) drop, peak drop on touched links)
                  options.append(gain / c, d, p, c)
      if options is empty: stop
      apply the option with the largest gain per unit cost
      used += c; changed.add(d)
"""

PSEUDO_LEX = """
LEX_BETTER(d, new paths):
   old = contribution of d's current path on each step
   new = contribution of the new path (cached ECMP splits)
   U   = links touched by old or new;  delta = new - old on U
   return sorted_desc(load[U] + delta) <lex sorted_desc(load[U])
"""


def sec_impl(r):
    r.h1("Implementation")
    r.h2("4.1 Code Structure")
    r.p("The solver is written in Python 3.12 with NumPy. SciPy and HiGHS are used only for the LP and ILP bounds, "
        "and NetworkX only for dominator trees. Table 4.1 shows which file handles which sub-problem.")
    mods = [
        ["srte/instance.py", "Loader", "Reads the three JSON files; maps node ids to indices"],
        ["srte/shortest_paths.py", "SP1", "Dijkstra, reuse after a failure, Floyd-Warshall, Bellman-Ford, DAGs"],
        ["srte/ecmp.py", "SP2", "ECMP split DP with per-segment and per-path caches"],
        ["srte/loads.py", "SP3", "Incremental loads, lazy max-heap, lexicographic move test, budget cost"],
        ["srte/annealing.py", "SP4", "Annealing stage of the planner (also run alone as an alternative)"],
        ["srte/planner.py", "SP4, SP5", "Shortlists, greedy, iterated local search, repair, polish"],
        ["srte/alternatives.py", "SP5, SP3", "Knapsack DP and truncation repair, full recomputation"],
        ["srte/bounds.py", "SP6", "Pruned LP bound, dominator cut bound, exact ILP (HiGHS)"],
        ["srte/solution.py", "Writer/checker", "Writes srpaths files; our own copy of the checker rules"],
        ["srte/solve.py", "Pipeline", "Algorithm MAIN: phases, time split, statistics"],
        ["run.py", "CLI", "Solves one instance or the whole dataset"],
        ["experiments/*.py", "Evaluation", "Experiment scripts and figure generation"],
        ["tests/test_core.py", "Tests", "12 unit tests, including the worked example of the challenge"],
    ]
    for m in mods:
        try:
            m.append(str(loc(m[0]))) if "*" not in m[0] else m.append(
                str(loc("experiments/run_experiments.py") + loc("experiments/make_figures.py")))
        except OSError:
            m.append("")
    r.table("modules", "Source files", ["File", "Part", "Content", "Lines"], mods, [4.4, 2.4, 7.8, 1.4], size=9.5)

    r.h2("4.2 Data Structures")
    r.bullets([
        "**Distance tables.** One n × n NumPy array per step. For n = 400 this is 1.3 MB per step.",
        "**Forwarding DAGs.** For each destination v, the DAG links are found with one vectorised test over all "
        "links. They are stored in CSR form (an index array plus a list of links grouped by their start router). "
        "Each DAG is built the first time it is needed and then kept.",
        "**Split caches.** One dictionary maps (step, u, v) to the links and fractions of one segment. A second one "
        "maps (step, s, waypoints, t) to the merged split of a whole path. So each path is computed once and reused "
        "every time the search looks at it again.",
        "**Loads.** An h × m array of utilisations, the current contribution of every demand at every step, and, "
        "for each link, the demands that cross it with their share. The last one is used to list the demands on a "
        "busy link.",
        "**Lazy max-heap.** Entries (−load, step, link). After a move, the touched links are pushed again, and old "
        "entries are thrown away when they reach the top. The heap is rebuilt when it grows past 8hm entries.",
        "**Merging without sorting.** To combine the old and new contribution of a demand, we use a boolean mark "
        "array and a scratch array of size m, so no sorting is needed (the first version used np.unique).",
    ])

    r.h2("4.3 The Search in Detail")
    r.p("**Shortlist (CANDIDATES).** Take a demand s → t and a busy link a = (x, y) at step τ. A router w is a "
        "candidate if a is on no shortest path s → w and on no shortest path w → t. This is checked for all w in "
        "one vectorised line: a is on some shortest s → w path exactly when dist(s, x) + w(a) + dist(y, w) = "
        "dist(s, w). We keep the C = 20 candidates with the shortest s → w → t length (C was tuned in Section 7.5). "
        "For two waypoints we take the 6 best first and second waypoints, check the middle segment, and keep the 6 "
        "shortest pairs. Shortlists depend only on the network, not on the loads, so they are cached.")
    r.p("**Moves (MOVES).** For a demand the search tries: removing all waypoints, every single waypoint in the "
        "shortlist, the shortlisted pairs, and, if the demand already has one waypoint, adding a second one before "
        "or after it. This covers the add, remove and swap moves of the design.")
    r.p("**Planning ahead.** In the planning phase, a move gives the demand the same path at both steps and is "
        "judged on the loads of both steps together. Such a move costs no budget, so the plan for step 0 is built "
        "with the failure already in mind. Section 7.6 compares this with planning for step 0 alone.")
    r.p("**Annealing stage.** Each step picks one of the 5 busiest (step, link) pairs at random, then a random "
        "demand among the 20 largest on it, then a random path from its MOVES list. The energy is the MLU plus "
        "0.01 times the mean of the 10 largest loads, which separates plans that have the same MLU. A worse move "
        "is accepted with probability exp(−Δ/T). T falls geometrically from 5% to 0.01% of the starting energy. "
        "The best plan seen is kept and put back at the end if needed.")
    r.p("**Time split.** With a limit of L seconds, the planning phase gets 70% of the time left after the "
        "distance tables are built. Annealing uses the first 75% of that, and the greedy and the local search "
        "share the rest equally. Repair uses at most 90% of what is then left. A final polish, which only changes "
        "demands that repair did not touch and costs no budget, uses the rest. The default is L = 45 s, so loading "
        "plus solving stays under the 60 s target.")
    r.code("Algorithm 4.1: Final pseudocode of the planner (SP4)", PSEUDO_PLAN)
    r.code("Algorithm 4.2: Move test used by every phase", PSEUDO_LEX)
    r.code("Algorithm 4.3: Budgeted repair (SP5)", PSEUDO_REPAIR)

    r.h2("4.4 Validation Tools")
    r.p("We check results in two independent ways. First, solution.check is our own copy of the official rules "
        "(segment limit, budget using the checker's own distance function, routing of every demand, loads). "
        "Second, we built Orange's official checker from its C++ source with g++ 12 in a Debian container "
        "(scripts/validate_official.sh) and ran it on every solution file. On Windows the native build was blocked "
        "by Smart App Control, so the container is the reliable way to run it. Both checkers agree on every "
        "instance (Section 7.1).")


def sec_correct(r):
    r.h1("Correctness")
    r.p("This section shows three things: every exact part computes what it should, the heuristic parts always "
        "return a valid plan, and the bounds are valid. The unit tests listed at the end back these arguments.")
    r.h3("Lemma 1 (distances after a failure)")
    r.p("Let D_0 be the distances in G_0 and let link a = (x, y) go down. If a is not in the shortest-path DAG of "
        "destination v, that is D_0(y, v) + w(a) ≠ D_0(x, v), then every distance to v is the same in G_1 as in G_0. "
        "**Proof.** Removing a link can only make distances longer. For every router u there is a shortest u → v "
        "path inside the DAG of v, and that path does not use a. So it still exists in G_1, and the distance cannot "
        "grow. ∎ This means only the destinations whose DAG contains a must be recomputed. That ranges from 2 of "
        "200 destinations (setA-11) to 117 of 150 (setA-10), depending on how central the failed link is. On all 20 "
        "instances the reused table is identical to a full recomputation.")
    r.h3("Dijkstra and the ECMP split")
    r.p("With positive weights, Dijkstra's invariant holds: a router's distance is final once it leaves the heap. "
        "The split DP visits routers in decreasing distance to v. Every DAG link goes from a larger to a strictly "
        "smaller distance, so when router x is visited, all of its incoming flow has already arrived. x then passes "
        "on exactly what it received, split equally over its DAG out-links, which is the ECMP rule. Flow is "
        "conserved at every router, and every DAG router except v has at least one DAG out-link, so the full unit "
        "reaches v. The tests check conservation for all 42 pairs of the toy network and reproduce Table 2 of the "
        "challenge description.")
    r.h3("Lemma 2 (move test on touched links only)")
    r.p("Let L be the multiset of all loads, and let a move change the loads of a set U of links from O to N, "
        "with C = L \\ O unchanged. Then sort(C ∪ N) is lexicographically smaller than sort(C ∪ O) if and only if "
        "sort(N) is smaller than sort(O). **Proof.** For two multisets of the same size, the sorted lists first "
        "differ at the largest element of their symmetric difference, and the list that holds that element is the "
        "larger one. Adding C to both sides does not change the symmetric difference. ∎ So the test costs "
        "O(|U| log |U|) instead of O(hm log hm). A randomised test checks the lemma on 500 cases.")
    r.h3("Incremental loads")
    r.p("The load of a link is a sum of the contributions of all demands. So subtracting a demand's old "
        "contribution and adding its new one gives the same result as recomputing everything. At the end of every "
        "run the solver recomputes all loads from scratch and records the largest difference. It stayed below "
        "10⁻¹³ in every run, which is floating-point rounding.")
    r.h3("Greedy and local search: validity and termination")
    r.p("Every move replaces a demand's waypoint list with another list that starts after its source, ends before "
        "its destination, has at most two different waypoints (neither equal to the source or destination), and "
        "can be routed at every step (a candidate with an unreachable segment is rejected). So every plan along the "
        "way is valid. Each accepted greedy move strictly lowers the sorted load list, and there are only finitely "
        "many plans, so the greedy phase stops even without a time limit. The annealing stage may accept worse "
        "moves, but it keeps the best plan it has seen and returns it, and the greedy that follows never makes the "
        "plan worse. The local search keeps the best plan seen and only replaces it with a strictly better one, so "
        "the final plan is never worse than the greedy result. We do not claim optimality, since the problem is "
        "NP-hard. The bounds in Section 7.2 measure how close we are.")
    r.h3("Budget")
    r.p("Planning and polish moves give a demand the same path at every step, so they cost no budget. Repair only "
        "makes a change if its cost fits in what is left, and the cost is the exact segment symmetric difference. "
        "Since we never write empty lists, this equals the official checker's distance. Each repair costs at "
        "least 3, so at most ⌊κ/3⌋ changes are made and the loop ends.")
    r.h3("Bounds")
    r.p("**Usable links.** If a segment u → v sends flow over (x, y), then (x, y) lies on a shortest u → v path. So "
        "(x, y) is itself a shortest x → y path and w(x, y) = dist(x, y). Links that fail this test carry nothing "
        "in any segment-routed plan. **LP bound.** Any segment-routed plan, restricted to usable links, is a valid "
        "fractional multi-commodity flow with the same MLU, so the LP optimum cannot be higher. **Cut bound.** If "
        "link a dominates t in the usable graph from s, every s → t path crosses a, so every plan sends all of "
        "v(d, t) over a. The same holds for the total usable capacity leaving a source or entering a destination. "
        "**ILP.** It lists every path with at most two waypoints, models the budget with one variable per segment "
        "(z ≥ |y₁ − y₀|), and minimises MLU. Its optimum is the best possible MLU for that set of paths, and the "
        "HiGHS dual bound is a valid lower bound for that set.")
    r.h3("Unit tests")
    r.p("tests/test_core.py has 12 tests, and all of them pass. They cover: the ECMP ratios of the challenge's "
        "worked example; flow conservation; the example load 0.3125 and the MLU drop from 0.4375 to 0.375 with "
        "waypoint v4; down links; the five budget distances in Table 1 of the challenge; equal results from "
        "Dijkstra, Floyd-Warshall and Bellman-Ford; Lemma 2; incremental loads equal to recomputation over 200 "
        "random moves; the budget never exceeded for five budgets; and the output file format.")


def sec_complexity(r, extra):
    r.h1("Complexity Analysis")
    r.p("Notation: n routers, m links, k demands, h steps, C shortlist size, K busy links examined, U the number of "
        "demands examined on one link (at most 40), and L the number of links in a split, which was 3 to 12 on "
        "average in our data.")
    r.table("complexity", "Time and space of each part", ["Part", "Time", "Space"], [
        ["SP1 all-pairs Dijkstra", "O(h · n (n + m) log n); step 1 only for the affected destinations", "O(h n²)"],
        ["SP1 forwarding DAG of one destination", "O(m) vectorised, once per destination", "O(m)"],
        ["SP2 split of one segment", "O(L log L) the first time, O(1) when cached", "O(L) per cached segment"],
        ["SP3 evaluate one move", "O(h · L) to merge + O(h L log(h L)) for Lemma 2", "O(m) scratch"],
        ["SP3 apply one move", "O(h · L · log(hm)) heap pushes", "O(h · m) loads"],
        ["SP3 busiest link", "O(log(hm)) amortised", "O(hm) heap"],
        ["SP4 shortlist of one demand", "O(n + C² ) vectorised, cached", "O(C)"],
        ["SP4 one annealing step", "O(h · L log L) to evaluate + O(hm) for the energy", "O(m)"],
        ["SP4 one greedy round", "O(K · U · (C + C₂ + 8) · h · L log L)", "O(k · L · h)"],
        ["SP5 repair of one step", "O((κ/3) · 3U(C + C₂) · L log L)", "O(options)"],
        ["SP6 LP", "Polynomial (simplex in practice); |sources| · m variables", "O(|sources| · m)"],
        ["SP6 cut bound", "O(|sources| · (n + m) α)", "O(n + m)"],
        ["SP6 ILP", "Exponential in the worst case", "O(k · n² · h)"],
    ], [4.6, 7.6, 3.8], size=9.5)
    r2 = extra.get("sp1_r2")
    fit = f" Fitting the measured Dijkstra time against n(n+m)log₂n gives R² = {r2:.3f}" if r2 else ""
    r.p("Most of the running time goes to SP4, which is why it has a time limit. SP1 is cheap: for the largest "
        "instance, n(n+m)log₂n is about 8.3 million basic steps." + fit +
        ", so the measured growth follows the theory (Section 7.7). Most of the memory goes to the split caches. "
        "They only hold paths the search has actually looked at, which is far less than a full table for all "
        "pairs (Section 7.7).")


def contribution(r):
    r.h1("Individual Contribution Statement")
    r.p("All three members reviewed each other's code and report sections before submission. The split below "
        "follows the plan in the design report.")
    r.table("contrib", "Contribution of each member", ["Member", "Tasks performed"], [
        ["Nameer Ahmed (454029)", "Instance loader, SP1 shortest paths with reuse after a failure, SP2 ECMP split "
                                  "engine and caches, SP3 incremental load evaluator and max-heap, the solution "
                                  "writer, unit tests for these modules. Report Sections 1, 2 and 4.1 to 4.2."],
        ["Muhammad Ahmad (461348)", "SP4 planner (shortlists, annealing stage, greedy, iterated local search, "
                                    "lexicographic move test), SP5 budgeted repair, the SP4 and SP5 alternatives "
                                    "(simulated annealing, knapsack DP, truncation), tuning of the time split, "
                                    "shortlist size and first versus best improvement. Report Sections 3, 4.3 and 5."],
        ["Abdullah Hassan (479819)", "SP6 bounds (pruned LP, dominator cut bound, exact ILP), our checker and the "
                                     "official checker build in Docker, the experiment scripts, figures, complexity "
                                     "measurements, the presentation and the final assembly. Report Sections 6 to 9."],
    ], [4.2, 11.8])


def references(r):
    r.doc.add_heading("References", level=1)
    refs = [
        "[1] A. Benhamiche, Y. Carlinet, M. Chopin, E. Gourdin, N. Perrot. Challenge EURO/ROADEF 2026, Problem "
        "Description and Challenge Rules, \"Keep the Flow!\", Orange Research, 2026.",
        "[2] Orange SA. EURO/ROADEF 2026 Challenge checker v1.1.0 and networktools library, gitlab.com/Orange-"
        "OpenSource/network-optimization-tools, 2026.",
        "[3] T. H. Cormen, C. E. Leiserson, R. L. Rivest, C. Stein. Introduction to Algorithms, 4th ed., MIT Press, "
        "2022 (Dijkstra, Bellman-Ford, Floyd-Warshall, dynamic programming, greedy methods, linear programming, "
        "NP-completeness).",
        "[4] C. Filsfils et al. Segment Routing Architecture, RFC 8402, IETF, 2018.",
        "[5] R. Bhatia, F. Hao, M. Kodialam, T. V. Lakshman. Optimized network traffic engineering using segment "
        "routing. IEEE INFOCOM, 2015.",
        "[6] B. Fortz, M. Thorup. Internet traffic engineering by optimizing OSPF weights. IEEE INFOCOM, 2000.",
        "[7] T. Lengauer, R. E. Tarjan. A fast algorithm for finding dominators in a flowgraph. ACM TOPLAS 1(1), 1979.",
        "[8] Q. Huangfu, J. A. J. Hall. Parallelizing the dual revised simplex method. Mathematical Programming "
        "Computation 10, 2018 (HiGHS).",
    ]
    for ref in refs:
        par = r.p(ref, "left", 11, 4)
        par.paragraph_format.left_indent = Cm(0.8)
        par.paragraph_format.first_line_indent = Cm(-0.8)


def main():
    extra = {}
    p = os.path.join(RES, "summary_extra.json")
    if os.path.exists(p):
        extra = json.load(open(p))
    r = Report()
    title_page(r)
    r.toc()
    r.page_break()
    sec_problem(r)
    sec_model(r)
    sec_design(r)
    sec_impl(r)
    sec_correct(r)
    sec_complexity(r, extra)
    results_section.build(r, RES, FIG, extra)
    contribution(r)
    references(r)
    results_section.appendix(r)
    out = os.path.join(HERE, "Final_Project_Report.docx")
    r.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
