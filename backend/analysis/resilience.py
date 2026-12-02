"""Single-link "what-if" resilience analysis (Feature C and optional Feature D).

* :func:`critical_link_analysis` - for every *active* link, fail only that
  link in a copy of the topology and measure the damage.
* :func:`recovery_priority_analysis` - for every *inactive* link, restore only
  that link in a copy of the topology and measure the improvement.

Both are evaluated on the **physical** topology with the existing
:func:`backend.ospf.models.connected_components` and the existing Dijkstra
implementation (through :func:`backend.routing.routing_table.build_routing_table`).
They never touch a running simulator and never modify their input.

Scope: one link at a time. Neither function computes a globally optimal
network design, every combination of multiple failures, or an optimal
multi-step recovery plan (see ``docs/analysis/README.md``).
"""

from __future__ import annotations

from typing import Any, Callable

from backend.analysis.connectivity import _analyze_normalized, normalize_topology, router_ids_of
from backend.ospf.models import TopologyData, copy_topology
from backend.routing.routing_table import build_routing_table

Pair = tuple[str, str]

CRITICAL_RANKING_RULE = (
    "1) newly_unreachable_pairs descending, 2) total_path_cost_increase "
    "descending, 3) link_id ascending (deterministic tie-break)."
)
RECOVERY_RANKING_RULE = (
    "1) newly_reachable_pairs descending, 2) total_path_cost_reduction "
    "descending, 3) link_id ascending (deterministic tie-break)."
)


# ----------------------------------------------------------------------
# Shortest-path costs
# ----------------------------------------------------------------------
def _pair_costs(topology: TopologyData) -> dict[Pair, int]:
    """Shortest-path cost of every reachable unordered pair (topology order).

    Unreachable pairs are simply absent: they are never represented by an
    infinite or sentinel number.
    """

    router_ids = router_ids_of(topology)
    costs: dict[Pair, int] = {}
    for index, source in enumerate(router_ids):
        if index == len(router_ids) - 1:
            break
        table = build_routing_table(topology, source)
        for destination in router_ids[index + 1 :]:
            cost = table[destination]["cost"]
            if cost is not None:
                costs[(source, destination)] = cost
    return costs


def all_pairs_shortest_costs(topology: TopologyData) -> list[dict[str, Any]]:
    """Return ``[{"source", "target", "cost", "reachable"}]`` for every
    unordered router pair, computed with the existing Dijkstra code.

    ``cost`` is ``None`` for unreachable pairs.
    """

    normalized = normalize_topology(topology)
    router_ids = router_ids_of(normalized)
    costs = _pair_costs(normalized)
    return [
        {
            "source": a,
            "target": b,
            "cost": costs.get((a, b)),
            "reachable": (a, b) in costs,
        }
        for i, a in enumerate(router_ids)
        for b in router_ids[i + 1 :]
    ]


def _pair_list(pairs: list[Pair]) -> list[list[str]]:
    return [list(pair) for pair in pairs]


def _cost_deltas(before: dict[Pair, int], after: dict[Pair, int]) -> dict[str, Any]:
    """Compare two pair-cost maps (keys follow the same router order)."""

    lost = [pair for pair in before if pair not in after]
    gained = [pair for pair in after if pair not in before]
    comparable = [pair for pair in before if pair in after]
    deltas = {pair: after[pair] - before[pair] for pair in comparable}
    return {"lost": lost, "gained": gained, "comparable": comparable, "deltas": deltas}


def _rank(
    candidates: list[dict[str, Any]], key: Callable[[dict[str, Any]], tuple]
) -> list[dict[str, Any]]:
    """Sort by ``key`` (+ link_id), then assign ``rank`` and ``impact_rank``.

    ``rank`` is unique (1..n). ``impact_rank`` is shared by candidates whose
    impact is identical (standard competition ranking: 1, 2, 2, 4).
    """

    ordered = sorted(candidates, key=lambda c: (*key(c), c["link_id"]))
    previous_key: tuple | None = None
    impact_rank = 0
    for position, candidate in enumerate(ordered, start=1):
        current_key = key(candidate)
        if current_key != previous_key:
            impact_rank = position
            previous_key = current_key
        candidate["rank"] = position
        candidate["impact_rank"] = impact_rank
    return ordered


