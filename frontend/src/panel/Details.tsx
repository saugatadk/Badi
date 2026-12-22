import type { ReactNode } from "react";
import { useApi } from "../api";
import { ACCESS_MARKS, bridgeMark, formatTime, PLACE_LABELS, placeMark, ROAD_LABELS } from "../status";
import type {
  AccessState,
  Bridge,
  FacilityPath,
  Network,
  RoadEvidence,
  Selection,
  SettlementAccess,
} from "../types";
import { BridgeSymbol, PlaceSymbol, RoadMark } from "../ui/Marks";
import { Queries } from "../ui/Queries";
import { ReportForm } from "./ReportForm";

interface DetailsProps {
  selection: Selection | null;
  network: Network;
  bridges: Bridge[];
  revision: number;
  onSelect: (selection: Selection) => void;
  onChanged: () => void;
}

export function Details({ selection, ...props }: DetailsProps) {
  if (!selection) {
    return (
      <>
        <h2>Nothing selected</h2>
        <p className="muted">
          Pick a road, bridge or place on the map to see its evidence and file a report.
        </p>
      </>
    );
  }
  if (selection.kind === "road") return <RoadDetails key={selection.id} id={selection.id} {...props} />;
  if (selection.kind === "settlement") return <PlaceDetails id={selection.id} {...props} />;
  return <BridgeDetails id={selection.id} {...props} />;
}

type ViewProps = Omit<DetailsProps, "selection"> & { id: string };

