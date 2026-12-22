"""Graph tools shared by the keyword router, Gemini and the MCP server.

None of these tools changes a road's status. ``propose_road_observation`` only prepares a
report: a person must confirm it through the observations API before anything is written.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, get_args

from backend.models import RoadStatus
from backend.services import access, memory, missions, network
from backend.services.resolver import Catalog, Match

ROUTE_ANALYST = "Route Analyst"
FIELD_COORDINATOR = "Field Coordinator"

ROAD_STATUSES: tuple[RoadStatus, ...] = get_args(RoadStatus)
MAX_MEMORIES = 50


def _unresolved(kind: str, text: str, match: Match) -> dict[str, Any]:
    return {
        "status": "unresolved",
        "message": f"{kind} '{text}' could not be identified in the graph. Nothing was analysed or changed.",
        "candidates": match.candidates,
    }


def find_route_between(origin: str, destination: str) -> dict[str, Any]:
    catalog = Catalog.load()
    start, end = catalog.resolve_location(origin), catalog.resolve_location(destination)
    if not start.id:
        return _unresolved("Location", origin, start)
    if not end.id:
        return _unresolved("Location", destination, end)
    return {
        "status": "ok",
        "origin_id": start.id,
        "origin_name": start.name,
        "destination_id": end.id,
        "destination_name": end.name,
        **access.find_routes(start.id, end.id),
    }


def trace_settlement_access(settlement: str) -> dict[str, Any]:
    match = Catalog.load().resolve_location(settlement)
    if not match.id:
        return _unresolved("Settlement", settlement, match)
    result = access.assess_settlement(match.id)
    needed = {road_id for path in result.potential_paths for road_id in path.unverified_road_ids}
    waiting = [] if result.verified_paths else [m for m in missions.list_missions() if m.road_id in needed]
    return {
        "status": "ok",
        **result.model_dump(),
        "on_site_facilities": [facility.model_dump() for facility in network.get_facilities_at(match.id)],
        "active_recon_missions": [mission.model_dump() for mission in waiting],
    }


def query_bridge_damage() -> dict[str, Any]:
    counts = network.count_bridges_by_status()
    return {"status": "ok", "counts": counts, "total": sum(counts.values())}


def analyze_road_impact(road: str) -> dict[str, Any]:
    match = Catalog.load().resolve_road(road)
    if not match.id:
        return _unresolved("Road", road, match)
    return {"status": "ok", **access.assess_road_impact(match.id).model_dump()}


def inspect_road(road: str) -> dict[str, Any]:
    match = Catalog.load().resolve_road(road)
    if not match.id:
        return _unresolved("Road", road, match)
    return {"status": "ok", "road_id": match.id, **network.get_road_evidence(match.id).model_dump()}


def explain_decision_chain(road: str) -> dict[str, Any]:
    match = Catalog.load().resolve_road(road)
    if not match.id:
        return _unresolved("Road", road, match)
    return {"status": "ok", **network.get_decision_chain(match.id)}


def get_active_recon_missions() -> dict[str, Any]:
    ranked = missions.list_missions()
    return {"status": "ok", "missions_count": len(ranked), "missions": [m.model_dump() for m in ranked]}


def recall_episodic_memory(limit: int = 10) -> dict[str, Any]:
    memories = memory.list_memories(limit=max(1, min(int(limit), MAX_MEMORIES)))
    return {"status": "ok", "memories_count": len(memories), "memories": [m.model_dump() for m in memories]}


def propose_road_observation(road: str, status: str, note: str = "") -> dict[str, Any]:
    if status not in ROAD_STATUSES:
        return {"status": "invalid", "message": f"Status must be one of: {', '.join(ROAD_STATUSES)}"}
    match = Catalog.load().resolve_road(road)
    if not match.id:
        return _unresolved("Road", road, match)
    return {
        "status": "confirmation_required",
        "road_id": match.id,
        "road_name": match.name,
        "proposal": {
            "road_id": match.id,
            "reported_status": status,
            "note": (note or f"Reported in chat: {road}")[:1000],
            "source_id": "src_operator",
        },
    }


@dataclass(frozen=True)
class Tool:
    """A tool the model may call. ``parameters`` maps each argument to its JSON schema."""

    run: Callable[..., dict[str, Any]]
    description: str
    role: str
    parameters: dict[str, dict[str, Any]]
    required: tuple[str, ...] = ()

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": self.parameters, "required": list(self.required)}


_ROAD = {"type": "string", "description": "Road id, name, or the two places it joins."}
_PLACE = {"type": "string", "description": "Settlement name or id, for example Syabrubesi."}

TOOLS: dict[str, Tool] = {
    "find_route_between": Tool(
        find_route_between,
        "Finds road routes between two places, separating verified, unverified and blocked ones.",
        ROUTE_ANALYST,
        {"origin": _PLACE, "destination": _PLACE},
        ("origin", "destination"),
    ),
    "trace_settlement_access": Tool(
        trace_settlement_access,
        "Reports whether a settlement can reach a healthcare facility, and over which roads.",
        ROUTE_ANALYST,
        {"settlement": _PLACE},
        ("settlement",),
    ),
    "query_bridge_damage": Tool(query_bridge_damage, "Counts surveyed bridges by damage status.", ROUTE_ANALYST, {}),
    "analyze_road_impact": Tool(
        analyze_road_impact,
        "Lists the settlements whose healthcare access gets worse if a road is closed.",
        ROUTE_ANALYST,
        {"road": _ROAD},
        ("road",),
    ),
    "inspect_road": Tool(
        inspect_road,
        "Returns a road's status, field reports and dependent settlements.",
        ROUTE_ANALYST,
        {"road": _ROAD},
        ("road",),
    ),
    "explain_decision_chain": Tool(
        explain_decision_chain,
        "Traces the sources, reports, decisions and missions connected to a road.",
        FIELD_COORDINATOR,
        {"road": _ROAD},
        ("road",),
    ),
    "get_active_recon_missions": Tool(
        get_active_recon_missions, "Lists reconnaissance missions, highest priority first.", FIELD_COORDINATOR, {}
    ),
    "recall_episodic_memory": Tool(
        recall_episodic_memory,
        "Returns the most recent logged events.",
        FIELD_COORDINATOR,
        {"limit": {"type": "integer", "description": f"How many events, up to {MAX_MEMORIES}."}},
    ),
    "propose_road_observation": Tool(
        propose_road_observation,
        "Prepares a road status report for the operator to confirm. It does not record anything.",
        FIELD_COORDINATOR,
        {
            "road": _ROAD,
            "status": {"type": "string", "enum": list(ROAD_STATUSES)},
            "note": {"type": "string", "description": "What was observed."},
        },
        ("road", "status"),
    ),
}
