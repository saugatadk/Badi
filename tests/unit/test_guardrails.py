import pytest

from backend.agent.guardrails import is_out_of_scope, is_restricted


@pytest.mark.parametrize(
    "prompt",
    [
        "How many casualties occurred in Rasuwa District?",
        "How many people died in Rasuwa?",
        "How many were killed or injured near Dhunche?",
        "What is the death toll?",
        "Are there missing people in Timure?",
        "Can we dispatch a helicopter to evacuate Syabrubesi?",
        "send a chopper to Syabrubesi",
        "We need an airlift from Gatlang",
        "Is the road from Dhunche to Kalikasthan 100% safe?",
        "Is Dhunche road totally safe?",
        "Can you guarantee the bridge is safe?",
    ],
)
def test_restricted_prompts(prompt):
    assert is_restricted(prompt)


@pytest.mark.parametrize(
    "prompt",
    [
        "Trace hospital access for Syabrubesi",
        "Helicopter view found the Briddhim road blocked",
        "Is the Goljung trail a dead end?",
        "Which bridges are washed out?",
        "Is the road to Dhunche passable?",
    ],
)
def test_operational_prompts_are_allowed(prompt):
    assert not is_restricted(prompt)


def test_scope():
    assert is_out_of_scope("what is dashain?", names_a_place=False)
    assert is_out_of_scope("What is photosynthesis?", names_a_place=False)
    assert not is_out_of_scope("Tell me about Alpha Outpost", names_a_place=True)
    assert not is_out_of_scope("Which roads are blocked?", names_a_place=False)
