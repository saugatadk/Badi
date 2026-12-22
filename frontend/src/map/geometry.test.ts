import { expect, test } from "vitest";
import type { Location, Road } from "../types";
import { boundsOf, labelSide, nearestRoad } from "./geometry";

const place = (id: string, lon: number, lat = 28) => ({ id, lon, lat }) as Location;
const road = (id: string, ...coordinates: [number, number][]) => ({ id, coordinates }) as Road;

test("finds the road closest to a point", () => {
  const roads = [road("west", [85.1, 28], [85.2, 28]), road("east", [85.4, 28], [85.5, 28])];
  expect(nearestRoad(roads, [85.24, 28.01])?.id).toBe("west");
  expect(nearestRoad([], [85, 28])).toBeUndefined();
});

test("labels avoid neighbouring places", () => {
  const [west, middle, east] = [place("w", 85.27), place("m", 85.31), place("e", 85.34)];
  const all = [west, middle, east] as Location[];
  expect(all.map((location) => labelSide(location, all))).toEqual(["left", "above", "right"]);
  expect(labelSide(west as Location, [west as Location])).toBe("right");
  // A place further north is not in the way.
  expect(labelSide(west as Location, [west as Location, place("n", 85.29, 28.1)])).toBe("right");
});

test("bounds cover places and road bends", () => {
  expect(boundsOf([place("a", 85.2, 28.1)], [road("r", [85.4, 27.9], [85.1, 28.3])])).toEqual([
    [85.1, 27.9],
    [85.4, 28.3],
  ]);
  expect(boundsOf([], [])).toBeNull();
});
