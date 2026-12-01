"""Allowlisted, source-labelled observations from a frozen OSPF snapshot."""

from __future__ import annotations

from typing import Any

from .models import ObservationRequest


SAFE_EVENT_TYPES = {"lsa_reception", "lsdb_update", "spf_calculation", "routing_table_update"}


def _route_rows(snapshot: dict, router_id: str) -> dict:
    return snapshot["routing_tables"].get(router_id, {})


def _own_lsa(snapshot: dict, router_id: str) -> dict | None:
    lsdb = snapshot["lsdbs"].get(router_id, {})
    return next((row for row in lsdb.get("lsas", []) if row["origin_router_id"] == router_id), None)


def _route_evidence(capture: dict, router_id: str, destination: str, evidence_id: str) -> dict:
    current = _route_rows(capture["snapshot"], router_id).get(destination, {})
    baseline = _route_rows(capture["initial_snapshot"], router_id).get(destination, {})
    return {
        "id": evidence_id, "kind": "route", "router_id": router_id, "destination": destination,
        "reachable": current.get("reachable", False), "cost": current.get("cost"),
        "next_hop": current.get("next_hop"), "baseline_cost": baseline.get("cost"),
        "baseline_next_hop": baseline.get("next_hop"), "source": "router_spf_table",
    }


def _link_reports(capture: dict, link_id: str | None = None) -> list[dict]:
    reports = []
    for router_id in sorted(capture["snapshot"]["lsdbs"]):
        current = _own_lsa(capture["snapshot"], router_id)
        initial = _own_lsa(capture["initial_snapshot"], router_id)
        baseline_links = {row["link_id"]: row for row in (initial or {}).get("links", [])}
        for row in (current or {}).get("links", []):
            if link_id is not None and row["link_id"] != link_id:
                continue
            baseline = baseline_links.get(row["link_id"], {})
            reports.append({
                "kind": "link_report", "link_id": row["link_id"], "reporting_router": router_id,
                "neighbor_id": row["neighbor_id"], "reported_active": row["active"],
                "reported_cost": row["cost"], "baseline_reported_active": baseline.get("active"),
                "baseline_reported_cost": baseline.get("cost"),
                "lsa_sequence": current["sequence_number"], "source": "router_own_lsa",
            })
    return reports


def _safe_events(snapshot: dict, level: int) -> list[dict]:
    rows = [row for row in snapshot["event_history"] if row["event_type"] in SAFE_EVENT_TYPES]
    result = []
    for row in rows[-(12 if level == 1 else 4):]:
        item = {"kind": "protocol_event", "event_type": row["event_type"], "time": row["time"],
                "source": "ospf_protocol_log"}
        if level == 1:
            item["router_id"] = row["router_id"]
        result.append(item)
    return result


