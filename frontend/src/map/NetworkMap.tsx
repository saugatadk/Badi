import {
  AttributionControl,
  addProtocol,
  FullscreenControl,
  type GeoJSONSource,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { bridgeMark, PLACE_LABELS, placeMark } from "../status";
import type { Bridge, Network, Road, Selection } from "../types";
import { BridgeSymbol, PlaceSymbol } from "../ui/Marks";
import { boundsOf, labelSide, nearestRoad } from "./geometry";
import {
  createStyle,
  ROAD_HIT_LAYER,
  ROADS_SOURCE,
  SELECTED_LAYER,
  SURVEY_LAYERS,
  selectedFilter,
} from "./style";

setWorkerUrl(workerUrl);
addProtocol("pmtiles", new Protocol().tile);

const HIT_RADIUS_PX = 5;
const PANEL_WIDTH_PX = 424;
const WIDE_SCREEN = "(min-width: 761px)";

interface NetworkMapProps {
  network: Network;
  bridges: Bridge[];
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
  showSurvey: boolean;
  panelOpen: boolean;
  /** Changing this number zooms the map back to the whole network. */
  fitRequest: number;
}

export default function NetworkMap(props: NetworkMapProps) {
  const { network, bridges, selection, onSelect, showSurvey, panelOpen, fitRequest } = props;
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [failure, setFailure] = useState("");

  // Map event handlers are attached once, and read the current props from here.
  const latest = useRef(props);
  latest.current = props;

  useEffect(() => {
    if (!container.current) return;
    let created: MapLibreMap;
    try {
      created = new MapLibreMap({
        container: container.current,
        style: createStyle(window.location.origin),
        center: [85.26, 28.08],
        zoom: 9.5,
        attributionControl: false,
      });
    } catch {
      setFailure("The map needs WebGL, which this browser has turned off. The panel still works.");
      return;
    }
    created.addControl(new NavigationControl(), "top-left");
    created.addControl(new FullscreenControl(), "top-left");
    created.addControl(new AttributionControl({ compact: false }), "bottom-left");
    attachPointer(created, latest);
    created.on("load", () => {
      created.setPadding(panelPadding(latest.current.panelOpen));
      setMap(created);
    });
    return () => {
      setMap(null);
      created.remove();
    };
  }, []);

  useEffect(() => {
    map?.getSource<GeoJSONSource>(ROADS_SOURCE)?.setData({
      type: "FeatureCollection",
      features: network.road_segments
        .filter((road) => road.coordinates.length > 1)
        .map(({ id, status, is_bridge, coordinates }) => ({
          type: "Feature",
          properties: { id, status, is_bridge },
          geometry: { type: "LineString", coordinates },
        })),
    });
  }, [map, network]);

  const selectedRoad = selection?.kind === "road" ? selection.id : "";
  useEffect(() => {
    map?.setFilter(SELECTED_LAYER, selectedFilter(selectedRoad));
  }, [map, selectedRoad]);

  useEffect(() => {
    for (const layer of SURVEY_LAYERS) {
      map?.setLayoutProperty(layer, "visibility", showSurvey ? "visible" : "none");
    }
  }, [map, showSurvey]);

  useEffect(() => {
    map?.easeTo({ padding: panelPadding(panelOpen), duration: 350 });
  }, [map, panelOpen]);

  const fit = useCallback(() => {
    const { locations, road_segments } = latest.current.network;
    const bounds = boundsOf(locations, road_segments);
    // Clear of the header, the key, the attribution, and the names of the easternmost places.
    const padding = isWideScreen()
      ? { top: 90, bottom: 50, left: 280, right: 130 }
      : { top: 24, bottom: 56, left: 60, right: 90 };
    if (bounds) map?.fitBounds(bounds, { padding, maxZoom: 12 });
  }, [map]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new request means "fit again".
  useEffect(() => fit(), [fit, fitRequest]);

  // Bring a selection made in the panel into view, without moving a map that already shows it.
  useEffect(() => {
    if (!map || !selection) return;
    const point = locate(selection, latest.current);
    if (point && !isVisible(map, point)) map.easeTo({ center: point, duration: 600 });
  }, [map, selection]);

  const isSelected = (kind: Selection["kind"], id: string) => selection?.kind === kind && selection.id === id;

  return (
    <>
      <section ref={container} className="map" aria-label="Map of the road network" />
      {failure && <p className="map-failure">{failure}</p>}
      {map &&
        bridges.map((bridge) => (
          <MapMarker key={bridge.id} map={map} lon={bridge.lon} lat={bridge.lat} layer="bridge">
            <button
              type="button"
              className="bridge-marker"
              aria-label={`${bridge.name}, bridge, ${bridge.status.toLowerCase()}`}
              aria-pressed={isSelected("bridge", bridge.id)}
              onClick={() => onSelect({ kind: "bridge", id: bridge.id })}
            >
              <BridgeSymbol mark={bridgeMark(bridge)} />
              <span className="marker-label">{bridge.name}</span>
            </button>
          </MapMarker>
        ))}
      {map &&
        network.locations.map((location) => (
          <MapMarker key={location.id} map={map} lon={location.lon} lat={location.lat} layer="place">
            <button
              type="button"
              className={`place-marker label-${labelSide(location, network.locations)}`}
              aria-label={`${location.name}, ${PLACE_LABELS[placeMark(location)].toLowerCase()}`}
              aria-pressed={isSelected("settlement", location.id)}
              onClick={() => onSelect({ kind: "settlement", id: location.id })}
            >
              <PlaceSymbol mark={placeMark(location)} />
              <span className="marker-label">{location.name}</span>
            </button>
          </MapMarker>
        ))}
    </>
  );
}

interface MapMarkerProps {
  map: MapLibreMap;
  lon: number;
  lat: number;
  layer: "bridge" | "place";
  children: ReactNode;
}

/** Lets React render the contents of a MapLibre marker. */
function MapMarker({ map, lon, lat, layer, children }: MapMarkerProps) {
  const [element] = useState(() => document.createElement("div"));
  useEffect(() => {
    element.classList.add(`marker-${layer}`);
    const marker = new Marker({ element }).setLngLat([lon, lat]).addTo(map);
    return () => {
      marker.remove();
    };
  }, [map, element, lon, lat, layer]);
  return createPortal(children, element);
}

function attachPointer(map: MapLibreMap, latest: { current: NetworkMapProps }) {
  const featuresNear = ({ x, y }: { x: number; y: number }, layers: string[]) =>
    map.queryRenderedFeatures(
      [
        [x - HIT_RADIUS_PX, y - HIT_RADIUS_PX],
        [x + HIT_RADIUS_PX, y + HIT_RADIUS_PX],
      ],
      { layers: layers.filter((layer) => map.getLayer(layer)) },
    );

  map.on("click", ({ point, lngLat, originalEvent }) => {
    // Clicks on markers and popups also arrive here, and have handlers of their own.
    if (originalEvent.target !== map.getCanvas()) return;
    const [road] = featuresNear(point, [ROAD_HIT_LAYER]);
    if (road) {
      latest.current.onSelect({ kind: "road", id: String(road.properties.id) });
      return;
    }
    const [feature] = featuresNear(point, SURVEY_LAYERS);
    if (!feature) return;
    const popup = new Popup({ offset: 8 }).setLngLat(lngLat);
    const nearest = nearestRoad(latest.current.network.road_segments, [lngLat.lng, lngLat.lat]);
    popup
      .setDOMContent(
        surveyPopup(feature.properties, nearest, (id) => {
          popup.remove();
          latest.current.onSelect({ kind: "road", id });
        }),
      )
      .addTo(map);
  });

  map.on("mousemove", ({ point }) => {
    const hit = featuresNear(point, [ROAD_HIT_LAYER, ...SURVEY_LAYERS]).length > 0;
    map.getCanvas().style.cursor = hit ? "pointer" : "";
  });
}

/** Built with textContent, because names come from OpenStreetMap and may contain anything. */
function surveyPopup(
  properties: Record<string, unknown>,
  nearest: Road | undefined,
  onSelect: (roadId: string) => void,
): HTMLElement {
  const root = document.createElement("div");
  const add = (tag: string, text: string) => {
    const element = document.createElement(tag);
    element.textContent = text;
    root.append(element);
    return element;
  };
  const category = String(properties.category ?? "feature").replaceAll("_", " ");
  add("strong", String(properties.name ?? properties.name_en ?? "Unnamed feature"));
  add(
    "p",
    `HOT survey, ${category}${properties.status ? `, ${String(properties.status).toLowerCase()}` : ""}`,
  );
  if (nearest) add("button", "Show the nearest network road").onclick = () => onSelect(nearest.id);
  return root;
}

function locate(selection: Selection, { network, bridges }: NetworkMapProps): [number, number] | undefined {
  if (selection.kind === "road") {
    const line = network.road_segments.find((road) => road.id === selection.id)?.coordinates;
    return line?.[Math.floor(line.length / 2)];
  }
  const place = [...network.locations, ...bridges].find(({ id }) => id === selection.id);
  return place && [place.lon, place.lat];
}

const isWideScreen = () => window.matchMedia(WIDE_SCREEN).matches;

/** Room for the panel, which floats over the right of the map on wide screens. */
function panelPadding(panelOpen: boolean) {
  return { top: 0, bottom: 0, left: 0, right: panelOpen && isWideScreen() ? PANEL_WIDTH_PX : 0 };
}

function isVisible(map: MapLibreMap, point: [number, number]): boolean {
  const { x, y } = map.project(point);
  const { clientWidth, clientHeight } = map.getContainer();
  return x > 20 && y > 20 && x < clientWidth - (map.getPadding().right ?? 0) - 20 && y < clientHeight - 20;
}
