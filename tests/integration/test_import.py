import pytest

from backend import config
from backend.errors import InvalidDatasetError
from backend.graph import get_client, run_query
from backend.ingest import import_dataset, import_file

SMALL = {
    "locations": [
        {"id": "loc_alpha", "name": "Alpha Outpost", "lat": 28.1, "lon": 85.3, "households": 120},
        {"id": "loc_beta", "name": "Beta Hub", "type": "facility_hub", "lat": 28.2, "lon": 85.4},
    ],
    "road_segments": [
        {
            "id": "road_ab",
            "name": "Alpha–Beta",
            "u": "loc_alpha",
            "v": "loc_beta",
            "length_km": 5.2,
            "status": "verified_passable",
        }
    ],
}


def snapshot():
    return sorted(run_query("MATCH (n) RETURN labels(n)[0], count(n)"))


def staging_graphs():
    return [name for name in get_client().list_graphs() if name.startswith(config.FALKORDB_GRAPH + "__")]


def test_import_replaces_the_graph():
    counts = import_dataset(SMALL)
    assert (counts["locations"], counts["road_segments"], counts["facilities"]) == (2, 1, 1)
    assert run_query("MATCH (r:RoadSegment) RETURN r.id, r.status") == [["road_ab", "unknown"]]
    assert staging_graphs() == []


def test_seed_loads_the_full_bridge_survey():
    assert run_query("MATCH (b:Bridge) RETURN count(DISTINCT b.id)") == [[58]]
    assert dict(run_query("MATCH (b:Bridge) RETURN b.status, count(b)")) == {
        "Washed out": 39,
        "Damaged": 4,
        "Intact": 15,
    }
    assert run_query("MATCH (:RoadSegment)-[i:INCLUDES_BRIDGE]->(b:Bridge) RETURN count(DISTINCT b)") == [[40]]


@pytest.mark.parametrize("raw", [[], "hello", {}, {"locations": [{"id": "a"}]}])
def test_invalid_import_keeps_the_existing_graph(raw):
    before = snapshot()
    with pytest.raises(InvalidDatasetError):
        import_dataset(raw)
    assert snapshot() == before


def test_failure_while_loading_keeps_the_existing_graph(monkeypatch):
    before = snapshot()

    def fail():
        raise RuntimeError("database error")

    monkeypatch.setattr("backend.ingest.recompute_missions", fail)
    with pytest.raises(RuntimeError):
        import_dataset(SMALL)
    assert snapshot() == before
    assert staging_graphs() == []


def test_seeding_twice_gives_the_same_graph():
    first = snapshot()
    import_file()
    assert snapshot() == first
