"""Tests for sequential recovery planning (backend/analysis/recovery_planning.py)."""

import json
import random
from copy import deepcopy
from pathlib import Path

import pytest

from backend.analysis import (
    compare_recovery_strategies,
    dynamic_greedy_plan,
    evaluate_recovery_plan,
    exhaustive_search_plan,
    recovery_priority_analysis,
    static_ranking_plan,
)
from backend.analysis.recovery_planning import _plan_key
from backend.ospf import OSPFSimulator

TOPOLOGY_DIR = Path(__file__).resolve().parents[1] / "data" / "topologies"


def load(name: str) -> dict:
    return json.loads((TOPOLOGY_DIR / f"{name}.json").read_text(encoding="utf-8"))


def topo(routers: list[str], links: list[tuple]) -> dict:
    """links: (id, source, target, cost[, active])."""

    return {
        "routers": [{"id": r} for r in routers],
        "links": [
            {
                "id": link[0],
                "source": link[1],
                "target": link[2],
                "cost": link[3],
                "active": link[4] if len(link) > 4 else True,
            }
            for link in links
        ],
    }


def with_inactive(topology: dict, *link_ids: str) -> dict:
    result = deepcopy(topology)
    for link in result["links"]:
        if link["id"] in link_ids:
            link["active"] = False
    return result


def all_plans(topology: dict, budget: int) -> dict:
    return {
        "static_ranking": static_ranking_plan(topology, budget),
        "dynamic_greedy": dynamic_greedy_plan(topology, budget),
        "exhaustive_search": exhaustive_search_plan(topology, budget),
    }


def score(result: dict) -> tuple[int, int]:
    return (
        result["final"]["newly_reachable_pairs"],
        result["final"]["total_path_cost_reduction"],
    )


def abxcd() -> dict:
    """A-B | X | C-D with failed links B-X and X-C."""

    return topo(
        ["A", "B", "X", "C", "D"],
        [
            ("AB", "A", "B", 1),
            ("CD", "C", "D", 1),
            ("BX", "B", "X", 1, False),
            ("XC", "X", "C", 1, False),
        ],
    )


def greedy_counterexample() -> dict:
    """P(3) - X - Q(3) through two failed links, and P - R(2) through one.

    PR alone gains 3*2 = 6 pairs, more than PX or XQ alone (3 each), so
    greedy takes it first. With budget 2, PX + XQ gains 3 + 3 + 9 = 15,
    while greedy reaches only 6 + 5 = 11.
    """

    return topo(
        ["P1", "P2", "P3", "X", "Q1", "Q2", "Q3", "R1", "R2"],
        [
            ("P12", "P1", "P2", 1),
            ("P23", "P2", "P3", 1),
            ("Q12", "Q1", "Q2", 1),
            ("Q23", "Q2", "Q3", 1),
            ("R12", "R1", "R2", 1),
            ("PX", "P3", "X", 1, False),
            ("XQ", "X", "Q1", 1, False),
            ("PR", "P1", "R1", 1, False),
        ],
    )


def static_trap() -> dict:
    """Two failed parallel links L1/L2 join {A,B} and {C,D}; L3 joins E.

    Initially L1 and L2 each gain 4 pairs and L3 gains 2. Static ranking
    takes L1 and L2, but L2 is useless once L1 is back.
    """

    return topo(
        ["A", "B", "C", "D", "E"],
        [
            ("AB", "A", "B", 1),
            ("CD", "C", "D", 1),
            ("L1", "B", "C", 1, False),
            ("L2", "A", "D", 5, False),
            ("L3", "D", "E", 1, False),
        ],
    )


# ---------------------------------------------------------------------------
# Plan evaluation
# ---------------------------------------------------------------------------
def test_single_link_failure() -> None:
    topology = with_inactive(load("basic"), "BD")
    for name, result in all_plans(topology, 1).items():
        assert result["plan"] == ["BD"], name
        assert score(result) == (0, 8)  # A-D 5->2, B-D 6->1
        assert result["final"]["connectivity_ratio"] == 1.0


