"""Model Context Protocol server: exposes the graph tools to external agents over stdio.

Run with: python -m backend.mcp_server
"""

import json
import logging
from typing import Any

from mcp.server.fastmcp import FastMCP

from backend.agent import tools
from backend.errors import NotFoundError
from backend.models import RoadStatus
from backend.services.observations import record_observation
from backend.services.resolver import Catalog

server = FastMCP(
    name="badi-falkordb-mcp",
    instructions=(
        "Flood route intelligence for Nepal's Trishuli corridor. Roads marked unknown or disputed are not safe. "
        "Reports filed here are unverified: they cannot mark a road as passable."
    ),
)

PLAYBOOKS: dict[str, dict[str, Any]] = {
    "bridge_washout": {
        "id": "SOP-BRIDGE-WASHOUT",
        "name": "River Crossing Structural Severance Protocol",
        "trigger": "Bridge confirmed washed out or submerged in high-velocity flood",
        "required_role": "Field Coordinator",
        "steps": [
            "1. Report the road as blocked with record_road_observation.",
            "2. Run analyze_road_impact to find settlements whose healthcare access gets worse.",
            "3. Check get_active_recon_missions for the alternate roads scouts should verify first.",
        ],
        "verification_criteria": "A ground scout or NDRRMA must confirm before the road is passable again.",
    },
    "isolated_community": {
        "id": "SOP-ISOLATED-COMMUNITY",
        "name": "Zero-Lifeline Settlement Emergency Triage",
        "trigger": "Settlement classified as ISOLATED_ON_MAP (every mapped route to healthcare is blocked)",
        "required_role": "Route Analyst",
        "steps": [
            "1. Run trace_settlement_access to see any on-site health post.",
            "2. Run inspect_road on the blocked roads around the settlement and check how recent the reports are.",
            "3. Alert relief coordinators with the household count.",
        ],
        "verification_criteria": "Keep monitoring until a verified passable route exists.",
    },
    "conflicting_reports": {
        "id": "SOP-CONTESTED-REPORT",
        "name": "Disputed Corridor Protocol",
        "trigger": "Field reports about one road contradict each other",
        "required_role": "Field Coordinator",
        "steps": [
            "1. Treat the road as unusable while it is disputed.",
            "2. Run explain_decision_chain to see who reported what.",
            "3. Wait for an authoritative report from a field scout or NDRRMA.",
        ],
        "verification_criteria": "Only a ground scout or an NDRRMA override can settle a dispute.",
    },
}


def _to_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


@server.tool()
def find_route_between(origin: str, destination: str) -> str:
    """Finds road routes between two places, separating verified, unverified and blocked ones."""
    return _to_json(tools.find_route_between(origin, destination))


@server.tool()
def trace_settlement_access(settlement: str) -> str:
    """Reports whether a settlement can reach a healthcare facility, and over which roads."""
    return _to_json(tools.trace_settlement_access(settlement))


@server.tool()
def query_bridge_damage() -> str:
    """Counts surveyed bridges by damage status."""
    return _to_json(tools.query_bridge_damage())


@server.tool()
def analyze_road_impact(road: str) -> str:
    """Lists the settlements whose healthcare access gets worse if a road is closed."""
    return _to_json(tools.analyze_road_impact(road))


@server.tool()
def inspect_road(road: str) -> str:
    """Returns a road's status, field reports and dependent settlements."""
    return _to_json(tools.inspect_road(road))


@server.tool()
def explain_decision_chain(road: str) -> str:
    """Traces the sources, reports, decisions and missions connected to a road."""
    return _to_json(tools.explain_decision_chain(road))


@server.tool()
def get_active_recon_missions() -> str:
    """Lists reconnaissance missions, highest priority first."""
    return _to_json(tools.get_active_recon_missions())


@server.tool()
def recall_episodic_memory(limit: int = 10) -> str:
    """Returns the most recent logged events."""
    return _to_json(tools.recall_episodic_memory(limit))


@server.tool()
def record_road_observation(road: str, status: RoadStatus, note: str, reporter: str = "external agent") -> str:
    """Files an unverified road report.

    It can mark a road blocked or disputed. A passability claim is logged, but the road keeps
    its status until a field scout confirms it.
    """
    match = Catalog.load().resolve_road(road)
    if not match.id:
        return _to_json({"status": "unresolved", "candidates": match.candidates})
    try:
        result = record_observation(
            match.id,
            status,
            f"{note[:900]} (reported by {reporter[:80]})",
            "src_mcp_agent",
            session_id="mcp_session",
        )
    except NotFoundError as exc:
        return _to_json({"status": "unresolved", "message": str(exc)})
    return _to_json({"status": "ok", "road_name": match.name, **result.model_dump()})


@server.tool()
def get_procedural_playbook(situation: str) -> str:
    """Returns a response checklist: bridge_washout, isolated_community or conflicting_reports."""
    key = situation.lower().strip().replace(" ", "_")
    if key in PLAYBOOKS:
        return _to_json(PLAYBOOKS[key])
    return _to_json({"status": "not_found", "available": list(PLAYBOOKS)})


if __name__ == "__main__":
    # stdout carries the protocol, so logging must stay on stderr.
    logging.basicConfig(level=logging.INFO)
    server.run(transport="stdio")
