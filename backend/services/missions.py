"""Ranks unverified roads by how much a scout's visit would help."""

import threading
from collections import defaultdict
from collections.abc import Iterable

from backend.graph import run_query
from backend.models import Mission, SettlementAccess
from backend.services.access import UNVERIFIED_STATUSES, assess_settlements
from backend.services.clock import new_id, utc_now

WEIGHT_SOLE_LIFELINE = 35.0
WEIGHT_DEPENDENTS = 30.0
WEIGHT_FACILITY = 20.0
WEIGHT_BRIDGE_OR_DISPUTED = 15.0
MAX_FACILITY_WEIGHT = 5.0
# Applied to roads that no settlement currently depends on.
DEFAULT_FACILITY_WEIGHT = 3.8

_recompute_lock = threading.Lock()


def recompute_missions() -> list[Mission]:
    """Re-ranks missions from the current graph and stores the result.

    Missions are merged on road id, so concurrent callers cannot create duplicates.
    """
    with _recompute_lock:
        roads = run_query(
            "MATCH (r:RoadSegment) WHERE r.status IN $statuses RETURN r.id, r.name, r.is_bridge, r.status",
            {"statuses": list(UNVERIFIED_STATUSES)},
        )
        missions = rank_missions([(r[0], r[1], bool(r[2]), r[3]) for r in roads], assess_settlements().values())
        run_query(
            "MATCH (m:Mission) WHERE NOT m.road_id IN $road_ids DETACH DELETE m",
            {"road_ids": [mission.road_id for mission in missions]},
        )
        if missions:
            run_query(
                "UNWIND $missions AS x "
                "MATCH (r:RoadSegment {id: x.road_id}) "
                "MERGE (m:Mission {road_id: x.road_id}) "
                "ON CREATE SET m.id = x.id, m.status = x.status "
                "SET m.road_name = x.road_name, m.priority_score = x.priority_score, m.reason = x.reason, "
                "    m.sole_lifeline_count = x.sole_lifeline_count, "
                "    m.total_dependent_count = x.total_dependent_count, m.timestamp = x.timestamp "
                "MERGE (m)-[:INVESTIGATES]->(r)",
                {"missions": [mission.model_dump() for mission in missions]},
            )
        return missions


def rank_missions(roads: list[tuple[str, str, bool, str]], settlements: Iterable[SettlementAccess]) -> list[Mission]:
    """Scores each unverified road, given as (id, name, is_bridge, status), out of 100.

    A road is a sole lifeline for a settlement when every remaining route needs it.
    Settlements that already have a verified route do not add urgency.
    """
    dependents: dict[str, list[SettlementAccess]] = defaultdict(list)
    lifelines: dict[str, list[SettlementAccess]] = defaultdict(list)
    facilities: dict[str, dict[str, float]] = defaultdict(dict)

    for settlement in settlements:
        if settlement.access_state != "NEEDS_RECON":
            continue
        road_sets = [set(path.unverified_road_ids) for path in settlement.potential_paths]
        for path in settlement.potential_paths:
            for road_id in path.unverified_road_ids:
                facilities[road_id][path.facility_name] = path.facility_weight
        for road_id in set.union(*road_sets):
            dependents[road_id].append(settlement)
        for road_id in set.intersection(*road_sets):
            lifelines[road_id].append(settlement)

    most_lifelines = max((len(s) for s in lifelines.values()), default=1)
    most_dependents = max((len(s) for s in dependents.values()), default=1)
    timestamp = utc_now()

    missions = []
    for road_id, name, is_bridge, status in roads:
        reached = facilities.get(road_id, {})
        score = (
            WEIGHT_SOLE_LIFELINE * len(lifelines.get(road_id, [])) / most_lifelines
            + WEIGHT_DEPENDENTS * len(dependents.get(road_id, [])) / most_dependents
            + WEIGHT_FACILITY * max(reached.values(), default=DEFAULT_FACILITY_WEIGHT) / MAX_FACILITY_WEIGHT
            + (WEIGHT_BRIDGE_OR_DISPUTED if is_bridge or status == "disputed" else 0.0)
        )
        missions.append(
            Mission(
                id=new_id("msn"),
                road_id=road_id,
                road_name=name,
                priority_score=round(score, 1),
                reason=_explain(
                    is_bridge, status, lifelines.get(road_id, []), dependents.get(road_id, []), sorted(reached)
                ),
                sole_lifeline_count=len(lifelines.get(road_id, [])),
                total_dependent_count=len(dependents.get(road_id, [])),
                timestamp=timestamp,
            )
        )
    return sorted(missions, key=lambda mission: (-mission.priority_score, mission.road_id))


def _explain(
    is_bridge: bool,
    status: str,
    lifelines: list[SettlementAccess],
    dependents: list[SettlementAccess],
    facilities: list[str],
) -> str:
    targets = ", ".join(facilities[:2])
    if lifelines:
        names = ", ".join(s.settlement_name for s in lifelines[:3])
        households = sum(s.households for s in lifelines)
        reason = (
            f"Cut-edge bottleneck: Sole remaining lifeline for {len(lifelines)} settlement(s) "
            f"({names} - {households} households) to {targets}."
        )
    elif dependents:
        names = ", ".join(s.settlement_name for s in dependents[:3])
        reason = (
            f"Key feeder bypass: Affects alternate transit for {len(dependents)} settlement(s) "
            f"({names}) connecting to {targets}."
        )
    else:
        reason = f"Unverified corridor segment ({status}); no settlement without verified access depends on it."
    if is_bridge:
        reason += " High risk: Flood-prone bridge structure."
    if status == "disputed":
        reason += " High urgency: Conflicting reports require resolution."
    return reason


def list_missions() -> list[Mission]:
    """Returns stored missions, highest priority first."""
    rows = run_query("MATCH (m:Mission) RETURN m ORDER BY m.priority_score DESC, m.road_id ASC")
    return [Mission(**row[0].properties) for row in rows]
