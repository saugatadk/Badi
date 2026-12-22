import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { OperatorProvider } from "../operator";
import { Ask, subjectOf } from "./Ask";

const PROPOSAL = {
  road_id: "road_a",
  reported_status: "verified_passable",
  note: "Looks open",
  source_id: "src_operator",
};

/** Answers each API path with a status and a body, and records the requests. */
function serve(routes: Record<string, [number, unknown]>) {
  const calls: { path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    calls.push({ path, body: init.body ? JSON.parse(String(init.body)) : undefined });
    const [status, body] = routes[path] ?? [404, { detail: "no route" }];
    return status === 204 ? new Response(null, { status }) : Response.json(body, { status });
  });
  return calls;
}

function open({ signedIn }: { signedIn: boolean }) {
  if (signedIn) sessionStorage.setItem("badi.operator-token", "secret");
  const onChanged = vi.fn();
  render(
    <OperatorProvider>
      <Ask onSelect={vi.fn()} onChanged={onChanged} />
    </OperatorProvider>,
  );
  return onChanged;
}

const reply = (answer: string, supporting_evidence = {}) => ({
  answer,
  cypher_executed: null,
  supporting_evidence,
});

test("a report from chat is recorded only after the operator confirms it", async () => {
  const calls = serve({
    "/api/agent/query": [
      200,
      reply("Ready to record", { status: "confirmation_required", road_id: "road_a", proposal: PROPOSAL }),
    ],
    "/api/observations": [
      200,
      { previous_status: "blocked", new_status: "blocked", held_for_verification: true },
    ],
  });
  open({ signedIn: true });
  await userEvent.type(screen.getByLabelText("Your question"), "road a is open{Enter}");
  const confirm = await screen.findByRole("button", { name: "Record this report" });
  expect(calls.map((call) => call.path)).toEqual(["/api/agent/query"]);

  await userEvent.click(confirm);
  await screen.findByText("Report logged. The road stays blocked until a field scout confirms it.");
  expect(calls[1]).toEqual({ path: "/api/observations", body: PROPOSAL });
  expect(screen.queryByRole("button", { name: "Record this report" })).toBeNull();
});

test("discarding a proposal records nothing", async () => {
  const calls = serve({
    "/api/agent/query": [200, reply("Ready", { status: "confirmation_required", proposal: PROPOSAL })],
  });
  open({ signedIn: true });
  await userEvent.type(screen.getByLabelText("Your question"), "road a is open{Enter}");
  await userEvent.click(await screen.findByRole("button", { name: "Discard" }));
  expect(screen.getByText("Not recorded.")).toBeTruthy();
  expect(calls).toHaveLength(1);
});

test("asking while signed out opens sign-in and keeps the question", async () => {
  const calls = serve({ "/api/auth/check": [204, null] });
  open({ signedIn: false });
  await userEvent.click(screen.getByRole("button", { name: "Which roads are blocked?" }));
  await userEvent.type(screen.getByLabelText("Operator token"), "secret{Enter}");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(sessionStorage.getItem("badi.operator-token")).toBe("secret");
  expect(screen.getByLabelText<HTMLInputElement>("Your question").value).toBe("Which roads are blocked?");
  expect(calls.map((call) => call.path)).toEqual(["/api/auth/check"]);
});

test("a wrong token is refused and not stored", async () => {
  serve({ "/api/auth/check": [401, { detail: "Invalid operator token" }] });
  open({ signedIn: false });
  await userEvent.click(screen.getByRole("button", { name: "Which roads are blocked?" }));
  await userEvent.type(screen.getByLabelText("Operator token"), "wrong{Enter}");
  expect((await screen.findByRole("alert")).textContent).toBe("That token was not accepted.");
  expect(sessionStorage.getItem("badi.operator-token")).toBeNull();
});

test("an expired token signs the operator out and asks again", async () => {
  serve({ "/api/agent/query": [401, { detail: "Invalid operator token" }] });
  open({ signedIn: true });
  await userEvent.type(screen.getByLabelText("Your question"), "hello{Enter}");
  await screen.findByRole("dialog");
  expect(sessionStorage.getItem("badi.operator-token")).toBeNull();
});

test("answers link to the road or place they are about", () => {
  expect(subjectOf({ road_id: "r" })).toEqual({ kind: "road", id: "r" });
  expect(subjectOf({ settlement_id: "s" })).toEqual({ kind: "settlement", id: "s" });
  expect(subjectOf({ counts: {} })).toBeNull();
});
