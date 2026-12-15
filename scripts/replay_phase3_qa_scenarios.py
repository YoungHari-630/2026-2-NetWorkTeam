"""Replay Phase 3 QA scenarios through the real OSPF SimulationService.

Generated files support QA and operator verification. Scenario labels,
triggering events, and analysis reports can reveal the fault even though
the explicit answer fields are omitted. Use the diagnosis observation
filter to prepare inputs for a blind model evaluation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from backend.analysis import (
    connectivity_analysis,
    critical_link_analysis,
    reconvergence_metrics_from_snapshot,
    recovery_priority_analysis,
    routing_consistency,
)
from backend.simulation.service import SimulationService


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCENARIOS = ROOT / "data" / "qa" / "phase3_llm_scenarios.json"
DEFAULT_OUTPUT = ROOT / "data" / "qa" / "replays"


def capture(service: SimulationService, scenario_id: str, checkpoint: str,
            event: dict[str, Any] | None) -> dict[str, Any]:
    snapshot = service.snapshot()
    topology = snapshot["topology"]
    connectivity = connectivity_analysis(topology)
    connectivity["routing_consistency"] = routing_consistency(
        topology, snapshot["routing_tables"]
    )

    run_id, step = snapshot["run_id"], snapshot["step"]
    reports = {
        "reconvergence": reconvergence_metrics_from_snapshot(snapshot),
        "connectivity": connectivity,
        "critical_links": critical_link_analysis(topology),
        "recovery": recovery_priority_analysis(topology),
    }
    for report in reports.values():
        report["run_id"] = run_id
        report["step"] = step

    return {
        "scenario_id": scenario_id,
        "checkpoint": checkpoint,
        "triggering_event": event,
        "identity": {"run_id": run_id, "step": step},
        "observations": service.observations(),
        "analysis_reports": reports,
    }


def replay_one(scenario: dict[str, Any]) -> list[dict[str, Any]]:
    service = SimulationService()
    topology = {
        "routers": [{"id": router_id} for router_id in scenario["initial_topology"]["routers"]],
        "links": scenario["initial_topology"]["links"],
    }
    service.set_topology(topology)

    captures = [capture(service, scenario["id"], "initial", None)]
    for event in scenario["events"]:
        service.change_link(event["link_id"], event["action"])
        label = f"after_event_{event['order']:02d}"
        captures.append(capture(service, scenario["id"], f"{label}_immediate", event))
        service.run()
        captures.append(capture(service, scenario["id"], f"{label}_converged", event))
    return captures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-file", type=Path, default=DEFAULT_SCENARIOS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--scenario-id", action="append", dest="scenario_ids")
    args = parser.parse_args()

    payload = json.loads(args.scenario_file.read_text(encoding="utf-8"))
    scenarios = payload["scenarios"]
    if args.scenario_ids:
        requested = set(args.scenario_ids)
        scenarios = [row for row in scenarios if row["id"] in requested]
        found = {row["id"] for row in scenarios}
        missing = requested - found
        if missing:
            parser.error("Unknown scenario IDs: " + ", ".join(sorted(missing)))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for scenario in scenarios:
        captures = replay_one(scenario)
        document = {
            "capture_type": "real_simulator_replay",
            "source_commit": payload.get("source_commit"),
            "scenario_id": scenario["id"],
            "scenario_name": scenario["name"],
            "fault_type": scenario["fault_type"],
            "checkpoint_count": len(captures),
            "checkpoints": captures,
        }
        destination = args.output_dir / f"{scenario['id'].lower()}_replay.json"
        destination.write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"{scenario['id']}: {len(captures)} checkpoints -> {destination}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
