"""ROLE 5 routing/OSPF edge cases not covered by the existing integration suite.

Run with: python -m pytest tests/qa/test_routing_edge_cases.py -q
These tests assert shortest-path cost and validity, not a particular equal-cost
tie path, because the public contract does not promise a tie-break policy.
"""
from __future__ import annotations

from backend.ospf import OSPFSimulator
from backend.routing.dijkstra import shortest_path


def topology(routers, links):
    return {"routers": [{"id": item} for item in routers], "links": links}


def link(link_id, source, target, cost=1, active=True):
    return {"id": link_id, "source": source, "target": target,
            "cost": cost, "active": active}


def floyd_warshall_cost(graph, source, destination):
    """Independent oracle; deliberately does not reuse the production heap."""
    nodes = [row["id"] for row in graph["routers"]]
    infinity = float("inf")
    distance = {a: {b: infinity for b in nodes} for a in nodes}
    for node in nodes:
        distance[node][node] = 0
    for edge in graph["links"]:
        if edge["active"]:
            a, b, weight = edge["source"], edge["target"], edge["cost"]
            distance[a][b] = min(distance[a][b], weight)
            distance[b][a] = min(distance[b][a], weight)
    for pivot in nodes:
        for a in nodes:
            for b in nodes:
                distance[a][b] = min(distance[a][b],
                                     distance[a][pivot] + distance[pivot][b])
    value = distance[source][destination]
    return None if value == infinity else value


def test_source_equals_destination_is_zero_cost():
    graph = topology(["solo", "other"], [link("edge", "solo", "other", 7)])
    assert shortest_path(graph, "solo", "solo") == {
        "source": "solo", "destination": "solo", "path": ["solo"],
        "total_cost": 0, "reachable": True,
    }


def test_equal_cost_alternatives_accept_any_valid_shortest_path():
    graph = topology(["S", "A", "B", "D"], [
        link("SA", "S", "A"), link("AD", "A", "D"),
        link("SB", "S", "B"), link("BD", "B", "D"),
    ])
    result = shortest_path(graph, "S", "D")
    assert result["reachable"] is True
    assert result["total_cost"] == 2
    assert result["path"] in (["S", "A", "D"], ["S", "B", "D"])
    assert len(result["path"]) == len(set(result["path"]))


def test_unreachable_when_every_alternative_is_down():
    graph = topology(["S", "A", "B", "D"], [
        link("SA", "S", "A", active=False), link("AD", "A", "D"),
        link("SB", "S", "B", active=False), link("BD", "B", "D"),
    ])
    result = shortest_path(graph, "S", "D")
    assert result == {
        "source": "S", "destination": "D", "path": [],
        "total_cost": None, "reachable": False,
    }


def test_isolated_router_is_unreachable_but_self_route_exists():
    graph = topology(["A", "B", "C"], [link("AB", "A", "B")])
    assert shortest_path(graph, "A", "C")["reachable"] is False
    assert shortest_path(graph, "C", "C")["total_cost"] == 0


def test_single_router_topology_initializes_and_converges():
    graph = topology(["only"], [])
    sim = OSPFSimulator(graph)
    assert sim.is_converged() is True
    assert sim.get_lsdb("only").sequence_summary() == {"only": 1}
    assert sim.get_routing_table("only")["only"]["cost"] == 0
    assert sim.run_until_idle() == []


def test_large_integer_link_cost_does_not_overflow():
    huge = 10**12
    graph = topology(["A", "B", "C"], [
        link("AB", "A", "B", huge), link("BC", "B", "C", huge),
        link("AC", "A", "C", huge * 3),
    ])
    result = shortest_path(graph, "A", "C")
    assert result["total_cost"] == huge * 2
    assert result["path"] == ["A", "B", "C"]


def test_unknown_router_ids_are_rejected():
    graph = topology(["A"], [])
    for source, destination in [("missing", "A"), ("A", "missing")]:
        try:
            shortest_path(graph, source, destination)
        except ValueError:
            pass
        else:
            raise AssertionError("Unknown router ID must raise ValueError")


def test_small_weighted_graph_matches_independent_floyd_warshall_oracle():
    graph = topology(["A", "B", "C", "D", "E", "F"], [
        link("AB", "A", "B", 9), link("AC", "A", "C", 2),
        link("BC", "B", "C", 1), link("BD", "B", "D", 4),
        link("CD", "C", "D", 5), link("CE", "C", "E", 8),
        link("DE", "D", "E", 1), link("EF", "E", "F", 3),
        link("BF", "B", "F", 30), link("AF", "A", "F", 50, active=False),
    ])
    for source in ["A", "B", "C", "D", "E", "F"]:
        for destination in ["A", "B", "C", "D", "E", "F"]:
            result = shortest_path(graph, source, destination)
            assert result["total_cost"] == floyd_warshall_cost(graph, source, destination)
            if result["reachable"]:
                assert result["path"][0] == source
                assert result["path"][-1] == destination
                assert len(result["path"]) == len(set(result["path"]))


def test_ospf_repeated_failure_recovery_increments_origin_sequence():
    graph = topology(["A", "B", "C", "D"], [
        link("AB", "A", "B"), link("AC", "A", "C", 2),
        link("BD", "B", "D"), link("CD", "C", "D", 3),
    ])
    sim = OSPFSimulator(graph)
    assert sim.get_routing_table("A")["D"]["cost"] == 2
    initial_a_seq = sim.get_lsdb("A").get("A").sequence_number

    sim.fail_link("BD")
    sim.run_until_idle()
    assert sim.get_topology()["links"][2]["active"] is False
    assert sim.get_routing_table("A")["D"]["cost"] == 5
    failed_endpoint_seq = {
        router_id: sim.get_lsdb(router_id).get(router_id).sequence_number
        for router_id in ("B", "D")
    }
    # A did not originate an LSA for BD, but receives both endpoints' updates.
    assert sim.get_lsdb("A").get("A").sequence_number == initial_a_seq
    for router_id in ("B", "D"):
        assert failed_endpoint_seq[router_id] > 1
        assert sim.get_lsdb("A").get(router_id).sequence_number == failed_endpoint_seq[router_id]

    sim.recover_link("BD")
    sim.run_until_idle()
    assert sim.get_routing_table("A")["D"]["cost"] == 2
    assert sim.get_lsdb("A").get("A").sequence_number == initial_a_seq
    for router_id in ("B", "D"):
        recovered_seq = sim.get_lsdb(router_id).get(router_id).sequence_number
        assert recovered_seq > failed_endpoint_seq[router_id]
        assert sim.get_lsdb("A").get(router_id).sequence_number == recovered_seq
    assert sim.is_converged() is True


def test_simultaneous_link_failures_can_partition_and_then_recover():
    graph = topology(["A", "B", "C", "D"], [
        link("AB", "A", "B"), link("AC", "A", "C"),
        link("BD", "B", "D"), link("CD", "C", "D"),
    ])
    sim = OSPFSimulator(graph)
    sim.fail_link("AB")
    sim.fail_link("AC")
    sim.run_until_idle()
    assert sim.partition_status()["partitioned"] is True
    assert sim.get_routing_table("A")["D"]["reachable"] is False

    sim.recover_link("AB")
    sim.run_until_idle()
    assert sim.partition_status()["partitioned"] is False
    assert sim.get_routing_table("A")["D"]["reachable"] is True
