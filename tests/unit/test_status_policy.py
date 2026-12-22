"""The safety rules: what a report may do to a road's status."""

import pytest

from backend.errors import InvalidReportError
from backend.services.observations import VERIFYING_SOURCES, resolve_status

UNVERIFIED_SOURCES = ["src_operator", "src_user", "src_mcp_agent", "src_hotosm", "src_anything_else"]
STATUSES = ["verified_passable", "blocked", "unknown", "disputed"]


@pytest.mark.parametrize("source", UNVERIFIED_SOURCES)
@pytest.mark.parametrize("current", STATUSES)
def test_unverified_passability_claims_never_change_a_road(source, current):
    result = resolve_status(current, "verified_passable", source)
    assert result.road_status == current
    assert result.recorded_status == "unknown"
    assert result.held


@pytest.mark.parametrize("source", UNVERIFIED_SOURCES)
def test_unverified_sources_cannot_override(source):
    with pytest.raises(InvalidReportError):
        resolve_status("blocked", "verified_passable", source, override=True)


@pytest.mark.parametrize("source", sorted(VERIFYING_SOURCES))
@pytest.mark.parametrize("current", STATUSES)
@pytest.mark.parametrize("reported", STATUSES)
def test_authoritative_override_always_wins(source, current, reported):
    assert resolve_status(current, reported, source, override=True).road_status == reported


@pytest.mark.parametrize(
    ("current", "reported", "expected"),
    [
        ("unknown", "verified_passable", "verified_passable"),
        ("unknown", "blocked", "blocked"),
        ("verified_passable", "blocked", "disputed"),
        ("blocked", "verified_passable", "disputed"),
        ("blocked", "unknown", "blocked"),
        ("verified_passable", "unknown", "unknown"),
        ("disputed", "verified_passable", "disputed"),
        ("disputed", "blocked", "disputed"),
        ("disputed", "unknown", "disputed"),
        ("verified_passable", "disputed", "disputed"),
        ("blocked", "blocked", "blocked"),
    ],
)
def test_scout_reports_without_override(current, reported, expected):
    assert resolve_status(current, reported, "src_scout").road_status == expected
