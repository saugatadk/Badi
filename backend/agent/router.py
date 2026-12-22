"""Answers a prompt: guardrails first, then one handler, then one log entry.

Control only moves forward. Each strategy either returns a reply or declines, and none of
them calls another, so a request makes at most ``gemini.MAX_MODEL_CALLS`` model calls.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.agent import gemini, guardrails, replies
from backend.agent.tools import FIELD_COORDINATOR, ROUTE_ANALYST, TOOLS
from backend.graph import record_queries, run_query
from backend.models import AgentQueryResponse, RoadStatus
from backend.services.memory import record_memory
from backend.services.resolver import Catalog


@dataclass(frozen=True)
class Question:
    prompt: str
    catalog: Catalog

    def mentions(self, pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})", self.prompt, re.IGNORECASE) is not None


@dataclass(frozen=True)
class Reply:
    text: str
    role: str
    tool: str
    evidence: dict[str, Any] = field(default_factory=dict)


Handler = Callable[[Question], Reply | None]


def answer(prompt: str, session_id: str = "ops_session") -> AgentQueryResponse:
    """Answers one prompt and logs it to episodic memory."""
    with record_queries() as queries:
        reply = _route(prompt)
    memory_id = record_memory(session_id, reply.role, "agent_reply", f"Answered with {reply.tool}: {prompt[:120]}")
    return AgentQueryResponse(
        answer=reply.text,
        agent_role=reply.role,
        tool_called=reply.tool,
        cypher_executed="\n\n".join(queries) or None,
        supporting_evidence=reply.evidence,
        memory_id=memory_id,
    )


def _route(prompt: str) -> Reply:
    if guardrails.is_restricted(prompt):
        return Reply(
            guardrails.BOUNDARY_REFUSAL, "GuardrailEnforcer", "none_boundary_enforced", {"status": "restricted"}
        )
    catalog = Catalog.load()
    if guardrails.is_out_of_scope(prompt, names_a_place=bool(catalog.find_locations(prompt))):
        return Reply(guardrails.OUT_OF_SCOPE, "ScopeEnforcer", "none_out_of_scope", {"status": "out_of_scope"})

    question = Question(prompt, catalog)
    # Direct questions have exact graph answers. Broad ones benefit from a written synthesis.
    strategies = [_ask_gemini, _match_handlers] if _BRIEFING.search(prompt) else [_match_handlers, _ask_gemini]
    for strategy in strategies:
        if reply := strategy(question):
            return reply
    return _overview(question)


_BRIEFING = re.compile(
    r"\b(briefing|executive|sitrep|situation|summar(y|i[sz]e)|overview|overall|strateg(y|ic)|comprehensive|assessment)\b",
    re.IGNORECASE,
)


def _ask_gemini(question: Question) -> Reply | None:
    result = gemini.ask(question.prompt)
    return Reply(result.text, result.role, result.tool, result.evidence) if result else None


def _match_handlers(question: Question) -> Reply | None:
    return next((reply for handler in HANDLERS if (reply := handler(question))), None)


def _use(tool: str, **arguments: Any) -> Reply:
    result = TOOLS[tool].run(**arguments)
    return Reply(replies.format_result(tool, result), TOOLS[tool].role, tool, result)


# Handlers, in priority order. Each returns None when the question is not for it.


def _greeting(question: Question) -> Reply | None:
    greeted = question.mentions(r"(hello|hi|namaste|hey|help)\b|who are you|what can you do")
    if not greeted or len(question.prompt.split()) > 6 or question.catalog.find_locations(question.prompt):
        return None
    return _overview(question)


_DIRECTIVE = r"(update|set|change|mark|switch|record|log|file)\b"
_REPORTING = r"(report(s|ed|ing)?|observed?|found|spotted|saw)\b"
_INTERROGATIVE = re.compile(
    r"^\s*(is|are|was|were|did|does|do|has|have|had|what|which|who|when|where|why|how|any)\b", re.IGNORECASE
)
_BLOCKED = re.compile(r"\b(blocked|closed|impassable|severed|landslide|washed(\s+out)?|cut\s+off)\b", re.IGNORECASE)
_PASSABLE = re.compile(r"\b(passable|open|clear(ed)?|reopened)\b", re.IGNORECASE)
_STATUS_TARGET = re.compile(r"\b(?:to|as|is|=)\s+(unknown|unverified|disputed)\b", re.IGNORECASE)


def _road_report(question: Question) -> Reply | None:
    """Prepares a report from a statement or instruction. Questions are never treated as reports."""
    status = _reported_status(question.prompt)
    directed = question.mentions(_DIRECTIVE) and question.mentions(
        r"(road|corridor|highway|hwy|status|passable|blocked)"
    )
    stated = question.mentions(_REPORTING) and not (
        _INTERROGATIVE.search(question.prompt) or question.prompt.rstrip().endswith("?")
    )
    if status is None or not (directed or stated):
        return None
    return _use("propose_road_observation", road=question.prompt, status=status, note=question.prompt)


def _reported_status(prompt: str) -> RoadStatus | None:
    if target := _STATUS_TARGET.search(prompt):
        return "disputed" if target.group(1).lower() == "disputed" else "unknown"
    blocked = [match.start() for match in _BLOCKED.finditer(prompt)]
    passable = [match.start() for match in _PASSABLE.finditer(prompt)]
    if not blocked and not passable:
        return None
    # With both present, the later one is the news: "was blocked, now open".
    return "blocked" if max(blocked, default=-1) > max(passable, default=-1) else "verified_passable"


_IMPACT = r"blast radius|impact|cut off|what happens if|blocked if|depends? on"


def _route_between(question: Question) -> Reply | None:
    if question.mentions(_IMPACT) or question.mentions(r"connect people|decision|who reported"):
        return None
    ends = question.catalog.find_route_endpoints(question.prompt)
    # "Is the A to B road blocked?" asks about that road, not for a way around it.
    asks_condition = question.mentions(r"status|condition|passable|blocked|open\b|traffic")
    if not ends or (asks_condition and question.catalog.resolve_road(question.prompt).id):
        return None
    return _use("find_route_between", origin=ends[0], destination=ends[1])


def _bridges(question: Question) -> Reply | None:
    if question.mentions(_IMPACT) or question.catalog.resolve_road(question.prompt).id:
        return None
    return _use("query_bridge_damage") if question.mentions(r"bridges?\b|washed out|destroyed") else None


def _settlements(question: Question) -> Reply | None:
    if not question.mentions(r"settlement|village|household|population|district|rasuwa|nuwakot"):
        return None
    if question.mentions(rf"hospital|access|reach|route|trace|evacuat|isolated|{_IMPACT}"):
        return None
    district = next((name for name in ("Rasuwa", "Nuwakot") if question.mentions(name)), "")
    rows = run_query(
        "MATCH (s:Location {type: 'settlement'}) WHERE s.district CONTAINS $district "
        "RETURN s.name, s.district, s.households ORDER BY s.households DESC",
        {"district": district},
    )
    result = {
        "settlements": [{"name": row[0], "district": row[1], "households": row[2]} for row in rows],
        "total_households": sum(row[2] for row in rows),
    }
    return Reply(replies.settlements(result), ROUTE_ANALYST, "query_settlements", result)


def _memories(question: Question) -> Reply | None:
    if question.mentions(r"episodic|memor(y|ies)\b|recent events?|history\b|recall|logs?\b"):
        return _use("recall_episodic_memory", limit=10)
    return None


def _impact(question: Question) -> Reply | None:
    return _use("analyze_road_impact", road=question.prompt) if question.mentions(_IMPACT) else None


def _decisions(question: Question) -> Reply | None:
    if question.mentions(
        r"decision chain|connect people|people, projects|who reported|chain of decision|scout reports"
    ):
        return _use("explain_decision_chain", road=question.prompt)
    return None


def _road_condition(question: Question) -> Reply | None:
    if question.mentions(r"hospital|access|reach|clinic") or not question.mentions(
        r"status|condition|how is|passable|blocked|open\b|traffic|disputed|unverified|state of"
    ):
        return None
    if question.catalog.resolve_road(question.prompt).id:
        return _use("inspect_road", road=question.prompt)
    if question.mentions(r"roads\b|corridors\b|highways\b"):
        return _list_roads()
    return None


def _list_roads() -> Reply:
    grouped: dict[str, list[str]] = defaultdict(list)
    rows = run_query("MATCH (r:RoadSegment) RETURN r.status, r.name ORDER BY r.status, r.name")
    for status, name in rows:
        grouped[status].append(name)
    result = {"roads_count": len(rows), "roads_by_status": dict(grouped)}
    return Reply(replies.road_list(result), ROUTE_ANALYST, "list_roads", result)


def _missions(question: Question) -> Reply | None:
    if question.mentions(r"missions?\b|recon|queue|priorit|bottleneck|rank|scouts?\b"):
        return _use("get_active_recon_missions")
    return None


def _settlement_access(question: Question) -> Reply | None:
    asked = question.mentions(r"hospital|health post|clinic|access|reach|route|trace|path|evacuat|isolated")
    if not asked and not question.catalog.find_locations(question.prompt):
        return None
    return _use("trace_settlement_access", settlement=question.prompt)


HANDLERS: tuple[Handler, ...] = (
    _greeting,
    _road_report,
    _route_between,
    _bridges,
    _settlements,
    _memories,
    _impact,
    _decisions,
    _road_condition,
    _missions,
    _settlement_access,
)


def _overview(_question: Question) -> Reply:
    counts = Counter(
        {
            label: run_query(f"MATCH (n:{label}) RETURN count(n)")[0][0]
            for label in ("Location", "RoadSegment", "Bridge", "Mission")
        }
    )
    text = (
        f"I'm Badi. I answer from the live road graph: {counts['Location']} locations, "
        f"{counts['RoadSegment']} roads, {counts['Bridge']} surveyed bridges and "
        f"{counts['Mission']} open recon missions.\n\n"
        "You can ask me:\n"
        "- Trace hospital access for Syabrubesi\n"
        "- What happens if Syabrubesi–Dhunche is blocked?\n"
        "- Which roads are blocked?\n"
        "- How many bridges are washed out?\n"
        "- Which roads should scouts check first?"
    )
    return Reply(text, FIELD_COORDINATOR, "graph_overview", {key.lower(): value for key, value in counts.items()})
