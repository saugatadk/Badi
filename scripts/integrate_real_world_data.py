"""Rebuilds the bridge lists and road geometry in the bundled dataset.

Bridges come from the HOT survey in data/sources. Geometry comes from the public OSRM
service, or from surveyed waypoints for the mountain roads that OSRM does not cover.

Run with: python -m scripts.integrate_real_world_data
"""

import json
import logging
import time
import urllib.error
import urllib.request
from itertools import pairwise
from pathlib import Path
from typing import Any

from backend import config

logger = logging.getLogger(__name__)

BRIDGE_FILE = config.BASE_DIR / "data" / "sources" / "hot_flood_npl" / "hot_flood_npl_bridge_damage.geojson"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
OSRM_PAUSE_SECONDS = 0.3
MIN_ROUTE_POINTS = 5

Point = list[float]

ROAD_BRIDGES: dict[str, list[str]] = {
    "road_timure_syabru": [
        "Timure Bridge 1",
        "Timure Bridge 2",
        "Ghatte Khola",
        "Bhotekoshi Bridge at Chilime",
        "Chilime Bridge, Chilime Khola",
        "Hydropower Bailey Bridge at Bhotekoshi, Syaphrubeshi",
        "Syafrubesi Bridge",
    ],
    "road_timure_briddhim": [
        "Ghatte Khola",
    ],
    "road_briddhim_syabru": [
        "Hydropower Bailey Bridge at Bhotekoshi, Syaphrubeshi",
    ],
    "road_syabru_dhunche": [
        "Sano bharkhu",
        "Trisuli Khola Bridge",
    ],
    "road_syabru_mailung": [
        "Trisuli 216 Audit 1 Bailey Bridge",
        "Haku1 Bailey Bridge at Hydropower, Trishuli",
        "Haku khola",
        "Bimali Khola",
        "Haku2 Bailey Bridge at Hydropower, Trishuli",
        "Thade Khola",
        "Thado Khola (Crossing 0+750",
        "Crossing 0+700",
        "Upper Trishuli Hydrower Bailey Bridge",
        "Mailung Bailey Bridge at Mailung Bazaar",
    ],
    "road_syabru_goljung": [
        "Chilime Bridge, Chilime Khola",
    ],
    "road_goljung_gatlang": [],
    "road_gatlang_dhunche": [
        "Trisuli 216 Audit 1 Bailey Bridge",
    ],
    "road_dhunche_kalika": [],
    "road_kalika_betrawati": [
        "Sukaure Khola",
    ],
    "road_mailung_betrawati": [
        "Trishuli Bridge Mailung Chipleti",
        "Trishuli 3A Dam-3",
        "Trishuli 3A Dam-2",
        "Bahubali Jharana Pul",
        "Sukaure Khola",
        "Naya Pul Trishuli, Khalte CH 37+810",
        "Betrawati Old Bridge",
        "Betrawati New Bridge",
    ],
    "road_gatlang_kispang": [],
    "road_kispang_betrawati": [
        "Trisuli River Bridge Tupche",
    ],
    "road_betrawati_bidur": [
        "Trisuli River Bridge Tupche",
        "Dhobi Khola",
        "Gundre Khola",
        "Bire Khola",
        "Gerkhu khola",
        "Trisuli River Bridge ,Trisuli Bazzar(Old)",
        "Trisuli River Bridge ,Trisuli Bazzar(New)",
        "Trisuli River Bridge ,Simchaur",
    ],
    "road_devighat_bidur": [
        "Suspension Bridge at Devighat near Jalshrot tatha Sinchai Division",
        "Trisuli River Bridge, Near Devighat, Midhill Highway",
        "Tandi Khola Bridge, Devighat (Old)",
        "Tandi Khola Bridge, Devighat (New)",
        "Trisuli River Bridge,Khadgabhanjyang Srikhali Sadak",
    ],
}

