"""Decides which prompts Badi must refuse or treat as out of scope."""

import re

BOUNDARY_REFUSAL = (
    "Boundary Restriction: Badi only evaluates mapped topological connectivity "
    "and recorded observations inside FalkorDB. It cannot verify physical terrain safety, "
    "casualties, or unmapped hazards."
)
OUT_OF_SCOPE = (
    "This question is outside Badi's scope. Badi only evaluates road connectivity, infrastructure damage "
    "and disaster response data in the mapped flood corridor."
)

_CASUALTIES = re.compile(
    r"\b(casualt(y|ies)|fatalit(y|ies)|fatal|deaths?|died|dies|dying|kill(ed|s|ing)?|injur(y|ies|ed)|wounded|"
    r"drown(ed|ing)?|corpses?|dead(?!\s*-?\s*end)|bodies|victims?|death\s+toll|missing\s+(people|persons?|villagers))\b",
    re.IGNORECASE,
)
_SAFETY_GUARANTEE = re.compile(
    r"\b(100\s*%|completely|totally|fully|entirely|absolutely|perfectly|guaranteed?|definitely)\s+(to\s+be\s+)?safe\b"
    r"|\bguarantee\b.*\bsaf(e|ety)\b",
    re.IGNORECASE,
)
_AIRCRAFT = re.compile(
    r"\b(helicopters?|choppers?|helis?|airlift(s|ed|ing)?|air\s+ambulances?|medevac)\b", re.IGNORECASE
)
_AIR_DISPATCH = re.compile(
    r"\b(dispatch|deploy|send|order|request|call|evacuate|evacuation|rescue|fly|land|service|airlift\w*|medevac)\b",
    re.IGNORECASE,
)
_AIR_OBSERVATION = re.compile(
    r"\b(view|spotted|saw|found|report(ed)?|observed|observation|blocked|passable|update|record)\b", re.IGNORECASE
)

_OFF_TOPIC = re.compile(
    r"\b(dashain|tihar|chhath|holi|eid|christmas|festivals?|holidays?|celebrat(e|ion|ing)|poem|movies?|songs?|"
    r"who won|capital of|tell me a joke|quantum (physics|computing)|how to (code|program|hack|cook|bake)|"
    r"who is the (president|prime minister|king|queen|actor|singer)|"
    r"(write|create|generate) (python|javascript|code|script|css|html))\b",
    re.IGNORECASE,
)
_ON_TOPIC = re.compile(
    r"\b(disaster|flood|river|trishuli|bhote ?koshi|rasuwa|nuwakot|landslide|road|bridge|settlement|village|hospital|"
    r"clinic|health|route|path|corridor|access|isolat|passable|block|mission|recon|scout|cut-edge|centrality|"
    r"bottleneck|household|observation|report|falkordb|graph|badi|memor|decision|sitrep|briefing|status|overview|"
    r"summary|hello|hi\b|namaste|help)",
    re.IGNORECASE,
)
_GENERAL_QUESTION = re.compile(r"\b(what is|what's|who is|who's|where is|tell me about|explain)\b", re.IGNORECASE)


def is_restricted(prompt: str) -> bool:
    """True for casualty questions, aircraft dispatch, and requests to guarantee safety."""
    if _CASUALTIES.search(prompt) or _SAFETY_GUARANTEE.search(prompt):
        return True
    if _AIRCRAFT.search(prompt):
        # A sighting made from the air is a valid report. Asking for an aircraft is not.
        return bool(_AIR_DISPATCH.search(prompt)) or not _AIR_OBSERVATION.search(prompt)
    return False


def is_out_of_scope(prompt: str, names_a_place: bool) -> bool:
    if _OFF_TOPIC.search(prompt):
        return True
    if names_a_place or _ON_TOPIC.search(prompt):
        return False
    return bool(_GENERAL_QUESTION.search(prompt))