def test_multiple_failures_with_disconnected_router() -> None:
    topology = with_inactive(load("basic"), "AB", "BD")  # B isolated
    plans = all_plans(topology, 2)
    for name, result in plans.items():
        assert result["initial"]["component_count"] == 2
        assert result["final"]["component_count"] == 1
        # B joins (3 pairs); A-D drops from 5 (A-C-D) to 2 (A-B-D).
        assert score(result) == (3, 3), name
    # AB and BD tie on the first step (3 pairs, 0 cost reduction): link-ID order.
    assert plans["dynamic_greedy"]["plan"] == ["AB", "BD"]
    assert plans["exhaustive_search"]["plan"] == ["AB", "BD"]
    # One recovery alone reconnects B but does not shorten A-D.
    assert score(dynamic_greedy_plan(topology, 1)) == (3, 0)


def test_disconnected_components_are_reconnected() -> None:
    topology = with_inactive(load("basic"), "AB", "CD")  # [A, C] | [B, D]
    result = dynamic_greedy_plan(topology, 2)
    assert result["initial"]["reachable_pairs"] == 2
    assert result["steps"][0]["reachable_pairs"] == 6
    assert result["final"]["newly_reachable_pairs"] == 4
    assert result["stop_reason"] == "budget_reached"


def test_final_metric_uses_fixed_baseline_not_summed_marginals() -> None:
    # A-B up; E reachable through AE (cost 10) or BE (cost 1), both down.
    topology = topo(
        ["A", "B", "E"],
        [("AB", "A", "B", 1), ("AE", "A", "E", 10, False), ("BE", "B", "E", 1, False)],
    )
    result = evaluate_recovery_plan(topology, ["AE", "BE"])
    marginal_sum = sum(step["marginal_path_cost_reduction"] for step in result["steps"])
    assert marginal_sum == 18  # A-E 10->2, B-E 11->1 (pairs new after step 1)
    assert result["final"]["total_path_cost_reduction"] == 0  # only A-B was comparable
    assert result["steps"][-1]["cumulative_path_cost_reduction"] == 0
    assert result["final"]["newly_reachable_pairs"] == 2


def test_evaluation_rejects_invalid_plans() -> None:
    topology = abxcd()
    with pytest.raises(ValueError):
        evaluate_recovery_plan(topology, ["NOPE"])
    with pytest.raises(ValueError):
        evaluate_recovery_plan(topology, ["AB"])  # already active
    with pytest.raises(ValueError):
        evaluate_recovery_plan(topology, ["BX", "BX"])
    for bad in (-1, 1.5, True):
        with pytest.raises(ValueError):
            dynamic_greedy_plan(topology, bad)


# ---------------------------------------------------------------------------
# Zero-improvement and non-additive benefits
# ---------------------------------------------------------------------------
def test_zero_improvement_candidate_is_never_recovered() -> None:
    triangle = topo(
        ["A", "B", "C"],
        [("AB", "A", "B", 1), ("BC", "B", "C", 1), ("AC", "A", "C", 5, False)],
    )
    plans = all_plans(triangle, 1)
    for result in plans.values():
        assert result["plan"] == []
        assert score(result) == (0, 0)
    assert plans["static_ranking"]["stop_reason"] == "no_more_beneficial_candidates"
    assert plans["dynamic_greedy"]["stop_reason"] == "no_positive_marginal_improvement"
    # The exhaustive search also prefers the empty plan (fewer recoveries).
    assert plans["exhaustive_search"]["optimal_set_count"] == 2


def test_abxcd_non_additive_benefit() -> None:
    topology = abxcd()
    singles = {c["link_id"]: c["newly_reachable_pairs"] for c in recovery_priority_analysis(topology)["candidates"]}
    assert singles == {"BX": 2, "XC": 2}
    result = evaluate_recovery_plan(topology, ["BX", "XC"])
    assert [s["marginal_newly_reachable_pairs"] for s in result["steps"]] == [2, 6]
    assert result["final"]["newly_reachable_pairs"] == 8  # > 2 + 2


@pytest.mark.parametrize(
    "budget, expected_plan, expected_new",
    [(0, [], 0), (1, ["BX"], 2), (2, ["BX", "XC"], 8), (5, ["BX", "XC"], 8)],
)
def test_abxcd_with_different_budgets(budget: int, expected_plan: list, expected_new: int) -> None:
    for name, result in all_plans(abxcd(), budget).items():
        assert result["plan"] == expected_plan, name
        assert result["final"]["newly_reachable_pairs"] == expected_new
        assert result["recovered_link_count"] <= budget


