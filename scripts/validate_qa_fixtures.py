"""Replay ROLE 5 QA fixtures against the actual OSPF and routing engines.

This audit never promotes a fixture to a private blind evaluation set. The
answer key was published with the cases, and the cases remain ineligible for
research evaluation even when their network state can be replayed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ospf.models import validate_topology  # noqa: E402
from backend.ospf.simulator import OSPFSimulator  # noqa: E402
from backend.routing.dijkstra import shortest_path  # noqa: E402

CASES_PATH = ROOT / "data/evaluation/qa_cases.json"
TRUTH_PATH = ROOT / "data/evaluation/qa_ground_truth.json"
MANIFEST_PATH = ROOT / "data/evaluation/qa_validation_manifest.json"
FAILURE_EVENTS = {"single_link_failure", "multiple_link_failures", "network_partition"}


def _compare_route(sim: OSPFSimulator, sample: dict, issues: list[str]) -> None:
    source = sample["router_id"]
    destination = sample["destination"]
    if source not in sim.router_ids or destination not in sim.router_ids:
        issues.append(f"route sample uses unknown router: {source}->{destination}")
        return
    spf = sim.get_routing_table(source)[destination]
    physical = shortest_path(sim.get_topology(), source, destination)
    if (spf["reachable"], spf["cost"]) != (
        physical["reachable"], physical["total_cost"]
    ):
        issues.append(f"OSPF and physical route differ after idle: {source}->{destination}")
    if (sample["reachable"], sample["total_cost"]) != (
        spf["reachable"], spf["cost"]
    ):
        issues.append(
            f"route {source}->{destination}: stated "
            f"{sample['reachable']}/{sample['total_cost']}, "
            f"engine {spf['reachable']}/{spf['cost']}"
        )


def audit_case(case: dict, truth: dict, fixtures: dict) -> dict:
    case_id = case["case_id"]
    issues: list[str] = []
    unsupported: list[str] = []
    topology_ref = case["topology_ref"]
    if topology_ref not in fixtures:
        return {"case_id": case_id, "status": "UNSUPPORTED", "reasons": [
            f"unknown topology fixture: {topology_ref}"
        ]}
    try:
        topology = validate_topology(fixtures[topology_ref])
    except (ValueError, KeyError, TypeError) as error:
        return {"case_id": case_id, "status": "UNSUPPORTED", "reasons": [
            f"invalid topology: {error}"
        ]}
    sim = OSPFSimulator(topology)
    initial = case["initial_state"]
    if initial["router_count"] != len(topology["routers"]):
        issues.append("initial router count differs from topology")
    if initial["link_count"] != len(topology["links"]):
        issues.append("initial link count differs from topology")
    if initial["all_links_initially_active"] != all(
        link["active"] for link in topology["links"]
    ):
        issues.append("initial active-link claim differs from topology")
    if initial["virtual_time"] != sim.time:
        issues.append("initial virtual time differs from engine")
    observation = case["observable_information"]
    if observation["router_ids"] != sim.router_ids:
        issues.append("observation router IDs differ from topology")
    if observation["observation_level"] != case["observation_level"]:
        issues.append("observation level differs from case header")

    links = {link["id"]: link for link in topology["links"]}
    events = truth["injected_events"]
    if truth["scenario_type"] == "normal_network" and events:
        issues.append("normal network has injected events")
    if truth["scenario_type"] != "normal_network" and not events:
        issues.append("non-normal scenario has no declared event")
    previously_failed: set[str] = set()
    for event in events:
        kind = event.get("event")
        link_id = event.get("link_id")
        if link_id not in links:
            unsupported.append(f"{kind}: link {link_id!r} is absent from {topology_ref}")
            continue
        if kind in FAILURE_EVENTS:
            sim.fail_link(link_id)
            sim.run_until_idle()
            previously_failed.add(link_id)
        elif kind == "link_cost_change":
            new_cost = event.get("new_cost")
            if type(new_cost) is not int or new_cost <= 0:
                unsupported.append(f"{kind}: positive integer new_cost is missing")
                continue
            sim.change_link_cost(link_id, new_cost)
            sim.run_until_idle()
        elif kind == "link_recovery":
            if link_id not in previously_failed:
                unsupported.append(f"{kind}: no declared prior failure for {link_id}")
                continue
            sim.recover_link(link_id)
            sim.run_until_idle()
        else:
            unsupported.append(f"{kind}: no physical engine event is declared")
    if unsupported:
        return {"case_id": case_id, "status": "UNSUPPORTED", "reasons": issues + unsupported}

    if not sim.is_converged():
        issues.append("engine did not converge after declared events")
    for sample in observation.get("route_samples", []):
        _compare_route(sim, sample, issues)
    for sample in observation.get("reachability_samples", []):
        source, destination = sample["source_router"], sample["destination"]
        if source not in sim.router_ids or destination not in sim.router_ids:
            issues.append(f"reachability uses unknown router: {source}->{destination}")
            continue
        actual = shortest_path(sim.get_topology(), source, destination)["reachable"]
        if sample["reachable"] != actual:
            issues.append(f"reachability {source}->{destination}: stated {sample['reachable']}, engine {actual}")
    summary = observation.get("lsdb_summary", {})
    sampled_ids = summary.get("sampled_router_ids", [])
    sequence_numbers = summary.get("sequence_numbers", [])
    if len(sampled_ids) != len(sequence_numbers):
        issues.append("LSDB sample IDs and sequence numbers have different lengths")
    for router_id, stated_seq in zip(sampled_ids, sequence_numbers):
        if router_id not in sim.router_ids:
            issues.append(f"LSDB sample has unknown router: {router_id}")
            continue
        actual_seq = sim.get_lsdb(router_id).get(router_id).sequence_number
        if stated_seq != actual_seq:
            issues.append(f"own LSA {router_id}: stated seq {stated_seq}, engine {actual_seq}")
    if "sample_time" in summary and summary["sample_time"] != sim.time:
        issues.append(f"LSDB sample time: stated {summary['sample_time']}, engine {sim.time}")

    for fact in observation.get("reported_link_facts", []):
        link_id, reporter = fact["link_id"], fact["reporting_router"]
        if link_id not in links or reporter not in sim.router_ids:
            issues.append(f"link fact has unknown link or router: {link_id}/{reporter}")
            continue
        actual_link = sim.get_lsdb(reporter).get(reporter).link(link_id)
        if actual_link is None:
            issues.append(f"link fact {link_id} is not advertised by {reporter}")
            continue
        actual_seq = sim.get_lsdb(reporter).get(reporter).sequence_number
        expected = (actual_link.neighbor_id, actual_link.active, actual_link.cost, actual_seq)
        stated = (fact["neighbor_id"], fact["reported_active"],
                  fact["reported_cost"], fact["sequence_number"])
        if stated != expected:
            issues.append(f"link fact {link_id}/{reporter}: stated {stated}, engine {expected}")
        if fact["baseline_cost"] != links[link_id]["cost"]:
            issues.append(f"link fact {link_id}: baseline cost differs from topology")

    truth_details = truth["ground_truth"]
    down_links = {link["id"] for link in sim.get_topology()["links"] if not link["active"]}
    if set(truth_details["link_ids"]) != down_links:
        issues.append(f"ground-truth links {truth_details['link_ids']} differ from down links {sorted(down_links)}")
    partitioned = sim.partition_status()["partitioned"]
    if truth_details["fault_type"] == "NETWORK_PARTITION" and not partitioned:
        issues.append("ground truth claims partition but physical graph is connected")
    if truth_details["diagnosis_status"] == "NO_FAULT" and down_links:
        issues.append("ground truth claims no fault while links are down")
    if truth["expected_diagnosis"]["location_claim_permitted"]:
        fact_ids = {fact["link_id"] for fact in observation.get("reported_link_facts", [])
                    if not fact["reported_active"]}
        if not down_links <= fact_ids:
            issues.append("expected location claim lacks reports for all failed links")
    status = "REPLAY_VERIFIED" if not issues else "INCONSISTENT"
    return {"case_id": case_id, "status": status, "reasons": issues,
            "engine_time": sim.time, "partitioned": partitioned,
            "down_links": sorted(down_links)}


def audit_files() -> list[dict]:
    cases_doc = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    truth_doc = json.loads(TRUTH_PATH.read_text(encoding="utf-8"))
    cases, truths = cases_doc["cases"], truth_doc["cases"]
    case_ids = [case["case_id"] for case in cases]
    truth_ids = [truth["case_id"] for truth in truths]
    if (len(cases) != cases_doc["case_count"] or len(truths) != truth_doc["case_count"]
            or len(case_ids) != len(set(case_ids)) or len(truth_ids) != len(set(truth_ids))
            or set(case_ids) != set(truth_ids)):
        raise ValueError("Case counts, unique IDs, or answer-key IDs do not match")
    truth_by_id = {truth["case_id"]: truth for truth in truths}
    return [audit_case(case, truth_by_id[case["case_id"]],
                       cases_doc["topology_fixtures"]) for case in cases]


def check_annotations(results: list[dict]) -> list[str]:
    cases_doc = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    truth_doc = json.loads(TRUTH_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    errors = []
    if cases_doc.get("evaluation_eligible") is not False:
        errors.append("observation dataset must explicitly disable evaluation")
    if truth_doc.get("strict_blind_eligible") is not False:
        errors.append("public answer key must explicitly disable strict blind use")
    if (manifest.get("dataset_version") != cases_doc["dataset_version"]
            or manifest.get("dataset_version") != truth_doc["dataset_version"]):
        errors.append("manifest dataset version differs from source files")
    if (manifest.get("research_evaluation_eligible") is not False
            or manifest.get("strict_blind_eligible") is not False):
        errors.append("manifest must quarantine all cases from research and blind evaluation")
    by_id = {result["case_id"]: result for result in results}
    if set(manifest["cases"]) != set(by_id):
        errors.append("manifest case IDs differ from source files")
    for case_id, result in by_id.items():
        row = manifest["cases"].get(case_id, {})
        if row.get("replay_status") != result["status"]:
            errors.append(f"{case_id}: declared status does not match replay")
        if row.get("evaluation_eligible") is not False:
            errors.append(f"{case_id}: evaluation must be disabled")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable results")
    parser.add_argument("--check", action="store_true", help="fail on stale or unsafe annotations")
    args = parser.parse_args()
    results = audit_files()
    errors = check_annotations(results) if args.check else []
    if args.json:
        print(json.dumps({"results": results, "annotation_errors": errors}, indent=2))
    else:
        for result in results:
            print(f"{result['case_id']} {result['status']}: " + "; ".join(result["reasons"]))
        for error in errors:
            print(f"ANNOTATION ERROR: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
