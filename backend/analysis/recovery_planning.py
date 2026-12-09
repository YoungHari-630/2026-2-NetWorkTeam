"""Sequential recovery planning and strategy comparison (Phase 3 extension).

Given a topology with several inactive (failed) links and a budget of ``k``
link recoveries (unit cost each), three strategies build an ordered recovery
plan:

* **Static ranking** - rank candidates once with
  :func:`backend.analysis.resilience.recovery_priority_analysis` on the
  initial topology and take the top ``k`` candidates that have an immediate
  benefit. Never re-ranked.
* **Dynamic greedy** - call ``recovery_priority_analysis`` on the *current*
  hypothetical topology, restore its top candidate, and repeat until the
  budget is spent or no candidate has a positive marginal benefit.
* **Exhaustive search** - enumerate every set of at most ``k`` candidates
  (small scenarios only, with an explicit size limit) and return a plan that
  is optimal for the objective below. Used as a reference.

Every plan is then scored by the same function, :func:`evaluate_recovery_plan`,
against the **fixed initial topology**.

Objective (maximize, lexicographic):

1. ``newly_reachable_pairs`` - unordered pairs unreachable initially and
   reachable after the whole plan.
2. ``total_path_cost_reduction`` - sum of (initial cost - final cost) over
   pairs reachable both initially and finally. Marginal step reductions are
   measured against a moving baseline and are **never** summed into this
   metric.

Tie-breaking between plans with the same objective value:

3. Earlier connectivity recovery: compare the number of reachable pairs after
   step 1, then step 2, ... (a shorter plan keeps its final value for the
   missing steps); higher is better.
4. Fewer recovered links.
5. Lexicographically smaller sequence of link IDs.

All work is hypothetical: every function copies its input and never touches
a live simulator. Results are JSON-compatible.
"""

from __future__ import annotations

from itertools import combinations, permutations
from math import comb, factorial
from time import perf_counter
from typing import Any, Callable, Sequence

from backend.analysis.connectivity import _analyze_normalized, normalize_topology
from backend.analysis.resilience import _pair_costs, recovery_priority_analysis
from backend.ospf.models import TopologyData, connected_components, copy_topology

Pair = tuple[str, str]

#: Default cap on the number of candidate sets the exhaustive search evaluates
#: (one all-pairs Dijkstra each, about 1.5 ms on mesh12).
DEFAULT_MAX_EXHAUSTIVE_EVALUATIONS = 2000
#: Default cap on the orderings tried to order one optimal set (connectivity
#: only, no Dijkstra). 8! = 40320.
DEFAULT_MAX_ORDERINGS = 40320

OBJECTIVE = {
    "maximize": [
        "newly_reachable_pairs (vs. the initial topology)",
        "total_path_cost_reduction (pairs reachable initially and finally, "
        "initial cost - final cost)",
    ],
    "tie_breaks": [
        "earlier connectivity recovery: higher reachable_pairs after step 1, "
        "then step 2, ... (a shorter plan keeps its final value)",
        "fewer recovered links",
        "lexicographically smaller link-ID sequence",
    ],
    "recovery_cost": "1 per recovered link",
}

LIMITATIONS = [
    "Static ranking and dynamic greedy are heuristics; dynamic greedy is not "
    "always optimal (see the documented counterexample).",
    "Exhaustive search is exponential and is only run when the number of "
    "candidate sets is within max_exhaustive_evaluations; otherwise it is "
    "skipped and reported as such, never truncated silently.",
    "Links are undirected with fixed positive costs; costs do not change "
    "during the plan and no new failure happens during recovery.",
    "Every recovery has the same unit cost; real repair time, crew or "
    "geography are not modeled.",
    "Benefits are measured on the physical topology (Dijkstra); OSPF "
    "reconvergence time after each recovery is not part of the objective.",
    "computation_time_ms is measured wall-clock time on the machine running "
    "the analysis and varies between runs.",
]


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _restore(topology: TopologyData, link_ids: Sequence[str]) -> TopologyData:
    restored = copy_topology(topology)
    wanted = set(link_ids)
    for link in restored["links"]:
        if link["id"] in wanted:
            link["active"] = True
    return restored


