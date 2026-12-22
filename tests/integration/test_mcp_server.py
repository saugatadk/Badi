import asyncio
import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from backend import config, mcp_server
from backend.graph import run_query


def call(name, **arguments):
    return json.loads(getattr(mcp_server, name)(**arguments))


def test_agents_cannot_verify_a_road():
    result = call(
        "record_road_observation", road="Syabrubesi to Goljung", status="verified_passable", note="looks fine"
    )
    assert result["new_status"] == "unknown"
    assert result["held_for_verification"] is True


def test_agents_can_report_a_blockage():
    result = call("record_road_observation", road="road_syabru_goljung", status="blocked", note="washed out")
    assert result["new_status"] == "blocked"
    assert run_query("MATCH (e:EpisodicMemory {session_id: 'mcp_session'}) RETURN count(e)") == [[1]]


@pytest.mark.parametrize("name", ["inspect_road", "analyze_road_impact", "explain_decision_chain"])
def test_unknown_roads_are_unresolved(name):
    assert call(name, road="Narnia")["status"] == "unresolved"


def test_playbooks():
    assert call("get_procedural_playbook", situation="bridge washout")["id"] == "SOP-BRIDGE-WASHOUT"
    assert call("get_procedural_playbook", situation="?")["status"] == "not_found"


def test_server_over_stdio():
    """Runs the server the way a client does, including rejection of an invalid status."""
    environment = {
        "FALKORDB_HOST": config.FALKORDB_HOST,
        "FALKORDB_PORT": str(config.FALKORDB_PORT),
        "FALKORDB_GRAPH": config.FALKORDB_GRAPH,
        "GEMINI_API_KEY": "",
    }
    parameters = StdioServerParameters(
        command=sys.executable, args=["-m", "backend.mcp_server"], env=environment, cwd=config.BASE_DIR
    )

    async def exercise():
        async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            bridges = await session.call_tool("query_bridge_damage", {})
            invalid = await session.call_tool(
                "record_road_observation", {"road": "road_syabru_goljung", "status": "open", "note": "x"}
            )
            return names, json.loads(bridges.content[0].text), invalid.isError

    names, bridges, rejected = asyncio.run(asyncio.wait_for(exercise(), timeout=30))
    assert len(names) == 10
    assert bridges["total"] == 58
    assert rejected
    assert run_query("MATCH (r:RoadSegment {id: 'road_syabru_goljung'}) RETURN r.status") == [["unknown"]]
