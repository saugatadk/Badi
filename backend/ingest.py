"""Loads a road network into FalkorDB.

A dataset is normalised, validated, and written to a separate staging graph. The live
graph is replaced in one step only after all of that has succeeded, so a bad file can
never destroy existing data.
"""

import json
import logging
import re
from contextlib import suppress
from pathlib import Path
from typing import Any

import redis.exceptions
from pydantic import ValidationError

from backend import config
from backend.errors import InvalidDatasetError
from backend.graph import get_client, run_query, use_graph
from backend.models import Dataset, RoadRecord, RoadStatus
from backend.services.clock import new_id, utc_now
from backend.services.memory import record_memory
from backend.services.missions import recompute_missions
from backend.services.observations import SOURCE_NAMES, VERIFYING_SOURCES

logger = logging.getLogger(__name__)

FACILITY_TYPES = frozenset({"hospital", "clinic", "health_post", "facility_hub"})
FACILITY_NAME = re.compile(r"\b(hospital|clinic|health post|medical)\b", re.IGNORECASE)
MAX_REPORTED_PROBLEMS = 5


def import_file(path: Path | None = None) -> dict[str, int]:
    """Replaces the graph with a dataset file, by default the bundled Trishuli network."""
    path = path or config.DATASET_FILE
    with open(path, encoding="utf-8") as handle:
        return import_dataset(json.load(handle), label=path.name)


def import_dataset(raw: Any, label: str = "uploaded JSON") -> dict[str, int]:
    """Validates ``raw`` and replaces the graph with it. Returns the imported counts."""
    dataset = parse_dataset(raw)
    staging = f"{config.FALKORDB_GRAPH}__{new_id('staging')}"
    connection = get_client().connection
    try:
        with use_graph(staging):
            _write_dataset(dataset)
            counts = {
                "sources": len(dataset.sources),
                "locations": len(dataset.locations),
                "facilities": len(dataset.facilities),
                "road_segments": len(dataset.road_segments),
                "bridges": run_query("MATCH (b:Bridge) RETURN count(b)")[0][0],
            }
            record_memory(
                "operator_import",
                "Field Coordinator",
                "GRAPH_IMPORT",
                f"Imported road network from {label}: {counts['locations']} locations, "
                f"{counts['road_segments']} roads, {counts['bridges']} bridges.",
            )
            counts["active_missions"] = len(recompute_missions())
        connection.rename(staging, config.FALKORDB_GRAPH)
    finally:
        # A no-op after a successful rename. If the database went away, keep the original error.
        with suppress(redis.exceptions.RedisError):
            connection.delete(staging)
    logger.info("Imported %s: %s", label, counts)
    return counts


def parse_dataset(raw: Any) -> Dataset:
    """Turns any supported JSON shape into a validated Dataset, without touching the database."""
    try:
        return Dataset.model_validate(normalize(raw))
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(part) for part in error['loc']) or 'dataset'}: {error['msg']}" for error in exc.errors()
        ]
        shown = "; ".join(problems[:MAX_REPORTED_PROBLEMS])
        extra = len(problems) - MAX_REPORTED_PROBLEMS
        raise InvalidDatasetError(shown + (f"; and {extra} more" if extra > 0 else "")) from exc


# Normalisation: accept Badi's own format, node-link graphs, and GeoJSON


def normalize(raw: Any) -> dict[str, Any]:
    """Maps the supported input shapes onto Badi's field names. Values are validated later."""
    if isinstance(raw, list):
        raw = {"nodes": raw}
    if not isinstance(raw, dict):
        raise InvalidDatasetError("Expected a JSON object with locations and roads")

    points, lines = _split_geojson(raw.get("features"))
    nodes = _first(raw, "locations", "nodes", "vertices", "settlements", "points") or []
    edges = _first(raw, "road_segments", "roads", "edges", "links", "lines", "connections") or []

    locations = [_normalize_location(entry) for entry in [*points, *_dicts(nodes)]]
    roads = [_normalize_road(entry) for entry in [*lines, *_dicts(edges)]]
    _add_line_endpoints(locations, roads)

    facilities = raw.get("facilities") or _infer_facilities(locations)
    return {
        "sources": _with_known_sources(_dicts(raw.get("sources")), roads),
        "locations": locations,
        "facilities": facilities,
        "road_segments": roads,
        "bridges": raw.get("bridges") or [],
        "building_damage_summary": raw.get("building_damage_summary"),
    }


def _first(entry: dict[str, Any], *keys: str) -> Any:
    """Returns the first value that is present. Zero and False count as present."""
    return next((entry[key] for key in keys if entry.get(key) not in (None, "")), None)


