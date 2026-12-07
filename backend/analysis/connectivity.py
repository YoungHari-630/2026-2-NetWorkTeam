"""Physical connectivity analysis (Feature B).

Physical connectivity is computed from the *active physical links* of a
topology with the existing :func:`backend.ospf.models.connected_components`.
It is the ground truth of which router pairs *can* communicate.

It is deliberately separate from :func:`routing_consistency`, which looks at
what the routers *believe* (their OSPF routing tables). During reconvergence
the two can temporarily disagree; after convergence they agree.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from backend.ospf.models import TopologyData, connected_components, validate_topology


def pair_count(router_count: int) -> int:
    """Number of unordered router pairs among ``router_count`` routers."""

    if router_count < 0:
        raise ValueError("router_count must be non-negative.")
    return router_count * (router_count - 1) // 2


def normalize_topology(topology: TopologyData) -> TopologyData:
    """Validate ``topology`` and return a normalized deep copy.

    Unlike :func:`backend.ospf.models.validate_topology`, an empty topology
    (``{"routers": [], "links": []}``) is accepted, because the editor can
    produce one and the analysis is still well defined for it.
    """

    if (
        isinstance(topology, dict)
        and topology.get("routers") == []
        and topology.get("links") == []
    ):
        return {"routers": [], "links": []}
    return validate_topology(topology)


def router_ids_of(topology: TopologyData) -> list[str]:
    return [router["id"] for router in topology["routers"]]


def _analyze_normalized(topology: TopologyData) -> dict[str, Any]:
    router_ids = router_ids_of(topology)
    components = connected_components(router_ids, topology["links"])
    router_count = len(router_ids)
    total_pairs = pair_count(router_count)
    reachable_pairs = sum(pair_count(len(component)) for component in components)
    return {
        "router_count": router_count,
        "active_link_count": sum(1 for link in topology["links"] if link["active"]),
        "inactive_link_count": sum(1 for link in topology["links"] if not link["active"]),
        "component_count": len(components),
        "components": [
            {"component_id": index, "size": len(members), "router_ids": members}
            for index, members in enumerate(components, start=1)
        ],
        "partitioned": len(components) > 1,
        "isolated_routers": [members[0] for members in components if len(members) == 1],
        "total_pairs": total_pairs,
        "reachable_pairs": reachable_pairs,
        "unreachable_pairs": total_pairs - reachable_pairs,
        # Undefined (null) when there is no router pair at all (N < 2).
        "connectivity_ratio": reachable_pairs / total_pairs if total_pairs else None,
    }


def connectivity_analysis(topology: TopologyData) -> dict[str, Any]:
    """Physical connectivity report of ``topology`` using active links only.

    Definitions (N routers, components of sizes n_i):

    * ``total_pairs``      = N * (N - 1) / 2
    * ``reachable_pairs``  = sum(n_i * (n_i - 1) / 2)
    * ``unreachable_pairs``= total_pairs - reachable_pairs
    * ``connectivity_ratio`` = reachable_pairs / total_pairs, or ``None``
      when N < 2 (no pair exists).

    The input is never modified.
    """

    return _analyze_normalized(normalize_topology(topology))


def _active_adjacency(topology: TopologyData) -> set[frozenset[str]]:
    return {
        frozenset((link["source"], link["target"]))
        for link in topology["links"]
        if link["active"]
    }


def routing_consistency(
    topology: TopologyData, routing_tables: Mapping[str, Mapping[str, Mapping[str, Any]]]
) -> dict[str, Any]:
    """Compare the routers' routing tables with physical connectivity.

    This measures *temporary OSPF routing inconsistency*, which is different
    from physical connectivity. Ordered pairs ``(source, destination)`` are
    used because each router owns its own table.

    Args:
        topology: The physical topology (e.g. ``snapshot["topology"]``).
        routing_tables: ``{router_id: {destination: row}}`` as found in
            ``snapshot["routing_tables"]``. A row is considered a route when
            ``row["reachable"]`` is true (or, for the plain routing-table
            format, when ``row["cost"]`` is not ``None``).

    Returns:
        Counts of ordered pairs where the routing view disagrees with the
        physical network:

        * ``stale_routes`` - the table has a route but the destination is
          physically unreachable.
        * ``missing_routes`` - the destination is physically reachable but
          the table has no route.
        * ``routes_over_inactive_links`` - the advertised path uses a hop
          whose physical link is down.
    """

    normalized = normalize_topology(topology)
    router_ids = router_ids_of(normalized)
    component_of: dict[str, int] = {}
    for index, members in enumerate(connected_components(router_ids, normalized["links"])):
        for router_id in members:
            component_of[router_id] = index
    active_hops = _active_adjacency(normalized)

    checked = physically_reachable = routed = 0
    stale: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    over_inactive: list[dict[str, Any]] = []
    for source in router_ids:
        table = routing_tables.get(source)
        if table is None:
            continue
        for destination in router_ids:
            if destination == source:
                continue
            checked += 1
            row = table.get(destination)
            has_route = bool(row) and bool(
                row.get("reachable", row.get("cost") is not None)
            )
            reachable = component_of[source] == component_of[destination]
            physically_reachable += reachable
            routed += has_route
            pair = {"source": source, "destination": destination}
            if has_route and not reachable:
                stale.append(pair)
            elif reachable and not has_route:
                missing.append(pair)
            if has_route:
                path = list(row.get("path") or [])
                broken = [
                    [a, b]
                    for a, b in zip(path, path[1:])
                    if frozenset((a, b)) not in active_hops
                ]
                if broken:
                    over_inactive.append({**pair, "path": path, "inactive_hops": broken})

    return {
        "ordered_pairs_checked": checked,
        "physically_reachable_ordered_pairs": physically_reachable,
        "routed_ordered_pairs": routed,
        "stale_route_count": len(stale),
        "missing_route_count": len(missing),
        "routes_over_inactive_links_count": len(over_inactive),
        "consistent": not (stale or missing or over_inactive),
        "stale_routes": stale,
        "missing_routes": missing,
        "routes_over_inactive_links": deepcopy(over_inactive),
    }
