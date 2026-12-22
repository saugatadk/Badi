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

/** Places closer together than this, about 6 km, would have overlapping labels when zoomed out. */
const CROWDED_DEGREES = 0.055;

/** Puts a place's label on the side facing away from its closest neighbour, or above if both sides are taken. */
export function labelSide(location: Location, others: Location[]): "left" | "right" | "above" {
  const neighbours = others
    .filter(({ id }) => id !== location.id)
    .map((other) => ({
      isEast: other.lon > location.lon,
      distance: scaledDistance([location.lon, location.lat], [other.lon, other.lat]),
    }))
    .sort((a, b) => a.distance - b.distance);
  const closest = neighbours[0];
  if (!closest) return "right";
  const isCrowded = neighbours.some(
    ({ isEast, distance }) => isEast !== closest.isEast && distance < CROWDED_DEGREES,
  );
  if (isCrowded) return "above";
  return closest.isEast ? "left" : "right";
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
