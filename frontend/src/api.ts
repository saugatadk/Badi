import { useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

interface RequestOptions {
  body?: unknown;
  token?: string;
  signal?: AbortSignal;
}

/** Calls the API. Sending a body, even an empty one, makes it a POST. */
export async function request<T>(path: string, { body, token, signal }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: typeof body === "string" ? body : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "The server can't be reached. Check that Badi is running.");
  }
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, describeError(response.status, payload));
  return payload as T;
}

function describeError(status: number, payload: unknown): string {
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => `${(item.loc ?? []).slice(1).join(".")}: ${item.msg}`).join("; ");
  }
  return `The server returned an error (${status}).`;
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

interface Loaded<T> {
  path: string;
  data?: T;
  error?: string;
}

/**
 * Loads a path, and again whenever `revision` changes. While reloading the same path it
 * keeps showing the previous data, so the screen does not flicker.
 */
export function useApi<T>(path: string | null, revision: number): { data?: T; error?: string } {
  const [state, setState] = useState<Loaded<T>>();

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new revision means the data changed.
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal })
      .then((data) => setState({ path, data }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        setState((previous) => ({
          path,
          data: previous?.path === path ? previous.data : undefined,
          error: messageOf(error),
        }));
      });
    return () => controller.abort();
  }, [path, revision]);

  return state && state.path === path ? state : {};
}
