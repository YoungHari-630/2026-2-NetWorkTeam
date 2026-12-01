"""FastAPI application for the OSPF/Dijkstra simulator."""

import importlib
import os
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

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

app = FastAPI(
    title="OSPF/Dijkstra Routing Reconvergence Simulator",
    description="API for topology state, link events, and route calculation.",
    version="0.2.0",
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
def get_snapshot(step: int | None = Query(default=None, ge=0)) -> dict[str, Any]:
    try:
        return simulation.snapshot(step)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Snapshot step {step} was not found.") from error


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
