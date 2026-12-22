import { renderHook, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { request, useApi } from "./api";

function respond(status: number, body?: unknown) {
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
    body === undefined ? new Response(null, { status }) : Response.json(body, { status }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

test("a body makes it an authenticated POST", async () => {
  const fetch = respond(200, { ok: true });
  await request("/api/x", { body: { a: 1 }, token: "secret" });
  expect(fetch.mock.calls[0]?.[1]).toMatchObject({
    method: "POST",
    body: '{"a":1}',
    headers: { Authorization: "Bearer secret" },
  });
});

test("an uploaded file is sent as it is, not encoded twice", async () => {
  const fetch = respond(200, {});
  await request("/api/x", { body: '{"locations":[]}' });
  expect(fetch.mock.calls[0]?.[1]?.body).toBe('{"locations":[]}');
});

test("server errors become readable messages", async () => {
  respond(404, { detail: "Road 'x' was not found" });
  await expect(request("/api/x")).rejects.toMatchObject({ status: 404, message: "Road 'x' was not found" });
  respond(422, { detail: [{ loc: ["body", "note"], msg: "Field required" }] });
  await expect(request("/api/x")).rejects.toThrow("note: Field required");
  respond(500);
  await expect(request("/api/x")).rejects.toThrow("The server returned an error (500).");
});

test("an unreachable server is explained", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  await expect(request("/api/x")).rejects.toThrow("can't be reached");
});

test("a failed reload keeps the last good data", async () => {
  respond(200, ["first"]);
  const { result, rerender } = renderHook(({ revision }) => useApi("/api/x", revision), {
    initialProps: { revision: 0 },
  });
  await waitFor(() => expect(result.current.data).toEqual(["first"]));
  respond(503, { detail: "FalkorDB is unreachable" });
  rerender({ revision: 1 });
  await waitFor(() => expect(result.current.error).toBe("FalkorDB is unreachable"));
  expect(result.current.data).toEqual(["first"]);
});

test("a new path never shows the previous path's data", async () => {
  respond(200, "road a");
  const { result, rerender } = renderHook(({ path }) => useApi(path, 0), { initialProps: { path: "/a" } });
  await waitFor(() => expect(result.current.data).toBe("road a"));
  rerender({ path: "/b" });
  expect(result.current.data).toBeUndefined();
});
