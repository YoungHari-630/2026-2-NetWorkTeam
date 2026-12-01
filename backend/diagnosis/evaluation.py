"""Ground truth stays server-side until a submitted diagnosis is evaluated."""

from __future__ import annotations

from typing import Any
from collections import defaultdict

from .models import DiagnosisResponse


def derive_truth(capture: dict) -> dict[str, Any]:
    snapshot = capture["snapshot"]
    initial = {row["id"]: row for row in capture["baseline"]["links"]}
    failed = sorted(row["id"] for row in snapshot["topology"]["links"]
                    if not row["active"] and initial.get(row["id"], {}).get("active", True))
    changed_cost = sorted(row["id"] for row in snapshot["topology"]["links"]
                          if row["id"] in initial and row["cost"] != initial[row["id"]]["cost"])
    new_partition = (snapshot["partition"]["partitioned"]
                     and not capture["initial_snapshot"]["partition"]["partitioned"])
    if failed:
        fault_type = ("NETWORK_PARTITION" if new_partition else
                      "MULTIPLE_LINK_FAILURES" if len(failed) > 1 else "LINK_FAILURE")
        status, locations = "FAULT_DETECTED", failed
    elif changed_cost:
        status, fault_type, locations = "FAULT_DETECTED", "LINK_COST_CHANGE", changed_cost
    elif not snapshot["convergence"]["converged"]:
        status, fault_type, locations = "FAULT_DETECTED", "LSDB_INCONSISTENCY", []
    else:
        status, fault_type, locations = "NO_FAULT", "NO_FAULT", []
    control = [row["event_type"] for row in snapshot["event_history"]
               if row["event_type"] in {"link_failure", "link_recovery", "link_cost_change"}]
    if status == "NO_FAULT" and control and control[-1] == "link_recovery":
        fault_type = "LINK_RECOVERY"
    return {
        "diagnosis_status": status, "fault_type": fault_type, "link_ids": locations,
        "router_ids": [], "last_transition": control[-1] if control else None,
        "physical_partition": bool(snapshot["partition"]["partitioned"]),
    }


def expected_status(truth: dict, observation: dict) -> str:
    if observation["observation_level"] == 3:
        return "INSUFFICIENT_EVIDENCE"
    if observation["observation_level"] == 2:
        changed = any(row["kind"] == "route" and
                      (row["cost"] != row["baseline_cost"] or row["next_hop"] != row["baseline_next_hop"])
                      for row in observation["evidence"])
        return "INSUFFICIENT_EVIDENCE" if changed or truth["diagnosis_status"] == "FAULT_DETECTED" else "NO_FAULT"
    if truth["diagnosis_status"] == "FAULT_DETECTED" and truth["link_ids"]:
        reported = {row["link_id"] for row in observation["evidence"]
                    if row["kind"] == "link_report" and
                    (row["reported_active"] is False or
                     row["reported_cost"] != row["baseline_reported_cost"])}
        if not set(truth["link_ids"]) <= reported:
            return "INSUFFICIENT_EVIDENCE"
    return truth["diagnosis_status"]


def evaluate(result: DiagnosisResponse, truth: dict, observation: dict,
             all_evidence: list[dict], additional_count: int,
             response_time_seconds: float | None, total_time_seconds: float | None) -> dict:
    expected = expected_status(truth, observation)
    actual = set(truth["link_ids"])
    predicted = set(result.suspected_link_ids)
    true_positive = len(actual & predicted)
    precision = true_positive / len(predicted) if predicted else 0.0 if actual else None
    recall = true_positive / len(actual) if actual else None
    f1 = (2 * precision * recall / (precision + recall) if precision + recall else 0.0
          ) if precision is not None and recall is not None else None
    ids = {row["id"] for row in all_evidence}
    references = result.evidence_references
    support = {row.get("link_id") for row in all_evidence if row["id"] in references}
    return {
        "expected_status_from_observations": expected,
        "fault_detection_accuracy": ((result.diagnosis_status == "FAULT_DETECTED") ==
                                     (truth["diagnosis_status"] == "FAULT_DETECTED")
                                     if expected != "INSUFFICIENT_EVIDENCE" else None),
        "fault_type_accuracy": (result.fault_type == truth["fault_type"]
                                if expected == "FAULT_DETECTED" or truth["fault_type"] == "LINK_RECOVERY"
                                else None),
        "fault_localization_accuracy": (predicted == actual if expected == "FAULT_DETECTED" else None),
        "localization_precision": precision, "localization_recall": recall, "localization_f1": f1,
        "false_positive": truth["diagnosis_status"] == "NO_FAULT" and result.diagnosis_status == "FAULT_DETECTED",
        "evidence_validity": (sum(ref in ids for ref in references) / len(references)
                              if references else None),
        "hallucination": False,
        "abstention_appropriateness": ((result.diagnosis_status == "INSUFFICIENT_EVIDENCE") == (expected == "INSUFFICIENT_EVIDENCE")),
        "additional_observation_count": additional_count,
        "response_time_seconds": response_time_seconds, "total_time_seconds": total_time_seconds,
        "location_evidence_support": (predicted <= support if predicted else None),
        "natural_language_evidence_manual_review_required": True,
    }


def summarize(records: list[dict]) -> dict:
    """Aggregate only stored trials, retaining denominators and N/A values."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        key = record["method"] if record["method"] == "A" else f'{record["method"]}:{record["provider_mode"]}'
        groups[key].append(record)
    output = {}
    metric_names = [
        "fault_detection_accuracy", "fault_type_accuracy", "fault_localization_accuracy",
        "localization_precision", "localization_recall", "localization_f1",
        "evidence_validity", "abstention_appropriateness",
        "additional_observation_count", "response_time_seconds", "total_time_seconds",
    ]
    for method, rows in sorted(groups.items()):
        valid = [row for row in rows if row["evaluation"] is not None]
        metrics = {}
        for name in metric_names:
            values = [float(row["evaluation"][name]) for row in valid
                      if row["evaluation"][name] is not None]
            metrics[name] = {"value": sum(values) / len(values) if values else None,
                             "denominator": len(values)}
        no_fault = [row for row in valid if row["ground_truth"]["diagnosis_status"] == "NO_FAULT"]
        metrics["false_positive_rate"] = {
            "value": (sum(bool(row["evaluation"]["false_positive"]) for row in no_fault) / len(no_fault)
                      if no_fault else None),
            "denominator": len(no_fault),
        }
        metrics["hallucination_rate"] = {
            "value": sum(row["error_status"] == "hallucination" for row in rows) / len(rows),
            "denominator": len(rows),
        }
        output[method] = {
            "trials": len(rows), "valid_trials": len(valid),
            "error_counts": {category: sum(row["error_status"] == category for row in rows)
                             for category in sorted({row["error_status"] for row in rows if row["error_status"]})},
            "metrics": metrics,
        }
    return {"methods": output}
