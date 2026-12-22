# Changelog

## 2.0.0 (unreleased)

### Before you upgrade

- **Back up your graph before running `docker compose up` again.** The database volume was mounted at a path FalkorDB does not use, so your data lives inside the old container and is lost when Compose replaces it. If you only use the sample network, load it again with `uv run python -m scripts.seed_falkordb`.
- **Set `BADI_OPERATOR_TOKEN`.** Every POST endpoint, including chat, now needs `Authorization: Bearer <token>`. Without a token on the server, Badi is read-only.
- **Install with uv and build the UI.** `requirements.txt` is replaced by `pyproject.toml` and `uv.lock`, and the UI needs `npm run build`. Python 3.12 or newer is required.
- **MCP clients** must use the tool names listed in the README, and start the server with `python -m backend.mcp_server`.
- `seed_falkordb --no-clear` is gone, because it created duplicates.

### Fixed: safety

- Only field scouts and NDRRMA can mark a road passable. Before, community reports, MCP agents and some chat messages could too, including the message "No scout has been there yet".
- An unconfirmed report no longer reopens a blocked road.
- Asking a question in chat no longer changes a road's status. Chat prepares a report for you to confirm.
- Closure impact counts settlements that lose access, not every settlement with a route over the road.
- Names that match nothing are reported as unknown instead of being swapped for another road.
- More wordings of casualty, aircraft and safety-guarantee questions are declined.

### Fixed: reliability

- A bad import can no longer erase or damage the current network.
- Imports no longer invent hospitals, coordinates or household counts.
- Simultaneous reports no longer overwrite each other or create duplicate missions.
- One question makes at most two Gemini calls. Before, some made hundreds.
- Unknown ids return 404 and invalid values 422, instead of 500.
- The landslide simulation blocks the road instead of leaving it disputed.
- Reloading the sample restores all 58 bridges, each with its own id. Before, it restored 40.
- The database volume keeps its data.
- `integrate_real_world_data.py` runs again.

### Security

- Changes need the operator token, and other websites can't call the API unless you allow them.
- Report text is shown as text. Before, HTML in a report ran in the browser.
- A Content Security Policy is set, and the UI loads no code from CDNs.
- FalkorDB's ports are open to the local computer only.

### Changed

- The web UI is rebuilt in React and TypeScript, with a phone layout and keyboard access.
- Statuses differ by line pattern and shape as well as colour.
- The backend is split into `services/` and `agent/`.
- Dependencies are updated and locked.
- CI, dependency audits and Dependabot are set up.
