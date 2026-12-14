"""Independent Phase 3 QA oracles and replay checks.

These tests compare production analysis with a separate Floyd-Warshall
implementation and replay event sequences through the real SimulationService.
They do not use mocks or claim LLM evaluation.
"""
from copy import deepcopy
import json
from pathlib import Path

from backend.analysis import (
    all_pairs_shortest_costs,
    connectivity_analysis,
    critical_link_analysis,
    reconvergence_metrics_from_snapshot,
    recovery_priority_analysis,
    routing_consistency,
)
from backend.simulation.service import SimulationService


SCENARIO_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "qa"
    / "phase3_llm_scenarios.json"
)


def _topology():
    return {
        "routers": [{"id": node} for node in ("A", "B", "C", "D")],
        "links": [
            {"id": "AB", "source": "A", "target": "B", "cost": 1, "active": True},
            {"id": "AC", "source": "A", "target": "C", "cost": 4, "active": True},
            {"id": "BC", "source": "B", "target": "C", "cost": 2, "active": True},
            {"id": "CD", "source": "C", "target": "D", "cost": 3, "active": True},
            {"id": "BD", "source": "B", "target": "D", "cost": 9, "active": False},
        ],
    }


def _floyd_warshall(topology):
    """Independent all-pairs oracle using Floyd-Warshall."""
    ids = [router["id"] for router in topology["routers"]]
    infinity = 10**12
    dist = {a: {b: (0 if a == b else infinity) for b in ids} for a in ids}
    for link in topology["links"]:
        if link["active"]:
            a, b, cost = link["source"], link["target"], link["cost"]
            dist[a][b] = min(dist[a][b], cost)
            dist[b][a] = min(dist[b][a], cost)
    for middle in ids:
        for source in ids:
            for target in ids:
                dist[source][target] = min(
                    dist[source][target],
                    dist[source][middle] + dist[middle][target],
                )
    return {
        (source, target): None if dist[source][target] == infinity else dist[source][target]
        for i, source in enumerate(ids)
        for target in ids[i + 1 :]
    }


