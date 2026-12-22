import {
  BRIDGE_STATUSES,
  bridgeMark,
  PLACE_LABELS,
  type PlaceMark,
  placeMark,
  ROAD_LABELS,
  ROAD_STATUSES,
} from "../status";
import type { Network } from "../types";
import { BridgeSymbol, PlaceSymbol, RoadMark } from "../ui/Marks";

const ALWAYS_LISTED: PlaceMark[] = ["reachable", "unconfirmed", "cut-off", "healthcare"];

interface MapKeyProps {
  network: Network;
  hiddenBridges: ReadonlySet<string>;
  onToggleBridges: (status: string) => void;
  showSurvey: boolean;
  onToggleSurvey: () => void;
  onFit: () => void;
}

/** Legend, live counts and layer switches in one place. */
export function MapKey(props: MapKeyProps) {
  const { network, hiddenBridges, onToggleBridges, showSurvey, onToggleSurvey, onFit } = props;
  const places = network.locations.map(placeMark);
  const placeCount = (mark: PlaceMark) => places.filter((place) => place === mark).length;
  const marks = (Object.keys(PLACE_LABELS) as PlaceMark[]).filter(
    (mark) => ALWAYS_LISTED.includes(mark) || placeCount(mark) > 0,
  );

  return (
    <details className="map-key surface" open={window.innerWidth > 760 && window.innerHeight > 700}>
      <summary>Map key</summary>
      <h3>Roads</h3>
      <ul>
        {ROAD_STATUSES.map((status) => (
          <li key={status}>
            <RoadMark status={status} />
            {ROAD_LABELS[status]}
            <b>{network.road_segments.filter((road) => road.status === status).length}</b>
          </li>
        ))}
      </ul>
      <h3>Places</h3>
      <ul>
        {marks.map((mark) => (
          <li key={mark}>
            <PlaceSymbol mark={mark} />
            {PLACE_LABELS[mark]}
            <b>{placeCount(mark)}</b>
          </li>
        ))}
      </ul>
      <h3>Bridges</h3>
      <ul>
        {BRIDGE_STATUSES.map((status) => (
          <li key={status}>
            <label>
              <BridgeSymbol mark={bridgeMark({ status })} />
              {status}
              <b>{network.bridge_summary[status] ?? 0}</b>
              <input
                type="checkbox"
                checked={!hiddenBridges.has(status)}
                onChange={() => onToggleBridges(status)}
                aria-label={`Show ${status.toLowerCase()} bridges`}
              />
            </label>
          </li>
        ))}
        <li>
          <label>
            <span className="survey-mark" />
            HOT survey lines
            <input type="checkbox" checked={showSurvey} onChange={onToggleSurvey} />
          </label>
        </li>
      </ul>
      <button type="button" onClick={onFit}>
        Show whole network
      </button>
    </details>
  );
}
