"""Reconvergence performance metrics (Feature A).

The metrics are aggregated from the simulator's existing event history
(``OSPFSimulator.get_history()`` / ``snapshot["event_history"]``). The
reconvergence episode boundaries are exactly the simulator's own:

* An episode **starts** with the first physical change record
  (``link_failure``, ``link_recovery``, ``link_cost_change``) processed while
  the network is converged. Further changes during the episode extend it.
* It **ends** with the ``convergence_status_change`` record whose
  ``details.converged`` is true. That record carries ``started_at``,
  ``converged_at``, ``duration``, ``trigger_event_ids`` and ``partitioned``
  computed by the simulator, which are reused verbatim.

Records are assigned to episodes by their **position in the history**
(``record_id`` order), never by timestamp alone. This keeps several events
that share the same virtual timestamp consistent with the simulator: a change
processed at time ``t`` *after* the network converged at ``t`` opens a new
episode, while records processed before the convergence record belong to the
episode it closes.

Records after the convergence record and before the next episode (for example
in-flight duplicate LSAs that are rejected) are reported as
``post_convergence_*``: the network was already converged, so they do not
extend the reconvergence time. This is why protocol convergence time differs
from the time at which the event queue becomes empty.

All times are **virtual simulation time units** as defined by
:class:`backend.ospf.models.SimulationConfig`; they are not milliseconds and
not real OSPF latency.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable, Mapping

TIME_UNIT = "virtual simulation time units"

TOPOLOGY_CHANGE_TYPES = frozenset({"link_failure", "link_recovery", "link_cost_change"})
CONVERGENCE_CHANGE = "convergence_status_change"

#: History record type -> metric name. They are distinct protocol operations
#: and are deliberately never added together.
COUNTED_RECORD_TYPES = {
    "lsa_generation": "lsa_generations",
    "lsa_transmission": "lsa_transmissions",
    "lsa_reception": "lsa_receptions",
    "lsdb_update": "lsdb_updates",
    "lsa_rejected": "lsa_rejections",
    "lsa_dropped": "lsa_drops",
    "spf_calculation": "spf_calculations",
    "routing_table_update": "routing_table_update_records",
}


def _empty_counts() -> dict[str, int]:
    return {name: 0 for name in COUNTED_RECORD_TYPES.values()}


class _Episode:
    def __init__(self, episode_id: int, first: Mapping[str, Any]) -> None:
        self.episode_id = episode_id
        self.started_at = first["time"]
        self.start_record_id = first["record_id"]
        self.records: list[Mapping[str, Any]] = []
        self.closing: Mapping[str, Any] | None = None
        self.post_convergence: list[Mapping[str, Any]] = []


def _split_episodes(history: Iterable[Mapping[str, Any]]) -> list[_Episode]:
    episodes: list[_Episode] = []
    current: _Episode | None = None
    for record in sorted(history, key=lambda row: row["record_id"]):
        event_type = record["event_type"]
        if current is None:
            if event_type in TOPOLOGY_CHANGE_TYPES:
                current = _Episode(len(episodes) + 1, record)
                episodes.append(current)
            elif episodes:
                episodes[-1].post_convergence.append(record)
                continue
            else:
                continue  # initialization or ignored changes before any episode
        current.records.append(record)
        if event_type == CONVERGENCE_CHANGE and record["details"].get("converged"):
            current.closing = record
            current = None
    return episodes


def _routing_table_changes(records: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Routers whose routing-table *contents* changed during the episode.

    Uses the ``routing_table_update`` records, which the simulator only emits
    when the new table differs from the previous one. An SPF run that leaves
    the table unchanged is therefore never counted.

    The *net* change composes all updates of a router: for each destination
    the first ``previous`` row is compared with the last ``current`` row. A
    route that changed and then changed back (e.g. link flapping) has an
    intermediate change but no net change.
    """

    first_previous: dict[str, dict[str, Any]] = {}
    last_current: dict[str, dict[str, Any]] = {}
    updated: set[str] = set()
    for record in records:
        if record["event_type"] != "routing_table_update":
            continue
        router_id = record["router_id"]
        updated.add(router_id)
        for change in record["details"].get("changes", []):
            destination = change["destination"]
            first_previous.setdefault(router_id, {}).setdefault(
                destination, change["previous"]
            )
            last_current.setdefault(router_id, {})[destination] = change["current"]

    net_changed = sorted(
        router_id
        for router_id, rows in last_current.items()
        if any(first_previous[router_id][dest] != row for dest, row in rows.items())
    )
    return {
        "routers_with_routing_table_changes": sorted(updated),
        "routing_table_changed_router_count": len(updated),
        "routers_with_net_routing_table_change": net_changed,
        "net_routing_table_changed_router_count": len(net_changed),
    }