def build_initial(capture: dict, level: int, unverified_report: str | None = None) -> dict:
    """No raw topology, physical status, control event or free-text log escapes."""
    snapshot = capture["snapshot"]
    routers = sorted(snapshot["routing_tables"])
    links = snapshot["topology"]["links"]
    evidence: list[dict[str, Any]] = []

    selected = routers if level == 1 else routers[: min(2, len(routers))] if level == 2 else routers[:1]
    route_snapshot = snapshot if level < 3 else capture["initial_snapshot"]
    route_capture = {**capture, "snapshot": route_snapshot}
    for router_id in selected:
        for destination in sorted(_route_rows(route_snapshot, router_id)):
            if destination != router_id:
                evidence.append(_route_evidence(route_capture, router_id, destination, f"EV{len(evidence)+1:04d}"))

    if level == 1:
        for row in _link_reports(capture):
            evidence.append({"id": f"EV{len(evidence)+1:04d}", **row})
        for row in capture.get("observed_transitions", [])[-20:]:
            evidence.append({"id": f"EV{len(evidence)+1:04d}", "kind": "link_transition",
                             **row, "source": "router_lsa_history"})
        for row in _safe_events(snapshot, level):
            evidence.append({"id": f"EV{len(evidence)+1:04d}", **row})
    elif level == 2:
        for row in _safe_events(snapshot, level):
            evidence.append({"id": f"EV{len(evidence)+1:04d}", **row})
    else:
        for router_id in selected:
            old = capture["initial_snapshot"]["lsdbs"].get(router_id, {})
            evidence.append({"id": f"EV{len(evidence)+1:04d}", "kind": "lsdb_version",
                             "router_id": router_id, "version": old.get("version"),
                             "captured_step": 0, "stale": snapshot["step"] > 0,
                             "source": "historical_router_lsdb"})
    if unverified_report:
        evidence.append({"id": f"EV{len(evidence)+1:04d}", "kind": "operator_report",
                         "claim": unverified_report, "verified": False,
                         "source": "unverified_human_report"})
    return {
        "observation_level": level, "step": snapshot["step"], "time": snapshot["time"],
        "router_ids": routers, "link_ids": sorted(link["id"] for link in links),
        "converged": bool(snapshot["convergence"]["converged"]) if level == 1 else None,
        "partition_reported": (any(not row["reachable"] for table in snapshot["routing_tables"].values()
                                   for row in table.values()) if level == 1 else None),
        "sampled_router_ids": selected, "stale_sample": level == 3 and snapshot["step"] > 0,
        "evidence": evidence,
    }


def build_additional(capture: dict, requests: list[ObservationRequest], start_id: int) -> list[dict]:
    """Read only from the captured state, never from the live simulation."""
    snapshot = capture["snapshot"]
    routers = set(snapshot["routing_tables"])
    links = {row["id"] for row in snapshot["topology"]["links"]}
    result = []
    for request in requests:
        if request.router_id and request.router_id not in routers:
            raise ValueError(f"Unknown router ID: {request.router_id}")
        if request.destination and request.destination not in routers:
            raise ValueError(f"Unknown destination: {request.destination}")
        if request.link_id and request.link_id not in links:
            raise ValueError(f"Unknown link ID: {request.link_id}")
        item: dict[str, Any] = {"id": f"AX{start_id+len(result):04d}", "kind": request.kind,
                                "captured_step": snapshot["step"]}
        if request.kind == "lsdb":
            lsdb = snapshot["lsdbs"][request.router_id]
            item.update(router_id=request.router_id, version=lsdb["version"], source="router_lsdb",
                        lsas=[{"origin_router_id": lsa["origin_router_id"],
                               "sequence_number": lsa["sequence_number"],
                               "links": [{"link_id": link["link_id"], "neighbor_id": link["neighbor_id"],
                                          "reported_active": link["active"], "reported_cost": link["cost"]}
                                         for link in lsa["links"]]}
                              for lsa in lsdb["lsas"]])
        elif request.kind == "routing_table":
            item.update(router_id=request.router_id, source="router_spf_table",
                        entries=[{key: value for key, value in _route_evidence(
                            capture, request.router_id, destination, item["id"]).items() if key != "id"}
                                 for destination in sorted(_route_rows(snapshot, request.router_id))])
        elif request.kind == "link_status":
            item.update(link_id=request.link_id, source="router_own_lsa",
                        reports=[{key: value for key, value in row.items()
                                  if key not in {"baseline_reported_active", "baseline_reported_cost"}}
                                 for row in _link_reports(capture, request.link_id)])
        elif request.kind in {"path_cost", "reachability"}:
            route = _route_evidence(capture, request.router_id, request.destination, item["id"])
            item.update(router_id=request.router_id, destination=request.destination,
                        source="router_spf_table",
                        value=route["cost"] if request.kind == "path_cost" else route["reachable"])
        elif request.kind == "recent_events":
            item.update(source="ospf_protocol_log", events=_safe_events(snapshot, 1))
        else:
            item.update(source="sanitized_snapshot", time=snapshot["time"],
                        converged=bool(snapshot["convergence"]["converged"]),
                        lsdb_versions={router: row["version"] for router, row in snapshot["lsdbs"].items()})
        result.append(item)
    return result
