"""Rebuilding the bundled dataset, with the OSRM service replaced by a stub."""

import json
import shutil
import urllib.error

import pytest

from backend import config
from backend.ingest import parse_dataset
from scripts import integrate_real_world_data as script


@pytest.fixture
def rebuild(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "OSRM_PAUSE_SECONDS", 0)

    def run(route):
        monkeypatch.setattr(script, "fetch_osrm_route", route)
        copy = tmp_path / "dataset.json"
        shutil.copy(config.DATASET_FILE, copy)
        script.main(copy)
        return json.loads(copy.read_text(encoding="utf-8"))

    return run


def test_rebuilt_dataset_is_valid_and_keeps_its_bridges(rebuild):
    original = json.loads(config.DATASET_FILE.read_text(encoding="utf-8"))
    rebuilt = rebuild(lambda start, end: None)
    parse_dataset(rebuilt)
    names = [[bridge["name"] for bridge in road["bridges"]] for road in original["road_segments"]]
    assert [[bridge["name"] for bridge in road["bridges"]] for road in rebuilt["road_segments"]] == names


def test_routes_are_anchored_to_the_locations_they_join(rebuild):
    rebuilt = rebuild(lambda start, end: [[0, 0]] * 6)
    points = {location["id"]: [location["lon"], location["lat"]] for location in rebuilt["locations"]}
    for road in rebuilt["road_segments"]:
        assert road["coordinates"][0] == points[road["u"]]
        assert road["coordinates"][-1] == points[road["v"]]


def test_osrm_outage_is_not_fatal(monkeypatch):
    def offline(*_args, **_kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(script.urllib.request, "urlopen", offline)
    assert script.fetch_osrm_route([85.3, 28.1], [85.4, 28.2]) is None


def test_interpolation_includes_both_ends():
    assert script.interpolate([[0, 0], [1, 2]], steps=2) == [[0, 0], [0.5, 1], [1, 2]]
