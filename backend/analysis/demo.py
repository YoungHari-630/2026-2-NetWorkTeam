"""Command-line demo of the analysis layer; also regenerates doc examples.

Usage (from the repository root)::

    python -m backend.analysis.demo                                  # basic, BD failure
    python -m backend.analysis.demo --topology data/topologies/mesh12.json --fail GWJ-JEJ
    python -m backend.analysis.demo --write-examples docs/analysis/examples

Every example file is produced by actually running the simulator and the
analysis functions; nothing is hand-written.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.analysis import (
    connectivity_analysis,
    critical_link_analysis,
    reconvergence_metrics_from_snapshot,
    recovery_priority_analysis,
    routing_consistency,
)
from backend.ospf.simulator import OSPFSimulator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TOPOLOGY = PROJECT_ROOT / "data" / "topologies" / "basic.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_scenario(topology: dict, fail: list[str]) -> dict:
    """Fail ``fail`` on a fresh simulator, run to idle, and analyze."""

    sim = OSPFSimulator(topology)
    for link_id in fail:
        sim.fail_link(link_id)
    sim.run_until_idle()
    snapshot = sim.snapshot()
    return {
        "input": {"topology": topology, "failed_links": fail},
        "reconvergence_metrics": reconvergence_metrics_from_snapshot(snapshot),
        "connectivity_after": connectivity_analysis(snapshot["topology"]),
        "routing_consistency_after": routing_consistency(
            snapshot["topology"], snapshot["routing_tables"]
        ),
        "critical_links_after": critical_link_analysis(snapshot["topology"]),
        "recovery_priority_after": recovery_priority_analysis(snapshot["topology"]),
    }


def write_examples(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    basic = _load(DEFAULT_TOPOLOGY)
    written: list[Path] = []

    def save(name: str, data: object) -> None:
        path = output_dir / name
        _dump(path, data)
        written.append(path)

    save("01_basic_connectivity.json", {"input": basic, "output": connectivity_analysis(basic)})
    save("02_basic_critical_links.json", {"input": basic, "output": critical_link_analysis(basic)})

    sim = OSPFSimulator(basic)
    sim.fail_link("BD")
    sim.run_until(0)
    at_t0 = sim.snapshot(include_history=False)
    sim.run_until(1)
    save(
        "03_bd_failure_ongoing_metrics.json",
        {
            "input": "basic topology, fail_link('BD'), run_until(0), run_until(1)",
            "routing_consistency_at_t0": routing_consistency(
                at_t0["topology"], at_t0["routing_tables"]
            ),
            "connectivity_at_t0": connectivity_analysis(at_t0["topology"]),
            "metrics_at_t1": reconvergence_metrics_from_snapshot(sim.snapshot()),
        },
    )
    save("04_bd_failure_full_analysis.json", run_scenario(basic, ["BD"]))
    save("05_partition_ab_cd_full_analysis.json", run_scenario(basic, ["AB", "CD"]))
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--topology", type=Path, default=DEFAULT_TOPOLOGY)
    parser.add_argument("--fail", action="append", help="link ID to fail (repeatable)")
    parser.add_argument("--write-examples", type=Path, metavar="DIR")
    args = parser.parse_args()

    if args.write_examples:
        for path in write_examples(args.write_examples):
            print(f"wrote {path}")
        return

    result = run_scenario(_load(args.topology), args.fail or ["BD"])
    for episode in result["reconvergence_metrics"]["episodes"]:
        print(
            f"episode {episode['episode_id']} ({episode['status']}): "
            f"t={episode['started_at']} -> {episode['converged_at']} "
            f"duration={episode['duration']} {episode['time_unit']}; "
            f"tx={episode['lsa_transmissions']} rx={episode['lsa_receptions']} "
            f"lsdb={episode['lsdb_updates']} spf={episode['spf_calculations']} "
            f"routers_changed={episode['routing_table_changed_router_count']}"
        )
    conn = result["connectivity_after"]
    print(
        f"connectivity: {conn['reachable_pairs']}/{conn['total_pairs']} pairs, "
        f"ratio={conn['connectivity_ratio']}, components={conn['component_count']}"
    )
    for c in result["critical_links_after"]["candidates"]:
        print(
            f"critical #{c['rank']}: {c['link_id']} lost={c['newly_unreachable_pairs']} "
            f"cost+={c['total_path_cost_increase']}"
        )
    for c in result["recovery_priority_after"]["candidates"]:
        print(
            f"recover #{c['rank']}: {c['link_id']} gained={c['newly_reachable_pairs']} "
            f"cost-={c['total_path_cost_reduction']}"
        )


if __name__ == "__main__":
    main()