def _dicts(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise InvalidDatasetError("Locations, roads and sources must be lists of objects")
    return value


def _without_none(entry: dict[str, Any]) -> dict[str, Any]:
    """Drops missing fields so that model defaults apply."""
    return {key: value for key, value in entry.items() if value is not None}


def _split_geojson(features: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    points, lines = [], []
    for feature in _dicts(features):
        geometry = feature.get("geometry") or {}
        entry = {**(feature.get("properties") or {}), "coordinates": geometry.get("coordinates")}
        if geometry.get("type") == "Point":
            points.append(entry)
        elif geometry.get("type") == "LineString":
            lines.append(entry)
        elif geometry.get("type") == "MultiLineString":
            parts = entry["coordinates"] or [[]]
            lines.append({**entry, "coordinates": [point for part in parts for point in part]})
    return points, lines


def _normalize_location(entry: dict[str, Any]) -> dict[str, Any]:
    name = _first(entry, "name", "label", "title")
    location_id = _first(entry, "id", "_id", "node_id", "key") or name
    lat, lon = _first(entry, "lat", "latitude", "y"), _first(entry, "lon", "lng", "longitude", "x")
    coordinates = entry.get("coordinates")
    if isinstance(coordinates, list) and len(coordinates) >= 2:
        lon, lat = coordinates[0], coordinates[1]
    return _without_none(
        {
            "id": _as_text(location_id),
            "name": _as_text(name or location_id),
            "type": _first(entry, "type", "category", "role"),
            "district": _first(entry, "district", "adm2_name", "admin", "region", "municipality"),
            "lat": lat,
            "lon": lon,
            # Population is deliberately not used here: it is not a household count.
            "households": _first(entry, "households", "household_count"),
        }
    )


def _normalize_road(entry: dict[str, Any]) -> dict[str, Any]:
    u = _as_text(_first(entry, "u", "source", "from", "start", "from_id", "node1"))
    v = _as_text(_first(entry, "v", "target", "to", "end", "to_id", "node2"))
    road_id = _as_text(_first(entry, "id", "road_id", "edge_id")) or f"road_{u}_{v}"
    return _without_none(
        {
            "id": road_id,
            "name": _first(entry, "name", "label", "title") or road_id,
            "u": u,
            "v": v,
            "length_km": _first(entry, "length_km", "length", "distance", "weight"),
            "is_bridge": entry.get("is_bridge"),
            "status": entry.get("status"),
            "coordinates": _first(entry, "coordinates", "coords"),
            "bridges": entry.get("bridges"),
            "initial_observation": entry.get("initial_observation") or None,
        }
    )


def _as_text(value: Any) -> str | None:
    return None if value is None else str(value)


def _add_line_endpoints(locations: list[dict[str, Any]], roads: list[dict[str, Any]]) -> None:
    """Gives a drawn road its missing end points, as junctions at the ends of its line."""
    known = {location.get("id") for location in locations}
    for road in roads:
        line = road.get("coordinates")
        if not isinstance(line, list) or len(line) < 2:
            continue
        for end, point in (("u", line[0]), ("v", line[-1])):
            end_id = road.setdefault(end, f"{road['id']}_{end}")
            if end_id not in known:
                known.add(end_id)
                locations.append({"id": end_id, "name": end_id, "type": "junction", "lon": point[0], "lat": point[1]})


def _infer_facilities(locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Uses locations that are described as medical. If there are none, there are no facilities."""
    return [
        {"id": f"fac_{location['id']}", "name": location["name"], "location_id": location["id"]}
        for location in locations
        if str(location.get("type", "")).lower() in FACILITY_TYPES or FACILITY_NAME.search(str(location.get("name")))
    ]


def _with_known_sources(sources: list[dict[str, Any]], roads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = dict(SOURCE_NAMES)
    for road in roads:
        source_id = (road.get("initial_observation") or {}).get("source_id")
        if source_id:
            names.setdefault(source_id, source_id)
    declared = {source.get("id") for source in sources}
    return sources + [{"id": key, "name": name} for key, name in names.items() if key not in declared]


# Writing


def initial_status(road: RoadRecord) -> RoadStatus:
    """A road starts as passable only if a source that inspects roads physically said so."""
    observation = road.initial_observation
    status = (observation and observation.status) or road.status
    if status == "verified_passable" and (observation is None or observation.source_id not in VERIFYING_SOURCES):
        return "unknown"
    return status


def _distinct_bridges(dataset: Dataset) -> list[dict[str, Any]]:
    """Lists each named bridge once, with an id no other bridge has.

    A bridge may appear on its own and on several roads. The standalone survey entry wins.
    Ids are checked because the bundled survey reuses some of them for different bridges.
    """
    bridges: dict[str, dict[str, Any]] = {}
    used_ids: set[str] = set()
    for bridge in [*dataset.bridges, *(b for road in dataset.road_segments for b in road.bridges)]:
        if bridge.name in bridges:
            continue
        bridge_id = bridge.id if bridge.id and bridge.id not in used_ids else new_id("bridge")
        used_ids.add(bridge_id)
        bridges[bridge.name] = {**bridge.model_dump(), "id": bridge_id}
    return list(bridges.values())


def _write_dataset(dataset: Dataset) -> None:
    timestamp = utc_now()
    _write_all("CREATE (:Source {id: x.id, name: x.name, url: x.url, license: x.license})", dataset.sources)
    _write_all(
        "CREATE (:Location {id: x.id, name: x.name, type: x.type, district: x.district, "
        "  lat: x.lat, lon: x.lon, households: x.households})",
        dataset.locations,
    )
    _write_all(
        "MATCH (l:Location {id: x.location_id}) "
        "CREATE (:Facility {id: x.id, name: x.name, location_id: x.location_id, type: x.type, "
        "  importance_weight: x.importance_weight})-[:AT_LOCATION]->(l)",
        dataset.facilities,
    )
    _write_all(
        "CREATE (:Bridge {id: x.id, name: x.name, status: x.status, location: x.location, "
        "  district: x.district, lat: x.lat, lon: x.lon})",
        _distinct_bridges(dataset),
    )

    locations = {location.id: location for location in dataset.locations}
    roads, observations = [], []
    for road in dataset.road_segments:
        status = initial_status(road)
        ends = [[locations[end].lon, locations[end].lat] for end in (road.u, road.v)]
        roads.append(
            {
                **road.model_dump(include={"id", "name", "u", "v", "length_km", "is_bridge"}),
                "status": status,
                "coordinates_json": json.dumps(road.coordinates if len(road.coordinates) > 1 else ends),
                "bridges": [bridge.name for bridge in road.bridges],
            }
        )
        if road.initial_observation:
            observations.append(
                {
                    "id": f"obs_init_{road.id}",
                    "road_id": road.id,
                    "source_id": road.initial_observation.source_id,
                    "status": status,
                    "note": road.initial_observation.note,
                    "timestamp": road.initial_observation.timestamp or timestamp,
                }
            )

    # Each road is a node, for evidence, and a pair of edges, for path finding.
    _write_all(
        "MATCH (u:Location {id: x.u}) MATCH (v:Location {id: x.v}) "
        "CREATE (r:RoadSegment {id: x.id, name: x.name, u: x.u, v: x.v, length_km: x.length_km, "
        "  is_bridge: x.is_bridge, status: x.status, coordinates_json: x.coordinates_json}) "
        "CREATE (r)-[:CONNECTS]->(u) CREATE (r)-[:CONNECTS]->(v) "
        "CREATE (u)-[:ROAD_TO {road_id: x.id, road_name: x.name, status: x.status, "
        "  length_km: x.length_km, is_bridge: x.is_bridge}]->(v) "
        "CREATE (v)-[:ROAD_TO {road_id: x.id, road_name: x.name, status: x.status, "
        "  length_km: x.length_km, is_bridge: x.is_bridge}]->(u)",
        roads,
    )
    _write_all(
        "MATCH (r:RoadSegment {id: x.id}) UNWIND x.bridges AS name MATCH (b:Bridge {name: name}) "
        "MERGE (r)-[:INCLUDES_BRIDGE]->(b)",
        [{"id": road["id"], "bridges": road["bridges"]} for road in roads if road["bridges"]],
    )
    _write_all(
        "MATCH (r:RoadSegment {id: x.road_id}) MATCH (s:Source {id: x.source_id}) "
        "CREATE (o:Observation {id: x.id, road_id: x.road_id, status: x.status, note: x.note, "
        "  timestamp: x.timestamp, is_simulated: false}) "
        "CREATE (r)-[:HAS_OBSERVATION]->(o) CREATE (o)-[:FROM_SOURCE]->(s)",
        observations,
    )
    if dataset.building_damage_summary:
        run_query(
            "CREATE (:BuildingSurvey {summary_json: $summary})",
            {"summary": json.dumps(dataset.building_damage_summary)},
        )


def _write_all(statement: str, records: list[Any]) -> None:
    if records:
        rows = [record if isinstance(record, dict) else record.model_dump() for record in records]
        run_query(f"UNWIND $rows AS x {statement}", {"rows": rows})
