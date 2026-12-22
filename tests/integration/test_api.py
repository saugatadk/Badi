import pytest

from backend import graph
from backend.errors import GraphUnavailableError
from backend.graph import run_query

READS = [
    "/api/health",
    "/api/network",
    "/api/bridges",
    "/api/missions",
    "/api/roads/road_syabru_dhunche",
    "/api/roads/road_syabru_dhunche/decision-chain",
    "/api/settlements/loc_syabrubesi/access",
    "/api/memory",
]


@pytest.mark.parametrize("path", READS)
def test_reading_is_open(anonymous, path):
    assert anonymous.get(path).status_code == 200


@pytest.mark.parametrize("path", READS)
def test_database_outage_returns_503_without_leaking_details(anonymous, monkeypatch, path):
    def offline():
        raise GraphUnavailableError

    monkeypatch.setattr(graph, "get_client", offline)
    response = anonymous.get(path)
    assert response.status_code == 503
    assert response.json() == {"detail": "FalkorDB is unreachable. The graph database service is required."}


def test_network_totals_match_the_graph(anonymous):
    body = anonymous.get("/api/network").json()
    assert len(body["locations"]) == 12
    assert body["kpis"]["verified_roads"] == sum(r["status"] == "verified_passable" for r in body["road_segments"])
    assert body["kpis"]["active_missions"] == len(anonymous.get("/api/missions").json())
    assert body["bridge_summary"]["Washed out"] == 39
    assert body["building_summary"]["by_status"]["Destroyed"] == 2886


@pytest.mark.parametrize("path", ["/api/roads/nope", "/api/roads/nope/decision-chain", "/api/settlements/nope/access"])
def test_unknown_ids_return_404(anonymous, path):
    assert anonymous.get(path).status_code == 404


@pytest.mark.parametrize("limit", [-1, 0, 201, "x"])
def test_memory_limit_is_validated(anonymous, limit):
    assert anonymous.get(f"/api/memory?limit={limit}").status_code == 422


def test_reported_queries_are_the_ones_that_ran(anonymous):
    body = anonymous.get("/api/settlements/loc_syabrubesi/access").json()
    assert '"loc_syabrubesi"' in body["cypher_executed"]
    assert "ROAD_TO*1..7" in body["cypher_executed"]


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({}, 200),
        ({"road_id": "nope"}, 404),
        ({"reported_status": "open"}, 422),
        ({"note": "  "}, 422),
        ({"note": "x" * 1001}, 422),
        ({"source_id": "Robert'); DROP"}, 422),
        ({"source_id": "src_user", "override": True}, 422),
        ({"session_id": "<script>"}, 422),
    ],
)
def test_observation_validation(operator, changes, status):
    payload = {"road_id": "road_syabru_goljung", "reported_status": "blocked", "note": "x", "source_id": "src_scout"}
    assert operator.post("/api/observations", json={**payload, **changes}).status_code == status


def test_landslide_demo_blocks_the_road_and_reset_restores_it(operator):
    assert operator.post("/api/demo/trigger-landslide").json()["new_status"] == "blocked"
    road = operator.get("/api/roads/road_syabru_dhunche").json()
    assert road["road"]["status"] == "blocked"
    assert road["observations"][0]["is_simulated"] is True
    assert [s["id"] for s in road["affected_settlements"]] == ["loc_syabrubesi"]
    assert operator.post("/api/demo/reset").status_code == 200
    assert operator.get("/api/roads/road_syabru_dhunche").json()["road"]["status"] == "verified_passable"


def test_wipe_then_import(operator):
    assert operator.post("/api/graph/wipe").json()["nodes_deleted"] > 0
    empty = operator.get("/api/network").json()
    assert empty["is_empty"] is True
    assert empty["building_summary"] is None
    assert operator.post("/api/graph/import-json?sample=true").json()["imported_counts"]["bridges"] == 58


@pytest.mark.parametrize(
    ("body", "status"), [(b"", 400), (b"{not json", 400), (b"[]", 422), (b'"hello"', 422), (b" " * 10_485_761, 413)]
)
def test_bad_uploads_leave_the_graph_alone(operator, body, status):
    before = run_query("MATCH (n) RETURN count(n)")
    assert operator.post("/api/graph/import-json", content=body).status_code == status
    assert run_query("MATCH (n) RETURN count(n)") == before
