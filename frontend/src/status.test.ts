import { expect, test } from "vitest";
import { bridgeMark, describeReport, placeMark } from "./status";
import type { Location, ReportResult } from "./types";

const place = (fields: Partial<Location>) =>
  ({ type: "settlement", access_state: null, ...fields }) as Location;

test("only places with verified access look reachable", () => {
  expect(placeMark(place({ access_state: "VERIFIED_ACCESS" }))).toBe("reachable");
  expect(placeMark(place({ access_state: "NEEDS_RECON" }))).toBe("unconfirmed");
  expect(placeMark(place({ access_state: "ISOLATED_ON_MAP" }))).toBe("cut-off");
  expect(placeMark(place({ access_state: "NO_MAPPED_ROUTE" }))).toBe("no-route");
  expect(placeMark(place({ type: "facility_hub" }))).toBe("healthcare");
});

test("a bridge with an unfamiliar status does not look intact", () => {
  expect(bridgeMark({ status: "Unknown" })).toBe("unsurveyed");
});

test("report outcomes are described exactly", () => {
  const result = { previous_status: "unknown", new_status: "blocked", held_for_verification: false };
  expect(describeReport(result as ReportResult)).toBe("Report logged. The road is now blocked.");
  expect(describeReport({ ...result, new_status: "unknown" } as ReportResult)).toContain("still unconfirmed");
  expect(describeReport({ ...result, held_for_verification: true } as ReportResult)).toContain(
    "stays blocked",
  );
});