def _baseline_summary(connectivity: dict[str, Any]) -> dict[str, Any]:
    return {
        key: connectivity[key]
        for key in (
            "router_count",
            "active_link_count",
            "inactive_link_count",
            "component_count",
            "components",
            "partitioned",
            "total_pairs",
            "reachable_pairs",
            "unreachable_pairs",
            "connectivity_ratio",
        )
    }


def _with_link_state(topology: TopologyData, link_id: str, active: bool) -> TopologyData:
    candidate = copy_topology(topology)
    for link in candidate["links"]:
        if link["id"] == link_id:
            link["active"] = active
    return candidate


# ----------------------------------------------------------------------
# Feature C - critical links
# ----------------------------------------------------------------------
def critical_link_analysis(topology: TopologyData) -> dict[str, Any]:
    """Rank active links by the impact of their individual failure.

    For each active link: copy the baseline, disable only that link, then
    recompute connected components, reachability and Dijkstra costs.

    Per-candidate metrics:

    * ``newly_unreachable_pairs`` - pairs reachable in the baseline but not
      after the failure.
    * ``comparable_pair_count`` - pairs reachable both before and after.
    * ``total_path_cost_increase`` - sum of shortest-path cost increases over
      comparable pairs (unreachable pairs are excluded, never infinite).
    * ``average_path_cost_increase`` - total / comparable pairs, ``None``
      when there is no comparable pair.

    Ranking: see :data:`CRITICAL_RANKING_RULE`.
    """

    baseline = normalize_topology(topology)
    baseline_connectivity = _analyze_normalized(baseline)
    baseline_costs = _pair_costs(baseline)

    candidates: list[dict[str, Any]] = []
    for link in baseline["links"]:
        if not link["active"]:
            continue
        failed = _with_link_state(baseline, link["id"], active=False)
        after = _analyze_normalized(failed)
        diff = _cost_deltas(baseline_costs, _pair_costs(failed))
        increases = {pair: delta for pair, delta in diff["deltas"].items() if delta > 0}
        comparable = len(diff["comparable"])
        total_increase = sum(increases.values())
        candidates.append(
            {
                "link_id": link["id"],
                "source_router": link["source"],
                "target_router": link["target"],
                "cost": link["cost"],
                "baseline_reachable_pairs": baseline_connectivity["reachable_pairs"],
                "remaining_reachable_pairs": after["reachable_pairs"],
                "newly_unreachable_pairs": len(diff["lost"]),
                "newly_unreachable_pair_list": _pair_list(diff["lost"]),
                "comparable_pair_count": comparable,
                "pairs_with_cost_increase": len(increases),
                "total_path_cost_increase": total_increase,
                "average_path_cost_increase": (
                    total_increase / comparable if comparable else None
                ),
                "max_path_cost_increase": max(increases.values()) if increases else (0 if comparable else None),
                "connectivity_ratio_after_failure": after["connectivity_ratio"],
                "resulting_component_count": after["component_count"],
                "disconnects_network": bool(diff["lost"]),
            }
        )

    ranked = _rank(
        candidates,
        lambda c: (-c["newly_unreachable_pairs"], -c["total_path_cost_increase"]),
    )
    most_critical = ranked[0] if ranked else None
    return {
        "analysis": "critical_links",
        "baseline": _baseline_summary(baseline_connectivity),
        "candidate_count": len(ranked),
        "most_critical_link": most_critical["link_id"] if most_critical else None,
        "ranking_rule": CRITICAL_RANKING_RULE,
        "scope": (
            "Impact of individual (single) active-link failures on the physical "
            "topology. Not a multi-failure or global network-design analysis."
        ),
        "candidates": ranked,
    }