function RoadDetails({ id, bridges, revision, onSelect, onChanged }: ViewProps) {
  const { data, error } = useApi<RoadEvidence>(`/api/roads/${encodeURIComponent(id)}`, revision);
  if (!data) return <p className={error ? "error" : "muted"}>{error ?? "Loading the road…"}</p>;
  const { road, endpoints, observations, affected_settlements: affected } = data;
  const surveyed = new Set(bridges.map((bridge) => bridge.id));

  return (
    <>
      <h2>{road.name}</h2>
      <p className={`status ${road.status}`}>
        <RoadMark status={road.status} />
        {ROAD_LABELS[road.status]}
      </p>
      <p className="muted">
        {endpoints.map((end) => end.name).join(" to ")}, {road.length_km} km
        {road.is_bridge && ", crosses a major bridge"}
      </p>

      <Section title={road.status === "blocked" ? "What this closure costs" : "If this road closes"}>
        {affected.length === 0 ? (
          <p>No place loses healthcare access quality, because other routes remain.</p>
        ) : (
          <ul className="rows">
            {affected.map((place) => (
              <li key={place.id}>
                <button type="button" onClick={() => onSelect({ kind: "settlement", id: place.id })}>
                  <span>{place.name}</span>
                  <span className="muted">{place.households.toLocaleString()} households</span>
                  <span className="change">
                    <Access state={place.access_with_road} /> <span aria-hidden="true">→</span>
                    <span className="visually-hidden">becomes</span>{" "}
                    <Access state={place.access_without_road} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="muted">
          {data.settlements_using_road} {data.settlements_using_road === 1 ? "place has" : "places have"} at
          least one route over this road.
        </p>
      </Section>

      <Section title="File a report">
        <ReportForm roadId={road.id} onRecorded={onChanged} />
      </Section>

      <Section title="Field reports">
        {observations.length === 0 && <p>No reports yet.</p>}
        <ol className="log">
          {observations.map((report) => (
            <li key={report.id}>
              <p className="log-meta">
                <time dateTime={report.timestamp}>{formatTime(report.timestamp)}</time> {report.source_name},{" "}
                {ROAD_LABELS[report.status].toLowerCase()}
                {report.is_simulated && " (simulated)"}
              </p>
              <p>{report.note}</p>
            </li>
          ))}
        </ol>
      </Section>

      {road.bridges.length > 0 && (
        <Section title={`Bridges on this road (${road.bridges.length})`}>
          <ul className="rows">
            {road.bridges.map((bridge) => (
              <li key={bridge.id}>
                <button
                  type="button"
                  disabled={!surveyed.has(bridge.id)}
                  onClick={() => onSelect({ kind: "bridge", id: bridge.id })}
                >
                  <span>{bridge.name}</span>
                  <span className={`status ${bridgeMark(bridge)}`}>
                    <BridgeSymbol mark={bridgeMark(bridge)} />
                    {bridge.status}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Queries cypher={data.cypher_executed} />
    </>
  );
}

function PlaceDetails({ id, network, revision, onSelect }: ViewProps) {
  const location = network.locations.find((item) => item.id === id);
  // The API reports healthcare access for settlements. Hubs have healthcare on site.
  const path = location?.type === "settlement" ? `/api/settlements/${encodeURIComponent(id)}/access` : null;
  const { data, error } = useApi<SettlementAccess>(path, revision);
  if (!location) return <p>This place is no longer in the network.</p>;
  const mark = placeMark(location);
  const facilities = network.facilities.filter((facility) => facility.location_id === id);
  const roads = network.road_segments.filter((road) => road.u === id || road.v === id);
  const paths = data ? [...data.verified_paths, ...data.potential_paths] : [];

  return (
    <>
      <h2>{location.name}</h2>
      <p className={`status ${mark}`}>
        <PlaceSymbol mark={mark} />
        {PLACE_LABELS[mark]}
      </p>
      <p className="muted">
        {location.households.toLocaleString()} households{location.district && `, ${location.district}`}
      </p>
      {facilities.length > 0 && (
        <Section title="Healthcare here">
          <ul className="rows">
            {facilities.map((facility) => (
              <li key={facility.id}>{facility.name}</li>
            ))}
          </ul>
        </Section>
      )}
      {path && (
        <Section title="Routes to healthcare">
          {error && <p className="error">{error}</p>}
          {!data && !error && <p className="muted">Tracing routes…</p>}
          {data && <p>{data.access_reason}</p>}
          <ul className="routes">
            {paths.map((route) => (
              <Route key={route.road_ids.join()} route={route} onSelect={onSelect} />
            ))}
          </ul>
        </Section>
      )}
      <Section title="Roads from here">
        <ul className="rows">
          {roads.map((road) => (
            <li key={road.id}>
              <button type="button" onClick={() => onSelect({ kind: "road", id: road.id })}>
                <span>{road.name}</span>
                <span className={`status ${road.status}`}>
                  <RoadMark status={road.status} />
                  {ROAD_LABELS[road.status]}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </Section>
      {data && <Queries cypher={data.cypher_executed} />}
    </>
  );
}

function Route({ route, onSelect }: { route: FacilityPath; onSelect: DetailsProps["onSelect"] }) {
  const unverified = new Set(route.unverified_road_ids);
  return (
    <li>
      <p>
        <strong>{route.facility_name}</strong>, {route.total_km} km
      </p>
      <ol>
        {route.road_ids.map((roadId, index) => (
          <li key={roadId}>
            <button type="button" className="link" onClick={() => onSelect({ kind: "road", id: roadId })}>
              {route.road_names[index]}
            </button>
            {unverified.has(roadId) && <span className="status unknown">not confirmed</span>}
          </li>
        ))}
      </ol>
    </li>
  );
}

function BridgeDetails({ id, network, bridges, onSelect }: ViewProps) {
  const bridge = bridges.find((item) => item.id === id);
  if (!bridge) return <p>This bridge is no longer in the network.</p>;
  const roads = network.road_segments.filter((road) => road.bridges.some((item) => item.id === id));
  const place = [bridge.location, bridge.district].filter(Boolean).join(", ");

  return (
    <>
      <h2>{bridge.name}</h2>
      <p className={`status ${bridgeMark(bridge)}`}>
        <BridgeSymbol mark={bridgeMark(bridge)} />
        {bridge.status}
      </p>
      <p className="muted">
        {place && `${place}, `}
        {bridge.lat.toFixed(4)}° N, {bridge.lon.toFixed(4)}° E
      </p>
      <Section title="On the network">
        {roads.length === 0 && <p>This bridge is not on any road in the network.</p>}
        <ul className="rows">
          {roads.map((road) => (
            <li key={road.id}>
              <button type="button" onClick={() => onSelect({ kind: "road", id: road.id })}>
                <span>{road.name}</span>
                <span className={`status ${road.status}`}>
                  <RoadMark status={road.status} />
                  {ROAD_LABELS[road.status]}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Source">
        <p>
          Humanitarian OpenStreetMap Team flood damage survey. Reports filed here don't change bridge records.
        </p>
      </Section>
    </>
  );
}

function Access({ state }: { state: AccessState }) {
  const mark = ACCESS_MARKS[state];
  return <span className={`status ${mark}`}>{PLACE_LABELS[mark].toLowerCase()}</span>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3>{title}</h3>
      {children}
    </section>
  );
}