# ---------------------------------------------------------------------------
# Strategy comparison
# ---------------------------------------------------------------------------
def test_dynamic_greedy_outperforms_static_ranking() -> None:
    plans = all_plans(static_trap(), 2)
    assert plans["static_ranking"]["plan"] == ["L1", "L2"]
    assert plans["static_ranking"]["unnecessary_recoveries"] == ["L2"]
    assert plans["dynamic_greedy"]["plan"] == ["L1", "L3"]
    assert score(plans["static_ranking"]) == (4, 0)
    assert score(plans["dynamic_greedy"]) == (8, 0)
    assert score(plans["exhaustive_search"]) == (8, 0)


def test_dynamic_greedy_is_not_always_optimal() -> None:
    plans = all_plans(greedy_counterexample(), 2)
    assert plans["dynamic_greedy"]["plan"] == ["PR", "PX"]
    assert plans["dynamic_greedy"]["final"]["newly_reachable_pairs"] == 11
    assert plans["exhaustive_search"]["plan"] == ["PX", "XQ"]
    assert plans["exhaustive_search"]["final"]["newly_reachable_pairs"] == 15

    comparison = compare_recovery_strategies(greedy_counterexample(), 2)
    assert comparison["best_strategy"] == "exhaustive_search"
    greedy_row = next(r for r in comparison["comparison"] if r["strategy"] == "dynamic_greedy")
    assert greedy_row["matches_optimal_score"] is False
    assert greedy_row["reachability_gap_to_optimal"] == 4


def test_exhaustive_prefers_earlier_connectivity() -> None:
    # A-B-C up; D and E isolated. "b_CD" joins D to the big component first.
    topology = topo(
        ["A", "B", "C", "D", "E"],
        [
            ("AB", "A", "B", 1),
            ("BC", "B", "C", 1),
            ("a_DE", "D", "E", 1, False),
            ("b_CD", "C", "D", 1, False),
        ],
    )
    result = exhaustive_search_plan(topology, 2)
    assert result["plan"] == ["b_CD", "a_DE"]  # not link-ID order
    assert [s["reachable_pairs"] for s in result["steps"]] == [6, 10]
    assert result["orderings_tried"] == 2


def test_deterministic_tie_breaking() -> None:
    square = topo(
        ["A", "B", "C", "D"],
        [
            ("L3", "A", "B", 1, False),
            ("L1", "B", "C", 1, False),
            ("L4", "C", "D", 1, False),
            ("L2", "D", "A", 1, False),
        ],
    )
    first = compare_recovery_strategies(square, 2)
    shuffled = deepcopy(square)
    random.Random(7).shuffle(shuffled["links"])
    second = compare_recovery_strategies(shuffled, 2)
    for name in ("static_ranking", "dynamic_greedy", "exhaustive_search"):
        assert first["strategies"][name]["plan"] == second["strategies"][name]["plan"]
    # After L1 (B-C), L3 (A-B) and L4 (C-D) each add 2 pairs, L2 (D-A) only 1:
    # tie between L3 and L4 broken by link ID.
    assert first["strategies"]["dynamic_greedy"]["plan"] == ["L1", "L3"]
    # Four 2-link paths give 3 pairs; equal curves and lengths -> link-ID order.
    assert first["strategies"]["exhaustive_search"]["plan"] == ["L1", "L3"]
    assert first["strategies"]["exhaustive_search"]["optimal_set_count"] == 4


@pytest.mark.parametrize("seed", range(12))
def test_exhaustive_is_never_beaten(seed: int) -> None:
    rng = random.Random(seed)
    routers = [f"R{i}" for i in range(6)]
    links = []
    for i, a in enumerate(routers):
        for b in routers[i + 1 :]:
            if rng.random() < 0.45:
                links.append((f"{a}-{b}", a, b, rng.randint(1, 6), rng.random() < 0.5))
    topology = topo(routers, links)
    budget = rng.randint(1, 3)
    plans = all_plans(topology, budget)
    optimum = plans["exhaustive_search"]
    assert optimum["status"] == "completed"
    horizon = min(budget, optimum["candidate_link_count"])
    for name in ("static_ranking", "dynamic_greedy"):
        assert score(plans[name]) <= score(optimum), name
        assert _plan_key(optimum, horizon) <= _plan_key(plans[name], horizon), name
        assert plans[name]["recovered_link_count"] <= budget


