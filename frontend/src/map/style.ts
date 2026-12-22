import type { ExpressionSpecification, FilterSpecification, StyleSpecification } from "maplibre-gl";
import type { RoadStatus } from "../types";

export const ROADS_SOURCE = "network-roads";
export const ROAD_HIT_LAYER = "road-casing";
export const SELECTED_LAYER = "road-selected";
export const SURVEY_LAYERS = ["survey-roads", "survey-bridges", "survey-destroyed"];

// Keep these in step with the custom properties in styles/base.css.
const COLOURS: Record<RoadStatus, string> = {
  verified_passable: "#5fd3a2",
  blocked: "#ff6a5c",
  unknown: "#f2b84b",
  disputed: "#c79bff",
};

const round = { "line-join": "round", "line-cap": "round" } as const;
const roadWidth = (bridge: number, road: number): ExpressionSpecification => [
  "case",
  ["get", "is_bridge"],
  bridge,
  road,
];
const withStatus = (status: RoadStatus): FilterSpecification => ["==", ["get", "status"], status];
const surveyLines = (category: string): FilterSpecification => [
  "all",
  ["==", ["geometry-type"], "LineString"],
  ["==", ["get", "category"], category],
];
const survey = { type: "line", source: "survey", "source-layer": "hot_flood_npl" } as const;
const road = { type: "line", source: ROADS_SOURCE } as const;

export function selectedFilter(roadId: string): FilterSpecification {
  return ["==", ["get", "id"], roadId];
}

export function createStyle(origin: string): StyleSpecification {
  return {
    version: 8,
    sources: {
      satellite: {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        maxzoom: 18,
        attribution: "Imagery: Esri, Maxar, Earthstar Geographics, GIS User Community",
      },
      survey: {
        type: "vector",
        url: `pmtiles://${origin}/hot_flood_npl.pmtiles`,
        attribution: "Survey: HOT, © OpenStreetMap contributors",
      },
      [ROADS_SOURCE]: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
    },
    layers: [
      { id: "ground", type: "background", paint: { "background-color": "#1b2524" } },
      {
        id: "satellite",
        type: "raster",
        source: "satellite",
        // Slightly muted, so that the network stands out from the forest.
        paint: { "raster-saturation": -0.35, "raster-brightness-max": 0.82 },
      },
      {
        ...survey,
        id: "survey-roads",
        filter: surveyLines("roads"),
        paint: { "line-color": "#e8ebe4", "line-width": 1, "line-opacity": 0.35 },
      },
      {
        ...survey,
        id: "survey-bridges",
        filter: surveyLines("bridges"),
        paint: { "line-color": "#e8ebe4", "line-width": 3, "line-opacity": 0.7 },
      },
      {
        ...survey,
        id: "survey-destroyed",
        filter: surveyLines("destroyed_features"),
        paint: { "line-color": COLOURS.blocked, "line-width": 2.5, "line-dasharray": [2, 2] },
      },
      {
        ...road,
        id: ROAD_HIT_LAYER,
        layout: round,
        paint: { "line-color": "#10171a", "line-width": roadWidth(8.5, 7) },
      },
      {
        ...road,
        id: SELECTED_LAYER,
        filter: selectedFilter(""),
        layout: round,
        paint: { "line-color": "#ffffff", "line-width": roadWidth(14, 12) },
      },
      {
        ...road,
        id: "road-passable",
        filter: withStatus("verified_passable"),
        layout: round,
        paint: { "line-color": COLOURS.verified_passable, "line-width": roadWidth(5, 3.8) },
      },
      {
        ...road,
        id: "road-blocked",
        filter: withStatus("blocked"),
        layout: round,
        paint: { "line-color": COLOURS.blocked, "line-width": roadWidth(4, 3) },
      },
      {
        ...road,
        id: "road-blocked-ticks",
        filter: withStatus("blocked"),
        paint: { "line-color": COLOURS.blocked, "line-width": 11, "line-dasharray": [0.22, 1.1] },
      },
      {
        ...road,
        id: "road-unknown",
        filter: withStatus("unknown"),
        paint: {
          "line-color": COLOURS.unknown,
          "line-width": roadWidth(5, 3.8),
          "line-dasharray": [2.2, 1.3],
        },
      },
      {
        ...road,
        id: "road-disputed",
        filter: withStatus("disputed"),
        paint: {
          "line-color": COLOURS.disputed,
          "line-width": roadWidth(5, 3.8),
          "line-dasharray": [0.9, 0.9],
        },
      },
    ],
  };
}
