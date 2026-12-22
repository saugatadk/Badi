import pytest

from backend.errors import NotFoundError
from backend.graph import run_query
from backend.services.access import assess_road_impact, assess_settlement, assess_settlements, find_routes
from backend.services.observations import record_observation

VALLEY_ROADS = ["road_syabru_dhunche", "road_dhunche_kalika", "road_betrawati_bidur", "road_kalika_betrawati"]


def close(road_id):
    record_observation(road_id, "blocked", "test", "src_scout", override=True)


def test_verified_access_uses_only_verified_roads():
    result = assess_settlement("loc_syabrubesi")
    assert result.access_state == "VERIFIED_ACCESS"
    statuses = dict(run_query("MATCH (r:RoadSegment) RETURN r.id, r.status"))
    for path in result.verified_paths:
        assert {statuses[road_id] for road_id in path.road_ids} == {"verified_passable"}


def test_unverified_routes_need_recon():
    result = assess_settlement("loc_timure")
    assert result.access_state == "NEEDS_RECON"
    assert result.verified_paths == []
    assert all(path.unverified_road_ids for path in result.potential_paths)


def test_paths_are_sorted_by_distance():
    distances = [path.total_km for path in assess_settlement("loc_gatlang").potential_paths]
    assert distances == sorted(distances)


def test_isolated_when_every_route_is_blocked():
    for (road_id,) in run_query("MATCH (r:RoadSegment)-[:CONNECTS]->(:Location {id: 'loc_timure'}) RETURN r.id"):
        close(road_id)
    assert assess_settlement("loc_timure").access_state == "ISOLATED_ON_MAP"


def test_no_mapped_route():
    run_query(
        "CREATE (:Location {id: 'x', name: 'X', type: 'settlement', district: '', lat: 1, lon: 1, households: 5})"
    )
    assert assess_settlement("x").access_state == "NO_MAPPED_ROUTE"


def test_unknown_settlement():
    with pytest.raises(NotFoundError):
        assess_settlement("loc_atlantis")


@pytest.mark.parametrize("road_id", VALLEY_ROADS)
def test_predicted_impact_matches_what_happens_when_the_road_closes(road_id):
    before = {key: value.access_state for key, value in assess_settlements().items()}
    predicted = {s.id: s.access_without_road for s in assess_road_impact(road_id).affected_settlements}
    close(road_id)
    after = {key: value.access_state for key, value in assess_settlements().items()}
    assert predicted == {key: after[key] for key in before if before[key] != after[key]}


def test_impact_is_still_reported_after_the_road_is_blocked():
    before = assess_road_impact("road_syabru_dhunche")
    close("road_syabru_dhunche")
    after = assess_road_impact("road_syabru_dhunche")
    assert after.road_status == "blocked"
    assert after.affected_settlements == before.affected_settlements != []


def test_using_a_road_is_not_the_same_as_depending_on_it():
    impact = assess_road_impact("road_dhunche_kalika")
    assert impact.settlements_using_road > impact.affected_count


def test_routes_prefer_verified_roads():
    result = find_routes("loc_dhunche", "loc_bidur")
    assert result["overall_state"] == "VERIFIED_ACCESS"
    assert result["primary_route"]["location_names"][0] == "Dhunche HQ"
    close("road_dhunche_kalika")
    assert find_routes("loc_dhunche", "loc_bidur")["overall_state"] == "NEEDS_RECON"


def test_no_route_to_a_disconnected_place():
    assert find_routes("loc_dhunche", "loc_atlantis")["overall_state"] == "NO_ROUTE_FOUND"
