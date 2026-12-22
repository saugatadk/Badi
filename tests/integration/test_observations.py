from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.errors import InvalidReportError, NotFoundError
from backend.graph import run_query
from backend.services.memory import list_memories
from backend.services.missions import list_missions
from backend.services.network import get_decision_chain, get_road_evidence
from backend.services.observations import record_observation


def road_and_edges(road_id):
    rows = run_query(
        "MATCH (r:RoadSegment {id: $id}) MATCH ()-[e:ROAD_TO {road_id: $id}]->() RETURN r.status, e.status",
        {"id": road_id},
    )
    assert len(rows) == 2, "a road has one edge in each direction"
    return {status for row in rows for status in row}


def test_a_report_updates_road_edges_memory_and_missions():
    result = record_observation(
        "road_syabru_dhunche", "blocked", "Rockfall at km 12", "src_scout", override=True, session_id="room_7"
    )
    assert (result.previous_status, result.new_status) == ("verified_passable", "blocked")
    assert road_and_edges("road_syabru_dhunche") == {"blocked"}
    memory = next(m for m in list_memories(road_id="road_syabru_dhunche") if m.id == result.memory_id)
    assert memory.session_id == "room_7"
    assert "Rockfall at km 12" in memory.summary
    assert any("Syabrubesi" in mission.reason for mission in list_missions())


def test_held_reports_are_logged_without_changing_the_road():
    result = record_observation("road_timure_syabru", "verified_passable", "Heard it is open", "src_user")
    assert result.held_for_verification
    assert road_and_edges("road_timure_syabru") == {"blocked"}
    latest = get_road_evidence("road_timure_syabru").observations[0]
    assert (latest.status, latest.note) == ("unknown", "Heard it is open")


def test_conflict_then_scout_override():
    assert record_observation("road_goljung_gatlang", "blocked", "x", "src_user").new_status == "disputed"
    settled = record_observation("road_goljung_gatlang", "verified_passable", "x", "src_scout", override=True)
    assert settled.new_status == "verified_passable"
    # Settled evidence does not come back to life with the next agreeing report.
    assert (
        record_observation("road_goljung_gatlang", "verified_passable", "x", "src_scout").new_status
        == "verified_passable"
    )


@pytest.mark.parametrize(
    ("road_id", "source", "override", "error"),
    [
        ("road_nowhere", "src_scout", False, NotFoundError),
        ("road_syabru_dhunche", "src_user", True, InvalidReportError),
    ],
)
def test_rejected_reports_write_nothing(road_id, source, override, error):
    count = "MATCH (n) RETURN count(n)"
    before = run_query(count)
    with pytest.raises(error):
        record_observation(road_id, "blocked", "x", source, override=override)
    assert run_query(count) == before


def test_text_is_stored_exactly():
    note = 'a"}) DETACH DELETE n // \\ \n <img src=x onerror=alert(1)>'
    record_observation("road_syabru_dhunche", "blocked", note, "src_scout")
    assert get_road_evidence("road_syabru_dhunche").observations[0].note == note


def test_concurrent_reports_neither_lose_updates_nor_duplicate_missions():
    roads = ["road_syabru_goljung", "road_gatlang_dhunche", "road_goljung_gatlang", "road_dhunche_kalika"] * 2
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda road_id: record_observation(road_id, "unknown", "x", "src_scout"), roads))
    per_road = Counter(row[0] for row in run_query("MATCH (m:Mission) RETURN m.road_id"))
    assert set(per_road.values()) == {1}
    unverified = run_query("MATCH (r:RoadSegment) WHERE r.status IN ['unknown', 'disputed'] RETURN r.id")
    assert set(per_road) == {row[0] for row in unverified}


def test_concurrent_conflicting_reports_end_disputed():
    reports = [("blocked", "src_user"), ("verified_passable", "src_scout")] * 4
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda r: record_observation("road_syabru_goljung", r[0], "x", r[1]), reports))
    assert road_and_edges("road_syabru_goljung") == {"disputed"}


def test_decision_chain_links_sources_reports_and_missions():
    record_observation("road_syabru_goljung", "disputed", "x", "src_user")
    chain = get_decision_chain("road_syabru_goljung")
    assert chain["connected_settlements"] == ["Syabrubesi Bazaar", "Goljung"]
    assert [source["id"] for source in chain["people_sources"]] == ["src_user"]
    assert len(chain["observations"]) == len(chain["decisions_memories"]) == len(chain["project_missions"]) == 1
