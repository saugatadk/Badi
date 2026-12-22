"""Integration tests run real Cypher in a graph of their own, which is deleted afterwards."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.errors import GraphUnavailableError
from backend.graph import get_client, ping
from backend.ingest import import_file
from backend.main import app
from tests.conftest import TEST_TOKEN


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if Path(__file__).parent in item.path.parents:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def database() -> Iterator[None]:
    assert config.FALKORDB_GRAPH.startswith("badi_test_"), "refusing to run against a real graph"
    try:
        ping()
    except GraphUnavailableError:
        message = "FalkorDB is not running. Start it with: docker compose up -d"
        # In CI a missing database must fail the build, not quietly skip these tests.
        if os.environ.get("CI"):
            pytest.fail(message)
        pytest.skip(message)
    yield
    connection = get_client().connection
    for key in connection.scan_iter(f"{config.FALKORDB_GRAPH}*"):
        connection.delete(key)


@pytest.fixture(autouse=True)
def seeded_graph(database: None) -> None:
    import_file()


@pytest.fixture
def anonymous() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def operator() -> TestClient:
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    return TestClient(app, headers=headers, raise_server_exceptions=False)
