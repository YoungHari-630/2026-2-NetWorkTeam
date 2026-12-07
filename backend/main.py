"""FastAPI application for the OSPF/Dijkstra simulator."""

import importlib
import csv
import io
import json
import os
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from backend.analysis import (
    connectivity_analysis,
    critical_link_analysis,
    reconvergence_metrics_from_snapshot,
    recovery_priority_analysis,
    routing_consistency,
)
from backend.diagnosis.models import AdditionalRequestBatch, ManualSubmission, SessionRequest
from backend.diagnosis.service import DiagnosisError, DiagnosisService

from backend.models import (
    LinkToggleRequest,
    LinkCostRequest,
    PresetSelectionRequest,
    RouteRequest,
    RouteResult,
    SimulationEventList,
    SimulationStartRequest,
    Topology,
)
from backend.simulation.service import SimulationService


simulation = SimulationService()
diagnosis = DiagnosisService()

app = FastAPI(
    title="OSPF/Dijkstra Routing Reconvergence Simulator",
    description="API for topology state, link events, route calculation, and network analysis.",
    version="0.3.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("ROUTE_LAB_CORS_ORIGINS", "").split(",") if origin.strip()],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


@app.get("/api/topology", response_model=Topology, tags=["topology"])
def get_topology() -> dict[str, Any]:
    """Return the current in-memory network topology."""

    return simulation.topology()


@app.post("/api/links/toggle", response_model=Topology, tags=["simulation"])
def post_toggle_link(request: LinkToggleRequest) -> dict[str, Any]:
    """Toggle one link between active and failed, then return the topology."""

    try:
        return simulation.toggle(request.link_id)
    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=f"Link '{request.link_id}' was not found.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/reset", response_model=Topology, tags=["simulation"])
def post_reset() -> dict[str, Any]:
    """Restore the initial topology and clear link-state simulation events."""

    return simulation.select("basic")["topology"]



@app.get(
    "/api/simulation/events",
    response_model=SimulationEventList,
    tags=["simulation"],
)
def get_simulation_events() -> dict[str, Any]:
    """Return recorded link events."""
    return simulation.legacy_events()


def _get_shortest_path() -> Callable[..., Any] | None:
    """Load Role 2's Dijkstra implementation."""

    module_name = "backend.routing.dijkstra"

    try:
        routing_module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name == module_name:
            return None
        raise

    return getattr(routing_module, "shortest_path", None)


@app.post("/api/route", response_model=RouteResult, tags=["routing"])
def post_route(request: RouteRequest) -> dict[str, Any]:
    """Calculate shortest path using Role 2's algorithm."""

    topology = simulation.topology()

    router_ids = {router["id"] for router in topology["routers"]}

    for router_id in (request.source, request.destination):
        if router_id not in router_ids:
            raise HTTPException(
                status_code=404,
                detail=f"Router '{router_id}' was not found.",
            )

    shortest_path = _get_shortest_path()

    if shortest_path is None:
        raise HTTPException(
            status_code=501,
            detail="Route calculation is not implemented yet.",
        )

    return shortest_path(
        topology,
        request.source,
        request.destination,
    )


@app.get("/api/topologies", tags=["topology"])
def get_presets() -> dict[str, Any]:
    return simulation.presets()


@app.post("/api/topology/select", tags=["topology"])
def post_select_topology(request: PresetSelectionRequest) -> dict[str, Any]:
    return simulation.select(request.preset)


@app.put("/api/topology", response_model=Topology, tags=["topology"])
def put_topology(topology: dict[str, Any]) -> dict[str, Any]:
    try:
        return simulation.set_topology(topology)["topology"]
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/links/cost", tags=["simulation"])
def post_link_cost(request: LinkCostRequest) -> dict[str, Any]:
    try:
        return simulation.change_cost(request.link_id, request.cost)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Link '{request.link_id}' was not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/routers/{router_id}/routes", tags=["routing"])
