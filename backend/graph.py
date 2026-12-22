"""FalkorDB access: one shared client, and one function through which every query runs."""

import json
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import redis.exceptions
from falkordb import FalkorDB

from backend import config
from backend.errors import GraphUnavailableError

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 5
QUERY_TIMEOUT_SECONDS = 30
MAX_LOGGED_PARAMS = 300

_client: FalkorDB | None = None
_client_lock = threading.Lock()
_graph_override: ContextVar[str | None] = ContextVar("graph_override", default=None)
_query_log: ContextVar[list[str] | None] = ContextVar("query_log", default=None)


def get_client() -> FalkorDB:
    """Returns the shared client. Its connection pool reconnects by itself after an outage."""
    global _client
    with _client_lock:
        if _client is None:
            try:
                _client = FalkorDB(
                    host=config.FALKORDB_HOST,
                    port=config.FALKORDB_PORT,
                    password=config.FALKORDB_PASSWORD,
                    socket_connect_timeout=CONNECT_TIMEOUT_SECONDS,
                    socket_timeout=QUERY_TIMEOUT_SECONDS,
                )
            except (redis.exceptions.ConnectionError, redis.exceptions.TimeoutError, OSError) as exc:
                raise _unavailable(exc) from exc
        return _client


def run_query(cypher: str, params: dict[str, Any] | None = None) -> list[list[Any]]:
    """Runs a parameterised query on the active graph and returns its rows."""
    graph_name = _graph_override.get() or config.FALKORDB_GRAPH
    client = get_client()
    try:
        result = client.select_graph(graph_name).query(cypher, params)
    except (redis.exceptions.ConnectionError, redis.exceptions.TimeoutError, OSError) as exc:
        raise _unavailable(exc) from exc

    log = _query_log.get()
    if log is not None:
        log.append(_describe(cypher, params))
    return result.result_set or []


def ping() -> None:
    """Raises GraphUnavailableError unless the graph answers a query."""
    run_query("RETURN 1")


@contextmanager
def use_graph(name: str) -> Iterator[None]:
    """Points run_query at another graph for the duration of the block."""
    token = _graph_override.set(name)
    try:
        yield
    finally:
        _graph_override.reset(token)


@contextmanager
def record_queries() -> Iterator[list[str]]:
    """Collects the queries that actually ran in the block, so answers can show their evidence."""
    log: list[str] = []
    token = _query_log.set(log)
    try:
        yield log
    finally:
        _query_log.reset(token)


def _describe(cypher: str, params: dict[str, Any] | None) -> str:
    if not params:
        return cypher
    rendered = json.dumps(params, ensure_ascii=False, default=str)
    if len(rendered) > MAX_LOGGED_PARAMS:
        rendered = rendered[:MAX_LOGGED_PARAMS] + "…"
    return f"// params: {rendered}\n{cypher}"


def _unavailable(exc: Exception) -> GraphUnavailableError:
    # The address and driver error go to the log only, never to API clients.
    logger.error("FalkorDB unavailable at %s:%s: %s", config.FALKORDB_HOST, config.FALKORDB_PORT, exc)
    return GraphUnavailableError()
