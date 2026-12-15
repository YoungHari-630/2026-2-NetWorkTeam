"""Recovery-planning scenarios, comparison benchmark and doc examples.

Usage (from the repository root)::

    python -m backend.analysis.recovery_planning_demo            # print comparisons
    python -m backend.analysis.recovery_planning_demo --write-examples docs/analysis/examples

Every example file is produced by actually running the strategies. Only the
``*_ms`` timing fields change between runs.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from statistics import mean

from backend.analysis.recovery_planning import compare_recovery_strategies

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TOPOLOGY_DIR = PROJECT_ROOT / "data" / "topologies"

BENCHMARK_SEED = 2026
BENCHMARK_SCENARIOS = 300


def _topo(routers: list[str], links: list[tuple]) -> dict:
    """links: (id, source, target, cost[, active])."""

    return {
        "routers": [{"id": r} for r in routers],
        "links": [
            {
                "id": link[0],
                "source": link[1],
                "target": link[2],
                "cost": link[3],
                "active": link[4] if len(link) > 4 else True,
            }
            for link in links
        ],
    }


def _with_inactive(topology: dict, link_ids: list[str]) -> dict:
    for link in topology["links"]:
        if link["id"] in link_ids:
            link["active"] = False
    return topology


def scenarios() -> dict[str, dict]:
    """Named scenarios: ``{"description", "topology", "budgets"}``."""

    basic = json.loads((TOPOLOGY_DIR / "basic.json").read_text(encoding="utf-8"))
    mesh = json.loads((TOPOLOGY_DIR / "mesh12.json").read_text(encoding="utf-8"))
    return {
        "basic_ab_bd": {
            "description": "basic topology, AB and BD failed (B isolated)",
            "topology": _with_inactive(basic, ["AB", "BD"]),
            "budgets": [1, 2],
        },
        "abxcd": {
            "description": "A-B | X | C-D: non-additive benefits (2 + 2 alone, 8 together)",
            "topology": _topo(
                ["A", "B", "X", "C", "D"],
                [
                    ("AB", "A", "B", 1),
                    ("CD", "C", "D", 1),
                    ("BX", "B", "X", 1, False),
                    ("XC", "X", "C", 1, False),
                ],
            ),
            "budgets": [1, 2],
        },
        "static_trap": {
            "description": "parallel failed links L1/L2 and a failed tail link L3: "
            "dynamic greedy beats static ranking",
            "topology": _topo(
                ["A", "B", "C", "D", "E"],
                [
                    ("AB", "A", "B", 1),
                    ("CD", "C", "D", 1),
                    ("L1", "B", "C", 1, False),
                    ("L2", "A", "D", 5, False),
                    ("L3", "D", "E", 1, False),
                ],
            ),
            "budgets": [2],
        },
        "greedy_counterexample": {
            "description": "P(3) - X - Q(3) and P - R(2): dynamic greedy is not optimal",
            "topology": _topo(
                ["P1", "P2", "P3", "X", "Q1", "Q2", "Q3", "R1", "R2"],
                [
                    ("P12", "P1", "P2", 1),
                    ("P23", "P2", "P3", 1),
                    ("Q12", "Q1", "Q2", 1),
                    ("Q23", "Q2", "Q3", 1),
                    ("R12", "R1", "R2", 1),
                    ("PX", "P3", "X", 1, False),
                    ("XQ", "X", "Q1", 1, False),
                    ("PR", "P1", "R1", 1, False),
                ],
            ),
            "budgets": [2],
        },
        "mesh12_regional_outage": {
            "description": "mesh12 with six failed links around DJN/DGU/GWJ",
            "topology": _with_inactive(
                mesh,
                ["SUW-DJN", "CJU-DJN", "DJN-JJU", "DJN-DGU", "GWJ-JEJ", "DGU-BSN"],
            ),
            "budgets": [1, 2, 3],
        },
    }


def random_topology(rng: random.Random) -> dict:
    routers = [f"R{i}" for i in range(rng.randint(4, 8))]
    links = [
        (f"{a}-{b}", a, b, rng.randint(1, 9), rng.random() < 0.5)
        for i, a in enumerate(routers)
        for b in routers[i + 1 :]
        if rng.random() < 0.4
    ]
    return _topo(routers, links)


def benchmark(count: int = BENCHMARK_SCENARIOS, seed: int = BENCHMARK_SEED) -> dict:
    """Compare the strategies on reproducible random scenarios.

    Topology and budget are drawn from ``random.Random(seed)``; only
    scenarios where the exhaustive search completes are counted.
    """

    rng = random.Random(seed)
    stats = {
        name: {"optimal": 0, "suboptimal": 0, "reachability_gaps": [], "cost_gaps": [],
               "times_ms": [], "recovered": [], "unnecessary": 0}
        for name in ("static_ranking", "dynamic_greedy", "exhaustive_search")
    }
    completed = 0
    for _ in range(count):
        topology = random_topology(rng)
        budget = rng.randint(1, 4)
        result = compare_recovery_strategies(topology, budget)
        if result["strategies"]["exhaustive_search"]["status"] != "completed":
            continue
        completed += 1
        for row in result["comparison"]:
            entry = stats[row["strategy"]]
            entry["optimal" if row["matches_optimal_score"] else "suboptimal"] += 1
            entry["reachability_gaps"].append(row["reachability_gap_to_optimal"])
            entry["cost_gaps"].append(row["cost_reduction_gap_to_optimal"])
            entry["times_ms"].append(row["computation_time_ms"])
            entry["recovered"].append(row["recovered_link_count"])
            entry["unnecessary"] += bool(row["unnecessary_recoveries"])

    summary = {}
    for name, entry in stats.items():
        suboptimal_gaps = [g for g in entry["reachability_gaps"] if g]
        summary[name] = {
            "scenarios": completed,
            "matches_optimal_score": entry["optimal"],
            "below_optimal_score": entry["suboptimal"],
            "optimal_rate": round(entry["optimal"] / completed, 4) if completed else None,
            "max_reachability_gap": max(entry["reachability_gaps"], default=None),
            "mean_reachability_gap_when_positive": (
                round(mean(suboptimal_gaps), 3) if suboptimal_gaps else None
            ),
            "max_cost_reduction_gap": max(entry["cost_gaps"], default=None),
            "mean_recovered_links": round(mean(entry["recovered"]), 3) if completed else None,
            "plans_with_unnecessary_recoveries": entry["unnecessary"],
            "mean_computation_time_ms": round(mean(entry["times_ms"]), 3) if completed else None,
            "max_computation_time_ms": round(max(entry["times_ms"]), 3) if completed else None,
        }
    return {
        "seed": seed,
        "generated_scenarios": count,
        "completed_scenarios": completed,
        "generator": "4-8 routers, each pair linked with p=0.4, cost 1-9, "
        "each link failed with p=0.5, budget 1-4",
        "strategies": summary,
    }


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_examples(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for index, (name, scenario) in enumerate(scenarios().items(), start=7):
        path = output_dir / f"{index:02d}_recovery_planning_{name}.json"
        _dump(
            path,
            {
                "scenario": name,
                "description": scenario["description"],
                "input": scenario["topology"],
                "results_by_budget": {
                    str(budget): compare_recovery_strategies(scenario["topology"], budget)
                    for budget in scenario["budgets"]
                },
            },
        )
        written.append(path)
    path = output_dir / "12_recovery_planning_random_benchmark.json"
    _dump(path, benchmark())
    written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-examples", type=Path, metavar="DIR")
    args = parser.parse_args()
    if args.write_examples:
        for path in write_examples(args.write_examples):
            print(f"wrote {path}")
        return

    for name, scenario in scenarios().items():
        print(f"== {name}: {scenario['description']}")
        for budget in scenario["budgets"]:
            result = compare_recovery_strategies(scenario["topology"], budget)
            for row in result["comparison"]:
                print(
                    f"  budget={budget} {row['strategy']:<17} plan={row['plan']} "
                    f"new_pairs={row['newly_reachable_pairs']} "
                    f"cost_reduction={row['total_path_cost_reduction']} "
                    f"by_step={row['reachable_pairs_by_step']} "
                    f"time={row['computation_time_ms']}ms"
                )
    print(json.dumps(benchmark(), indent=2))


if __name__ == "__main__":
    main()
