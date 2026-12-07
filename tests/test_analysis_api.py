"""Phase 3 REST integration and snapshot identity checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.simulation.service import SimulationService


ANALYSES = ("reconvergence", "connectivity", "critical-links", "recovery")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "simulation", SimulationService())
    with TestClient(main.app) as value:
        yield value


def snapshot(client, **query):
    response = client.get("/api/simulation/snapshot", params=query)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()


def identity(payload):
    return payload["run_id"], payload["step"]


def read_reports(client):
    before = snapshot(client)
    history = client.get("/api/simulation/history").json()
    legacy_events = client.get("/api/simulation/events").json()
    reports = {}
    for name in ANALYSES:
        response = client.get(f"/api/analysis/{name}")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        reports[name] = response.json()
        assert identity(reports[name]) == identity(before)
    assert snapshot(client) == before
    assert client.get("/api/simulation/history").json() == history
    assert client.get("/api/simulation/events").json() == legacy_events
    return reports


def set_link(client, link_id, action):
    response = client.post("/api/simulation/start", json={"link_id": link_id, "action": action})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("preset,routers,links", [("basic", 4, 4), ("ring8", 8, 10), ("mesh12", 12, 16)])
def test_analysis_for_healthy_presets(client, preset, routers, links):
    selected = client.post("/api/topology/select", json={"preset": preset})
    assert selected.status_code == 200
    assert selected.json() == snapshot(client)
    reports = read_reports(client)

    assert reports["reconvergence"]["episodes"] == []
    assert reports["reconvergence"]["matches_simulator_episodes"] is True
    physical = reports["connectivity"]
    assert physical["router_count"] == routers
    assert physical["active_link_count"] == links
    assert physical["reachable_pairs"] == routers * (routers - 1) // 2
    assert physical["connectivity_ratio"] == 1.0
    assert physical["routing_consistency"]["consistent"] is True
    critical = reports["critical-links"]
    assert critical["candidate_count"] == links
    assert critical["most_critical_link"] == critical["candidates"][0]["link_id"]
    assert reports["recovery"]["candidate_count"] == 0
    assert reports["recovery"]["candidates"] == []
    assert reports["recovery"]["recommended_link"] is None


def test_analysis_for_empty_topology(client):
    response = client.put("/api/topology", json={"routers": [], "links": []})
    assert response.status_code == 200
    assert response.json() == {"routers": [], "links": []}
    assert snapshot(client)["simulation_ready"] is False
    reports = read_reports(client)

    reconvergence = reports["reconvergence"]
    assert reconvergence["episodes"] == []
    assert reconvergence["summary"] == dict.fromkeys(
        ("total_duration", "average_duration", "max_duration", "min_duration")
    )
    assert "matches_simulator_episodes" not in reconvergence
    physical = reports["connectivity"]
    assert physical["components"] == []
    assert physical["total_pairs"] == 0 and physical["connectivity_ratio"] is None
    assert physical["routing_consistency"]["ordered_pairs_checked"] == 0
    assert reports["critical-links"]["candidates"] == []
    assert reports["critical-links"]["most_critical_link"] is None
    assert reports["recovery"]["candidates"] == []
    assert reports["recovery"]["recommended_link"] is None


def test_single_failure_tracks_ongoing_and_completed_reconvergence(client):
    initial = snapshot(client)
    failed = set_link(client, "BD", "fail")
    assert identity(failed) == (initial["run_id"], 1)
    reports = read_reports(client)
    ongoing = reports["reconvergence"]["episodes"][0]
    assert ongoing["status"] == "ongoing" and ongoing["convergence_status"] == "converging"
    assert ongoing["duration"] is None and ongoing["elapsed_so_far"] == 0
    assert ongoing["topology_changes"][0]["link_id"] == "BD"
    assert reports["connectivity"]["partitioned"] is False
    assert reports["connectivity"]["routing_consistency"]["routes_over_inactive_links_count"] > 0
    recovery = reports["recovery"]
    assert recovery["recommended_link"] == "BD"
    assert recovery["candidates"][0]["total_path_cost_reduction"] == 8

    finished = client.post("/api/simulation/run")
    assert finished.status_code == 200
    done = finished.json()["snapshot"]
    assert done["run_id"] == initial["run_id"] and done["step"] > failed["step"]
    reports = read_reports(client)
    finished_episode = reports["reconvergence"]["episodes"][0]
    assert finished_episode["status"] == "completed"
    assert finished_episode["convergence_status"] == "converged"
    assert finished_episode["duration"] > 0 and finished_episode["elapsed_so_far"] is None
    assert all(finished_episode[key] > 0 for key in ("lsa_transmissions", "lsdb_updates", "spf_calculations"))
    assert reports["reconvergence"]["matches_simulator_episodes"] is True
    assert reports["connectivity"]["routing_consistency"]["consistent"] is True


def test_multiple_failures_report_partition_and_tied_recoveries(client):
    set_link(client, "AB", "fail")
    set_link(client, "CD", "fail")
    reports = read_reports(client)
    physical = reports["connectivity"]
    assert physical["partitioned"] is True
    assert {frozenset(row["router_ids"]) for row in physical["components"]} == {
        frozenset(("A", "C")), frozenset(("B", "D")),
    }
    assert physical["reachable_pairs"] == 2 and physical["unreachable_pairs"] == 4
    critical = reports["critical-links"]
    assert {row["link_id"] for row in critical["candidates"]} == {"AC", "BD"}
    assert all(row["newly_unreachable_pairs"] == 1 for row in critical["candidates"])
    recovery = reports["recovery"]
    assert recovery["recommended_link"] == "AB"
    assert [(row["link_id"], row["newly_reachable_pairs"], row["impact_rank"])
            for row in recovery["candidates"]] == [("AB", 4, 1), ("CD", 4, 1)]


def test_custom_zero_benefit_candidate_stays_zero_after_another_link_recovers(client):
    initial_run = snapshot(client)["run_id"]
    topology = {
        "routers": [{"id": router} for router in ("A", "B", "C", "D")],
        "links": [
            {"id": "AB", "source": "A", "target": "B", "cost": 1, "active": True},
            {"id": "BC", "source": "B", "target": "C", "cost": 1, "active": True},
            {"id": "AC", "source": "A", "target": "C", "cost": 5, "active": False},
            {"id": "CD", "source": "C", "target": "D", "cost": 1, "active": False},
        ],
    }
    assert client.put("/api/topology", json=topology).status_code == 200
    custom = snapshot(client)
    assert custom["preset"] == "custom" and custom["step"] == 0
    assert custom["run_id"] != initial_run
    before = read_reports(client)["recovery"]
    assert before["recommended_link"] == "CD"
    assert before["candidates"][1]["link_id"] == "AC"
    assert before["candidates"][1]["has_immediate_benefit"] is False

    restored = set_link(client, "CD", "recover")
    assert identity(restored) == (custom["run_id"], 1)
    reports = read_reports(client)
    after = reports["recovery"]
    assert reports["connectivity"]["reachable_pairs"] == 6
    assert after["recommended_link"] is None and after["candidate_count"] == 1
    candidate = after["candidates"][0]
    assert candidate["link_id"] == "AC" and candidate["has_immediate_benefit"] is False
    for result in (before["candidates"][1], candidate):
        assert result["newly_reachable_pairs"] == result["total_path_cost_reduction"] == 0


def test_reset_and_reselect_rotate_identity_and_clear_prior_steps(client):
    first = snapshot(client)
    assert UUID(first["run_id"]).version == 4 and first["step"] == 0
    set_link(client, "BD", "fail")
    assert identity(snapshot(client, step=0)) == identity(first)
    assert identity(snapshot(client, step=1)) == (first["run_id"], 1)

    reset_response = client.post("/api/simulation/reset")
    assert reset_response.status_code == 200
    reset = reset_response.json()
    assert reset == snapshot(client, step=0)
    assert reset["topology"] == first["topology"]
    assert client.get("/api/simulation/snapshot", params={"step": 1}).status_code == 404
    assert client.get("/api/simulation/snapshot", params={"step": -1}).status_code == 422

    same_preset = client.post("/api/topology/select", json={"preset": "basic"}).json()
    legacy_reset = client.post("/api/reset")
    assert legacy_reset.status_code == 200 and legacy_reset.json() == first["topology"]
    latest = snapshot(client)
    assert {state["step"] for state in (first, reset, same_preset, latest)} == {0}
    assert len({state["run_id"] for state in (first, reset, same_preset, latest)}) == 4
    read_reports(client)


def test_analysis_keeps_captured_state_when_reset_finishes_during_calculation(client, monkeypatch):
    old = set_link(client, "BD", "fail")
    entered = Event()
    resume = Event()
    analyze = main.recovery_priority_analysis

    def paused_analysis(topology):
        entered.set()
        assert resume.wait(timeout=5), "Analysis was not released"
        return analyze(topology)

    monkeypatch.setattr(main, "recovery_priority_analysis", paused_analysis)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(client.get, "/api/analysis/recovery")
        try:
            assert entered.wait(timeout=5), "Analysis did not begin"
            reset = client.post("/api/simulation/reset")
            assert reset.status_code == 200
        finally:
            resume.set()
        response = pending.result(timeout=5)

    assert response.status_code == 200
    old_report = response.json()
    assert identity(old_report) == identity(old)
    assert old_report["recommended_link"] == "BD"
    latest = client.get("/api/analysis/recovery").json()
    assert identity(latest) == identity(reset.json())
    assert latest["run_id"] != old_report["run_id"]
    assert latest["candidates"] == [] and latest["recommended_link"] is None
