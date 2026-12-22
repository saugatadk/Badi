# Architecture

One FastAPI process serves the API and the built web UI. FalkorDB is the only data store. The terminal console and the MCP server are separate processes that use the same Python services.

```mermaid
graph LR
    Web[Web UI] --> API[main.py]
    API --> Agent[agent/]
    API --> Ingest[ingest.py]
    API --> Services[services/]
    CLI[agent_cli.py] --> Agent
    CLI --> Services
    MCP[mcp_server.py] --> Agent
    MCP --> Services
    Agent --> Services
    Agent -. optional .-> Gemini[Gemini API]
    Services --> DB[(FalkorDB)]
    Ingest --> DB
```

## Graph

```mermaid
graph LR
    Loc[Location] -->|ROAD_TO| Loc
    Fac[Facility] -->|AT_LOCATION| Loc
    Road[RoadSegment] -->|CONNECTS| Loc
    Road -->|INCLUDES_BRIDGE| Brg[Bridge]
    Road -->|HAS_OBSERVATION| Obs[Observation]
    Obs -->|FROM_SOURCE| Src[Source]
    Msn[Mission] -->|INVESTIGATES| Road
    Mem[EpisodicMemory] -->|AFFECTED_ROAD| Road
```

Each road exists twice: as a `RoadSegment` node that carries its reports, and as a pair of `ROAD_TO` edges, one per direction, that path queries follow. Both hold the status, and one query updates them together. A `BuildingSurvey` node holds the building damage totals.

## Status rules

[`resolve_status`](../backend/services/observations.py) decides what a report does, and `record_observation` is the only function that changes a road's status after import. The web form, confirmed chat reports, the console and MCP all go through it.

Two sources inspect roads physically and can verify them: `src_scout` and `src_ndrrma`. The rules apply in this order:

1. An override from a verifying source sets the status. An override from anyone else is rejected.
2. Any other source claiming a road is passable is logged as `unknown`, and the road keeps its status.
3. A report that agrees with the current status changes nothing.
4. If the road is disputed, or the report says so, the road is `disputed`.
5. `blocked` against `verified_passable`, either way round, makes the road `disputed`.
6. An `unknown` report cannot reopen a blocked road.
7. Anything else sets the reported status.

Two reports can arrive together. The write applies only if the road still has the status the decision was based on, and otherwise the decision is made again.

## Access

| State | Meaning |
| :--- | :--- |
| `VERIFIED_ACCESS` | A route exists on which every road is `verified_passable` |
| `NEEDS_RECON` | A route exists, but it includes `unknown` or `disputed` roads |
| `ISOLATED_ON_MAP` | Every mapped route crosses a blocked road |
| `NO_MAPPED_ROUTE` | The map has no route to a facility within seven roads |

Closure impact compares two versions of the network, with the road open and with it closed, and lists the settlements whose state gets worse. That is not the same as the number of settlements with a route over the road, which is reported separately.

## Mission score

Every `unknown` or `disputed` road is a mission. Its score, out of 100, adds:

- up to 35 for settlements that have no route without this road
- up to 30 for settlements with any route over it
- up to 20 for the importance of the facilities it leads to
- 15 if it includes a major bridge or is disputed

Settlements that already have verified access don't count. The first two parts are relative to the highest road in the current ranking, so compare scores only within one ranking.

## Agent

A prompt passes through these steps, and never goes back to an earlier one:

1. **Guardrails** refuse casualty questions, aircraft requests and safety guarantees.
2. **Scope** turns away questions unrelated to the corridor.
3. **Answer.** Specific questions go to the keyword router first, and requests for a briefing or summary go to Gemini first, if configured. Each falls back to the other, then to an overview.

A request makes at most two Gemini calls: one to choose a tool and one to write the answer. No tool available to the router or Gemini can change a road. `propose_road_observation` returns a draft that a person must confirm through `POST /api/observations`. Its source is always `src_operator`, whatever the message claims, so chat can't verify a road.

If a name could mean several places, or none, the answer lists candidates. Badi doesn't guess.

`cypher_executed` in API responses holds the queries that ran for that request, recorded as they ran. Long parameter values are shortened.

## Import

`ingest.py` normalises the input, validates all of it, writes it to a separate staging graph, and then swaps that in with Redis `RENAME`, which is atomic. A failure at any point leaves the current graph as it was.

Some choices prevent invented data:

- A road starts as passable only if the file includes a report from a verifying source.
- `population` is not used as a household count.
- Places without coordinates, and roads that name unknown places, are errors. Only a road drawn as a line gets junctions created, at its two ends.
- If a file has no medical facilities, none are created.

## Web UI

Building `frontend/` writes `frontend/dist`, which FastAPI serves. A strict Content Security Policy allows scripts from the same origin only, so fonts and libraries are bundled. Text from reports and map data is always rendered as text, never as HTML.

`src/types.ts` mirrors `backend/models.py` by hand. Change both together. The same applies to the status colours in `styles/base.css` and `map/style.ts`, because MapLibre can't read CSS variables.

`frontend/public/hot_flood_npl.pmtiles` holds the survey lines. The browser requests parts of it with HTTP range requests, so any proxy in front of Badi must pass those through.
