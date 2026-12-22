import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { OperatorProvider } from "../operator";
import { ReportForm } from "./ReportForm";

const fetch = vi.fn();

beforeEach(() => {
  fetch.mockReset();
  fetch.mockImplementation(async () =>
    Response.json({ previous_status: "unknown", new_status: "blocked", held_for_verification: false }),
  );
  vi.stubGlobal("fetch", fetch);
  sessionStorage.setItem("badi.operator-token", "secret");
  render(
    <OperatorProvider>
      <ReportForm roadId="road_a" onRecorded={vi.fn()} />
    </OperatorProvider>,
  );
});

const sentBody = () => JSON.parse(fetch.mock.calls[0]?.[1].body);

test("sends what the form shows", async () => {
  await userEvent.type(screen.getByLabelText("What was seen"), "Rockfall");
  await userEvent.click(screen.getByLabelText("This settles any conflicting reports"));
  await userEvent.click(screen.getByRole("button", { name: "Record report" }));
  expect(sentBody()).toEqual({
    road_id: "road_a",
    reported_status: "blocked",
    source_id: "src_scout",
    note: "Rockfall",
    override: true,
  });
});

test("an override chosen for a scout is not sent for a source that can't verify", async () => {
  await userEvent.click(screen.getByLabelText("This settles any conflicting reports"));
  await userEvent.selectOptions(screen.getByLabelText("According to"), "Operator");
  await userEvent.click(screen.getByLabelText("Passable"));
  expect(screen.getByText(/can't verify a road/)).toBeTruthy();
  await userEvent.type(screen.getByLabelText("What was seen"), "Heard it is open");
  await userEvent.click(screen.getByRole("button", { name: "Record report" }));
  expect(sentBody()).toMatchObject({ source_id: "src_operator", override: false });
});

test("an empty note can't be sent", () => {
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Record report" }).disabled).toBe(true);
});
