"""Pydantic models: graph entities, the import format, and API requests and responses."""

from collections import Counter
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

RoadStatus = Literal["verified_passable", "blocked", "unknown", "disputed"]
AccessState = Literal["VERIFIED_ACCESS", "NEEDS_RECON", "ISOLATED_ON_MAP", "NO_MAPPED_ROUTE"]

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
SessionId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
SourceId = Annotated[str, StringConstraints(pattern=r"^src_[a-z0-9_]{1,40}$")]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


# Graph entities


class Location(BaseModel):
    id: str
    name: str
    type: str
    district: str
    lat: float
    lon: float
    households: int
    access_state: AccessState | None = None
    access_reason: str | None = None
    verified_paths_count: int = 0
    potential_paths_count: int = 0


class Facility(BaseModel):
    id: str
    name: str
    location_id: str
    type: str
    importance_weight: float


class Bridge(BaseModel):
    id: str
    name: str
    status: str
    location: str = ""
    district: str = ""
    lat: float
    lon: float


class Road(BaseModel):
    id: str
    name: str
    u: str
    v: str
    length_km: float
    is_bridge: bool
    status: RoadStatus
    coordinates: list[list[float]] = []
    bridges: list[Bridge] = []
    bridge_count: int = 0


class Observation(BaseModel):
    id: str
    road_id: str
    source_id: str
    source_name: str
    status: RoadStatus
    note: str
    timestamp: str
    is_simulated: bool = False


class Mission(BaseModel):
    id: str
    road_id: str
    road_name: str
    priority_score: float
    reason: str
    sole_lifeline_count: int = 0
    total_dependent_count: int = 0
    status: str = "proposed"
    timestamp: str


class Memory(BaseModel):
    id: str
    session_id: str
    agent_role: str
    event_type: str
    summary: str
    road_id: str | None = None
    timestamp: str


class FacilityPath(BaseModel):
    """One route from a settlement to a healthcare facility that crosses no blocked road."""

    locations: list[str]
    location_names: list[str]
    road_ids: list[str]
    road_names: list[str]
    total_km: float
    facility_id: str
    facility_name: str
    facility_weight: float
    unverified_road_ids: list[str] = []


# Import format


class SourceRecord(BaseModel):
    id: Identifier
    name: Name
    url: str = ""
    license: str = ""


class LocationRecord(BaseModel):
    id: Identifier
    name: Name
    type: Identifier = "settlement"
    district: str = ""
    lat: Latitude
    lon: Longitude
    households: int = Field(default=0, ge=0)


class FacilityRecord(BaseModel):
    id: Identifier
    name: Name
    location_id: Identifier
    type: Identifier = "hospital"
    importance_weight: float = Field(default=1.5, ge=0, le=5)


class BridgeRecord(BaseModel):
    id: Identifier | None = None
    name: Name
    status: str = "Unknown"
    location: str = ""
    district: str = ""
    lat: Latitude
    lon: Longitude


class InitialObservation(BaseModel):
    source_id: SourceId = "src_ndrrma"
    status: RoadStatus | None = None
    note: str = "Initial observation"
    timestamp: str | None = None


class RoadRecord(BaseModel):
    id: Identifier
    name: Name
    u: Identifier
    v: Identifier
    length_km: float = Field(gt=0)
    is_bridge: bool = False
    status: RoadStatus = "unknown"
    coordinates: list[Annotated[list[float], Field(min_length=2)]] = []
    bridges: list[BridgeRecord] = []
    initial_observation: InitialObservation | None = None


class Dataset(BaseModel):
    """A validated topology. Building one touches no database."""

    sources: list[SourceRecord] = []
    locations: list[LocationRecord] = Field(min_length=1)
    facilities: list[FacilityRecord] = []
    road_segments: list[RoadRecord] = []
    bridges: list[BridgeRecord] = []
    building_damage_summary: dict[str, Any] | None = None

    @model_validator(mode="after")
    def check_references(self) -> "Dataset":
        problems: list[str] = []
        ids = {
            "source": [record.id for record in self.sources],
            "location": [record.id for record in self.locations],
            "facility": [record.id for record in self.facilities],
            "road": [record.id for record in self.road_segments],
        }
        for label, keys in ids.items():
            duplicates = [key for key, count in Counter(keys).items() if count > 1]
            problems += [f"duplicate {label} id '{key}'" for key in duplicates]

        known = {location.id for location in self.locations}
        for road in self.road_segments:
            problems += [
                f"road '{road.id}' ends at unknown location '{end}'" for end in (road.u, road.v) if end not in known
            ]
        for facility in self.facilities:
            if facility.location_id not in known:
                problems.append(f"facility '{facility.id}' is at unknown location '{facility.location_id}'")
        if problems:
            raise ValueError("; ".join(problems[:10]))
        return self


# API requests


class ObservationRequest(BaseModel):
    road_id: Identifier
    reported_status: RoadStatus
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    source_id: SourceId = "src_operator"
    is_simulated: bool = False
    override: bool = False
    session_id: SessionId = "ops_session"


class AgentQueryRequest(BaseModel):
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    session_id: SessionId = "ops_session"


# API responses


class ObservationResponse(BaseModel):
    observation_id: str
    memory_id: str
    road_id: str
    recorded_status: RoadStatus
    previous_status: RoadStatus
    new_status: RoadStatus
    resolution_reason: str
    held_for_verification: bool
    missions_count: int
    timestamp: str


class AffectedSettlement(BaseModel):
    id: str
    name: str
    households: int
    access_with_road: AccessState
    access_without_road: AccessState


class RoadImpact(BaseModel):
    """What closing one road changes, compared with the same network with that road open."""

    road_id: str
    road_name: str
    road_status: RoadStatus
    affected_settlements: list[AffectedSettlement]
    affected_count: int
    isolated_count: int
    total_households_affected: int
    settlements_using_road: int


class SettlementAccess(BaseModel):
    settlement_id: str
    settlement_name: str
    households: int
    district: str
    access_state: AccessState
    access_reason: str
    verified_paths: list[FacilityPath]
    potential_paths: list[FacilityPath]


class SettlementAccessResponse(SettlementAccess):
    cypher_executed: str


class RoadEvidence(BaseModel):
    road: Road
    endpoints: list[Location]
    observations: list[Observation]
    memories: list[Memory]
    affected_settlements: list[AffectedSettlement]
    settlements_using_road: int


class RoadEvidenceResponse(RoadEvidence):
    cypher_executed: str


class AgentQueryResponse(BaseModel):
    answer: str
    agent_role: str
    tool_called: str | None = None
    cypher_executed: str | None = None
    supporting_evidence: dict[str, Any] = {}
    memory_id: str | None = None


class KPISummary(BaseModel):
    verified_settlements: int
    needs_recon_settlements: int
    isolated_settlements: int
    verified_roads: int
    unknown_roads: int
    blocked_roads: int
    disputed_roads: int
    active_missions: int
    episodic_memories: int


class NetworkResponse(BaseModel):
    locations: list[Location]
    facilities: list[Facility]
    road_segments: list[Road]
    kpis: KPISummary
    is_empty: bool
    building_summary: dict[str, Any] | None
    bridge_summary: dict[str, int]
    timestamp: str


class GraphWipeResponse(BaseModel):
    status: Literal["wiped"] = "wiped"
    nodes_deleted: int
    timestamp: str


class GraphImportResponse(BaseModel):
    status: Literal["success"] = "success"
    message: str
    imported_counts: dict[str, int]
    timestamp: str
