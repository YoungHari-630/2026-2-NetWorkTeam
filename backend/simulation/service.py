"""Thread-safe API state around the existing OSPF engine.

Structural topology edits replace a run. Link failure, recovery, and cost
changes are protocol events in the current run. The engine is the only owner
of the physical topology; this adapter only keeps immutable response history.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from backend.ospf import OSPFSimulator
from backend.ospf.models import validate_cost, validate_topology


ROOT = Path(__file__).resolve().parents[2]
PRESET_FILES = {
    "basic": ROOT / "data/topologies/basic.json",
    "ring8": ROOT / "data/topologies/ring8.json",
    "mesh12": ROOT / "data/topologies/mesh12.json",
}


class SimulationService:
    def __init__(self) -> None:
        self._lock = RLock()
        self._presets = {
            name: validate_topology(json.loads(path.read_text(encoding="utf-8")))
            for name, path in PRESET_FILES.items()
        }
        self._install(self._presets["basic"], "basic")

    def _install(self, topology: dict[str, Any], preset: str) -> None:
        self._run_id = uuid4().hex
        self._initial_topology = deepcopy(topology)
        self._preset = preset
        self._sim = OSPFSimulator(topology) if topology["routers"] else None
        self._step = 0
        self._legacy_events: list[dict[str, Any]] = []
        self._history: list[dict[str, Any]] = []
        if self._sim:
            self._history = [self._adapt_record(row, 0) for row in self._sim.get_history()]
        self._snapshots = {0: self._current_snapshot()}

    @staticmethod
    def _adapt_record(row: dict[str, Any], step: int) -> dict[str, Any]:
        details = row["details"]
        return {
            **row,
            "step": step,
            "related_link": details.get("link_id"),
            "origin_router_id": details.get("origin_router_id"),
        }

    def _current_snapshot(self) -> dict[str, Any]:
        if self._sim:
            snapshot = self._sim.snapshot()
        else:
            snapshot = {
                "time": 0,
                "config": None,
                "topology": deepcopy(self._initial_topology),
                "lsdbs": {},
                "routing_tables": {},
                "pending_events": [],
                "event_history": [],
                "convergence": {"converged": False, "status": "not_started", "reasons": ["Add a router to start the simulation."]},
                "partition": {"partitioned": False, "component_count": 0, "components": [], "isolated_routers": []},
            }
        snapshot.update(
            run_id=self._run_id,
            step=self._step,
            preset=self._preset,
            simulation_ready=self._sim is not None,
        )
        return snapshot

    def snapshot(self, step: int | None = None) -> dict[str, Any]:
        with self._lock:
            if step is None:
                return deepcopy(self._current_snapshot())
            if step not in self._snapshots:
                raise KeyError(step)
            return deepcopy(self._snapshots[step])

    def presets(self) -> dict[str, Any]:
        with self._lock:
            return {
                "presets": [
                    {"name": name, "router_count": len(topology["routers"]), "link_count": len(topology["links"])}
                    for name, topology in self._presets.items()
                ],
                "selected": self._preset,
            }

    def select(self, name: str) -> dict[str, Any]:
        with self._lock:
            if name not in self._presets:
                raise KeyError(name)
            self._install(self._presets[name], name)
            return self._current_snapshot()

    def set_topology(self, topology: dict[str, Any]) -> dict[str, Any]:
        # An empty canvas is useful while editing, but cannot run OSPF.
        if topology == {"routers": [], "links": []}:
            normalized = deepcopy(topology)
        else:
            normalized = validate_topology(topology)
        with self._lock:
            self._install(normalized, "custom")
            return self._current_snapshot()

    def reset_selected(self) -> dict[str, Any]:
        with self._lock:
            self._install(self._initial_topology, self._preset)
            return self._current_snapshot()

    def topology(self) -> dict[str, Any]:
        with self._lock:
            return self._sim.get_topology() if self._sim else deepcopy(self._initial_topology)

    def _require_sim(self) -> OSPFSimulator:
        if self._sim is None:
            raise ValueError("Add at least one router before running the simulation.")
        return self._sim

    def _process_one(self) -> dict[str, Any] | None:
        processed = self._require_sim().step()
        if processed is None:
            return None
        self._step += 1
        records = [self._adapt_record(row, self._step) for row in processed["records"]]
        self._history.extend(records)
        for row in records:
            if row["event_type"] not in ("link_failure", "link_recovery"):
                continue
            details = row["details"]
            index = len(self._legacy_events) + 1
            self._legacy_events.append({
                "event_id": f"E{index:04d}",
                "step": index,
                "event_type": "link_restored" if details["new_state"] else "link_failed",
                "router_id": None,
                "source": details["source"],
                "destination": details["target"],
                "related_link": details["link_id"],
                "previous_state": details["previous_state"],
                "new_state": details["new_state"],
                "description": f"Link {details['link_id']} {'restored' if details['new_state'] else 'failed'}.",
            })
        self._snapshots[self._step] = self._current_snapshot()
        return {"event": processed["event"], "records": records}

    def toggle(self, link_id: str) -> dict[str, Any]:
        return self.change_link(link_id, "toggle")

    def change_link(self, link_id: str, action: str) -> dict[str, Any]:
        with self._lock:
            sim = self._require_sim()
            if action == "fail":
                sim.fail_link(link_id)
            elif action == "recover":
                sim.recover_link(link_id)
            elif action == "toggle":
                sim.toggle_link(link_id)
            else:
                raise ValueError(f"Unknown link action: {action}")
            self._process_one()  # Preserve the existing immediate physical toggle API.
            return self.topology()

    def change_cost(self, link_id: str, cost: int) -> dict[str, Any]:
        validate_cost(cost)
        with self._lock:
            self._require_sim().change_link_cost(link_id, cost)
            self._process_one()
            return self._current_snapshot()

    def step(self) -> dict[str, Any]:
        with self._lock:
            processed = self._process_one()
            return {"processed": processed, "snapshot": self._current_snapshot()}

    def run(self) -> dict[str, Any]:
        with self._lock:
            sim = self._require_sim()
            count = 0
            while sim.get_pending_events():
                if count >= sim.config.max_events:
                    raise RuntimeError("Simulation event limit reached.")
                self._process_one()
                count += 1
            return {"processed_events": count, "snapshot": self._current_snapshot()}

    def legacy_events(self) -> dict[str, Any]:
        with self._lock:
            return {"events": deepcopy(self._legacy_events)}

    def history(self) -> dict[str, Any]:
        with self._lock:
            return {"events": deepcopy(self._history), "step": self._step, "time": self._sim.time if self._sim else 0}

    def routes(self, router_id: str) -> dict[str, Any]:
        with self._lock:
            sim = self._require_sim()
            table = sim.get_routing_table(router_id)
            return {
                "router_id": router_id,
                "step": self._step,
                "lsdb_version": sim.get_lsdb(router_id).version,
                "entries": [
                    {**{key: value for key, value in row.items() if key != "cost"}, "total_cost": row["cost"]}
                    for row in table.values()
                ],
            }

    def lsdb(self, router_id: str) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._require_sim().get_lsdb(router_id).to_dict())

    def convergence(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._require_sim().convergence_status())

    def partition(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._require_sim().partition_status())

    def observations(self) -> dict[str, Any]:
        """Read-only diagnostic input without the physical failure ground truth."""
        with self._lock:
            snapshot = self._current_snapshot()
            observed = {key: deepcopy(snapshot[key]) for key in ("step", "time", "lsdbs", "routing_tables", "convergence", "partition")}
            # Link changes are experiment controls, not router observations.
            control_types = {"link_failure", "link_recovery", "link_cost_change", "link_change_ignored"}
            observed["event_history"] = [
                deepcopy(record) for record in snapshot["event_history"]
                if record["event_type"] not in control_types
            ]
            return observed

    def diagnosis_capture(self) -> dict[str, Any]:
        """Freeze one run state and its baseline for the server-side evaluator.

        The baseline and physical topology must never be returned to a prompt
        or an additional-observation response.
        """
        with self._lock:
            observed_transitions = []
            prior: dict[tuple[str, str], tuple[bool, int]] = {}
            for step, snapshot in sorted(self._snapshots.items()):
                for router_id, lsdb in snapshot["lsdbs"].items():
                    own = next((lsa for lsa in lsdb["lsas"] if lsa["origin_router_id"] == router_id), None)
                    for link in (own or {}).get("links", []):
                        key = (router_id, link["link_id"])
                        current = (link["active"], link["cost"])
                        if key in prior and prior[key] != current:
                            observed_transitions.append({
                                "step": step, "reporting_router": router_id,
                                "link_id": link["link_id"],
                                "previous_reported_active": prior[key][0],
                                "reported_active": current[0],
                                "previous_reported_cost": prior[key][1],
                                "reported_cost": current[1],
                            })
                        prior[key] = current
            return {
                "run_id": self._run_id,
                "snapshot": deepcopy(self._current_snapshot()),
                "baseline": deepcopy(self._initial_topology),
                "initial_snapshot": deepcopy(self._snapshots[0]),
                "observed_transitions": observed_transitions,
            }
