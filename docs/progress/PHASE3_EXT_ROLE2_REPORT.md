# Phase 3 Extension — Role 2 Report: Sequential Network Recovery Optimization

**Date:** 2026-12-08
**Branch:** `feature/phase3-recovery-planning` (from `main` at `29aea29`)

## 1. Summary

The one-step recovery ranking was extended into multi-step recovery
planning under a recovery budget, with three strategies compared on the
same initial topology:

| Strategy | Status | Function |
| --- | --- | --- |
| Static ranking | Done | `static_ranking_plan` |
| Dynamic greedy (primary) | Done | `dynamic_greedy_plan` |
| Exhaustive search (reference, size-limited) | Done | `exhaustive_search_plan` |
| Shared plan scoring | Done | `evaluate_recovery_plan` |
| Comparison | Done | `compare_recovery_strategies` |

Details, objective, complexity, results and API recommendations:
[`docs/analysis/recovery-planning.md`](../analysis/recovery-planning.md).

## 2. Tests

- Baseline on `29aea29`: **191 passed**.
- After this work: **224 passed** (191 existing + 33 new), 0 failed. The
  34 warnings are pre-existing FastAPI/Starlette deprecation notices.
- No existing test was changed. `recovery_priority_analysis` and the other
  Phase 3 functions are unchanged.

Every validation scenario requested is covered in
`tests/test_recovery_planning.py`: single and multiple failures,
disconnected components, zero-improvement candidates, non-additive
benefits, the A–B | X | C–D example, budgets 0/1/2/5, deterministic
tie-breaking, dynamic greedy beating static ranking, a counterexample
where dynamic greedy is not optimal, and the exhaustive size limit.

An additional property check runs 12 random topologies in the test suite
(and was run on 500 outside it): the exhaustive plan is never beaten by
either heuristic under the full objective and tie-breaks.

## 3. Files

Added:

| File | Purpose |
| --- | --- |
| `backend/analysis/recovery_planning.py` | Strategies, plan scoring, comparison |
| `backend/analysis/recovery_planning_demo.py` | Scenarios, random benchmark, example generator |
| `tests/test_recovery_planning.py` | 33 tests |
| `docs/analysis/recovery-planning.md` | Algorithms, complexity, objective, results, limitations, API recommendations |
| `docs/analysis/examples/07–12_*.json` | Generated example outputs and benchmark |
| `docs/progress/PHASE3_EXT_ROLE2_REPORT.md` | This report |

Modified: `backend/analysis/__init__.py` (exports),
`docs/analysis/README.md` and `README.md` (links only).

Not modified: simulator, routing, service, API routes, frontend, LLM
diagnosis.

## 4. Key results

- **Dynamic beats static**: in the "static trap" scenario static ranking
  wastes its second recovery on a parallel link (+4 pairs), dynamic greedy
  re-ranks and gains +8. On mesh12 with six failed links and budget 3,
  static gains +35 pairs, dynamic and exhaustive +46.
- **Greedy is not optimal**: P(3)–X–Q(3) and P–R(2), budget 2. Greedy
  takes P–R (+6) then P–X: +11. Optimal P–X + X–Q: +15.
- **Random benchmark** (300 seeded scenarios, all solved exactly):
  static matches the optimal score in 83 %, dynamic greedy in 94 %,
  exhaustive 100 %. Mean times: about 1.7 ms, 2.8 ms and 9.8 ms; worst
  exhaustive case about 0.5 s. This is an illustration on one generator,
  not a guarantee.

## 5. Design decisions

- One scoring function for all strategies, always against the fixed
  initial topology. Marginal step values are reported but never summed
  into the final cost metric.
- Static ranking skips zero-improvement candidates; this is safe because
  such a link can never gain benefit from later recoveries (proved in the
  earlier Phase 3 discussion).
- Exhaustive search scores **sets** (the final score does not depend on
  order) and only enumerates orderings of optimal sets, using cheap
  connectivity checks. Above `max_evaluations` (default 2000) it is
  skipped explicitly, never truncated.

## 6. Known limitations and remaining work

- Heuristics are not optimal; exhaustive search is exponential and only a
  small-scenario reference.
- The objective ignores path quality for newly reconnected pairs (shared
  definition); unit recovery cost; no cost changes or new failures during
  recovery.
- OSPF reconvergence time per recovery step is not part of the objective.
- **Remaining for ROLE 1**: the API route (`GET /api/analysis/recovery-plan`
  suggested, with budget validation and a server-side cap on
  `max_exhaustive_evaluations`) and any benchmark runner integration.