def _inactive_ids(topology: TopologyData) -> list[str]:
    return sorted(link["id"] for link in topology["links"] if not link["active"])


def _validate_budget(budget: int | None, candidate_count: int) -> int:
    if budget is None:
        return candidate_count
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("budget must be a non-negative integer or None.")
    return budget


def _reachable_count(topology: TopologyData) -> int:
    router_ids = [router["id"] for router in topology["routers"]]
    components = connected_components(router_ids, topology["links"])
    return sum(len(c) * (len(c) - 1) // 2 for c in components)


def _final_score(
    initial_costs: dict[Pair, int], final_costs: dict[Pair, int]
) -> tuple[int, int]:
    newly_reachable = sum(1 for pair in final_costs if pair not in initial_costs)
    reduction = sum(
        initial_costs[pair] - final_costs[pair]
        for pair in initial_costs
        if pair in final_costs
    )
    return newly_reachable, reduction


def _plan_key(evaluation: dict[str, Any], horizon: int) -> tuple:
    """Sort key implementing the objective and tie-breaks (smaller is better)."""

    curve = [step["reachable_pairs"] for step in evaluation["steps"]]
    final = evaluation["final"]["reachable_pairs"]
    curve += [final] * (horizon - len(curve))
    return (
        -evaluation["final"]["newly_reachable_pairs"],
        -evaluation["final"]["total_path_cost_reduction"],
        tuple(-value for value in curve),
        len(evaluation["plan"]),
        tuple(evaluation["plan"]),
    )


# ----------------------------------------------------------------------
# Plan evaluation (shared by every strategy)
# ----------------------------------------------------------------------
def evaluate_recovery_plan(topology: TopologyData, plan: Sequence[str]) -> dict[str, Any]:
    """Score an ordered recovery plan against the fixed initial topology.

    Args:
        topology: Initial topology (not modified).
        plan: Distinct IDs of links that are inactive in ``topology``, in
            recovery order.

    Returns:
        ``{"plan", "recovered_link_count", "initial", "steps", "final",
        "unnecessary_recoveries"}``. Each step reports the state after that
        recovery and its *marginal* gain against the previous step. The
        ``final`` block is measured against the initial topology only.

    Raises:
        ValueError: On an unknown, active or repeated link ID.
    """

    initial = normalize_topology(topology)
    inactive = set(_inactive_ids(initial))
    known = {link["id"] for link in initial["links"]}
    plan = list(plan)
    if len(set(plan)) != len(plan):
        raise ValueError("A recovery plan must not repeat a link.")
    for link_id in plan:
        if link_id not in known:
            raise ValueError(f"Unknown link: {link_id}")
        if link_id not in inactive:
            raise ValueError(f"Link {link_id} is already active.")

    initial_state = _analyze_normalized(initial)
    initial_costs = _pair_costs(initial)
    links = {link["id"]: link for link in initial["links"]}

    steps: list[dict[str, Any]] = []
    previous_costs = initial_costs
    current = initial
    for index, link_id in enumerate(plan, start=1):
        current = _restore(current, [link_id])
        state = _analyze_normalized(current)
        costs = _pair_costs(current)
        marginal_new, marginal_reduction = _final_score(previous_costs, costs)
        cumulative_new, cumulative_reduction = _final_score(initial_costs, costs)
        steps.append(
            {
                "step": index,
                "link_id": link_id,
                "source_router": links[link_id]["source"],
                "target_router": links[link_id]["target"],
                "reachable_pairs": state["reachable_pairs"],
                "connectivity_ratio": state["connectivity_ratio"],
                "component_count": state["component_count"],
                "marginal_newly_reachable_pairs": marginal_new,
                "marginal_path_cost_reduction": marginal_reduction,
                "cumulative_newly_reachable_pairs": cumulative_new,
                "cumulative_path_cost_reduction": cumulative_reduction,
                "useful": bool(marginal_new or marginal_reduction),
            }
        )
        previous_costs = costs

    final_state = _analyze_normalized(current)
    newly_reachable, reduction = _final_score(initial_costs, previous_costs)
    return {
        "plan": plan,
        "recovered_link_count": len(plan),
        "initial": {
            "reachable_pairs": initial_state["reachable_pairs"],
            "connectivity_ratio": initial_state["connectivity_ratio"],
            "component_count": initial_state["component_count"],
        },
        "steps": steps,
        "final": {
            "reachable_pairs": final_state["reachable_pairs"],
            "connectivity_ratio": final_state["connectivity_ratio"],
            "component_count": final_state["component_count"],
            "newly_reachable_pairs": newly_reachable,
            "total_path_cost_reduction": reduction,
        },
        "unnecessary_recoveries": [step["link_id"] for step in steps if not step["useful"]],
    }


def _timed(run: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    start = perf_counter()
    result = run()
    result["computation_time_ms"] = round((perf_counter() - start) * 1000, 3)
    return result


# ----------------------------------------------------------------------
# Strategy A - static ranking
# ----------------------------------------------------------------------
def static_ranking_plan(topology: TopologyData, budget: int | None = None) -> dict[str, Any]:
    """Recover the top-``budget`` candidates of the *initial* ranking.

    Candidates without an immediate benefit in the initial ranking are never
    selected: a zero-improvement link cannot gain benefit from later
    recoveries (docs/analysis/README.md, section 5), so selecting it could
    only waste budget. The ranking is not recomputed after a recovery, so a
    selected link may turn out useless (reported in
    ``unnecessary_recoveries``).
    """

    def run() -> dict[str, Any]:
        initial = normalize_topology(topology)
        ranking = recovery_priority_analysis(initial)
        limit = _validate_budget(budget, ranking["candidate_count"])
        eligible = [c for c in ranking["candidates"] if c["has_immediate_benefit"]]
        plan = [c["link_id"] for c in eligible[:limit]]
        result = evaluate_recovery_plan(initial, plan)
        result.update(
            strategy="static_ranking",
            budget=limit,
            initial_ranking=[
                {
                    "link_id": c["link_id"],
                    "rank": c["rank"],
                    "newly_reachable_pairs": c["newly_reachable_pairs"],
                    "total_path_cost_reduction": c["total_path_cost_reduction"],
                    "has_immediate_benefit": c["has_immediate_benefit"],
                }
                for c in ranking["candidates"]
            ],
            stop_reason=(
                "budget_reached" if len(plan) == limit else "no_more_beneficial_candidates"
            ),
        )
        return result

    return _timed(run)


# ----------------------------------------------------------------------
# Strategy B - dynamic greedy
# ----------------------------------------------------------------------
def dynamic_greedy_plan(topology: TopologyData, budget: int | None = None) -> dict[str, Any]:
    """Repeatedly recover the best marginal candidate of the current state.

    Each iteration reuses ``recovery_priority_analysis`` on the hypothetical
    topology (newly reachable pairs, then cost reduction, then link ID), so
    the choice is always a one-step marginal decision. Stops when the budget
    is spent or no remaining candidate has a positive benefit.

    Dynamic greedy is **not** guaranteed to be optimal.
    """

    def run() -> dict[str, Any]:
        current = normalize_topology(topology)
        limit = _validate_budget(budget, len(_inactive_ids(current)))
        plan: list[str] = []
        decisions: list[dict[str, Any]] = []
        stop_reason = "budget_reached"
        while len(plan) < limit:
            ranking = recovery_priority_analysis(current)
            if not ranking["candidates"]:
                stop_reason = "no_inactive_links_left"
                break
            best = ranking["candidates"][0]
            if not best["has_immediate_benefit"]:
                stop_reason = "no_positive_marginal_improvement"
                break
            plan.append(best["link_id"])
            decisions.append(
                {
                    "step": len(plan),
                    "selected_link": best["link_id"],
                    "candidates_evaluated": ranking["candidate_count"],
                    "expected_newly_reachable_pairs": best["newly_reachable_pairs"],
                    "expected_path_cost_reduction": best["total_path_cost_reduction"],
                }
            )
            current = _restore(current, [best["link_id"]])
        result = evaluate_recovery_plan(topology, plan)
        result.update(
            strategy="dynamic_greedy",
            budget=limit,
            decisions=decisions,
            stop_reason=stop_reason,
        )
        return result

    return _timed(run)


# ----------------------------------------------------------------------
# Strategy C - exhaustive search
# ----------------------------------------------------------------------
def exhaustive_search_plan(
    topology: TopologyData,
    budget: int | None = None,
    *,
    max_evaluations: int = DEFAULT_MAX_EXHAUSTIVE_EVALUATIONS,
    max_orderings: int = DEFAULT_MAX_ORDERINGS,
) -> dict[str, Any]:
    """Optimal plan for the objective, for small scenarios only.

    1. Every set of 0..``budget`` inactive links is scored (one all-pairs
       Dijkstra per set). The final score depends only on the set, not on
       the order.
    2. For every set with the best score, every ordering is tried using only
       connected components (no Dijkstra) to apply the tie-breaks.

    If step 1 would exceed ``max_evaluations`` sets, nothing is searched and
    ``status`` is ``"skipped_size_limit"`` with ``plan`` set to ``None``.
    """

    def run() -> dict[str, Any]:
        initial = normalize_topology(topology)
        candidates = _inactive_ids(initial)
        limit = _validate_budget(budget, len(candidates))
        horizon = min(limit, len(candidates))
        set_count = sum(comb(len(candidates), size) for size in range(horizon + 1))
        base = {
            "strategy": "exhaustive_search",
            "budget": limit,
            "candidate_link_count": len(candidates),
            "search_space_sets": set_count,
            "max_evaluations": max_evaluations,
        }
        if set_count > max_evaluations:
            return {
                **base,
                "status": "skipped_size_limit",
                "plan": None,
                "reason": (
                    f"{set_count} candidate sets exceed max_evaluations="
                    f"{max_evaluations}; lower the budget or raise the limit."
                ),
            }

        initial_costs = _pair_costs(initial)
        best_score: tuple[int, int] | None = None
        best_sets: list[tuple[str, ...]] = []
        for size in range(horizon + 1):
            for subset in combinations(candidates, size):
                score = _final_score(initial_costs, _pair_costs(_restore(initial, subset)))
                if best_score is None or score > best_score:
                    best_score, best_sets = score, [subset]
                elif score == best_score:
                    best_sets.append(subset)

        orderings_tried = 0
        order_exact = True
        best_orders: list[tuple[str, ...]] = []
        for subset in best_sets:
            if factorial(len(subset)) > max_orderings:
                # Too many orders: order by dynamic greedy inside the set.
                order_exact = False
                best_orders.append(tuple(_greedy_order(initial, subset)))
                continue
            best_curve: tuple | None = None
            best_order: tuple[str, ...] = ()
            for order in permutations(subset):
                orderings_tried += 1
                current = initial
                curve = []
                for link_id in order:
                    current = _restore(current, [link_id])
                    curve.append(-_reachable_count(current))
                key = (tuple(curve), order)
                if best_curve is None or key < best_curve:
                    best_curve, best_order = key, order
            best_orders.append(best_order)

        evaluations = [evaluate_recovery_plan(initial, order) for order in best_orders]
        chosen = min(evaluations, key=lambda e: _plan_key(e, horizon))
        return {
            **chosen,
            **base,
            "status": "completed",
            "optimal_set_count": len(best_sets),
            "orderings_tried": orderings_tried,
            "order_exact": order_exact,
        }

    return _timed(run)


def _greedy_order(initial: TopologyData, subset: Sequence[str]) -> list[str]:
    """Order ``subset`` by best reachability gain at each step (fallback).

    ``max`` keeps the first maximum, and ``remaining`` is sorted, so ties go
    to the smaller link ID.
    """

    remaining = sorted(subset)
    current = initial
    order: list[str] = []
    while remaining:
        best = max(remaining, key=lambda link_id: _reachable_count(_restore(current, [link_id])))
        order.append(best)
        remaining.remove(best)
        current = _restore(current, [best])
    return order


# ----------------------------------------------------------------------
# Comparison
# ----------------------------------------------------------------------
def compare_recovery_strategies(
    topology: TopologyData,
    budget: int | None = None,
    *,
    include_exhaustive: bool = True,
    max_exhaustive_evaluations: int = DEFAULT_MAX_EXHAUSTIVE_EVALUATIONS,
) -> dict[str, Any]:
    """Run every strategy on the same initial topology and budget.

    Returns the three plans, a per-step reachability table, a ranking of the
    strategies by the shared objective, and the gap of each heuristic to the
    exhaustive optimum when it was computed.
    """

    initial = normalize_topology(topology)
    candidates = _inactive_ids(initial)
    limit = _validate_budget(budget, len(candidates))
    horizon = min(limit, len(candidates))

    strategies = {
        "static_ranking": static_ranking_plan(initial, limit),
        "dynamic_greedy": dynamic_greedy_plan(initial, limit),
    }
    if include_exhaustive:
        strategies["exhaustive_search"] = exhaustive_search_plan(
            initial, limit, max_evaluations=max_exhaustive_evaluations
        )

    comparable = {
        name: result for name, result in strategies.items() if result.get("plan") is not None
    }
    ordered = sorted(comparable, key=lambda name: (_plan_key(comparable[name], horizon), name))
    optimum = strategies.get("exhaustive_search")
    optimum_final = optimum["final"] if optimum and optimum.get("status") == "completed" else None

    summary = []
    for name in ordered:
        result = comparable[name]
        row = {
            "strategy": name,
            "plan": result["plan"],
            "recovered_link_count": result["recovered_link_count"],
            "newly_reachable_pairs": result["final"]["newly_reachable_pairs"],
            "total_path_cost_reduction": result["final"]["total_path_cost_reduction"],
            "final_reachable_pairs": result["final"]["reachable_pairs"],
            "final_connectivity_ratio": result["final"]["connectivity_ratio"],
            "reachable_pairs_by_step": [s["reachable_pairs"] for s in result["steps"]],
            "unnecessary_recoveries": result["unnecessary_recoveries"],
            "computation_time_ms": result["computation_time_ms"],
            "matches_optimal_score": None,
            "reachability_gap_to_optimal": None,
            "cost_reduction_gap_to_optimal": None,
        }
        if optimum_final is not None:
            row["reachability_gap_to_optimal"] = (
                optimum_final["newly_reachable_pairs"] - row["newly_reachable_pairs"]
            )
            row["cost_reduction_gap_to_optimal"] = (
                optimum_final["total_path_cost_reduction"] - row["total_path_cost_reduction"]
            )
            row["matches_optimal_score"] = (
                row["reachability_gap_to_optimal"] == 0
                and row["cost_reduction_gap_to_optimal"] == 0
            )
        summary.append(row)
    for position, row in enumerate(summary, start=1):
        row["rank"] = position

    return {
        "analysis": "recovery_planning",
        "budget": limit,
        "candidate_links": candidates,
        "initial": _analyze_normalized(initial),
        "objective": OBJECTIVE,
        "limitations": list(LIMITATIONS),
        "comparison": summary,
        "best_strategy": summary[0]["strategy"] if summary else None,
        "strategies": strategies,
    }
