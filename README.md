# Badi (बाढी)

Badi helps relief teams in Nepal's Trishuli corridor work out which villages can still reach healthcare by road after a flood, and which roads scouts should check first. *Badi* is Nepali for flood.

![The Badi map, showing road status along the Trishuli corridor and an answer about closing the Syabrubesi–Dhunche highway](docs/screenshot.jpg)

It rests on one rule: **a road nobody has confirmed is not safe.** Roads start as unconfirmed, and only a field scout or Nepal's disaster authority (NDRRMA) can mark one passable.

> [!WARNING]
> Badi knows only its map data and the reports filed in it. It does not know the state of the ground right now. Don't use it as the only basis for sending people anywhere.

## What it does

- **Healthcare access.** For each settlement, finds routes to a health facility and says whether every road on them is confirmed, some need scouting, or all are blocked.
- **Closure impact.** Shows which settlements lose access if a given road closes.
- **Scouting priorities.** Ranks unconfirmed roads by how many settlements depend on them, and re-ranks after every report.
- **Field reports.** Records who reported what. Conflicting reports make a road *disputed* until a scout or NDRRMA settles it.
- **Questions in plain English.** Answers from the graph and shows the queries it ran. Google Gemini is optional; without it, a built-in keyword router answers. Badi declines questions about casualties, aircraft and guarantees of safety.
- **Other ways in.** A terminal console, a JSON API, and a [Model Context Protocol](https://modelcontextprotocol.io) server for external agents.

The bundled sample covers 12 places, 15 roads and 58 surveyed bridges in Rasuwa and Nuwakot. You can import your own network instead.

## Install

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/getting-started/installation/), and [Node.js](https://nodejs.org) 22.22.2 or newer. uv installs Python 3.12 or newer if you don't have it.

```bash
git clone https://github.com/saugatadk/Badi.git
cd Badi

cp .env.example .env                       # then set BADI_OPERATOR_TOKEN, see below
docker compose up -d                       # start the FalkorDB database
uv sync                                    # install the Python packages
npm --prefix frontend ci                   # install and build the web UI
npm --prefix frontend run build
uv run python -m scripts.seed_falkordb     # load the sample network
uv run uvicorn backend.main:app            # start Badi
```

Open <http://localhost:8000>. API documentation is at <http://localhost:8000/docs>, and FalkorDB's own browser is at <http://localhost:3000>.

> [!CAUTION]
> `seed_falkordb` replaces everything in the configured graph, including reports.

## Configuration

Settings come from environment variables or a `.env` file in the project root.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `BADI_OPERATOR_TOKEN` | empty | Secret needed for every change and for chat. **While empty, Badi is read-only.** Generate one with `openssl rand -hex 32`. |
| `FALKORDB_HOST`, `FALKORDB_PORT` | `localhost`, `6379` | Where the database is |
| `FALKORDB_PASSWORD` | empty | Database password, if you set one |
| `FALKORDB_GRAPH` | `badi_trishuli_graph` | Graph name |
| `GEMINI_API_KEY` | empty | Enables Gemini. Prompts and the graph data needed to answer them are then sent to Google. |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Model to use |
| `BADI_CORS_ORIGINS` | empty | Other websites allowed to call the API, comma-separated |

## Use

### Web

Anyone who can open the page can view the map. Choose **Operator sign-in** and enter the token to ask questions, file reports, or use the **Network** menu, which can simulate a landslide, reload the sample or erase the network. The token stays in that browser tab until you close it.

Pick a road, bridge or place to see its evidence. If you describe a road report in chat, Badi prepares it and records it only when you confirm. `Alt+D` hides the side panel.

### Terminal

```bash
uv run python agent_cli.py
```

Try `Trace hospital access for Syabrubesi`, `Which roads are blocked?` or `What happens if Syabrubesi–Dhunche is blocked?` The console talks to the database directly, so it needs no token.

### API

```bash
curl http://localhost:8000/api/settlements/loc_syabrubesi/access

curl http://localhost:8000/api/observations \
  -H "Authorization: Bearer $BADI_OPERATOR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"road_id": "road_syabru_goljung", "reported_status": "blocked",
       "note": "Slide at the second bend", "source_id": "src_scout"}'
```

### MCP

Point an MCP client at `uv run python -m backend.mcp_server`, run from this directory. It communicates over stdio and offers ten tools: `find_route_between`, `trace_settlement_access`, `query_bridge_damage`, `analyze_road_impact`, `inspect_road`, `explain_decision_chain`, `get_active_recon_missions`, `recall_episodic_memory`, `record_road_observation` and `get_procedural_playbook`. Agents can report a road blocked, but they can't mark one passable.

### Your own network

Erase the network, then drop in a JSON file. Badi accepts its own format (download the sample from the same screen as a template), node-link JSON, and GeoJSON. Every place needs coordinates and every road needs `length_km`. A file with problems is rejected with a list of them, and the current network is kept.

## How it is built

| Part | Technology |
| :--- | :--- |
| Database | [FalkorDB](https://www.falkordb.com), a graph database queried with Cypher |
| Server | Python, FastAPI, Pydantic |
| Agent | Keyword router, plus optional Gemini tool calling through the Google GenAI SDK |
| Web UI | React, TypeScript, Vite, MapLibre GL, PMTiles |
| Checks | pytest, Ruff, mypy, Vitest, Biome, GitHub Actions |

```text
backend/
  main.py          HTTP API; also serves the built web UI
  mcp_server.py    MCP server
  ingest.py        Import: normalise, validate, load, swap
  agent/           Guardrails, keyword router, Gemini, tools, reply text
  services/        Access, observations, missions, memory, name matching
frontend/src/      Web UI: map/, panel/, ui/, styles/
data/              Sample network, and the survey it came from in sources/
scripts/           Load the sample; rebuild it from the survey
tests/             unit/ needs no database, integration/ does
docs/              Architecture notes
agent_cli.py       Terminal console
```

[docs/architecture.md](docs/architecture.md) covers the graph schema, the status rules and the reasons behind the design.

## Test

```bash
uv run pytest                    # integration tests are skipped if FalkorDB is not running
npm --prefix frontend test
```

Integration tests create a graph of their own and delete it afterwards. They never touch your data. [CONTRIBUTING.md](CONTRIBUTING.md) lists every check that CI runs.

## Security and known limits

- Everyone shares one operator token. There are no user accounts, so reports record a source but not a person.
- There is no rate limiting. The server speaks plain HTTP and listens only on your computer by default. Before putting it on a network, place it behind a reverse proxy that adds HTTPS and rate limits.
- Reading needs no token, including field notes and the event log. Don't record personal details in them.
- The terminal console and MCP server rely on access to the computer they run on, not on the token.
- Satellite images load from Esri, so Esri can see which area a user is viewing. Without internet access, the network still appears on a plain background.
- Route searches stop at 7 roads to healthcare and 8 roads between two places.
- Bridge records come from the survey and don't change when a road report is filed.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Licence and data

The code is under the [MIT License](LICENSE).

- **Humanitarian OpenStreetMap Team (HOT)**: 2026 Nepal flood mapping, © OpenStreetMap contributors, under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
- **National Disaster Risk Reduction and Management Authority (NDRRMA)**: hazard and infrastructure data, used under Nepal Open Government Data terms.
- **Satellite imagery**: Esri, Maxar, Earthstar Geographics and the GIS User Community. It is loaded from Esri's servers and is not part of this repository, apart from the screenshot.