def get_router_routes(router_id: str) -> dict[str, Any]:
    try:
        return simulation.routes(router_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Router '{router_id}' was not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/routers/{router_id}/lsdb", tags=["simulation"])
def get_router_lsdb(router_id: str) -> dict[str, Any]:
    try:
        return simulation.lsdb(router_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Router '{router_id}' was not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/simulation/snapshot", tags=["simulation"])
def get_snapshot(response: Response, step: int | None = Query(default=None, ge=0)) -> dict[str, Any]:
    try:
        snapshot = simulation.snapshot(step)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Snapshot step {step} was not found.") from error
    response.headers["Cache-Control"] = "no-store"
    return snapshot


@app.get("/api/simulation/history", tags=["simulation"])
def get_history() -> dict[str, Any]:
    return simulation.history()


@app.post("/api/simulation/start", tags=["simulation"])
def post_start(request: SimulationStartRequest) -> dict[str, Any]:
    try:
        simulation.change_link(request.link_id, request.action)
        return simulation.snapshot()
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Link '{request.link_id}' was not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/simulation/step", tags=["simulation"])
def post_step() -> dict[str, Any]:
    try:
        return simulation.step()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/simulation/run", tags=["simulation"])
def post_run() -> dict[str, Any]:
    try:
        return simulation.run()
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/simulation/reset", tags=["simulation"])
def post_simulation_reset() -> dict[str, Any]:
    return simulation.reset_selected()


@app.get("/api/simulation/convergence", tags=["simulation"])
def get_convergence() -> dict[str, Any]:
    try:
        return simulation.convergence()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/simulation/partition", tags=["simulation"])
def get_partition() -> dict[str, Any]:
    try:
        return simulation.partition()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/simulation/observations", tags=["simulation"])
def get_observations() -> dict[str, Any]:
    return simulation.observations()


def _analysis_response(
    response: Response, snapshot: dict[str, Any], report: dict[str, Any]
) -> dict[str, Any]:
    # Use the same detached snapshot for the identity and the analysis input.
    response.headers["Cache-Control"] = "no-store"
    return {**report, "run_id": snapshot["run_id"], "step": snapshot["step"]}


@app.get("/api/analysis/reconvergence", tags=["analysis"])
def get_analysis_reconvergence(response: Response) -> dict[str, Any]:
    """Report OSPF reconvergence episodes from the current run history."""
    snapshot = simulation.snapshot()
    return _analysis_response(response, snapshot, reconvergence_metrics_from_snapshot(snapshot))


@app.get("/api/analysis/connectivity", tags=["analysis"])
def get_analysis_connectivity(response: Response) -> dict[str, Any]:
    """Describe physical partitions and check the current OSPF routing view."""
    snapshot = simulation.snapshot()
    topology = snapshot["topology"]
    report = connectivity_analysis(topology)
    report["routing_consistency"] = routing_consistency(topology, snapshot["routing_tables"])
    return _analysis_response(response, snapshot, report)


@app.get("/api/analysis/critical-links", tags=["analysis"])
def get_analysis_critical_links(response: Response) -> dict[str, Any]:
    """Measure the hypothetical impact of failing each active link alone."""
    snapshot = simulation.snapshot()
    return _analysis_response(response, snapshot, critical_link_analysis(snapshot["topology"]))


@app.get("/api/analysis/recovery", tags=["analysis"])
def get_analysis_recovery(response: Response) -> dict[str, Any]:
    """Rank the hypothetical benefit of restoring each inactive link alone."""
    snapshot = simulation.snapshot()
    return _analysis_response(response, snapshot, recovery_priority_analysis(snapshot["topology"]))


def _diagnosis_error(error: DiagnosisError) -> HTTPException:
    return HTTPException(status_code=422, detail={"category": error.category, "message": str(error)})


@app.get("/api/diagnosis/config", tags=["diagnosis"])
def get_diagnosis_config() -> dict[str, Any]:
    return {"mode": "manual_web", "api_enabled": False, "max_additional_rounds": diagnosis.MAX_ROUNDS,
            "max_additional_requests": diagnosis.MAX_REQUESTS}


@app.post("/api/diagnosis/sessions", tags=["diagnosis"])
def post_diagnosis_session(request: SessionRequest) -> dict[str, Any]:
    try:
        return diagnosis.create(simulation.diagnosis_capture(), request.level)
    except DiagnosisError as error:
        raise _diagnosis_error(error) from error


@app.get("/api/diagnosis/sessions/{session_id}", tags=["diagnosis"])
def get_diagnosis_session(session_id: str) -> dict[str, Any]:
    try:
        return diagnosis.get(session_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Diagnosis session not found.") from error


@app.post("/api/diagnosis/sessions/{session_id}/additional", tags=["diagnosis"])
def post_additional_observations(session_id: str, request: AdditionalRequestBatch) -> dict[str, Any]:
    try:
        return diagnosis.additional(session_id, request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Diagnosis session not found.") from error
    except DiagnosisError as error:
        raise _diagnosis_error(error) from error


@app.post("/api/diagnosis/sessions/{session_id}/responses", tags=["diagnosis"])
def post_manual_diagnosis(session_id: str, request: ManualSubmission) -> dict[str, Any]:
    try:
        return diagnosis.submit(session_id, request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Diagnosis session not found.") from error
    except DiagnosisError as error:
        raise _diagnosis_error(error) from error


@app.get("/api/diagnosis/sessions/{session_id}/export", tags=["diagnosis"])
def get_experiment_export(session_id: str, format: str = Query(default="json", pattern="^(json|csv)$")):
    try:
        rows = diagnosis.export(session_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Diagnosis session not found.") from error
    except DiagnosisError as error:
        raise _diagnosis_error(error) from error
    if format == "json":
        return {"experiments": rows}
    return _experiment_csv(rows)


def _experiment_csv(rows: list[dict]) -> Response:
    output = io.StringIO()
    fields = list(rows[0]) if rows else []
    writer = csv.DictWriter(output, fieldnames=fields)
    if fields:
        writer.writeheader()
    for row in rows:
        writer.writerow({key: value if isinstance(value, (str, int, float, type(None)))
                         else json.dumps(value, ensure_ascii=False)
                         for key, value in row.items()})
    return Response(output.getvalue(), media_type="text/csv; charset=utf-8")


@app.get("/api/diagnosis/sessions/{session_id}/summary", tags=["diagnosis"])
def get_diagnosis_summary(session_id: str) -> dict[str, Any]:
    try:
        return diagnosis.summary(session_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Diagnosis session not found.") from error
    except DiagnosisError as error:
        raise _diagnosis_error(error) from error


@app.get("/api/diagnosis/experiments/summary", tags=["diagnosis"])
def get_all_diagnosis_summary() -> dict[str, Any]:
    return diagnosis.summary()


@app.get("/api/diagnosis/experiments/export", tags=["diagnosis"])
def get_all_experiment_export(format: str = Query(default="json", pattern="^(json|csv)$")):
    rows = diagnosis.export_completed()
    return {"experiments": rows} if format == "json" else _experiment_csv(rows)
