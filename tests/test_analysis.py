"""Tests for the Phase 3 analysis layer (backend/analysis)."""

import json
import random
from copy import deepcopy
from pathlib import Path

import pytest

from backend.analysis import (
    TIME_UNIT,
    all_pairs_shortest_costs,
    connectivity_analysis,
    critical_link_analysis,
    pair_count,
    reconvergence_metrics,
    reconvergence_metrics_from_snapshot,
    recovery_priority_analysis,
    routing_consistency,
)
from backend.ospf import OSPFSimulator, SimulationConfig

TOPOLOGY_DIR = Path(__file__).resolve().parents[1] / "data" / "topologies"


def load(name: str) -> dict:
    return json.loads((TOPOLOGY_DIR / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def basic() -> dict:
    return load("basic")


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


def by_id(result: dict) -> dict:
    return {c["link_id"]: c for c in result["candidates"]}


# ---------------------------------------------------------------------------
# Feature A - reconvergence metrics
# ---------------------------------------------------------------------------
def test_basic_bd_failure_still_reconverges_and_is_measured(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    assert sim.get_routing_table("A")["D"]["path"] == ["A", "C", "D"]

    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["time_unit"] == TIME_UNIT
    assert result["matches_simulator_episodes"] is True
    assert result["episode_count"] == result["completed_episode_count"] == 1
    assert result["has_ongoing_episode"] is False

    episode = result["episodes"][0]
    assert episode["episode_id"] == 1
    assert episode["status"] == "completed"
    assert (episode["started_at"], episode["converged_at"], episode["duration"]) == (0, 3, 3)
    assert episode["convergence_status"] == "converged"
    assert episode["partitioned_at_convergence"] is False
    assert [c["link_id"] for c in episode["topology_changes"]] == ["BD"]

    # Distinct operations, counted separately (verified against the trace).
    assert episode["lsa_generations"] == 2
    assert episode["lsa_transmissions"] == 6
    assert episode["lsa_receptions"] == 6
    assert episode["lsdb_updates"] == 8
    assert episode["lsdb_updates_self_originated"] == 2
    assert episode["lsdb_updates_from_flooding"] == 6
    assert episode["lsa_rejections"] == 0
    assert episode["spf_calculations"] == 8

    # C ran SPF twice but its table did not change.
    assert episode["routers_with_routing_table_changes"] == ["A", "B", "D"]
    assert episode["routing_table_changed_router_count"] == 3
    assert episode["routers_with_net_routing_table_change"] == ["A", "B", "D"]


def test_basic_bd_failure_then_recovery_gives_two_episodes(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    sim.recover_link("BD")
    sim.run_until_idle()
    assert sim.get_routing_table("A")["D"]["path"] == ["A", "B", "D"]

    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["matches_simulator_episodes"] is True
    assert [e["episode_id"] for e in result["episodes"]] == [1, 2]
    recovery = result["episodes"][1]
    assert recovery["topology_changes"][0]["event_type"] == "link_recovery"
    assert recovery["started_at"] == 3
    assert recovery["duration"] == recovery["converged_at"] - recovery["started_at"]
    assert recovery["start_record_id"] > result["episodes"][0]["end_record_id"]
    assert result["summary"]["total_duration"] == sum(e["duration"] for e in result["episodes"])


def test_duration_scales_with_virtual_delay(basic: dict) -> None:
    sim = OSPFSimulator(basic, SimulationConfig(transmission_delay=2))
    sim.fail_link("BD")
    sim.run_until_idle()
    episode = reconvergence_metrics(sim.get_history())["episodes"][0]
    assert episode["duration"] == 6
    assert episode["time_unit"] == TIME_UNIT


def test_event_counts_match_history_records(basic: dict) -> None:
    sim = OSPFSimulator(load("mesh12"))
    sim.fail_link("GWJ-JEJ")
    sim.run_until_idle()
    history = sim.get_history()
    episode = reconvergence_metrics(history)["episodes"][0]
    window = [
        r for r in history
        if episode["start_record_id"] <= r["record_id"] <= episode["end_record_id"]
    ]
    for event_type, name in [
        ("lsa_transmission", "lsa_transmissions"),
        ("lsa_reception", "lsa_receptions"),
        ("lsdb_update", "lsdb_updates"),
        ("spf_calculation", "spf_calculations"),
    ]:
        assert episode[name] == sum(r["event_type"] == event_type for r in window)
    # Receptions = installations + rejections (+ none dropped on arrival here).
    assert episode["lsa_receptions"] == episode["lsdb_updates_from_flooding"] + episode["lsa_rejections"]


def test_convergence_time_differs_from_queue_drain_time() -> None:
    sim = OSPFSimulator(load("mesh12"))
    sim.fail_link("GWJ-JEJ")
    sim.run_until_idle()
    episode = reconvergence_metrics(sim.get_history())["episodes"][0]
    # Late duplicate LSAs are rejected after convergence: they are reported
    # separately and do not extend the reconvergence duration.
    assert episode["post_convergence_record_count"] > 0
    assert episode["post_convergence_counts"]["lsa_rejections"] > 0
    assert episode["last_activity_time"] > episode["converged_at"]
    assert episode["converged_at"] == sim.convergence_status()["reconvergence_episodes"][0]["converged_at"]


def test_ongoing_episode_is_incomplete(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until(1)
    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["episode_count"] == 1
    assert result["completed_episode_count"] == 0
    assert result["has_ongoing_episode"] is True
    episode = result["episodes"][0]
    assert episode["status"] == "ongoing" and episode["complete"] is False
    assert episode["converged_at"] is None and episode["duration"] is None
    assert episode["elapsed_so_far"] == 1
    assert episode["convergence_status"] == "converging"
    assert episode["current_partition"]["partitioned"] is False
    assert episode["trigger_event_ids"] == ["E00001"]
    assert result["summary"]["average_duration"] is None


def test_missing_episodes() -> None:
    assert reconvergence_metrics([])["episode_count"] == 0
    sim = OSPFSimulator(load("basic"))
    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["episodes"] == []
    assert result["has_ongoing_episode"] is False
    assert result["summary"]["total_duration"] is None
    assert result["matches_simulator_episodes"] is True


def test_ignored_change_does_not_open_an_episode(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.recover_link("BD")  # already up
    sim.run_until_idle()
    assert reconvergence_metrics(sim.get_history())["episode_count"] == 0


def test_same_time_change_before_convergence_extends_episode(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.fail_link("AC", delay=3)  # t=3, processed before the t=3 receptions
    sim.run_until_idle()
    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["matches_simulator_episodes"] is True
    assert result["episode_count"] == 1
    assert len(result["episodes"][0]["trigger_event_ids"]) == 2


def test_simultaneous_failures_form_one_episode(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.fail_link("AB")
    sim.run_until_idle()
    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["matches_simulator_episodes"] is True
    episode = result["episodes"][0]
    assert episode["trigger_event_ids"] == ["E00001", "E00002"]
    assert episode["partitioned_at_convergence"] is True


def test_change_at_convergence_timestamp_opens_new_episode(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    converged_at = sim.convergence_status()["reconvergence_episodes"][0]["converged_at"]
    assert sim.time == converged_at
    sim.fail_link("AC")  # same virtual timestamp, but after convergence
    sim.run_until_idle()
    result = reconvergence_metrics_from_snapshot(sim.snapshot())
    assert result["matches_simulator_episodes"] is True
    assert result["episode_count"] == 2
    assert result["episodes"][1]["started_at"] == converged_at


def test_flapping_changes_tables_but_has_no_net_change(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.recover_link("BD", delay=1)
    sim.run_until_idle()
    episode = reconvergence_metrics_from_snapshot(sim.snapshot())["episodes"][0]
    assert episode["routers_with_routing_table_changes"]
    assert episode["routers_with_net_routing_table_change"] == []


def test_metrics_do_not_modify_history(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    snapshot = sim.snapshot()
    before = deepcopy(snapshot)
    result = reconvergence_metrics_from_snapshot(snapshot)
    assert snapshot == before
    json.dumps(result)  # JSON-compatible


# ---------------------------------------------------------------------------
# Feature B - connectivity
# ---------------------------------------------------------------------------
def test_pair_count() -> None:
    assert [pair_count(n) for n in range(5)] == [0, 0, 1, 3, 6]


def test_fully_connected_topology(basic: dict) -> None:
    result = connectivity_analysis(basic)
    assert result["component_count"] == 1
    assert result["components"][0]["router_ids"] == ["A", "B", "C", "D"]
    assert (result["total_pairs"], result["reachable_pairs"], result["unreachable_pairs"]) == (6, 6, 0)
    assert result["connectivity_ratio"] == 1.0
    assert result["partitioned"] is False


def test_partitioned_topology_matches_spec_example(basic: dict) -> None:
    result = connectivity_analysis(with_inactive(basic, "AB", "CD"))
    assert [c["router_ids"] for c in result["components"]] == [["A", "C"], ["B", "D"]]
    assert result["component_count"] == 2
    assert (result["total_pairs"], result["reachable_pairs"], result["unreachable_pairs"]) == (6, 2, 4)
    assert result["connectivity_ratio"] == pytest.approx(1 / 3)
    assert result["partitioned"] is True


def test_isolated_routers() -> None:
    result = connectivity_analysis(topo(["A", "B", "C"], []))
    assert result["isolated_routers"] == ["A", "B", "C"]
    assert result["connectivity_ratio"] == 0.0


@pytest.mark.parametrize("routers", [[], ["A"]])
def test_empty_and_single_router_topology(routers: list[str]) -> None:
    result = connectivity_analysis(topo(routers, []))
    assert result["total_pairs"] == result["reachable_pairs"] == result["unreachable_pairs"] == 0
    assert result["connectivity_ratio"] is None
    assert result["component_count"] == len(routers)


def test_connectivity_uses_only_active_links_and_keeps_input(basic: dict) -> None:
    topology = with_inactive(basic, "AB", "BD")
    before = deepcopy(topology)
    result = connectivity_analysis(topology)
    assert result["isolated_routers"] == ["B"]
    assert result["reachable_pairs"] == 3
    assert topology == before


def test_physical_connectivity_differs_from_routing_view_during_reconvergence(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until(0)
    snapshot = sim.snapshot()
    # Physically still fully connected...
    assert connectivity_analysis(snapshot["topology"])["connectivity_ratio"] == 1.0
    # ...but A still routes to D over the failed BD link.
    view = routing_consistency(snapshot["topology"], snapshot["routing_tables"])
    assert view["consistent"] is False
    assert {"source": "A", "destination": "D"} in [
        {k: r[k] for k in ("source", "destination")} for r in view["routes_over_inactive_links"]
    ]
    sim.run_until_idle()
    snapshot = sim.snapshot()
    assert routing_consistency(snapshot["topology"], snapshot["routing_tables"])["consistent"] is True


def test_routing_consistency_after_partition(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("AB")
    sim.fail_link("CD")
    sim.run_until_idle()
    snapshot = sim.snapshot()
    view = routing_consistency(snapshot["topology"], snapshot["routing_tables"])
    assert view["consistent"] is True
    assert view["physically_reachable_ordered_pairs"] == 4
    assert view["routed_ordered_pairs"] == 4


# ---------------------------------------------------------------------------
# Feature C - critical links
# ---------------------------------------------------------------------------
def triangle_with_tail() -> dict:
    # Triangle A-B-C plus a pendant router D attached to C only.
    return topo(
        ["A", "B", "C", "D"],
        [("AB", "A", "B", 1), ("BC", "B", "C", 1), ("AC", "A", "C", 1), ("CD", "C", "D", 1)],
    )


def test_critical_bridge_is_ranked_first() -> None:
    result = critical_link_analysis(triangle_with_tail())
    assert result["most_critical_link"] == "CD"
    cd = by_id(result)["CD"]
    assert cd["rank"] == 1
    assert cd["newly_unreachable_pairs"] == 3
    assert sorted(cd["newly_unreachable_pair_list"]) == [["A", "D"], ["B", "D"], ["C", "D"]]
    assert cd["baseline_reachable_pairs"] == 6
    assert cd["remaining_reachable_pairs"] == 3
    assert cd["resulting_component_count"] == 2
    assert cd["connectivity_ratio_after_failure"] == pytest.approx(0.5)
    assert cd["comparable_pair_count"] == 3
    assert cd["total_path_cost_increase"] == 0
    assert cd["disconnects_network"] is True


def test_non_critical_links_have_alternative_routes(basic: dict) -> None:
    result = critical_link_analysis(basic)
    assert result["candidate_count"] == 4
    for candidate in result["candidates"]:
        assert candidate["newly_unreachable_pairs"] == 0
        assert candidate["resulting_component_count"] == 1
        assert candidate["connectivity_ratio_after_failure"] == 1.0
        assert candidate["comparable_pair_count"] == 6


def test_cost_increase_without_connectivity_loss(basic: dict) -> None:
    ab = by_id(critical_link_analysis(basic))["AB"]
    # A-B 1->6, A-D 2->5, B-C 3->4.
    assert ab["newly_unreachable_pairs"] == 0
    assert ab["pairs_with_cost_increase"] == 3
    assert ab["total_path_cost_increase"] == 9
    assert ab["max_path_cost_increase"] == 5
    assert ab["average_path_cost_increase"] == pytest.approx(9 / 6)
    assert [c["link_id"] for c in critical_link_analysis(basic)["candidates"]] == ["AB", "BD", "AC", "CD"]


def test_equal_impact_links_share_impact_rank_and_use_link_id_order() -> None:
    square = topo(
        ["A", "B", "C", "D"],
        [("L3", "A", "B", 1), ("L1", "B", "C", 1), ("L4", "C", "D", 1), ("L2", "D", "A", 1)],
    )
    result = critical_link_analysis(square)
    assert [c["link_id"] for c in result["candidates"]] == ["L1", "L2", "L3", "L4"]
    assert [c["rank"] for c in result["candidates"]] == [1, 2, 3, 4]
    assert {c["impact_rank"] for c in result["candidates"]} == {1}
    assert len({c["total_path_cost_increase"] for c in result["candidates"]}) == 1


def test_ranking_is_deterministic_regardless_of_input_order() -> None:
    mesh = load("mesh12")
    expected = critical_link_analysis(mesh)
    rng = random.Random(42)
    for _ in range(3):
        shuffled = deepcopy(mesh)
        rng.shuffle(shuffled["links"])
        result = critical_link_analysis(shuffled)
        assert [c["link_id"] for c in result["candidates"]] == [
            c["link_id"] for c in expected["candidates"]
        ]
        assert result == critical_link_analysis(shuffled)


def test_already_disconnected_baseline() -> None:
    topology = topo(
        ["A", "B", "C", "D", "E"],
        [
            ("AB", "A", "B", 1),
            ("AC", "A", "C", 1),
            ("BC", "B", "C", 1),
            ("CD", "C", "D", 1, False),
            ("DE", "D", "E", 1),
        ],
    )
    result = critical_link_analysis(topology)
    assert result["baseline"]["reachable_pairs"] == 4
    assert result["baseline"]["connectivity_ratio"] == pytest.approx(4 / 10)
    assert "CD" not in by_id(result)  # inactive links are not candidates
    de = by_id(result)["DE"]
    assert result["most_critical_link"] == "DE"
    assert de["newly_unreachable_pairs"] == 1  # only pairs that were reachable
    assert de["connectivity_ratio_after_failure"] == pytest.approx(3 / 10)
    assert de["resulting_component_count"] == 3


def test_no_comparable_pairs_gives_null_average() -> None:
    result = critical_link_analysis(topo(["A", "B"], [("AB", "A", "B", 4)]))
    ab = result["candidates"][0]
    assert ab["newly_unreachable_pairs"] == 1
    assert ab["comparable_pair_count"] == 0
    assert ab["average_path_cost_increase"] is None
    assert ab["max_path_cost_increase"] is None
    assert ab["connectivity_ratio_after_failure"] == 0.0


@pytest.mark.parametrize("routers", [[], ["A"]])
def test_critical_analysis_on_trivial_topologies(routers: list[str]) -> None:
    result = critical_link_analysis(topo(routers, []))
    assert result["candidates"] == []
    assert result["most_critical_link"] is None
    assert result["baseline"]["connectivity_ratio"] is None


def test_original_topology_and_simulator_are_preserved(basic: dict) -> None:
    before = deepcopy(basic)
    critical_link_analysis(basic)
    recovery_priority_analysis(with_inactive(basic, "BD"))
    assert basic == before

    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    snapshot = sim.snapshot()
    critical_link_analysis(sim.get_topology())
    recovery_priority_analysis(snapshot["topology"])
    connectivity_analysis(snapshot["topology"])
    reconvergence_metrics_from_snapshot(snapshot)
    assert sim.snapshot() == snapshot


def test_all_pairs_costs_use_dijkstra(basic: dict) -> None:
    costs = {(r["source"], r["target"]): r["cost"] for r in all_pairs_shortest_costs(basic)}
    assert costs == {
        ("A", "B"): 1, ("A", "C"): 2, ("A", "D"): 2,
        ("B", "C"): 3, ("B", "D"): 1, ("C", "D"): 3,
    }
    rows = all_pairs_shortest_costs(with_inactive(basic, "AB", "CD"))
    assert {(r["source"], r["target"]) for r in rows if not r["reachable"]} == {
        ("A", "B"), ("A", "D"), ("B", "C"), ("C", "D")
    }
    assert all(r["cost"] is None for r in rows if not r["reachable"])


def test_results_are_json_serializable(basic: dict) -> None:
    for result in (
        connectivity_analysis(basic),
        critical_link_analysis(basic),
        recovery_priority_analysis(with_inactive(basic, "BD")),
    ):
        assert json.loads(json.dumps(result)) == result


# ---------------------------------------------------------------------------
# Feature D - recovery priority (optional)
# ---------------------------------------------------------------------------
def test_recovery_reconnecting_two_components(basic: dict) -> None:
    result = recovery_priority_analysis(with_inactive(basic, "AB", "CD"))
    candidates = by_id(result)
    for link_id in ("AB", "CD"):
        assert candidates[link_id]["newly_reachable_pairs"] == 4
        assert candidates[link_id]["resulting_component_count"] == 1
        assert candidates[link_id]["connectivity_ratio_after_recovery"] == 1.0
        assert candidates[link_id]["has_immediate_benefit"] is True
    # Multiple equally beneficial candidates: shared impact rank, link-ID order.
    assert [c["link_id"] for c in result["candidates"]] == ["AB", "CD"]
    assert [c["impact_rank"] for c in result["candidates"]] == [1, 1]
    assert result["recommended_link"] == "AB"


def test_recovery_that_only_improves_cost(basic: dict) -> None:
    result = recovery_priority_analysis(with_inactive(basic, "BD"))
    bd = result["candidates"][0]
    assert bd["newly_reachable_pairs"] == 0
    assert bd["total_path_cost_reduction"] == 8  # A-D 5->2, B-D 6->1
    assert bd["pairs_with_cost_reduction"] == 2
    assert bd["average_path_cost_reduction"] == pytest.approx(8 / 6)
    assert result["recommended_link"] == "BD"


def test_reconnection_ranks_above_cost_reduction(basic: dict) -> None:
    topology = with_inactive(basic, "BD")
    topology["routers"].append({"id": "E"})
    topology["links"].append(
        {"id": "CE", "source": "C", "target": "E", "cost": 1, "active": False}
    )
    result = recovery_priority_analysis(topology)
    # CE reconnects E (4 pairs) and outranks BD's larger cost reduction (8).
    assert [c["link_id"] for c in result["candidates"]] == ["CE", "BD"]
    assert by_id(result)["CE"]["newly_reachable_pairs"] == 4
    assert by_id(result)["CE"]["total_path_cost_reduction"] == 0
    assert by_id(result)["BD"]["total_path_cost_reduction"] == 8
    assert [c["impact_rank"] for c in result["candidates"]] == [1, 2]


def test_no_immediate_benefit_from_single_recovery() -> None:
    triangle = topo(
        ["A", "B", "C"],
        [("AB", "A", "B", 1), ("BC", "B", "C", 1), ("AC", "A", "C", 5, False)],
    )
    result = recovery_priority_analysis(triangle)
    ac = result["candidates"][0]
    assert ac["has_immediate_benefit"] is False
    assert ac["newly_reachable_pairs"] == 0 and ac["total_path_cost_reduction"] == 0
    assert result["recommended_link"] is None
    assert result["limitations"]


def test_marginal_benefit_grows_after_another_recovery() -> None:
    # A-B | X | C-D, with X joined to both sides by failed links.
    topology = topo(
        ["A", "B", "X", "C", "D"],
        [
            ("AB", "A", "B", 1),
            ("CD", "C", "D", 1),
            ("BX", "B", "X", 1, False),
            ("XC", "X", "C", 1, False),
        ],
    )
    first = by_id(recovery_priority_analysis(topology))
    assert first["BX"]["newly_reachable_pairs"] == 2
    assert first["XC"]["newly_reachable_pairs"] == 2
    restored = deepcopy(topology)
    for link in restored["links"]:
        if link["id"] == "BX":
            link["active"] = True
    second = by_id(recovery_priority_analysis(restored))
    assert second["XC"]["newly_reachable_pairs"] == 6  # grew from 2 to 6


def test_recovery_with_nothing_to_recover(basic: dict) -> None:
    result = recovery_priority_analysis(basic)
    assert result["candidates"] == [] and result["recommended_link"] is None


def test_recovery_does_not_recover_a_real_link(basic: dict) -> None:
    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until_idle()
    before = sim.snapshot()
    result = recovery_priority_analysis(sim.get_topology())
    assert result["recommended_link"] == "BD"
    assert sim.snapshot() == before
    assert sim.get_pending_events() == []
    assert next(l for l in sim.get_topology()["links"] if l["id"] == "BD")["active"] is False


def test_documented_analysis_examples_match_a_real_run(tmp_path: Path) -> None:
    from backend.analysis.demo import write_examples

    docs_dir = TOPOLOGY_DIR.parents[1] / "docs" / "analysis" / "examples"
    for generated in write_examples(tmp_path):
        committed = docs_dir / generated.name
        assert committed.read_text(encoding="utf-8") == generated.read_text(encoding="utf-8"), (
            f"{committed.name} is stale; run "
            "python -m backend.analysis.demo --write-examples docs/analysis/examples"
        )