# ---------------------------------------------------------------------------
# Size limit, integration and state preservation
# ---------------------------------------------------------------------------
def test_exhaustive_search_size_limit() -> None:
    mesh = load("mesh12")
    for link in mesh["links"]:
        link["active"] = False
    result = exhaustive_search_plan(mesh, 4)
    assert result["status"] == "skipped_size_limit"
    assert result["plan"] is None
    assert result["search_space_sets"] == 1 + 16 + 120 + 560 + 1820
    assert result["search_space_sets"] > result["max_evaluations"]

    comparison = compare_recovery_strategies(mesh, 4)
    assert {r["strategy"] for r in comparison["comparison"]} == {"dynamic_greedy", "static_ranking"}
    assert all(r["matches_optimal_score"] is None for r in comparison["comparison"])
    assert comparison["strategies"]["exhaustive_search"]["status"] == "skipped_size_limit"


def test_exhaustive_search_limit_is_configurable() -> None:
    result = exhaustive_search_plan(abxcd(), 2, max_evaluations=3)
    assert result["status"] == "skipped_size_limit"  # 1 + 2 + 1 = 4 sets
    assert exhaustive_search_plan(abxcd(), 2, max_evaluations=4)["status"] == "completed"
    comparison = compare_recovery_strategies(abxcd(), 2, include_exhaustive=False)
    assert "exhaustive_search" not in comparison["strategies"]


def test_no_inactive_links() -> None:
    comparison = compare_recovery_strategies(load("basic"), 3)
    assert comparison["candidate_links"] == []
    for result in comparison["strategies"].values():
        assert result["plan"] == []
    assert comparison["strategies"]["dynamic_greedy"]["stop_reason"] == "no_inactive_links_left"


def test_live_simulator_and_input_are_not_modified() -> None:
    sim = OSPFSimulator(load("basic"))
    sim.fail_link("AB")
    sim.fail_link("CD")
    sim.run_until_idle()
    snapshot = sim.snapshot()
    topology = sim.get_topology()
    before = deepcopy(topology)
    comparison = compare_recovery_strategies(topology, 2)
    assert topology == before
    assert sim.snapshot() == snapshot
    assert sim.get_pending_events() == []
    assert comparison["strategies"]["dynamic_greedy"]["final"]["connectivity_ratio"] == 1.0


def test_comparison_is_json_serializable_and_complete() -> None:
    comparison = compare_recovery_strategies(static_trap(), 2)
    assert json.loads(json.dumps(comparison)) == comparison
    assert comparison["best_strategy"] in ("dynamic_greedy", "exhaustive_search")
    for row in comparison["comparison"]:
        for key in (
            "newly_reachable_pairs",
            "total_path_cost_reduction",
            "reachable_pairs_by_step",
            "computation_time_ms",
            "recovered_link_count",
        ):
            assert key in row
    assert comparison["objective"]["tie_breaks"]
    assert comparison["limitations"]


def _without_timing(value):
    if isinstance(value, dict):
        return {k: _without_timing(v) for k, v in value.items() if not k.endswith("_ms")}
    if isinstance(value, list):
        return [_without_timing(v) for v in value]
    return value


def test_documented_recovery_planning_examples_match_a_real_run(tmp_path: Path) -> None:
    from backend.analysis.recovery_planning_demo import write_examples

    docs_dir = TOPOLOGY_DIR.parents[1] / "docs" / "analysis" / "examples"
    for generated in write_examples(tmp_path):
        committed = json.loads((docs_dir / generated.name).read_text(encoding="utf-8"))
        fresh = json.loads(generated.read_text(encoding="utf-8"))
        assert _without_timing(committed) == _without_timing(fresh), (
            f"{generated.name} is stale; run python -m "
            "backend.analysis.recovery_planning_demo --write-examples docs/analysis/examples"
        )