def _count(records: list[Mapping[str, Any]]) -> dict[str, Any]:
    counts = _empty_counts()
    rejections = {"duplicate": 0, "outdated": 0}
    self_installs = 0
    for record in records:
        name = COUNTED_RECORD_TYPES.get(record["event_type"])
        if name is None:
            continue
        counts[name] += 1
        if name == "lsa_rejections":
            reason = record["details"].get("reason", "other")
            rejections[reason] = rejections.get(reason, 0) + 1
        elif name == "lsdb_updates":
            if record["details"].get("origin_router_id") == record["router_id"]:
                self_installs += 1
    counts["lsa_rejections_by_reason"] = rejections
    counts["lsdb_updates_self_originated"] = self_installs
    counts["lsdb_updates_from_flooding"] = counts["lsdb_updates"] - self_installs
    return counts


def _episode_metrics(episode: _Episode, current_time: Any) -> dict[str, Any]:
    closing = episode.closing
    complete = closing is not None
    triggers = [
        record for record in episode.records if record["event_type"] in TOPOLOGY_CHANGE_TYPES
    ]
    details = closing["details"] if complete else {}
    metrics: dict[str, Any] = {
        "episode_id": episode.episode_id,
        "status": "completed" if complete else "ongoing",
        "complete": complete,
        "time_unit": TIME_UNIT,
        "started_at": details.get("started_at", episode.started_at),
        "converged_at": details.get("converged_at") if complete else None,
        "duration": details.get("duration") if complete else None,
        "elapsed_so_far": (
            current_time - episode.started_at
            if not complete and current_time is not None
            else None
        ),
        "convergence_status": "converged" if complete else "converging",
        "partitioned_at_convergence": details.get("partitioned") if complete else None,
        "trigger_event_ids": (
            list(details.get("trigger_event_ids", []))
            if complete
            else [record["caused_by"] for record in triggers]
        ),
        "topology_changes": [
            {
                "time": record["time"],
                "event_type": record["event_type"],
                "link_id": record["details"].get("link_id"),
                "event_id": record["caused_by"],
            }
            for record in triggers
        ],
        "start_record_id": episode.start_record_id,
        "end_record_id": closing["record_id"] if complete else None,
        "record_count": len(episode.records),
    }
    metrics.update(_count(episode.records))
    metrics.update(_routing_table_changes(episode.records))
    post = episode.post_convergence
    metrics["post_convergence_record_count"] = len(post)
    metrics["post_convergence_counts"] = {
        key: value
        for key, value in _count(post).items()
        if key in ("lsa_transmissions", "lsa_receptions", "lsa_rejections", "lsa_drops")
    }
    metrics["last_activity_time"] = (
        (post or episode.records)[-1]["time"] if (post or episode.records) else None
    )
    return metrics


def reconvergence_metrics(
    event_history: Iterable[Mapping[str, Any]],
    *,
    current_time: Any = None,
    partition: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate per-episode reconvergence metrics from an event history.

    Args:
        event_history: History records as produced by the simulator (the
            SimulationService adds extra keys such as ``step``; they are
            ignored).
        current_time: Optional current virtual time, used only to report
            ``elapsed_so_far`` of an ongoing episode.
        partition: Optional current ``partition_status()``, reported as the
            partition status of an ongoing episode.

    Returns:
        ``{"time_unit", "episode_count", "completed_episode_count",
        "has_ongoing_episode", "episodes": [...], "summary": {...}}``.
        The input is never modified.
    """

    episodes = [_episode_metrics(ep, current_time) for ep in _split_episodes(event_history)]
    if partition is not None and episodes and not episodes[-1]["complete"]:
        episodes[-1]["current_partition"] = deepcopy(dict(partition))

    completed = [episode for episode in episodes if episode["complete"]]
    durations = [episode["duration"] for episode in completed]
    return {
        "time_unit": TIME_UNIT,
        "episode_count": len(episodes),
        "completed_episode_count": len(completed),
        "has_ongoing_episode": bool(episodes) and not episodes[-1]["complete"],
        "episodes": episodes,
        "summary": {
            "total_duration": sum(durations) if durations else None,
            "average_duration": sum(durations) / len(durations) if durations else None,
            "max_duration": max(durations) if durations else None,
            "min_duration": min(durations) if durations else None,
        },
    }


def reconvergence_metrics_from_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Same as :func:`reconvergence_metrics` for a full simulator snapshot.

    Uses ``snapshot["event_history"]`` (so the snapshot must be taken with
    ``include_history=True``), ``snapshot["time"]`` and
    ``snapshot["partition"]``. Also reports whether the episodes derived from
    the history match ``snapshot["convergence"]["reconvergence_episodes"]``.
    """

    result = reconvergence_metrics(
        snapshot.get("event_history", []),
        current_time=snapshot.get("time"),
        partition=snapshot.get("partition"),
    )
    reference = (snapshot.get("convergence") or {}).get("reconvergence_episodes")
    if reference is not None:
        derived = [
            {
                "started_at": episode["started_at"],
                "converged_at": episode["converged_at"],
                "duration": episode["duration"],
                "trigger_event_ids": episode["trigger_event_ids"],
                "partitioned": episode["partitioned_at_convergence"],
            }
            for episode in result["episodes"]
            if episode["complete"]
        ]
        result["matches_simulator_episodes"] = derived == list(reference)
    return result
