# Sequential Recovery Planning (Phase 3 extension, ROLE 2)

`backend/analysis/recovery_planning.py` extends the one-step recovery
ranking (`recovery_priority_analysis`, [README section 5](README.md#5-feature-d-optional--one-step-recovery-priority))
into **multi-step recovery plans** under a recovery budget, and compares
three strategies on the same input. The one-step analysis is unchanged and
is reused by two of the strategies.

All functions are hypothetical analyses: they copy the input topology, never
touch a running simulator, never recover a real link, and return
JSON-compatible results.

## 1. Model and objective

Shared assumptions:

- Undirected links with fixed positive costs; costs do not change during
  the plan and no new failure occurs.
- The candidates are the **inactive** links of the initial topology.
- Each recovery has a unit cost; the budget `k` is the maximum number of
  recovered links (`None` = number of candidates).
- Every strategy starts from the same initial topology `T0`.

A plan is an ordered list of distinct candidate link IDs, of length ≤ `k`.
Every plan is scored by the same function, `evaluate_recovery_plan`,
against the **fixed** initial topology:

| Order | Criterion | Definition | Better |
| --- | --- | --- | --- |
| 1 | `newly_reachable_pairs` | unordered pairs unreachable in `T0`, reachable after the whole plan | higher |
| 2 | `total_path_cost_reduction` | Σ (cost in `T0` − final cost) over pairs reachable in `T0` and at the end | higher |
| 3 | earlier connectivity | `reachable_pairs` after step 1, then step 2, … (a shorter plan keeps its final value for the missing steps) | higher, compared step by step |
| 4 | recovered links | `recovered_link_count` | fewer |
| 5 | link IDs | the plan's link-ID sequence | lexicographically smaller |

Criteria 1–2 are the objective; 3–5 are tie-breaks. Since recovering links
only adds paths, every pair reachable in `T0` is still reachable at the end,
so criterion 2 is always defined.

**Moving baseline.** Each step also reports
`marginal_newly_reachable_pairs` and `marginal_path_cost_reduction`
against the previous step. These marginal values are informational only
and are **never summed** into the final metric: a marginal reduction can
come from a pair that only became reachable at an earlier step. Example
(tested): A–B up, E behind failed links A–E (cost 10) and B–E (cost 1).
Plan [A–E, B–E]: the marginal reductions sum to 18, but the fixed-baseline
reduction is 0, because only A–B was reachable initially. The
`cumulative_*` step fields are measured against `T0` and are consistent
with the final metric.

## 2. Algorithms and complexity

Notation: N routers, m links, f candidate (inactive) links, k budget.
One **evaluation** `E` = all-pairs shortest-path costs with the existing
Dijkstra code (`build_routing_table` for each source), about
O(N² (N + m) log N). Measured: 0.04 ms (basic), 0.4 ms (ring8),
1.5 ms (mesh12).

### A. Static ranking — `static_ranking_plan(topology, budget)`

1. Run `recovery_priority_analysis` once on `T0`.
2. Take the first `k` candidates of that ranking that have an immediate
   benefit (`has_immediate_benefit`). Never re-rank.
3. Evaluate the plan step by step (actual, not predicted, improvements).

Zero-improvement candidates are skipped: a link with no benefit in `T0` can
never gain one from later recoveries (README section 5), so recovering it
would only waste budget. A selected link can still become useless after an
earlier recovery: it is then listed in `unnecessary_recoveries`.

Cost: (f + 1) evaluations for the ranking + k for the plan → O((f + k) E).

### B. Dynamic greedy — `dynamic_greedy_plan(topology, budget)` (primary)

1. Run `recovery_priority_analysis` on the **current** hypothetical
   topology (marginal ranking: newly reachable pairs, then cost reduction,
   then link ID).
2. If the top candidate has no positive benefit, stop
   (`no_positive_marginal_improvement`).
3. Restore it in the hypothetical copy and repeat until the budget is spent
   (`budget_reached`) or no inactive link is left.

`decisions` records the expected gain of each choice;
`steps` records the evaluated gain.

Cost: Σᵢ (f − i + 1) evaluations for i = 0..k−1, plus k → O(k f E).

**Dynamic greedy is not always optimal** (see section 3).

### C. Exhaustive search — `exhaustive_search_plan(topology, budget, *, max_evaluations=2000, max_orderings=40320)`

1. The final score depends only on the **set** of recovered links. Score
   every set of 0..min(k, f) candidates: Σⱼ C(f, j) evaluations.
2. For every set with the best score, try every ordering to apply the
   tie-breaks. Orderings only need connected components (no Dijkstra):
   |S|! × |S| × O(N + m) per set.
3. Return the best plan according to all five criteria.

**Size limit.** If Σⱼ C(f, j) > `max_evaluations` (default 2000, about 3 s
on mesh12), nothing is searched: `status` is `"skipped_size_limit"`,
`plan` is `null`, and `search_space_sets` gives the size. The search is
never truncated silently. If one optimal set has more than `max_orderings`
orderings (|S| > 8 with the default), it is ordered by a greedy
reachability rule and `order_exact` is `false`; the final score is still
optimal.

Example: mesh12 with all 16 links down gives 697 sets for k = 3
(about 1 s) and 2 517 sets for k = 4 (skipped).

### Comparison — `compare_recovery_strategies(topology, budget, *, include_exhaustive=True, max_exhaustive_evaluations=2000)`

Runs the three strategies on the same `T0` and budget and returns:

- `comparison`: one row per strategy that produced a plan, sorted by the
  objective and tie-breaks (`rank` 1 = best; equal plans are ordered by
  strategy name). Each row has `plan`, `recovered_link_count`,
  `newly_reachable_pairs`, `total_path_cost_reduction`,
  `final_reachable_pairs`, `final_connectivity_ratio`,
  `reachable_pairs_by_step`, `unnecessary_recoveries`,
  `computation_time_ms`, and, when the exhaustive search completed,
  `matches_optimal_score`, `reachability_gap_to_optimal`,
  `cost_reduction_gap_to_optimal` (otherwise `null`).
- `best_strategy`, `objective`, `limitations`, `candidate_links`,
  `initial` (Feature B connectivity of `T0`).
- `strategies`: the full result of each strategy (steps, decisions,
  `stop_reason`, search-space size, …).

`computation_time_ms` is real wall-clock time of the analysis (not
simulated time) and changes between runs.

## 3. Comparison results

Generated by `python -m backend.analysis.recovery_planning_demo
--write-examples docs/analysis/examples` (files 07–12). Times are
indicative.

| Scenario (budget) | Static ranking | Dynamic greedy | Exhaustive (optimal) |
| --- | --- | --- | --- |
| basic, AB + BD down (2) | AB, BD → +3 pairs, −3 cost | AB, BD → +3, −3 | AB, BD → +3, −3 |
| A–B \| X \| C–D (1) | BX → +2 | BX → +2 | BX → +2 |
| A–B \| X \| C–D (2) | BX, XC → +8 | BX, XC → +8 | BX, XC → +8 |
| static trap: L1/L2 parallel, L3 tail (2) | L1, **L2** → +4 (L2 useless) | L1, L3 → **+8** | L1, L3 → +8 |
| greedy counterexample (2) | PR, PX → +11 | PR, PX → **+11** | PX, XQ → **+15** |
| mesh12, 6 links down (2) | +35 | +35 | +35 |
| mesh12, 6 links down (3) | CJU-DJN, DJN-DGU, DJN-JJU → +35, −10 | CJU-DJN, DJN-DGU, GWJ-JEJ → **+46** | same as greedy → +46 |

**Non-additivity (A–B | X | C–D).** BX and XC gain 2 pairs each alone,
but 8 together (marginal gains 2 then 6).

**Dynamic beats static (static trap).** L1 and L2 both join {A, B} and
{C, D} (+4 each initially), L3 joins E (+2 initially). Static takes L1 and
L2; L2 is useless after L1. Greedy re-ranks after L1 and takes L3
(now +4).

**Greedy is not optimal (counterexample).** Components P (3 routers),
Q (3), R (2) and an isolated router X; failed links P–X, X–Q, P–R. Alone,
P–R gains 3 × 2 = 6 pairs and P–X or X–Q gain 3 each, so greedy takes P–R
first, then P–X (+5): **11**. Recovering P–X and X–Q joins P, X and Q:
3 + 3 + 9 = **15**. Greedy cannot see that a link with a small immediate
gain enables a large gain at the next step.

**Random benchmark** (`12_recovery_planning_random_benchmark.json`,
seed 2026, 300 scenarios: 4–8 routers, link probability 0.4, cost 1–9,
failure probability 0.5, budget 1–4; exhaustive completed in all 300):

| Strategy | Optimal score | Below optimum | Max reachability gap | Max cost gap | Mean links | Mean / max time |
| --- | --- | --- | --- | --- | --- | --- |
| Static ranking | 249 (83 %) | 51 | 13 pairs | 44 | 1.72 | ≈ 1.7 / 7 ms |
| Dynamic greedy | 282 (94 %) | 18 | 0 pairs | 34 | 1.70 | ≈ 2.8 / 19 ms |
| Exhaustive search | 300 (100 %) | 0 | 0 | 0 | 1.63 | ≈ 9.8 / 511 ms |

In this sample, dynamic greedy always reached the optimal number of
reachable pairs and lost only on path-cost reduction, but the
counterexample above shows that it can also lose reachability. The
benchmark is an illustration on one random generator, not a proof. The
exhaustive search uses fewer links on average because of the "fewer
recoveries" tie-break; greedy keeps recovering while the marginal gain is
positive, even when that gain only shortens paths of pairs that were not
reachable in `T0` (not counted by the objective).

## 4. Known limitations

- Static ranking and dynamic greedy are heuristics; dynamic greedy is not
  always optimal.
- Exhaustive search is exponential in the number of failed links; it is
  only a reference for small scenarios and is skipped above the limit.
- The objective counts cost reductions only for pairs reachable in `T0`.
  Path quality for newly reconnected pairs is not part of it (by the shared
  definition); this can make a greedy recovery "useful" at the step level
  but not improve the final score.
- Unit recovery cost; repair time, crews and geography are not modeled.
- Benefits are measured on the physical topology (Dijkstra). OSPF
  reconvergence time after each recovery is not part of the objective; it
  can be measured separately with Feature A by replaying the plan in the
  simulator.
- No cost changes, router failures or new failures during the plan.
- `computation_time_ms` depends on the machine and varies between runs.

## 5. Integration recommendations (for ROLE 1)

Suggested read-only route, same style as the existing analysis routes:

```text
GET /api/analysis/recovery-plan?budget=2&include_exhaustive=true&max_exhaustive_evaluations=2000
```

```python
from backend.analysis import compare_recovery_strategies

snapshot = simulation.snapshot()
report = compare_recovery_strategies(
    snapshot["topology"],
    budget,                       # int >= 0, or None for "all candidates"
    include_exhaustive=include_exhaustive,
    max_exhaustive_evaluations=max_exhaustive_evaluations,
)
return _analysis_response(response, snapshot, report)  # adds run_id, step
```

Recommendations:

- Validate `budget` (non-negative integer) and map `ValueError` to 422.
- Clamp `max_exhaustive_evaluations` on the server (for example ≤ 5000) so
  one request cannot block the API; the default 2000 is about 3 s worst
  case on mesh12.
- Show `strategies.exhaustive_search.status == "skipped_size_limit"` as
  "optimal reference not computed" instead of an error.
- `evaluate_recovery_plan(topology, plan)` can score a user-chosen plan
  with the same metrics (raises `ValueError` on unknown, active or repeated
  links).
- Never apply a plan to the live simulator from this route; it is advisory.

Response example (static trap, budget 2, from
[`examples/09_recovery_planning_static_trap.json`](examples/09_recovery_planning_static_trap.json),
shortened; the API adds `run_id` and `step`):

```json
{
  "analysis": "recovery_planning",
  "budget": 2,
  "candidate_links": ["L1", "L2", "L3"],
  "best_strategy": "dynamic_greedy",
  "comparison": [
    {"strategy": "dynamic_greedy", "plan": ["L1", "L3"], "newly_reachable_pairs": 8,
     "total_path_cost_reduction": 0, "reachable_pairs_by_step": [6, 10],
     "unnecessary_recoveries": [], "matches_optimal_score": true, "rank": 1, "...": "..."},
    {"strategy": "exhaustive_search", "plan": ["L1", "L3"], "rank": 2, "...": "..."},
    {"strategy": "static_ranking", "plan": ["L1", "L2"], "newly_reachable_pairs": 4,
     "reachable_pairs_by_step": [6, 6], "unnecessary_recoveries": ["L2"],
     "matches_optimal_score": false, "reachability_gap_to_optimal": 4, "rank": 3, "...": "..."}
  ],
  "strategies": {
    "dynamic_greedy": {
      "plan": ["L1", "L3"], "stop_reason": "budget_reached",
      "steps": [{"step": 2, "link_id": "L3", "reachable_pairs": 10,
                 "marginal_newly_reachable_pairs": 4,
                 "cumulative_newly_reachable_pairs": 8, "useful": true, "...": "..."}],
      "decisions": ["..."], "final": {"newly_reachable_pairs": 8, "...": "..."}
    },
    "exhaustive_search": {"status": "completed", "search_space_sets": 7, "...": "..."},
    "static_ranking": {"initial_ranking": ["..."], "...": "..."}
  },
  "objective": {"maximize": ["..."], "tie_breaks": ["..."]},
  "limitations": ["..."]
}
```

No frontend component and no LLM diagnosis code was changed.

## 6. Tests

`python -m pytest tests/test_recovery_planning.py -q` — 33 tests:

- single and multiple link failures, disconnected components
- fixed-baseline final metric vs summed marginal reductions
- zero-improvement candidates (never recovered by any strategy)
- non-additive benefits and the A–B | X | C–D example with budgets 0, 1,
  2 and 5
- dynamic greedy outperforming static ranking
- counterexample: dynamic greedy is not optimal
- earlier-connectivity tie-break, deterministic tie-breaking with shuffled
  input
- exhaustive never beaten by either heuristic (12 random topologies)
- exhaustive size limit (default and configurable), no inactive links
- invalid plans and budgets, live simulator and input preservation,
  JSON serialization
- documented examples match a real run (timing fields excluded)
