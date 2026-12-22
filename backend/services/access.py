"""Which settlements can reach healthcare, and what closing a road would change.

Unverified never counts as safe: a settlement has VERIFIED_ACCESS only when every
road on some route to a facility is verified passable.
"""

from collections import defaultdict
from typing import Any

from backend.errors import NotFoundError
from backend.graph import run_query
from backend.models import (
    AccessState,
    AffectedSettlement,
    FacilityPath,
    RoadImpact,
    SettlementAccess,
)

UNVERIFIED_STATUSES = ("unknown", "disputed")
MAX_FACILITY_HOPS = 7
MAX_ROUTE_HOPS = 8
MAX_ROUTES = 6

ROUTE_TIER_LABELS = {1: "Verified Passable", 2: "Needs Reconnaissance", 3: "Severed / Blocked"}
ROUTE_TIER_STATES = {1: "VERIFIED_ACCESS", 2: "NEEDS_RECON", 3: "SEVERED"}


def find_open_paths(settlement_ids: list[str], assume_open: str = "") -> dict[str, list[FacilityPath]]:
    """Finds every route to a facility that avoids blocked roads, shortest distance first.

    ``assume_open`` names a road to treat as passable even if it is currently blocked.
    """
    rows = run_query(
        f"MATCH p = (s:Location)-[:ROAD_TO*1..{MAX_FACILITY_HOPS}]->(hub:Location) "
        "WHERE s.id IN $settlement_ids "
        "  AND NONE(rel IN relationships(p) WHERE rel.status = 'blocked' AND rel.road_id <> $assume_open) "
        "  AND ALL(n IN nodes(p) WHERE 1 = size([m IN nodes(p) WHERE m = n])) "
        "MATCH (f:Facility)-[:AT_LOCATION]->(hub) "
        "RETURN s.id, [n IN nodes(p) | n.id], [n IN nodes(p) | n.name], "
        "       [r IN relationships(p) | {id: r.road_id, name: r.road_name, status: r.status, km: r.length_km}], "
        "       f.id, f.name, f.importance_weight",
        {"settlement_ids": settlement_ids, "assume_open": assume_open},
    )
    paths: dict[str, list[FacilityPath]] = defaultdict(list)
    for settlement_id, ids, names, segments, facility_id, facility_name, weight in rows:
        paths[settlement_id].append(
            FacilityPath(
                locations=ids,
                location_names=names,
                road_ids=[s["id"] for s in segments],
                road_names=[s["name"] for s in segments],
                total_km=round(sum(s["km"] for s in segments), 2),
                facility_id=facility_id,
                facility_name=facility_name,
                facility_weight=weight,
                unverified_road_ids=[s["id"] for s in segments if s["status"] in UNVERIFIED_STATUSES],
            )
        )
    for found in paths.values():
        found.sort(key=lambda path: path.total_km)
    return paths


def assess_settlements() -> dict[str, SettlementAccess]:
    """Classifies healthcare access for every settlement."""
    return _assess(run_query(f"MATCH (s:Location {{type: 'settlement'}}) {_LOCATION_COLUMNS}"))


def assess_settlement(location_id: str) -> SettlementAccess:
    """Classifies healthcare access for one location of any type."""
    rows = run_query(f"MATCH (s:Location {{id: $id}}) {_LOCATION_COLUMNS}", {"id": location_id})
    if not rows:
        raise NotFoundError(f"Settlement '{location_id}' not found")
    return _assess(rows)[location_id]


_LOCATION_COLUMNS = "RETURN s.id, s.name, s.households, s.district"


def _assess(rows: list[list[Any]]) -> dict[str, SettlementAccess]:
    if not rows:
        return {}
    open_paths = find_open_paths([row[0] for row in rows])
    cut_off = [row[0] for row in rows if not open_paths.get(row[0])]
    mapped = _with_any_mapped_route(cut_off) if cut_off else set()

    result = {}
    for location_id, name, households, district in rows:
        paths = open_paths.get(location_id, [])
        verified = [path for path in paths if not path.unverified_road_ids]
        potential = [path for path in paths if path.unverified_road_ids]
        state: AccessState
        if verified:
            state = "VERIFIED_ACCESS"
            reason = f"Verified passable route available to {verified[0].facility_name} ({verified[0].total_km} km)"
        elif potential:
            state = "NEEDS_RECON"
            reason = f"No verified paths. {len(potential)} potential route(s) require physical reconnaissance"
        elif location_id in mapped:
            state = "ISOLATED_ON_MAP"
            reason = "Every mapped route to a healthcare facility crosses a road reported blocked"
        else:
            state = "NO_MAPPED_ROUTE"
            reason = f"No mapped route connects {name} to a healthcare facility within {MAX_FACILITY_HOPS} roads"
        result[location_id] = SettlementAccess(
            settlement_id=location_id,
            settlement_name=name,
            households=households,
            district=district,
            access_state=state,
            access_reason=reason,
            verified_paths=verified,
            potential_paths=potential,
        )
    return result