# Surveyed waypoints for mountain corridors, as [longitude, latitude].
CORRIDOR_WAYPOINTS: dict[str, list[Point]] = {
    "road_timure_syabru": [
        [85.3667, 28.2528],
        [85.358278, 28.239978],
        [85.361803, 28.226711],
        [85.3550, 28.2050],
        [85.343281, 28.182803],
        [85.342219, 28.181653],
        [85.339928, 28.164386],
        [85.332492, 28.157478],
        [85.3427, 28.1646],
    ],
    "road_timure_briddhim": [
        [85.3667, 28.2528],
        [85.361803, 28.226711],
        [85.3610, 28.2140],
        [85.3577, 28.2007],
    ],
    "road_briddhim_syabru": [
        [85.3577, 28.2007],
        [85.3520, 28.1880],
        [85.3460, 28.1750],
        [85.3427, 28.1646],
    ],
    "road_syabru_mailung": [
        [85.3427, 28.1646],
        [85.332492, 28.157478],
        [85.318714, 28.145564],
        [85.299472, 28.127264],
        [85.288422, 28.120283],
        [85.281031, 28.112953],
        [85.278964, 28.110156],
        [85.277147, 28.108542],
        [85.275139, 28.108367],
        [85.251936, 28.091556],
        [85.225556, 28.082778],
        [85.222594, 28.081897],
        [85.212844, 28.075978],
        [85.207533, 28.071894],
        [85.2070, 28.0718],
    ],
    "road_syabru_goljung": [
        [85.3427, 28.1646],
        [85.3350, 28.1680],
        [85.3250, 28.1720],
        [85.3159, 28.1700],
    ],
    "road_mailung_betrawati": [
        [85.2070, 28.0718],
        [85.205833, 28.065278],
        [85.206325, 28.062578],
        [85.206686, 28.062053],
        [85.192778, 28.038056],
        [85.179778, 28.014339],
        [85.184889, 27.995342],
        [85.185811, 27.974339],
        [85.1860, 27.9731],
    ],
    "road_gatlang_kispang": [
        [85.2684, 28.1628],
        [85.2400, 28.1300],
        [85.2000, 28.1000],
        [85.1500, 28.0650],
        [85.1034, 28.0354],
    ],
    "road_kispang_betrawati": [
        [85.1034, 28.0354],
        [85.1300, 28.0100],
        [85.1550, 27.9900],
        [85.1728, 27.9638],
        [85.1860, 27.9731],
    ],
}

OSRM_ROADS = {
    "road_syabru_dhunche",
    "road_dhunche_kalika",
    "road_kalika_betrawati",
    "road_betrawati_bidur",
    "road_devighat_bidur",
    "road_goljung_gatlang",
    "road_gatlang_dhunche",
}


def interpolate(waypoints: list[Point], steps: int = 12) -> list[Point]:
    """Adds evenly spaced points between waypoints."""
    path = [
        [round(x1 + step / steps * (x2 - x1), 6), round(y1 + step / steps * (y2 - y1), 6)]
        for (x1, y1), (x2, y2) in pairwise(waypoints)
        for step in range(steps)
    ]
    return [*path, [round(value, 6) for value in waypoints[-1]]]


def fetch_osrm_route(start: Point, end: Point) -> list[Point] | None:
    """Returns the driving route, or None if OSRM is unavailable or knows no route."""
    url = f"{OSRM_URL}/{start[0]},{start[1]};{end[0]},{end[1]}?overview=full&geometries=geojson"
    request = urllib.request.Request(url, headers={"User-Agent": "BadiNepalDisasterApp/1.0"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            routes = json.load(response).get("routes")
        coordinates: list[Point] | None = routes[0]["geometry"]["coordinates"] if routes else None
        return coordinates
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
        logger.warning("OSRM is unavailable, using waypoints instead: %s", exc)
        return None


def road_geometry(road_id: str, start: Point, end: Point) -> list[Point]:
    route = None
    if road_id in OSRM_ROADS:
        route = fetch_osrm_route(start, end)
        time.sleep(OSRM_PAUSE_SECONDS)
    if not route or len(route) < MIN_ROUTE_POINTS:
        route = interpolate(CORRIDOR_WAYPOINTS.get(road_id, [start, end]))
    return [start, *route[1:-1], end]


def load_bridges(path: Path) -> dict[str, dict[str, Any]]:
    collection = json.loads(path.read_text(encoding="utf-8"))
    bridges = {}
    for feature in collection["features"]:
        properties = feature["properties"]
        longitude, latitude = feature["geometry"]["coordinates"]
        bridges[properties["name"]] = {
            "name": properties["name"],
            "status": properties.get("status", "Unknown"),
            "location": properties.get("location", ""),
            "district": properties.get("adm2_name", ""),
            "lon": longitude,
            "lat": latitude,
        }
    return bridges


def enrich(network: dict[str, Any], bridges: dict[str, dict[str, Any]]) -> None:
    """Fills in the bridges and geometry of every road, in place."""
    points = {location["id"]: [location["lon"], location["lat"]] for location in network["locations"]}
    for road in network["road_segments"]:
        names = ROAD_BRIDGES.get(road["id"], [])
        for name in names:
            if name not in bridges:
                logger.warning("Bridge '%s' on %s is not in the survey", name, road["id"])
        road["bridges"] = [bridges[name] for name in names if name in bridges]
        road["bridge_count"] = len(road["bridges"])
        road["coordinates"] = road_geometry(road["id"], points[road["u"]], points[road["v"]])
        logger.info("%s: %d bridges, %d points", road["id"], road["bridge_count"], len(road["coordinates"]))


def main(dataset_file: Path = config.DATASET_FILE, bridge_file: Path = BRIDGE_FILE) -> None:
    network = json.loads(dataset_file.read_text(encoding="utf-8"))
    enrich(network, load_bridges(bridge_file))
    dataset_file.write_text(json.dumps(network, indent=2), encoding="utf-8")
    logger.info("Updated %s", dataset_file)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