# ----------------------------------------------------------------------
# Feature D (optional) - one-step recovery priority
# ----------------------------------------------------------------------
RECOVERY_LIMITATIONS = [
    "One-step marginal recommendation: each candidate is evaluated alone, "
    "restoring exactly one link from the current topology.",
    "Not a globally optimal multi-step recovery plan; the best order for "
    "restoring several links is not computed.",
    "Marginal benefits are not additive: a candidate's benefit can grow after "
    "another link is recovered (e.g. two failed links on both sides of an "
    "isolated router: each alone gains p or q pairs, both together gain "
    "p + q + p*q), so ranking candidates one at a time is not an optimal "
    "recovery order.",
    "A zero-improvement candidate (endpoints already connected, cost not "
    "lower than the current shortest path) cannot gain reachability or cost "
    "benefit from further recoveries alone, because recoveries only shorten "
    "paths. It may still matter as redundancy against future failures, or "
    "after cost changes, which this analysis does not measure.",
    "No link is recovered automatically; the result is advisory only.",
]


def recovery_priority_analysis(topology: TopologyData) -> dict[str, Any]:
    """Rank inactive links by the improvement of restoring each one alone.

    Per-candidate metrics:

    * ``newly_reachable_pairs`` - pairs unreachable now but reachable after
      restoring the link.
    * ``total_path_cost_reduction`` - sum of shortest-path cost reductions
      over pairs reachable both before and after.

    Ranking: see :data:`RECOVERY_RANKING_RULE`. Nothing is modified: the
    recommendation never recovers a real link.
    """

    current = normalize_topology(topology)
    current_connectivity = _analyze_normalized(current)
    current_costs = _pair_costs(current)

    candidates: list[dict[str, Any]] = []
    for link in current["links"]:
        if link["active"]:
            continue
        restored = _with_link_state(current, link["id"], active=True)
        after = _analyze_normalized(restored)
        diff = _cost_deltas(current_costs, _pair_costs(restored))
        reductions = {pair: -delta for pair, delta in diff["deltas"].items() if delta < 0}
        comparable = len(diff["comparable"])
        total_reduction = sum(reductions.values())
        newly_reachable = len(diff["gained"])
        candidates.append(
            {
                "link_id": link["id"],
                "source_router": link["source"],
                "target_router": link["target"],
                "cost": link["cost"],
                "current_reachable_pairs": current_connectivity["reachable_pairs"],
                "reachable_pairs_after_recovery": after["reachable_pairs"],
                "newly_reachable_pairs": newly_reachable,
                "newly_reachable_pair_list": _pair_list(diff["gained"]),
                "comparable_pair_count": comparable,
                "pairs_with_cost_reduction": len(reductions),
                "total_path_cost_reduction": total_reduction,
                "average_path_cost_reduction": (
                    total_reduction / comparable if comparable else None
                ),
                "max_path_cost_reduction": max(reductions.values()) if reductions else (0 if comparable else None),
                "connectivity_ratio_after_recovery": after["connectivity_ratio"],
                "resulting_component_count": after["component_count"],
                "has_immediate_benefit": bool(newly_reachable or total_reduction),
            }
        )

    ranked = _rank(
        candidates,
        lambda c: (-c["newly_reachable_pairs"], -c["total_path_cost_reduction"]),
    )
    best = ranked[0] if ranked and ranked[0]["has_immediate_benefit"] else None
    return {
        "analysis": "recovery_priority",
        "current": _baseline_summary(current_connectivity),
        "candidate_count": len(ranked),
        "recommended_link": best["link_id"] if best else None,
        "ranking_rule": RECOVERY_RANKING_RULE,
        "limitations": list(RECOVERY_LIMITATIONS),
        "candidates": ranked,
    }