def _with_any_mapped_route(settlement_ids: list[str]) -> set[str]:
    rows = run_query(
        f"MATCH (s:Location)-[:ROAD_TO*1..{MAX_FACILITY_HOPS}]->(:Location)<-[:AT_LOCATION]-(:Facility) "
        "WHERE s.id IN $settlement_ids RETURN DISTINCT s.id",
        {"settlement_ids": settlement_ids},
    )
    return {row[0] for row in rows}


def _state_of(paths: list[FacilityPath]) -> AccessState:
    if not paths:
        return "ISOLATED_ON_MAP"
    return "VERIFIED_ACCESS" if any(not path.unverified_road_ids for path in paths) else "NEEDS_RECON"


def assess_road_impact(road_id: str) -> RoadImpact:
    """Compares healthcare access with the road open and with it closed.

    A settlement is affected only if closing the road worsens its access. Merely having
    some route over the road is reported separately, as ``settlements_using_road``.
    """
    road = run_query("MATCH (r:RoadSegment {id: $id}) RETURN r.name, r.status", {"id": road_id})
    if not road:
        raise NotFoundError(f"Road '{road_id}' not found")
    road_name, road_status = road[0]

    settlements = run_query(f"MATCH (s:Location {{type: 'settlement'}}) {_LOCATION_COLUMNS} ORDER BY s.households DESC")
    paths = find_open_paths([row[0] for row in settlements], assume_open=road_id)

    affected = []
    using = 0
    for settlement_id, name, households, _district in settlements:
        with_road = paths.get(settlement_id, [])
        without_road = [path for path in with_road if road_id not in path.road_ids]
        using += len(without_road) < len(with_road)
        before, after = _state_of(with_road), _state_of(without_road)
        if before != after:
            affected.append(
                AffectedSettlement(
                    id=settlement_id,
                    name=name,
                    households=households,
                    access_with_road=before,
                    access_without_road=after,
                )
            )
    return RoadImpact(
        road_id=road_id,
        road_name=road_name,
        road_status=road_status,
        affected_settlements=affected,
        affected_count=len(affected),
        isolated_count=sum(s.access_without_road == "ISOLATED_ON_MAP" for s in affected),
        total_households_affected=sum(s.households for s in affected),
        settlements_using_road=using,
    )


def find_routes(origin_id: str, destination_id: str) -> dict[str, Any]:
    """Finds routes between two locations: verified first, then unverified, then blocked."""
    rows = run_query(
        f"MATCH p = (a:Location {{id: $origin}})-[:ROAD_TO*1..{MAX_ROUTE_HOPS}]->(b:Location {{id: $destination}}) "
        "WHERE ALL(n IN nodes(p) WHERE 1 = size([m IN nodes(p) WHERE m = n])) "
        "WITH p, reduce(total = 0.0, r IN relationships(p) | total + r.length_km) AS total_km, "
        "     CASE WHEN ALL(r IN relationships(p) WHERE r.status = 'verified_passable') THEN 1 "
        "          WHEN NONE(r IN relationships(p) WHERE r.status = 'blocked') THEN 2 "
        "          ELSE 3 END AS tier "
        "RETURN [n IN nodes(p) | {id: n.id, name: n.name}], "
        "       [r IN relationships(p) | {road_id: r.road_id, name: r.road_name, status: r.status, "
        "                                 length_km: r.length_km, is_bridge: r.is_bridge}], "
        "       total_km, tier "
        f"ORDER BY tier ASC, total_km ASC LIMIT {MAX_ROUTES}",
        {"origin": origin_id, "destination": destination_id},
    )
    unverified = {s["road_id"] for row in rows for s in row[1] if s["status"] in UNVERIFIED_STATUSES}
    missions = _missions_for(sorted(unverified)) if unverified else {}

    routes = [
        {
            "tier_label": ROUTE_TIER_LABELS[tier],
            "locations": locations,
            "location_names": [location["name"] for location in locations],
            "segments": segments,
            "road_ids": [segment["road_id"] for segment in segments],
            "road_names": [segment["name"] for segment in segments],
            "total_km": round(total_km, 2),
            "linked_missions": [missions[s["road_id"]] for s in segments if s["road_id"] in missions],
        }
        for locations, segments, total_km, tier in rows
    ]
    return {
        "overall_state": ROUTE_TIER_STATES[rows[0][3]] if rows else "NO_ROUTE_FOUND",
        "routes_count": len(routes),
        "routes": routes,
        "primary_route": routes[0] if routes else None,
    }


def _missions_for(road_ids: list[str]) -> dict[str, dict[str, Any]]:
    rows = run_query(
        "MATCH (m:Mission) WHERE m.road_id IN $road_ids RETURN m.road_id, m.priority_score, m.reason",
        {"road_ids": road_ids},
    )
    return {row[0]: {"road_id": row[0], "priority_score": row[1], "reason": row[2]} for row in rows}
