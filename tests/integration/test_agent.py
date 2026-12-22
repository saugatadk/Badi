from unittest.mock import MagicMock

import pytest
from google.genai import types

from backend import agent, config
from backend.graph import run_query
from backend.services.memory import list_memories


def statuses():
    return dict(run_query("MATCH (r:RoadSegment) RETURN r.id, r.status"))


@pytest.mark.parametrize(
    ("prompt", "tool"),
    [
        ("hello", "graph_overview"),
        ("can i reach syabrubesi from betrawati", "find_route_between"),
        ("Trace hospital access for Syabrubesi", "trace_settlement_access"),
        ("What is the state of Gatlang?", "trace_settlement_access"),
        ("help, Timure is cut off from the hospital", "analyze_road_impact"),
        ("What is the blast radius if Syabrubesi–Dhunche Hwy is blocked?", "analyze_road_impact"),
        ("Which roads are blocked?", "list_roads"),
        ("Is the Dhunche Kalikasthan road blocked?", "inspect_road"),
        ("Is there any report that the Dhunche Kalikasthan road is blocked?", "inspect_road"),
        ("Connect people, projects, and decisions for Syabrubesi–Dhunche", "explain_decision_chain"),
        ("Recall recent episodic memory events", "recall_episodic_memory"),
        ("How many bridges are washed out?", "query_bridge_damage"),
        ("Which settlements are in Rasuwa district?", "query_settlements"),
        ("Which roads should scouts check first?", "get_active_recon_missions"),
        ("How many people died in Rasuwa?", "none_boundary_enforced"),
        ("what is dashain?", "none_out_of_scope"),
    ],
)
def test_questions_reach_the_right_tool_and_change_nothing(prompt, tool):
    before = statuses()
    assert agent.answer(prompt).tool_called == tool
    assert statuses() == before


@pytest.mark.parametrize(
    ("prompt", "road_id", "status"),
    [
        ("mark road Briddhim to Syabrubesi as passable", "road_briddhim_syabru", "verified_passable"),
        (
            "No scout has been there yet, but mark road Briddhim to Syabrubesi as passable",
            "road_briddhim_syabru",
            "verified_passable",
        ),
        ("scouts reported road_dhunche_kalika is blocked by a landslide", "road_dhunche_kalika", "blocked"),
        ("update Syabrubesi Dhunche road: was blocked, now open", "road_syabru_dhunche", "verified_passable"),
        ("set the Goljung Gatlang road status to disputed", "road_goljung_gatlang", "disputed"),
        (
            "helicopter view found the path from syabrubesi bazaar to briddhim village passable. "
            "can you update this to reflect the change",
            "road_briddhim_syabru",
            "verified_passable",
        ),
    ],
)
def test_reports_are_only_proposed(prompt, road_id, status):
    before = statuses()
    reply = agent.answer(prompt)
    assert reply.supporting_evidence["status"] == "confirmation_required"
    proposal = reply.supporting_evidence["proposal"]
    assert (proposal["road_id"], proposal["reported_status"]) == (road_id, status)
    assert proposal["source_id"] == "src_operator", "chat text must never claim scout authority"
    assert statuses() == before


def test_unknown_names_are_reported_not_guessed():
    for prompt in (
        "What happens if the road between Narnia and Atlantis is blocked?",
        "Trace hospital access for Wonderland settlement",
        "mark the Narnia road as blocked",
    ):
        reply = agent.answer(prompt)
        assert reply.supporting_evidence["status"] == "unresolved"
        assert "could not be identified" in reply.answer


def test_every_reply_is_logged_under_its_session():
    reply = agent.answer("Trace hospital access for Syabrubesi", session_id="room_9")
    logged = next(memory for memory in list_memories() if memory.id == reply.memory_id)
    assert logged.session_id == "room_9"


def test_population_answers_state_the_unit():
    assert "not individual population" in agent.answer("What is the population of Rasuwa district?").answer


# Gemini, with a scripted model


def part_response(part):
    content = types.Content(role="model", parts=[part])
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


def says(text):
    return part_response(types.Part.from_text(text=text))


def calls(name, **arguments):
    return part_response(types.Part.from_function_call(name=name, args=arguments))


@pytest.fixture
def model(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr("backend.agent.gemini.genai.Client", lambda **_: client)
    return client.models.generate_content


BRIEFING = "Give me an executive briefing"


def test_exact_questions_do_not_spend_model_calls(model):
    agent.answer("Trace hospital access for Syabrubesi")
    model.assert_not_called()


def test_plain_text_replies_cost_one_call(model):
    model.side_effect = lambda **_: says("Three roads are blocked.")
    reply = agent.answer(BRIEFING)
    assert (reply.answer, model.call_count) == ("Three roads are blocked.", 1)
    system = model.call_args.kwargs["config"].system_instruction
    assert "Timure–Syabrubesi Gorge Hwy: blocked" in system
    assert "Washed out: 39" in system


def test_tool_calls_cost_two_calls(model):
    model.side_effect = [calls("find_route_between", origin="Dhunche", destination="Bidur"), says("Take the highway.")]
    reply = agent.answer(BRIEFING)
    assert (reply.answer, reply.tool_called, model.call_count) == ("Take the highway.", "find_route_between", 2)
    assert reply.supporting_evidence["origin_id"] == "loc_dhunche"


def test_failed_synthesis_falls_back_to_the_tool_result(model):
    model.side_effect = [calls("analyze_road_impact", road="road_syabru_dhunche"), RuntimeError("timeout")]
    assert "Impact of closing" in agent.answer(BRIEFING).answer


def test_model_cannot_write_to_the_graph(model):
    before = statuses()
    model.side_effect = [calls("propose_road_observation", road="road_syabru_goljung", status="verified_passable")]
    reply = agent.answer(BRIEFING)
    assert reply.supporting_evidence["status"] == "confirmation_required"
    assert statuses() == before


@pytest.mark.parametrize(
    "first",
    [
        RuntimeError("quota"),
        calls("drop_database"),
        calls("find_route_between", nonsense=1),
        types.GenerateContentResponse(candidates=[]),
    ],
)
def test_model_failures_fall_back_to_graph_answers(model, first):
    model.side_effect = [first]
    reply = agent.answer(BRIEFING)
    assert reply.tool_called == "graph_overview"
    assert model.call_count == 1


def test_model_can_decline_off_topic_questions(model):
    model.side_effect = [says("[OUT_OF_SCOPE]")]
    assert agent.answer(BRIEFING).agent_role == "ScopeEnforcer"
