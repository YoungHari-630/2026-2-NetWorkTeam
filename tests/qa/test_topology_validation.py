"""ROLE 5 topology/API boundary tests.

The existing ROLE 1 integration suite covers common invalid topology cases.
This file adds duplicate-link-ID, invalid lookup, and run-replacement checks.
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.ospf.models import validate_topology
from backend.simulation.service import SimulationService


@pytest.fixture
def client():
    with TestClient(app) as value:
        value.post("/api/reset")
        yield value
        value.post("/api/reset")


def valid_topology():
    return {
        "routers": [{"id": "A"}, {"id": "B"}],
        "links": [{"id": "AB", "source": "A", "target": "B",
                   "cost": 3, "active": True}],
    }


def test_duplicate_link_ids_are_rejected_by_shared_validator():
    graph = valid_topology()
    graph["links"].append({"id": "AB", "source": "A", "target": "B",
                           "cost": 8, "active": True})
    with pytest.raises(ValueError, match="Duplicate link id"):
        validate_topology(graph)


def test_duplicate_link_ids_are_rejected_by_topology_api_without_mutation(client):
    before = client.get("/api/topology").json()
    graph = {
        "routers": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
        "links": [
            {"id": "same", "source": "A", "target": "B", "cost": 1, "active": True},
            {"id": "same", "source": "B", "target": "C", "cost": 2, "active": True},
        ],
    }
    response = client.put("/api/topology", json=graph)
    assert response.status_code == 422
    assert client.get("/api/topology").json() == before


def test_unknown_router_and_link_api_ids_return_not_found(client):
    assert client.get("/api/routers/NO-SUCH-ROUTER/routes").status_code == 404
    assert client.get("/api/routers/NO-SUCH-ROUTER/lsdb").status_code == 404
    response = client.post("/api/simulation/start",
                           json={"link_id": "NO-SUCH-LINK", "action": "fail"})
    assert response.status_code == 404


def test_structural_replacement_discards_pending_events_from_previous_run():
    service = SimulationService()
    service.change_link("BD", "fail")
    assert service.snapshot()["pending_events"]
    replacement = valid_topology()
    snapshot = service.set_topology(replacement)
    assert snapshot["step"] == 0
    assert snapshot["pending_events"] == []
    assert service.topology() == replacement
    assert service.history()["events"]
    assert all(row["event_type"] != "link_failure"
               for row in service.history()["events"])


def test_topology_validation_rejects_boolean_and_non_positive_costs():
    for invalid_cost in [True, False, 0, -1, 1.5, "2"]:
        graph = valid_topology()
        graph["links"][0]["cost"] = invalid_cost
        with pytest.raises(ValueError):
            validate_topology(graph)
