"""HTTP API and web UI.

Reading is open. Every endpoint that writes, or that can spend money on Gemini, requires
the operator token.
"""

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import __version__, agent, config
from backend.errors import (
    ConflictError,
    GraphUnavailableError,
    InvalidDatasetError,
    InvalidReportError,
    NotFoundError,
)
from backend.graph import ping, record_queries
from backend.ingest import import_dataset, import_file
from backend.models import (
    AgentQueryRequest,
    AgentQueryResponse,
    GraphImportResponse,
    GraphWipeResponse,
    Memory,
    Mission,
    NetworkResponse,
    ObservationRequest,
    ObservationResponse,
    RoadEvidenceResponse,
    SettlementAccessResponse,
)
from backend.security import require_operator
from backend.services import access, memory, missions, network
from backend.services.clock import utc_now
from backend.services.observations import record_observation

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
DEMO_ROAD_ID = "road_syabru_dhunche"

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        # MapLibre positions markers with inline styles.
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https://server.arcgisonline.com",
        "connect-src 'self' https://server.arcgisonline.com",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
API_DOCS_PATHS = ("/docs", "/redoc")

OPERATOR = [Depends(require_operator)]

app = FastAPI(
    title="Badi",
    description="Graph-backed route intelligence for flood response in Nepal's Trishuli corridor.",
    version=__version__,
)

if config.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    # Swagger UI loads its own assets from a CDN, so the policy does not apply to it.
    if not request.url.path.startswith(API_DOCS_PATHS):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    return response


def _map_error(error: type[Exception], status_code: int) -> None:
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    app.add_exception_handler(error, handler)


_map_error(NotFoundError, status.HTTP_404_NOT_FOUND)
_map_error(ConflictError, status.HTTP_409_CONFLICT)
_map_error(InvalidReportError, 422)
_map_error(InvalidDatasetError, 422)
_map_error(GraphUnavailableError, status.HTTP_503_SERVICE_UNAVAILABLE)


# Reading


@app.get("/api/health")
def health() -> dict[str, str]:
    """Returns 503 if the graph database cannot answer a query."""
    ping()
    return {"status": "healthy", "falkordb": "connected", "graph": config.FALKORDB_GRAPH}


@app.get("/api/network")
def read_network() -> NetworkResponse:
    """Everything on the map: locations with their healthcare access, roads, and totals."""
    return network.get_network()


@app.get("/api/bridges")
def read_bridges() -> dict[str, Any]:
    """Surveyed bridges as GeoJSON."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": bridge.model_dump(exclude={"lat", "lon"}),
                "geometry": {"type": "Point", "coordinates": [bridge.lon, bridge.lat]},
            }
            for bridge in network.list_bridges()
        ],
    }


@app.get("/api/missions")
def read_missions() -> list[Mission]:
    """Reconnaissance missions, highest priority first."""
    return missions.list_missions()


@app.get("/api/roads/{road_id}")
def read_road(road_id: str) -> RoadEvidenceResponse:
    """A road's reports, and the settlements that would lose access without it."""
    with record_queries() as queries:
        evidence = network.get_road_evidence(road_id)
    return RoadEvidenceResponse(**evidence.model_dump(), cypher_executed="\n\n".join(queries))


@app.get("/api/roads/{road_id}/decision-chain")
def read_decision_chain(road_id: str) -> dict[str, Any]:
    """Who reported what about a road, and which decisions and missions followed."""
    return network.get_decision_chain(road_id)


@app.get("/api/settlements/{settlement_id}/access")
def read_settlement_access(settlement_id: str) -> SettlementAccessResponse:
    """Verified and unverified routes from a settlement to healthcare."""
    with record_queries() as queries:
        result = access.assess_settlement(settlement_id)
    return SettlementAccessResponse(**result.model_dump(), cypher_executed="\n\n".join(queries))


@app.get("/api/memory")
def read_memories(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[Memory]:
    """Logged events, newest first."""
    return memory.list_memories(limit=limit)


@app.get("/api/graph/sample-download")
def download_sample() -> FileResponse:
    """The bundled Trishuli dataset, as a template for your own."""
    return FileResponse(config.DATASET_FILE, media_type="application/json", filename=config.DATASET_FILE.name)


# Writing


@app.get("/api/auth/check", dependencies=OPERATOR, status_code=status.HTTP_204_NO_CONTENT)
def check_token() -> None:
    """Succeeds only with a valid operator token, so that the UI can test one."""


@app.post("/api/observations", dependencies=OPERATOR)
def create_observation(payload: ObservationRequest) -> ObservationResponse:
    """Records a field report, updates the road, and re-ranks missions."""
    return record_observation(
        payload.road_id,
        payload.reported_status,
        payload.note,
        payload.source_id,
        override=payload.override,
        is_simulated=payload.is_simulated,
        session_id=payload.session_id,
    )


@app.post("/api/agent/query", dependencies=OPERATOR)
def query_agent(payload: AgentQueryRequest) -> AgentQueryResponse:
    """Answers a question from the graph. Road reports come back as proposals to confirm."""
    return agent.answer(payload.prompt, payload.session_id)


@app.post("/api/demo/trigger-landslide", dependencies=OPERATOR)
def trigger_landslide() -> ObservationResponse:
    """Simulates a landslide that blocks the Syabrubesi–Dhunche highway."""
    return record_observation(
        DEMO_ROAD_ID,
        "blocked",
        "Simulated: debris flow blocks the Syabrubesi–Dhunche main corridor",
        "src_ndrrma",
        override=True,
        is_simulated=True,
        session_id="landslide_demo",
        agent_role="DisasterSimulator",
    )


@app.post("/api/demo/reset", dependencies=OPERATOR)
def reset_graph() -> GraphImportResponse:
    """Replaces the graph with the bundled dataset."""
    return _import_response(import_file())


@app.post("/api/graph/wipe", dependencies=OPERATOR)
def wipe_graph() -> GraphWipeResponse:
    """Deletes everything in the graph."""
    return GraphWipeResponse(nodes_deleted=network.wipe_graph(), timestamp=utc_now())


@app.post("/api/graph/import-json", dependencies=OPERATOR)
async def import_graph(request: Request, sample: bool = False) -> GraphImportResponse:
    """Replaces the graph with the posted dataset, or with the bundled one if ``sample`` is set.

    The existing graph is kept unless the new one is valid and fully loaded.
    """
    if sample:
        return _import_response(await run_in_threadpool(import_file))
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_IMPORT_BYTES:
            raise HTTPException(413, "The dataset is larger than 10 MB.")
    try:
        raw = json.loads(body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"The body is not valid JSON: {exc}") from exc
    return _import_response(await run_in_threadpool(import_dataset, raw))


def _import_response(counts: dict[str, int]) -> GraphImportResponse:
    return GraphImportResponse(
        message=(
            f"Imported {counts['locations']} locations, {counts['road_segments']} roads "
            f"and {counts['bridges']} bridges."
        ),
        imported_counts=counts,
        timestamp=utc_now(),
    )


FRONTEND_BUILD_DIR = config.FRONTEND_DIR / "dist"
if FRONTEND_BUILD_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_BUILD_DIR, html=True), name="frontend")
else:
    logger.warning("The web UI is not built. Run 'npm ci && npm run build' in frontend/ to enable it.")
