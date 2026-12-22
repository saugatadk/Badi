import type { BridgeMark, PlaceMark } from "../status";
import type { RoadStatus } from "../types";

/** The road line styles used on the map, drawn small. */
export function RoadMark({ status }: { status: RoadStatus }) {
  return (
    <svg className={`mark road-mark ${status}`} viewBox="0 0 28 12" width="28" height="12" aria-hidden="true">
      <path d="M1 6h26" />
      {status === "blocked" && <path className="ticks" d="M7 1v10M14 1v10M21 1v10" />}
    </svg>
  );
}

export function PlaceSymbol({ mark }: { mark: PlaceMark }) {
  return (
    <svg className={`mark place-mark ${mark}`} viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      {mark === "healthcare" ? (
        <>
          <rect x="2" y="2" width="16" height="16" rx="3" />
          <path d="M10 5.5v9M5.5 10h9" />
        </>
      ) : (
        <circle cx="10" cy="10" r={mark === "junction" ? 4 : 7} />
      )}
      {mark === "cut-off" && <path d="M6 10h8" />}
    </svg>
  );
}

export function BridgeSymbol({ mark }: { mark: BridgeMark }) {
  return (
    <svg className={`mark bridge-mark ${mark}`} viewBox="0 0 14 14" width="14" height="14" aria-hidden="true">
      {mark === "washed-out" && <path className="outline" d="M3 3l8 8M11 3l-8 8" />}
      {mark === "washed-out" && <path d="M3 3l8 8M11 3l-8 8" />}
      {mark === "damaged" && <path d="M7 2l5.5 10h-11z" />}
      {(mark === "intact" || mark === "unsurveyed") && <circle cx="7" cy="7" r="3.5" />}
    </svg>
  );
}
