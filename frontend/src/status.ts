import type { AccessState, Bridge, BridgeStatus, Location, ReportResult, RoadStatus } from "./types";

export const ROAD_STATUSES: RoadStatus[] = ["verified_passable", "blocked", "unknown", "disputed"];
export const ROAD_LABELS: Record<RoadStatus, string> = {
  verified_passable: "Passable",
  blocked: "Blocked",
  unknown: "Unconfirmed",
  disputed: "Disputed",
};

export const BRIDGE_STATUSES: BridgeStatus[] = ["Washed out", "Damaged", "Intact"];

/** Every shape on the map that is not a road. Colour and shape both carry the meaning. */
export type PlaceMark = "reachable" | "unconfirmed" | "cut-off" | "no-route" | "healthcare" | "junction";
export type BridgeMark = "washed-out" | "damaged" | "intact" | "unsurveyed";

export const ACCESS_MARKS: Record<AccessState, PlaceMark> = {
  VERIFIED_ACCESS: "reachable",
  NEEDS_RECON: "unconfirmed",
  ISOLATED_ON_MAP: "cut-off",
  NO_MAPPED_ROUTE: "no-route",
};

export const PLACE_LABELS: Record<PlaceMark, string> = {
  reachable: "Can reach healthcare",
  unconfirmed: "Route unconfirmed",
  "cut-off": "Cut off",
  "no-route": "No mapped route",
  healthcare: "Healthcare on site",
  junction: "Junction",
};

export function placeMark(location: Location): PlaceMark {
  if (location.type === "facility_hub") return "healthcare";
  return location.access_state ? ACCESS_MARKS[location.access_state] : "junction";
}

export function bridgeMark(bridge: Pick<Bridge, "status">): BridgeMark {
  if (bridge.status === "Washed out") return "washed-out";
  if (bridge.status === "Damaged") return "damaged";
  return bridge.status === "Intact" ? "intact" : "unsurveyed";
}

export function describeReport(result: ReportResult): string {
  if (result.held_for_verification) {
    const status = ROAD_LABELS[result.new_status].toLowerCase();
    return `Report logged. The road stays ${status} until a field scout confirms it.`;
  }
  return result.previous_status === result.new_status
    ? `Report logged. The road is still ${ROAD_LABELS[result.new_status].toLowerCase()}.`
    : `Report logged. The road is now ${ROAD_LABELS[result.new_status].toLowerCase()}.`;
}

export function formatTime(timestamp: string): string {
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime())
    ? timestamp
    : date.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
