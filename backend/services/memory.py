"""Episodic memory: a persistent log of reports, decisions and agent actions."""

from typing import Any

from backend.graph import run_query
from backend.models import Memory
from backend.services.clock import new_id, utc_now


def record_memory(session_id: str, agent_role: str, event_type: str, summary: str, road_id: str | None = None) -> str:
    """Stores a memory, linking it to a road when one is given, and returns its id."""
    memory_id = new_id("mem")
    run_query(
        "CREATE (e:EpisodicMemory {id: $id, session_id: $session_id, agent_role: $agent_role, "
        "  event_type: $event_type, summary: $summary, road_id: $road_id, timestamp: $timestamp}) "
        "WITH e MATCH (r:RoadSegment {id: $road_id}) CREATE (e)-[:AFFECTED_ROAD]->(r)",
        {
            "id": memory_id,
            "session_id": session_id,
            "agent_role": agent_role,
            "event_type": event_type,
            "summary": summary,
            "road_id": road_id or "",
            "timestamp": utc_now(),
        },
    )
    return memory_id


def list_memories(limit: int = 50, road_id: str | None = None) -> list[Memory]:
    """Returns memories newest first, optionally only those about one road."""
    params: dict[str, Any] = {"limit": limit}
    where = ""
    if road_id:
        where = "WHERE e.road_id = $road_id "
        params["road_id"] = road_id
    rows = run_query(f"MATCH (e:EpisodicMemory) {where}RETURN e ORDER BY e.timestamp DESC LIMIT $limit", params)
    memories = [dict(row[0].properties) for row in rows]
    return [Memory(**{**memory, "road_id": memory.get("road_id") or None}) for memory in memories]