def _load_scenarios():
    payload = json.loads(SCENARIO_FILE.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.1"
    return payload["scenarios"]


def _capture(service):
    snapshot = service.snapshot()
    topology = snapshot["topology"]
    connectivity = connectivity_analysis(topology)
    connectivity["routing_consistency"] = routing_consistency(
        topology, snapshot["routing_tables"]
    )
    return {
        "snapshot": snapshot,
        "connectivity": connectivity,
        "critical_links": critical_link_analysis(topology),
        "recovery": recovery_priority_analysis(topology),
        "reconvergence": reconvergence_metrics_from_snapshot(snapshot),
    }


def _replay_scenario(scenario):
    service = SimulationService()
    topology = {
        "routers": [{"id": router_id} for router_id in scenario["initial_topology"]["routers"]],
        "links": deepcopy(scenario["initial_topology"]["links"]),
    }
    service.set_topology(topology)
    captures = {"initial": _capture(service)}

    for event in scenario["events"]:
        service.change_link(event["link_id"], event["action"])
        label = f"after_event_{event['order']:02d}"
        captures[f"{label}_immediate"] = _capture(service)
        service.run()
        captures[f"{label}_converged"] = _capture(service)

    return service, captures


def _candidate_map(report):
    return {row["link_id"]: row for row in report["candidates"]}


def test_all_pairs_costs_match_independent_floyd_warshall():
    topology = _topology()
    before = deepcopy(topology)
    expected = _floyd_warshall(topology)
    actual = {
        (row["source"], row["target"]): row["cost"]
        for row in all_pairs_shortest_costs(topology)
    }
    assert actual == expected
    assert topology == before


def test_connectivity_pair_counts_match_independent_reachability_oracle():
    topology = _topology()
    before = deepcopy(topology)
    expected = _floyd_warshall(topology)
    reachable = sum(cost is not None for cost in expected.values())
    total = len(expected)
    result = connectivity_analysis(topology)
    assert result["total_pairs"] == total
    assert result["reachable_pairs"] == reachable
    assert result["unreachable_pairs"] == total - reachable
    assert topology == before


def test_critical_and_recovery_analyses_do_not_mutate_input():
    topology = _topology()
    before = deepcopy(topology)
    critical_link_analysis(topology)
    recovery_priority_analysis(topology)
    assert topology == before


def test_unreachable_pairs_are_none_not_infinite_or_sentinel():
    topology = {
        "routers": [{"id": node} for node in ("A", "B", "C")],
        "links": [
            {"id": "AB", "source": "A", "target": "B", "cost": 2, "active": True},
        ],
    }
    rows = all_pairs_shortest_costs(topology)
    assert {(row["source"], row["target"]): row["cost"] for row in rows} == {
        ("A", "B"): 2,
        ("A", "C"): None,
        ("B", "C"): None,
    }


def test_all_eight_scenario_event_sequences_replay_without_invalid_transitions():
    scenarios = _load_scenarios()
    assert len(scenarios) == 8
    for scenario in scenarios:
        service, captures = _replay_scenario(scenario)
        assert len(captures) == 1 + 2 * len(scenario["events"])
        assert captures["initial"]["snapshot"]["step"] == 0
        for capture in captures.values():
            json.dumps(capture["connectivity"])
            json.dumps(capture["critical_links"])
            json.dumps(capture["recovery"])
            assert capture["snapshot"]["run_id"]
            assert isinstance(capture["snapshot"]["step"], int)
        assert service.snapshot()["preset"] == "custom"


def test_scenario_01_healthy_and_scenario_02_alternate_path():
    scenarios = {row["id"]: row for row in _load_scenarios()}
    _, healthy = _replay_scenario(scenarios["P3-QA-01"])
    assert healthy["initial"]["connectivity"]["partitioned"] is False
    assert healthy["initial"]["connectivity"]["unreachable_pairs"] == 0

    _, alternate = _replay_scenario(scenarios["P3-QA-02"])
    after_failure = alternate["after_event_01_converged"]["connectivity"]
    assert after_failure["partitioned"] is False
    assert after_failure["unreachable_pairs"] == 0


def test_scenario_03_multiple_failures_partition_into_two_pairs():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-03")
    _, captures = _replay_scenario(scenario)
    report = captures["after_event_02_converged"]["connectivity"]
    components = {frozenset(row["router_ids"]) for row in report["components"]}
    assert components == {frozenset(("A", "C")), frozenset(("B", "D"))}
    assert report["reachable_pairs"] == 2
    assert report["unreachable_pairs"] == 4


def test_scenario_04_zero_benefit_candidate_is_retained():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-04")
    _, captures = _replay_scenario(scenario)
    candidates = _candidate_map(captures["after_event_01_converged"]["recovery"])
    assert candidates["AC"]["newly_reachable_pairs"] == 0
    assert candidates["AC"]["total_path_cost_reduction"] == 0
    assert candidates["AC"]["has_immediate_benefit"] is False


def test_scenario_05_recovery_marginal_benefit_is_non_additive():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-05")
    _, captures = _replay_scenario(scenario)
    before = _candidate_map(captures["after_event_02_converged"]["recovery"])
    assert before["BX"]["newly_reachable_pairs"] == 2
    assert before["XC"]["newly_reachable_pairs"] == 2

    after_bx = _candidate_map(captures["after_event_03_converged"]["recovery"])
    assert after_bx["XC"]["newly_reachable_pairs"] == 6
    assert captures["after_event_04_converged"]["connectivity"]["unreachable_pairs"] == 0


def test_scenario_06_equal_recovery_candidates_have_deterministic_tie_break():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-06")
    _, captures = _replay_scenario(scenario)
    report = captures["after_event_02_converged"]["recovery"]
    candidates = _candidate_map(report)
    assert candidates["AB"]["newly_reachable_pairs"] == 3
    assert candidates["BD"]["newly_reachable_pairs"] == 3
    assert candidates["AB"]["impact_rank"] == candidates["BD"]["impact_rank"] == 1
    assert report["recommended_link"] == "AB"


def test_scenario_07_all_routers_are_isolated():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-07")
    _, captures = _replay_scenario(scenario)
    report = captures["after_event_03_converged"]["connectivity"]
    assert report["component_count"] == 4
    assert report["reachable_pairs"] == 0
    assert report["unreachable_pairs"] == 6


def test_scenario_08_zero_benefit_remains_zero_after_other_recovery():
    scenario = next(row for row in _load_scenarios() if row["id"] == "P3-QA-08")
    _, captures = _replay_scenario(scenario)
    before = _candidate_map(captures["after_event_02_converged"]["recovery"])
    assert before["CD"]["newly_reachable_pairs"] == 3
    assert before["AC"]["newly_reachable_pairs"] == 0
    after = captures["after_event_03_converged"]
    assert after["connectivity"]["reachable_pairs"] == 6
    assert after["recovery"]["recommended_link"] is None
    candidate = _candidate_map(after["recovery"])["AC"]
    assert candidate["newly_reachable_pairs"] == 0
    assert candidate["total_path_cost_reduction"] == 0
    assert candidate["has_immediate_benefit"] is False
