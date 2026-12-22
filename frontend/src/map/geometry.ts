import type { Location, Road } from "../types";

type Point = [longitude: number, latitude: number];

/** Degrees of longitude shrink away from the equator. This scales them to match latitude. */
function scaledDistance([x1, y1]: Point, [x2, y2]: Point): number {
  return Math.hypot((x1 - x2) * Math.cos((y1 * Math.PI) / 180), y1 - y2);
}

export function nearestRoad(roads: Road[], point: Point): Road | undefined {
  let best: { road: Road; distance: number } | undefined;
  for (const road of roads) {
    for (const vertex of road.coordinates) {
      const distance = scaledDistance(point, vertex);
      if (!best || distance < best.distance) best = { road, distance };
    }
  }
  return best?.road;
}

/** A label can run into another place that is about level with it and at most this far away. */
const LABEL_WIDTH_DEGREES = 0.06;
const LABEL_HEIGHT_DEGREES = 0.02;

/** Picks the side of a place where its name does not run into a neighbour. */
export function labelSide(location: Location, others: Location[]): "left" | "right" | "above" {
  const offsets = others
    .filter(({ id, lat }) => id !== location.id && Math.abs(lat - location.lat) < LABEL_HEIGHT_DEGREES)
    .map(({ lon }) => lon - location.lon);
  const isTakenRight = offsets.some((offset) => offset >= 0 && offset < LABEL_WIDTH_DEGREES);
  const isTakenLeft = offsets.some((offset) => offset <= 0 && offset > -LABEL_WIDTH_DEGREES);
  if (!isTakenRight) return "right";
  return isTakenLeft ? "above" : "left";
}

/** The south-west and north-east corners of everything on the map. */
export function boundsOf(locations: Location[], roads: Road[]): [Point, Point] | null {
  const points: Point[] = [
    ...locations.map((location): Point => [location.lon, location.lat]),
    ...roads.flatMap((road) => road.coordinates),
  ];
  const first = points[0];
  if (!first) return null;
  const low: Point = [...first];
  const high: Point = [...first];
  for (const [lon, lat] of points) {
    low[0] = Math.min(low[0], lon);
    low[1] = Math.min(low[1], lat);
    high[0] = Math.max(high[0], lon);
    high[1] = Math.max(high[1], lat);
  }
  return [low, high];
}
