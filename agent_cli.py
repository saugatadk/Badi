#!/usr/bin/env python3
"""Interactive terminal console for the Badi agent."""

import sys

from backend import agent, config
from backend.errors import ConflictError, GraphUnavailableError
from backend.graph import ping
from backend.models import AgentQueryResponse, ObservationRequest
from backend.services.observations import record_observation

SESSION_ID = "cli_session"

CYAN, GREEN, YELLOW, RED = "\033[96m", "\033[92m", "\033[93m", "\033[91m"
BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"

BANNER = f"""{CYAN}{BOLD}Badi (बाढी): flood response route intelligence{RESET}
{DIM}Graph '{config.FALKORDB_GRAPH}' on {config.FALKORDB_HOST}:{config.FALKORDB_PORT}. Type 'exit' to leave.{RESET}

Try:
  Trace hospital access for Syabrubesi
  What happens if Syabrubesi–Dhunche is blocked?
  Which roads are blocked?
  Recall recent events
"""


def main() -> int:
    print(BANNER)
    try:
        ping()
    except GraphUnavailableError as exc:
        print(f"{RED}{exc}{RESET}\nStart it with: docker compose up -d", file=sys.stderr)
        return 1

    while True:
        try:
            prompt = input(f"{BOLD}{GREEN}Operator > {RESET}").strip()
            if prompt.lower() in {"exit", "quit", "q"}:
                return 0
            if prompt:
                show(agent.answer(prompt, SESSION_ID))
        except (KeyboardInterrupt, EOFError):
            print()
            return 0
        except (GraphUnavailableError, ConflictError) as exc:
            print(f"{RED}{exc}{RESET}\n")


def show(response: AgentQueryResponse) -> None:
    print(f"\n{BOLD}{response.agent_role}{RESET}\n{response.answer}\n")
    if response.cypher_executed:
        print(f"{DIM}Queries run ({response.tool_called}):\n{response.cypher_executed}{RESET}\n")
    if response.supporting_evidence.get("status") == "confirmation_required":
        confirm(ObservationRequest(**response.supporting_evidence["proposal"], session_id=SESSION_ID))


def confirm(report: ObservationRequest) -> None:
    if input(f"{YELLOW}Record this report? [y/N] {RESET}").strip().lower() != "y":
        print("Not recorded.\n")
        return
    result = record_observation(
        report.road_id, report.reported_status, report.note, report.source_id, session_id=report.session_id
    )
    print(f"{GREEN}Recorded. Road status: {result.new_status}.{RESET} {result.resolution_reason}\n")


if __name__ == "__main__":
    sys.exit(main())
