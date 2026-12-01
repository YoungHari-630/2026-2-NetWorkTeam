"""FastAPI/OSPF integration behavior, including the legacy API contract."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.main import app, simulation


@pytest.fixture
def client():
    with TestClient(app) as value:
        value.post("/api/reset")
        yield value
        value.post("/api/reset")


def cost(client: TestClient, source="A", destination="D"):
    return client.post("/api/route", json={"source": source, "destination": destination}).json()["total_cost"]


def ospf_cost(client: TestClient, router="A", destination="D"):
    response = client.get(f"/api/routers/{router}/routes")
    assert response.status_code == 200
    return next(row["total_cost"] for row in response.json()["entries"] if row["destination"] == destination)


def test_legacy_route_toggle_events_and_reconvergence(client: TestClient):
    assert cost(client) == ospf_cost(client) == 2
    changed = client.post("/api/links/toggle", json={"link_id": "BD"})
    assert changed.status_code == 200
    assert next(link for link in changed.json()["links"] if link["id"] == "BD")["active"] is False
    assert cost(client) == 5  # Central Dijkstra uses the current physical topology.
    assert ospf_cost(client) == 2  # A has not received the newer LSA yet.
    assert client.get("/api/simulation/events").json()["events"][0]["event_type"] == "link_failed"
    assert client.get("/api/simulation/snapshot").json()["convergence"]["converged"] is False

    done = client.post("/api/simulation/run")
    assert done.status_code == 200 and done.json()["processed_events"] > 0
    assert ospf_cost(client) == 5
    assert done.json()["snapshot"]["convergence"]["converged"] is True
    types = {record["event_type"] for record in client.get("/api/simulation/history").json()["events"]}
    assert {"lsa_generation", "lsa_transmission", "lsa_reception", "lsdb_update", "spf_calculation", "routing_table_update", "convergence_status_change"} <= types

    client.post("/api/links/toggle", json={"link_id": "BD"})
    client.post("/api/simulation/run")
    assert cost(client) == ospf_cost(client) == 2
    assert [event["event_type"] for event in client.get("/api/simulation/events").json()["events"]] == ["link_failed", "link_restored"]


def test_step_and_snapshot_are_real_and_historical(client: TestClient):
    client.post("/api/links/toggle", json={"link_id": "BD"})
    first = client.get("/api/simulation/snapshot?step=1").json()
    assert first["step"] == 1 and first["time"] == 0
    assert first["pending_events"]
    processed = client.post("/api/simulation/step").json()
    assert processed["processed"]["event"]["event_type"] == "lsa_generation"
    assert processed["snapshot"]["step"] == 2
    assert processed["snapshot"]["lsdbs"]["B"]["lsas"][1]["sequence_number"] == 2
    assert client.get("/api/simulation/snapshot?step=1").json() == first
    first["topology"]["routers"].clear()
    assert len(client.get("/api/simulation/snapshot?step=1").json()["topology"]["routers"]) == 4
    assert client.get("/api/simulation/snapshot?step=9999").status_code == 404


def test_start_endpoint_processes_link_change_before_lsa_queue(client: TestClient):
    started = client.post("/api/simulation/start", json={"link_id": "BD", "action": "fail"})
    assert started.status_code == 200
    snapshot = started.json()
    assert snapshot["step"] == 1 and snapshot["time"] == 0
    assert next(link for link in snapshot["topology"]["links"] if link["id"] == "BD")["active"] is False
    assert snapshot["pending_events"] and ospf_cost(client) == 2
    assert client.post("/api/simulation/start", json={"link_id": "BD", "action": "invalid"}).status_code == 422


def test_router_lsdbs_diverge_temporarily(client: TestClient):
    client.post("/api/links/toggle", json={"link_id": "BD"})
    client.post("/api/simulation/step")  # B generates a newer Router-LSA.
    b = client.get("/api/routers/B/lsdb").json()
    a = client.get("/api/routers/A/lsdb").json()
    sequence = lambda db: next(lsa["sequence_number"] for lsa in db["lsas"] if lsa["origin_router_id"] == "B")
    assert sequence(b) == 2 and sequence(a) == 1
    assert client.get("/api/routers/missing/lsdb").status_code == 404


@pytest.mark.parametrize("preset,count", [("ring8", 8), ("mesh12", 12)])
def test_real_preset_simulation(client: TestClient, preset: str, count: int):
    response = client.post("/api/topology/select", json={"preset": preset})
    assert response.status_code == 200
    assert response.json()["simulation_ready"] is True
    assert len(response.json()["topology"]["routers"]) == count
    assert client.get("/api/topologies").json()["selected"] == preset
    link_id = response.json()["topology"]["links"][0]["id"]
    client.post("/api/links/toggle", json={"link_id": link_id})
    done = client.post("/api/simulation/run").json()["snapshot"]
    assert done["convergence"]["converged"] is True
    assert done["lsdbs"] and done["routing_tables"]
    assert next(link for link in done["topology"]["links"] if link["id"] == link_id)["active"] is False


def test_custom_topology_structural_edit_and_empty_draft(client: TestClient):
    empty = client.put("/api/topology", json={"routers": [], "links": []})
    assert empty.status_code == 200
    assert client.get("/api/simulation/snapshot").json()["simulation_ready"] is False
    assert client.post("/api/simulation/step").status_code == 409
    custom = {"routers": [{"id": "X"}, {"id": "Y"}], "links": [{"id": "XY", "source": "X", "target": "Y", "cost": 4, "active": True}]}
    assert client.put("/api/topology", json=custom).status_code == 200
    assert cost(client, "X", "Y") == ospf_cost(client, "X", "Y") == 4
    custom["routers"].append({"id": "Z"})
    custom["links"].append({"id": "YZ", "source": "Y", "target": "Z", "cost": 2, "active": True})
    assert client.put("/api/topology", json=custom).status_code == 200
    assert cost(client, "X", "Z") == 6
    assert client.get("/api/simulation/snapshot").json()["step"] == 0
    custom["routers"].remove({"id": "Y"})
    custom["links"].clear()
    assert client.put("/api/topology", json=custom).status_code == 200
    assert client.get("/api/simulation/partition").json()["partitioned"] is True


@pytest.mark.parametrize("topology", [
    {"routers": [{"id": "A"}, {"id": "A"}], "links": []},
    {"routers": [{"id": "A"}], "links": [{"id": "X", "source": "A", "target": "B", "cost": 1, "active": True}]},
    {"routers": [{"id": "A"}], "links": [{"id": "X", "source": "A", "target": "A", "cost": 1, "active": True}]},
    {"routers": [{"id": "A"}, {"id": "B"}], "links": [{"id": "X", "source": "A", "target": "B", "cost": 0, "active": True}]},
    {"routers": [{"id": "A"}, {"id": "B"}], "links": [{"id": "X", "source": "A", "target": "B", "cost": 1, "active": "yes"}]},
    {"routers": [], "links": [{"id": "X", "source": "A", "target": "B", "cost": 1, "active": True}]},
])
def test_invalid_topology_rejected_without_state_change(client: TestClient, topology: dict):
    before = client.get("/api/topology").json()
    assert client.put("/api/topology", json=topology).status_code == 422
    assert client.get("/api/topology").json() == before


def test_cost_change_is_an_event_not_a_structural_reset(client: TestClient):
    client.post("/api/links/toggle", json={"link_id": "CD"})
    before = client.get("/api/simulation/snapshot").json()["step"]
    changed = client.post("/api/links/cost", json={"link_id": "BD", "cost": 8})
    assert changed.status_code == 200
    assert changed.json()["step"] == before + 1
    assert next(link for link in changed.json()["topology"]["links"] if link["id"] == "CD")["active"] is False
    assert client.post("/api/links/cost", json={"link_id": "BD", "cost": 0}).status_code == 422
    assert client.post("/api/links/cost", json={"link_id": "BD", "cost": 1.5}).status_code == 422


def test_partition_repair_and_selected_reset(client: TestClient):
    client.post("/api/links/toggle", json={"link_id": "AB"})
    client.post("/api/links/toggle", json={"link_id": "AC"})
    client.post("/api/simulation/run")
    assert client.get("/api/simulation/partition").json()["isolated_routers"] == ["A"]
    assert ospf_cost(client) is None
    client.post("/api/links/toggle", json={"link_id": "AB"})
    client.post("/api/simulation/run")
    assert client.get("/api/simulation/partition").json()["partitioned"] is False
    assert ospf_cost(client) == 2
    reset = client.post("/api/simulation/reset").json()
    assert reset["step"] == 0 and reset["time"] == 0
    assert client.get("/api/simulation/events").json() == {"events": []}


def test_legacy_reset_goes_back_to_basic_and_observations_are_read_only(client: TestClient):
    client.post("/api/topology/select", json={"preset": "ring8"})
    client.post("/api/reset")
    assert len(client.get("/api/topology").json()["routers"]) == 4
    observations = client.get("/api/simulation/observations").json()
    assert "topology" not in observations and "lsdbs" in observations
    assert "routing_tables" in observations and "event_history" in observations
    assert client.get("/api/simulation/convergence").json()["converged"] is True


def test_observations_exclude_direct_fault_controls(client: TestClient):
    client.post("/api/links/toggle", json={"link_id": "BD"})
    client.post("/api/simulation/step")
    observations = client.get("/api/simulation/observations").json()
    assert "topology" not in observations
    assert all(record["event_type"] not in {"link_failure", "link_recovery", "link_cost_change", "link_change_ignored"}
               for record in observations["event_history"])
    assert any(record["event_type"] == "lsa_generation" for record in observations["event_history"])
    assert any(record["event_type"] == "link_failure" for record in client.get("/api/simulation/history").json()["events"])


def test_concurrent_toggles_share_one_consistent_engine(client: TestClient):
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(simulation.toggle, ["BD"] * 4))
    assert next(link for link in simulation.topology()["links"] if link["id"] == "BD")["active"] is True
    assert len(simulation.legacy_events()["events"]) == 4
    assert simulation.snapshot()["topology"] == simulation.topology()
