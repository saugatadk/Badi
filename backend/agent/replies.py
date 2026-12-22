"""Turns tool results into answers. Each function returns Markdown text."""

from typing import Any

STATE_LABELS = {
    "verified_passable": "Verified passable",
    "unknown": "Unconfirmed",
    "VERIFIED_ACCESS": "Verified access",
    "NEEDS_RECON": "Needs reconnaissance",
    "ISOLATED_ON_MAP": "Isolated",
    "NO_MAPPED_ROUTE": "No mapped route",
    "SEVERED": "Severed or blocked",
    "NO_ROUTE_FOUND": "No route found",
}


def label(status: str) -> str:
    return STATE_LABELS.get(status, status.replace("_", " ").capitalize())


def _count(number: int, noun: str) -> str:
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}s"


def _households(count: int) -> str:
    return _count(count, "household")


def unresolved(result: dict[str, Any]) -> str:
    if result["status"] == "invalid":
        return str(result["message"])
    options = ", ".join(result["candidates"]) or "none"
    return f"{result['message']}\n\nDid you mean one of these? {options}."


def route(result: dict[str, Any]) -> str:
    lines = [f"**{result['origin_name']} to {result['destination_name']}: {label(result['overall_state'])}**"]
    if not result["routes"]:
        lines.append("No mapped roads connect these places.")
    for index, option in enumerate(result["routes"][:3], start=1):
        lines.append(f"\n**Option {index}: {option['tier_label']}, {option['total_km']} km**")
        lines += [f"- {s['name']}: {label(s['status']).lower()}" for s in option["segments"]]
        for mission in option["linked_missions"][:2]:
            lines.append(f"- Active recon mission, priority {mission['priority_score']}/100: {mission['reason']}")
    return "\n".join(lines)


def settlement_access(result: dict[str, Any]) -> str:
    lines = [f"**{result['settlement_name']}: {label(result['access_state'])}**", f"- {result['access_reason']}"]
    if result["on_site_facilities"]:
        lines.append(f"- On site: {', '.join(f['name'] for f in result['on_site_facilities'])}")
    paths = result["verified_paths"] or result["potential_paths"]
    if paths:
        lines.append(f"- Shortest route: {' → '.join(paths[0]['location_names'])} ({paths[0]['total_km']} km)")
    for mission in result["active_recon_missions"][:2]:
        lines.append(f"- To verify first: {mission['road_name']} (priority {mission['priority_score']}/100)")
    return "\n".join(lines)


def bridge_damage(result: dict[str, Any]) -> str:
    if not result["total"]:
        return "No surveyed bridges are recorded in the graph."
    counts = sorted(result["counts"].items(), key=lambda item: -item[1])
    return "\n".join([f"**{result['total']} surveyed bridges**", *(f"- {name}: {count}" for name, count in counts)])


def road_impact(result: dict[str, Any]) -> str:
    name = result["road_name"]
    if result["road_status"] == "blocked":
        lead = f"{name} is already blocked. Compared with it being open:"
    else:
        lead = f"If {name} is closed:"
    lines = [f"**Impact of closing {name}**", lead]
    if result["affected_settlements"]:
        lines += [
            f"- {s['name']} ({_households(s['households'])}): "
            f"{label(s['access_with_road']).lower()} → {label(s['access_without_road']).lower()}"
            for s in result["affected_settlements"]
        ]
        lines.append(
            f"\nThat affects {_count(result['affected_count'], 'settlement')} and "
            f"{_households(result['total_households_affected'])}. "
            f"Settlements with no usable route left: {result['isolated_count']}."
        )
    else:
        lines.append("- No settlement's healthcare access gets worse, because other routes remain.")
    lines.append(f"Settlements with at least one route over this road: {result['settlements_using_road']}.")
    return "\n".join(lines)


def road_condition(result: dict[str, Any]) -> str:
    road = result["road"]
    ends = " to ".join(end["name"] for end in result["endpoints"])
    lines = [f"**{road['name']}: {label(road['status'])}**", f"- {ends}, {road['length_km']} km"]
    if result["observations"]:
        latest = result["observations"][0]
        lines.append(f"- Latest report, {latest['source_name']}, {latest['timestamp'][:16]} UTC: {latest['note']}")
    else:
        lines.append("- No field reports recorded")
    lines.append(f"- Settlements with at least one route over it: {result['settlements_using_road']}")
    return "\n".join(lines)


def road_list(result: dict[str, Any]) -> str:
    lines = [f"**Road status across {result['roads_count']} roads**"]
    for status, names in result["roads_by_status"].items():
        lines.append(f"\n**{label(status)} ({len(names)})**")
        lines += [f"- {name}" for name in names]
    return "\n".join(lines)


def decision_chain(result: dict[str, Any]) -> str:
    lines = [
        f"**Decision chain for {result['road_name']} ({label(result['road_status']).lower()})**",
        f"- Connects: {', '.join(result['connected_settlements'])}",
        f"- Reported by: {', '.join(s['name'] for s in result['people_sources']) or 'nobody yet'}",
        f"- Field reports: {len(result['observations'])}",
        f"- Logged decisions: {len(result['decisions_memories'])}",
    ]
    lines += [f"- Mission, priority {m['priority_score']}/100: {m['reason']}" for m in result["project_missions"]]
    return "\n".join(lines)


def mission_queue(result: dict[str, Any]) -> str:
    if not result["missions"]:
        return "No reconnaissance missions are open: every road is either verified or confirmed blocked."
    lines = [f"**{result['missions_count']} open reconnaissance missions**"]
    for rank, mission in enumerate(result["missions"][:5], start=1):
        lines.append(f"\n**{rank}. {mission['road_name']}, priority {mission['priority_score']}/100**")
        lines.append(mission["reason"])
    return "\n".join(lines)


def memories(result: dict[str, Any]) -> str:
    if not result["memories"]:
        return "No events have been logged yet."
    lines = [f"**Most recent of {result['memories_count']} recalled events**"]
    lines += [f"- {m['timestamp'][:16]} UTC, {m['agent_role']}: {m['summary']}" for m in result["memories"][:5]]
    return "\n".join(lines)


def settlements(result: dict[str, Any]) -> str:
    if not result["settlements"]:
        return "No settlements match."
    rows = result["settlements"]
    lines = [f"**{len(rows)} settlements, {_households(result['total_households'])}**"]
    lines += [f"- {s['name']} ({s['district']}): {_households(s['households'])}" for s in rows]
    lines.append("\nThe graph records surveyed household counts, not individual population.")
    return "\n".join(lines)


def proposal(result: dict[str, Any]) -> str:
    status = result["proposal"]["reported_status"]
    text = (
        f"**Ready to record: {result['road_name']}, {label(status).lower()}**\n"
        "Nothing has been saved yet. Confirm to file this as an operator report."
    )
    if status == "verified_passable":
        text += (
            "\n\nAn operator report cannot verify a road. It will be logged, and the road will keep its current "
            "status until a field scout confirms it."
        )
    return text


FORMATTERS = {
    "find_route_between": route,
    "trace_settlement_access": settlement_access,
    "query_bridge_damage": bridge_damage,
    "analyze_road_impact": road_impact,
    "inspect_road": road_condition,
    "explain_decision_chain": decision_chain,
    "get_active_recon_missions": mission_queue,
    "recall_episodic_memory": memories,
    "propose_road_observation": proposal,
}


def format_result(tool: str, result: dict[str, Any]) -> str:
    if result["status"] in ("unresolved", "invalid"):
        return unresolved(result)
    return FORMATTERS[tool](result)
