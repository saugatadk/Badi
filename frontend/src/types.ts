// Mirrors the response models in backend/models.py.

export type RoadStatus = "verified_passable" | "blocked" | "unknown" | "disputed";
export type AccessState = "VERIFIED_ACCESS" | "NEEDS_RECON" | "ISOLATED_ON_MAP" | "NO_MAPPED_ROUTE";
export type BridgeStatus = "Washed out" | "Damaged" | "Intact";

export interface Location {
  id: string;
  name: string;
  type: string;
  district: string;
  lat: number;
  lon: number;
  households: number;
  access_state: AccessState | null;
}

export interface Facility {
  id: string;
  name: string;
  location_id: string;
  type: string;
}

export interface Bridge {
  id: string;
  name: string;
  status: string;
  location: string;
  district: string;
  lat: number;
  lon: number;
}

export interface Road {
  id: string;
  name: string;
  u: string;
  v: string;
  length_km: number;
  is_bridge: boolean;
  status: RoadStatus;
  coordinates: [number, number][];
  bridges: Bridge[];
}

export interface Network {
  locations: Location[];
  facilities: Facility[];
  road_segments: Road[];
  is_empty: boolean;
  building_summary: { by_status?: Record<string, number> } | null;
  bridge_summary: Record<string, number>;
}

export interface BridgeCollection {
  features: { properties: Omit<Bridge, "lat" | "lon">; geometry: { coordinates: [number, number] } }[];
}

export interface Mission {
  id: string;
  road_id: string;
  road_name: string;
  priority_score: number;
  reason: string;
  sole_lifeline_count: number;
}

export interface Memory {
  id: string;
  session_id: string;
  agent_role: string;
  event_type: string;
  summary: string;
  road_id: string | null;
  timestamp: string;
}

export interface AffectedSettlement {
  id: string;
  name: string;
  households: number;
  access_with_road: AccessState;
  access_without_road: AccessState;
}

export interface RoadEvidence {
  road: Road;
  endpoints: Location[];
  observations: {
    id: string;
    source_name: string;
    status: RoadStatus;
    note: string;
    timestamp: string;
    is_simulated: boolean;
  }[];
  affected_settlements: AffectedSettlement[];
  settlements_using_road: number;
  cypher_executed: string;
}

export interface FacilityPath {
  location_names: string[];
  road_ids: string[];
  road_names: string[];
  total_km: number;
  facility_name: string;
  unverified_road_ids: string[];
}

export interface SettlementAccess {
  settlement_id: string;
  access_state: AccessState;
  access_reason: string;
  verified_paths: FacilityPath[];
  potential_paths: FacilityPath[];
  cypher_executed: string;
}

export interface ReportRequest {
  road_id: string;
  reported_status: RoadStatus;
  note: string;
  source_id: string;
  override?: boolean;
}

export interface ReportResult {
  road_id: string;
  previous_status: RoadStatus;
  new_status: RoadStatus;
  resolution_reason: string;
  held_for_verification: boolean;
}

export interface AgentReply {
  answer: string;
  agent_role: string;
  tool_called: string | null;
  cypher_executed: string | null;
  supporting_evidence: Record<string, unknown>;
}

export interface ImportResult {
  message: string;
}

export type Selection = { kind: "road" | "settlement" | "bridge"; id: string };
