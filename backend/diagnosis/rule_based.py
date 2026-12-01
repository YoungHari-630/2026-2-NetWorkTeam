"""A transparent baseline using only the same released observations as Kimi."""

from __future__ import annotations

from .models import DiagnosisResponse


def diagnose(observation: dict, case_id: str) -> DiagnosisResponse:
    evidence = observation["evidence"]
    reports: dict[str, list[dict]] = {}
    for row in evidence:
        if row["kind"] == "link_report":
            reports.setdefault(row["link_id"], []).append(row)

    down = []
    changed_cost = []
    ambiguous = []
    references = []
    for link_id, rows in reports.items():
        states = {row["reported_active"] for row in rows}
        if len(states) > 1:
            ambiguous.append(link_id)
            continue
        if states == {False} and len(rows) >= 2:
            down.append(link_id)
            references.extend(row["id"] for row in rows)
        elif len(rows) >= 2 and all(
            row["baseline_reported_cost"] is not None
            and row["reported_cost"] != row["baseline_reported_cost"] for row in rows
        ):
            changed_cost.append(link_id)
            references.extend(row["id"] for row in rows)

    if ambiguous:
        return _result(case_id, "INSUFFICIENT_EVIDENCE", "UNKNOWN", [], [],
                       [row["id"] for row in evidence if row.get("link_id") in ambiguous],
                       "Endpoint advertisements disagree; wait for convergence or request both LSDBs.",
                       ["Current endpoint LSDBs"], ["Wait for protocol updates and inspect both LSDBs."])
    if down:
        fault_type = ("NETWORK_PARTITION" if observation["partition_reported"]
                      else "MULTIPLE_LINK_FAILURES" if len(down) > 1 else "LINK_FAILURE")
        return _result(case_id, "FAULT_DETECTED", fault_type, [], down, references,
                       "Both endpoint LSA reports mark the listed links down.",
                       [], ["Inspect the listed links and restore them if appropriate."])
    if changed_cost:
        return _result(case_id, "FAULT_DETECTED", "LINK_COST_CHANGE", [], changed_cost, references,
                       "Both endpoint LSA reports show a cost different from the baseline.",
                       [], ["Verify the link metric configuration."])
    recoveries: dict[str, list[dict]] = {}
    for row in evidence:
        if (row["kind"] == "link_transition" and
                row["previous_reported_active"] is False and row["reported_active"] is True):
            recoveries.setdefault(row["link_id"], []).append(row)
    recovered = [link_id for link_id, rows in recoveries.items()
                 if len({row["reporting_router"] for row in rows}) >= 2
                 and all(report["reported_active"] for report in reports.get(link_id, []))]
    if recovered and observation["converged"]:
        return _result(case_id, "NO_FAULT", "LINK_RECOVERY", [], recovered,
                       [row["id"] for link_id in recovered for row in recoveries[link_id]],
                       "Both endpoint LSA histories show the links returning from down to up.",
                       [], ["Verify reachability and continue monitoring."])
    if observation["observation_level"] == 1 and observation["converged"]:
        route_diffs = [row for row in evidence if row["kind"] == "route"
                       and (row["cost"] != row["baseline_cost"]
                            or row["next_hop"] != row["baseline_next_hop"])]
        if not route_diffs:
            return _result(case_id, "NO_FAULT", "NO_FAULT", [], [], [],
                           "Released link reports and routes match the baseline.",
                           [], ["Continue monitoring."])
    return _result(case_id, "INSUFFICIENT_EVIDENCE", "UNKNOWN", [], [],
                   [row["id"] for row in evidence if row["kind"] == "route"
                    and (row["cost"] != row["baseline_cost"]
                         or row["next_hop"] != row["baseline_next_hop"])][:6],
                   "The released observations do not localize a fault reliably.",
                   ["Endpoint LSDB reports or more router routes"],
                   ["Request additional read-only observations."])


def _result(case_id: str, status: str, fault_type: str, router_ids: list[str],
            link_ids: list[str], evidence: list[str], explanation: str,
            missing: list[str], actions: list[str]) -> DiagnosisResponse:
    return DiagnosisResponse(
        case_id=case_id, diagnosis_status=status, fault_type=fault_type,
        suspected_router_ids=router_ids, suspected_link_ids=sorted(link_ids),
        alternative_hypotheses=[], evidence_references=evidence,
        explanation=explanation, uncertainty="high" if status == "INSUFFICIENT_EVIDENCE" else "low",
        missing_information=missing, requested_observations=[], recommended_actions=actions,
    )
