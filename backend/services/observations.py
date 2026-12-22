"""Recording field reports. This is the only code path that changes a road's status."""

from dataclasses import dataclass

from backend.errors import ConflictError, InvalidReportError, NotFoundError
from backend.graph import run_query
from backend.models import ObservationResponse, RoadStatus
from backend.services.clock import new_id, utc_now
from backend.services.missions import recompute_missions

# Sources that inspect a road physically. Only they can verify a road or settle a dispute.
VERIFYING_SOURCES = frozenset({"src_scout", "src_ndrrma"})

SOURCE_NAMES = {
    "src_scout": "Field Recon Scout Report",
    "src_ndrrma": "NDRRMA Field Bulletin",
    "src_hotosm": "HOTOSM Nepal Flood Mapping",
    "src_operator": "Operator Console Submission",
    "src_user": "Community Field Report",
    "src_mcp_agent": "External MCP Agent",
}

MAX_WRITE_ATTEMPTS = 10


@dataclass(frozen=True)
class Resolution:
    """The outcome of one report: what to store on it, and what the road becomes."""

    recorded_status: RoadStatus
    road_status: RoadStatus
    reason: str
    held: bool = False


def resolve_status(current: RoadStatus, reported: RoadStatus, source_id: str, override: bool = False) -> Resolution:
    """Applies the safety rules to one report.

    The current status already sums up all earlier evidence, so no history is needed.
    """
    can_verify = source_id in VERIFYING_SOURCES
    if override:
        if not can_verify:
            raise InvalidReportError(f"Source '{source_id}' cannot override. Only field scouts and NDRRMA can.")
        return Resolution(reported, reported, "Authoritative ground report overrides earlier evidence")

    if reported == "verified_passable" and not can_verify:
        return Resolution(
            "unknown",
            current,
            f"Passability claim is not ground-verified, so the road stays '{current}' until a scout confirms it",
            held=True,
        )
    if reported == current:
        return Resolution(reported, current, f"Report agrees with the current status '{current}'")
    if "disputed" in (current, reported):
        return Resolution(reported, "disputed", "Road is disputed until an authoritative ground report settles it")
    if {current, reported} == {"blocked", "verified_passable"}:
        return Resolution(reported, "disputed", "Conflicting field reports: disputed pending ground reconnaissance")
    if current == "blocked":
        return Resolution(reported, "blocked", "An inconclusive report cannot reopen a blocked road")
    return Resolution(reported, reported, f"Status updated from '{current}' to '{reported}'")


def record_observation(
    road_id: str,
    reported_status: RoadStatus,
    note: str,
    source_id: str,
    *,
    override: bool = False,
    is_simulated: bool = False,
    session_id: str = "ops_session",
    agent_role: str = "Field Coordinator",
) -> ObservationResponse:
    """Stores a report, updates the road and its edges, logs a memory, and re-ranks missions."""
    observation_id, memory_id, timestamp = new_id("obs"), new_id("mem"), utc_now()

    for _ in range(MAX_WRITE_ATTEMPTS):
        rows = run_query("MATCH (r:RoadSegment {id: $id}) RETURN r.status", {"id": road_id})
        if not rows:
            raise NotFoundError(f"Road '{road_id}' not found. No report was recorded.")
        current: RoadStatus = rows[0][0]
        resolution = resolve_status(current, reported_status, source_id, override)

        # One query, applied only if the status is still what the decision was based on.
        written = run_query(
            "MATCH (r:RoadSegment {id: $road_id}) WHERE r.status = $expected_status "
            "MERGE (s:Source {id: $source_id}) ON CREATE SET s.name = $source_name "
            "CREATE (o:Observation {id: $observation_id, road_id: $road_id, status: $recorded_status, "
            "  reported_status: $reported_status, note: $note, timestamp: $timestamp, is_simulated: $is_simulated}) "
            "CREATE (e:EpisodicMemory {id: $memory_id, session_id: $session_id, agent_role: $agent_role, "
            "  event_type: 'observation_recorded', summary: $summary, road_id: $road_id, timestamp: $timestamp}) "
            "CREATE (r)-[:HAS_OBSERVATION]->(o) CREATE (o)-[:FROM_SOURCE]->(s) CREATE (e)-[:AFFECTED_ROAD]->(r) "
            "SET r.status = $new_status "
            "WITH r MATCH ()-[edge:ROAD_TO {road_id: $road_id}]->() SET edge.status = $new_status "
            "RETURN DISTINCT r.id",
            {
                "road_id": road_id,
                "expected_status": current,
                "new_status": resolution.road_status,
                "recorded_status": resolution.recorded_status,
                "reported_status": reported_status,
                "source_id": source_id,
                "source_name": SOURCE_NAMES.get(source_id, source_id),
                "observation_id": observation_id,
                "memory_id": memory_id,
                "session_id": session_id,
                "agent_role": agent_role,
                "note": note,
                "is_simulated": is_simulated,
                "timestamp": timestamp,
                "summary": (
                    f"{SOURCE_NAMES.get(source_id, source_id)} reported {road_id} as '{reported_status}'. "
                    f"Road status: '{resolution.road_status}'. {resolution.reason}. Note: {note}"
                ),
            },
        )
        if written:
            return ObservationResponse(
                observation_id=observation_id,
                memory_id=memory_id,
                road_id=road_id,
                recorded_status=resolution.recorded_status,
                previous_status=current,
                new_status=resolution.road_status,
                resolution_reason=resolution.reason,
                held_for_verification=resolution.held,
                missions_count=len(recompute_missions()),
                timestamp=timestamp,
            )
    raise ConflictError(f"Road '{road_id}' is being updated by other reports. Try again.")
