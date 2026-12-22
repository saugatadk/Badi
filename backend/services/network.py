"""Read models: the whole network, one road's evidence, and its decision chain."""

import json
from collections import Counter
from typing import Any

from backend.errors import NotFoundError
from backend.graph import run_query
from backend.models import (
    Bridge,
    Facility,
    KPISummary,
    Location,
    NetworkResponse,
    Observation,
    Road,
    RoadEvidence,
)
from backend.services.access import assess_road_impact, assess_settlements
from backend.services.clock import utc_now
from backend.services.memory import list_memories


def get_network() -> NetworkResponse:
    """Returns everything the dashboard shows, with access computed for each settlement."""
    access = assess_settlements()
    locations = []
    for (node,) in run_query("MATCH (l:Location) RETURN l ORDER BY l.name"):
        location = Location(**node.properties)
        if assessed := access.get(location.id):
            location.access_state = assessed.access_state
            location.access_reason = assessed.access_reason
            location.verified_paths_count = len(assessed.verified_paths)
            location.potential_paths_count = len(assessed.potential_paths)
        locations.append(location)

    roads = _load_roads("MATCH (r:RoadSegment) ", {})
    road_counts = Counter(road.status for road in roads)
    access_counts = Counter(assessed.access_state for assessed in access.values())
    missions = run_query("MATCH (m:Mission) RETURN count(m)")[0][0]
    memories = run_query("MATCH (e:EpisodicMemory) RETURN count(e)")[0][0]
    survey = run_query("MATCH (b:BuildingSurvey) RETURN b.summary_json LIMIT 1")

    return NetworkResponse(
        locations=locations,
        facilities=[Facility(**node.properties) for (node,) in run_query("MATCH (f:Facility) RETURN f ORDER BY f.id")],
        road_segments=roads,
        kpis=KPISummary(
            verified_settlements=access_counts["VERIFIED_ACCESS"],
            needs_recon_settlements=access_counts["NEEDS_RECON"],
            isolated_settlements=access_counts["ISOLATED_ON_MAP"] + access_counts["NO_MAPPED_ROUTE"],
            verified_roads=road_counts["verified_passable"],
            unknown_roads=road_counts["unknown"],
            blocked_roads=road_counts["blocked"],
            disputed_roads=road_counts["disputed"],
            active_missions=missions,
            episodic_memories=memories,
        ),
        is_empty=not locations,
        building_summary=json.loads(survey[0][0]) if survey else None,
        bridge_summary=count_bridges_by_status(),
        timestamp=utc_now(),
    )


def _load_roads(match: str, params: dict[str, Any]) -> list[Road]:
    rows = run_query(
        f"{match}OPTIONAL MATCH (r)-[:INCLUDES_BRIDGE]->(b:Bridge) "
        "WITH r, b ORDER BY b.name RETURN r, collect(b) ORDER BY r.id",
        params,
    )
    roads = []
    for node, bridge_nodes in rows:
        properties = dict(node.properties)
        coordinates = json.loads(properties.pop("coordinates_json", None) or "[]")
        bridges = [Bridge(**bridge.properties) for bridge in bridge_nodes]
        roads.append(Road(**properties, coordinates=coordinates, bridges=bridges, bridge_count=len(bridges)))
    return roads


def list_bridges() -> list[Bridge]:
    return [Bridge(**node.properties) for (node,) in run_query("MATCH (b:Bridge) RETURN b ORDER BY b.name")]


def count_bridges_by_status() -> dict[str, int]:
    return dict(run_query("MATCH (b:Bridge) RETURN b.status, count(b)"))


def get_facilities_at(location_id: str) -> list[Facility]:
    rows = run_query(
        "MATCH (f:Facility)-[:AT_LOCATION]->(:Location {id: $id}) RETURN f ORDER BY f.importance_weight DESC",
        {"id": location_id},
    )
    return [Facility(**node.properties) for (node,) in rows]


def get_road_evidence(road_id: str) -> RoadEvidence:
    """Returns a road with its endpoints, reports, memories and closure impact."""
    road = _get_road(road_id)
    impact = assess_road_impact(road_id)
    return RoadEvidence(
        road=road,
        endpoints=_get_endpoints(road),
        observations=_get_observations(road_id),
        memories=list_memories(road_id=road_id),
        affected_settlements=impact.affected_settlements,
        settlements_using_road=impact.settlements_using_road,
    )


def get_decision_chain(road_id: str) -> dict[str, Any]:
    """Traces who reported what about a road, and which decisions and missions followed."""
    road = _get_road(road_id)
    observations = _get_observations(road_id)
    missions = run_query(
        "MATCH (m:Mission)-[:INVESTIGATES]->(:RoadSegment {id: $id}) RETURN m.id, m.priority_score, m.reason",
        {"id": road_id},
    )
    sources = {o.source_id: o.source_name for o in observations}
    return {
        "road_id": road.id,
        "road_name": road.name,
        "road_status": road.status,
        "connected_settlements": [location.name for location in _get_endpoints(road)],
        "people_sources": [{"id": key, "name": name} for key, name in sources.items()],
        "observations": [o.model_dump() for o in observations],
        "decisions_memories": [m.model_dump() for m in list_memories(road_id=road_id)],
        "project_missions": [{"id": m[0], "priority_score": m[1], "reason": m[2]} for m in missions],
    }


def _get_road(road_id: str) -> Road:
    roads = _load_roads("MATCH (r:RoadSegment {id: $id}) ", {"id": road_id})
    if not roads:
        raise NotFoundError(f"Road '{road_id}' not found")
    return roads[0]


def _get_endpoints(road: Road) -> list[Location]:
    rows = run_query("MATCH (l:Location) WHERE l.id IN $ids RETURN l", {"ids": [road.u, road.v]})
    by_id = {node.properties["id"]: Location(**node.properties) for (node,) in rows}
    return [by_id[key] for key in (road.u, road.v) if key in by_id]


def _get_observations(road_id: str) -> list[Observation]:
    rows = run_query(
        "MATCH (:RoadSegment {id: $id})-[:HAS_OBSERVATION]->(o:Observation)-[:FROM_SOURCE]->(s:Source) "
        "RETURN o, s.id, s.name ORDER BY o.timestamp DESC",
        {"id": road_id},
    )
    return [Observation(**o.properties, source_id=source_id, source_name=name) for o, source_id, name in rows]


def wipe_graph() -> int:
    """Deletes every node and returns how many there were."""
    count: int = run_query("MATCH (n) RETURN count(n)")[0][0]
    run_query("MATCH (n) DETACH DELETE n")
    return count
