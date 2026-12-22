from backend.models import FacilityPath, SettlementAccess
from backend.services.missions import rank_missions


def settlement(name, *unverified_routes, state="NEEDS_RECON"):
    paths = [
        FacilityPath(
            locations=[],
            location_names=[],
            road_ids=list(roads),
            road_names=[],
            total_km=1,
            facility_id="f",
            facility_name="District Hospital",
            facility_weight=5,
            unverified_road_ids=list(roads),
        )
        for roads in unverified_routes
    ]
    return SettlementAccess(
        settlement_id=name,
        settlement_name=name,
        households=100,
        district="",
        access_state=state,
        access_reason="",
        verified_paths=[],
        potential_paths=paths,
    )


def road(road_id, is_bridge=False, status="unknown"):
    return (road_id, road_id.upper(), is_bridge, status)


def test_road_shared_by_every_route_is_the_sole_lifeline():
    ranked = rank_missions(
        [road("left"), road("right"), road("trunk")], [settlement("A", ["trunk", "left"], ["trunk", "right"])]
    )
    assert ranked[0].road_id == "trunk"
    assert ranked[0].sole_lifeline_count == 1
    assert "Sole remaining lifeline" in ranked[0].reason
    assert {m.road_id: m.sole_lifeline_count for m in ranked[1:]} == {"left": 0, "right": 0}


def test_settlements_with_verified_access_add_no_urgency():
    ranked = rank_missions([road("x")], [settlement("A", ["x"], state="VERIFIED_ACCESS")])
    assert ranked[0].total_dependent_count == 0


def test_bridges_and_disputes_raise_priority():
    ranked = {
        m.road_id: m.priority_score
        for m in rank_missions([road("plain"), road("bridge", True), road("disputed", status="disputed")], [])
    }
    assert ranked["bridge"] == ranked["disputed"] == ranked["plain"] + 15


def test_scores_stay_within_one_hundred():
    ranked = rank_missions([road("x", True, "disputed")], [settlement("A", ["x"])])
    assert ranked[0].priority_score == 100


def test_nothing_to_rank():
    assert rank_missions([], []) == []
