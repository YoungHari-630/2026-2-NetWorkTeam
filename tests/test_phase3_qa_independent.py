"""Independent Phase 3 QA oracles (not reusing the production Dijkstra routine)."""

from copy import deepcopy

from backend.analysis import (
    all_pairs_shortest_costs,
    connectivity_analysis,
    critical_link_analysis,
    recovery_priority_analysis,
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
