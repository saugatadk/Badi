"""Parsing and validation of imported networks. No database involved."""

import json
import tomllib

import pytest

from backend import __version__, config
from backend.errors import InvalidDatasetError
from backend.ingest import initial_status, parse_dataset

A = {"id": "a", "name": "Alpha", "lat": 28.1, "lon": 85.3}
B = {"id": "b", "name": "Beta Hospital", "lat": 28.2, "lon": 85.4}
ROAD = {"id": "r", "u": "a", "v": "b", "length_km": 5}


def test_bundled_dataset_is_valid():
    dataset = parse_dataset(json.loads(config.DATASET_FILE.read_text(encoding="utf-8")))
    assert (len(dataset.locations), len(dataset.road_segments), len(dataset.bridges)) == (12, 15, 58)


@pytest.mark.parametrize(
    ("raw", "problem"),
    [
        ([], "locations"),
        ({}, "locations"),
        ("hello", "JSON object"),
        (None, "JSON object"),
        ({"locations": "nope"}, "lists of objects"),
        ({"locations": [{"id": "a", "name": "Alpha"}]}, "lat"),
        ({"locations": [{**A, "lat": 912}]}, "lat"),
        ({"locations": [A, A]}, "duplicate location id 'a'"),
        ({"locations": [A], "roads": [ROAD]}, "unknown location 'b'"),
        ({"locations": [A, B], "roads": [{**ROAD, "status": "open"}]}, "status"),
        ({"locations": [A, B], "roads": [{**ROAD, "length_km": 0}]}, "length_km"),
        ({"locations": [A, B], "roads": [{"id": "r", "u": "a", "v": "b"}]}, "length_km"),
        ({"locations": [A], "facilities": [{"id": "f", "name": "F", "location_id": "z"}]}, "unknown location 'z'"),
    ],
)
def test_invalid_datasets_are_rejected_with_a_reason(raw, problem):
    with pytest.raises(InvalidDatasetError, match=problem):
        parse_dataset(raw)


def test_node_link_format():
    dataset = parse_dataset(
        {
            "nodes": [
                {"id": 1, "label": "Base Camp", "latitude": 28.15, "longitude": 85.32, "population": 450},
                {"id": 2, "label": "Forward Hospital", "type": "hospital", "latitude": 28.18, "longitude": 85.35},
            ],
            "links": [{"source": 1, "target": 2, "distance": 4.8}],
        }
    )
    assert [location.id for location in dataset.locations] == ["1", "2"]
    assert dataset.road_segments[0].length_km == 4.8
    assert [facility.location_id for facility in dataset.facilities] == ["2"]
    assert dataset.locations[0].households == 0, "population must not be recorded as households"


def test_geojson_roads_without_named_ends_get_junctions_on_the_line():
    dataset = parse_dataset(
        {
            "type": "FeatureCollection",
            "features": [
                {"properties": {"name": "North"}, "geometry": {"type": "Point", "coordinates": [85.31, 28.14]}},
                {
                    "properties": {"id": "trail", "source": "North", "length_km": 3.2},
                    "geometry": {"type": "LineString", "coordinates": [[85.31, 28.14], [85.33, 28.16]]},
                },
            ],
        }
    )
    junction = dataset.locations[1]
    assert (junction.type, junction.lon, junction.lat) == ("junction", 85.33, 28.16)


def test_no_facility_is_ever_invented():
    dataset = parse_dataset({"locations": [A, {**B, "name": "Raidanda"}], "roads": [ROAD]})
    assert dataset.facilities == []


@pytest.mark.parametrize(
    ("observation", "expected"),
    [
        (None, "unknown"),
        ({"source_id": "src_user"}, "unknown"),
        ({"source_id": "src_scout"}, "verified_passable"),
        ({"source_id": "src_scout", "status": "blocked"}, "blocked"),
    ],
)
def test_imported_roads_are_passable_only_on_ground_evidence(observation, expected):
    road = {**ROAD, "status": "verified_passable", "initial_observation": observation}
    dataset = parse_dataset({"locations": [A, B], "roads": [road]})
    assert initial_status(dataset.road_segments[0]) == expected


def test_package_version_matches_the_project_file():
    project = tomllib.loads((config.BASE_DIR / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__
