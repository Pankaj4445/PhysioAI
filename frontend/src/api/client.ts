import { QueryClient } from "@tanstack/react-query";
import { useAuth } from "../store/auth";
import type { User } from "../types";

export const queries = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 15_000 } },
});
let refreshInFlight: Promise<string | null> | null = null;

type Token = { access_token: string };

export function refresh() {
  if (!refreshInFlight) {
    const task = async () => {
      const response = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "same-origin",
      });
      if (!response.ok) return null;
      return ((await response.json()) as Token).access_token;
    };
    refreshInFlight = (
      navigator.locks ? navigator.locks.request("physio-refresh", task) : task()
    )
      .then((token) => {
        const store = useAuth.getState();
        store.setToken(token);
        if (!token && store.user) {
          store.setUser(null);
          queries.clear();
        }
        return token;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

export async function apiResponse(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<Response> {
  const access = useAuth.getState().token;
  const send = (token: string | null) => {
    const headers = new Headers(init.headers);
    if (init.body && !headers.has("Content-Type"))
      headers.set("Content-Type", "application/json");
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(`/api/v1${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
    });
  };
  let response = await send(access);
  if (response.status === 401 && retry) {
    const replacement =
      (useAuth.getState().token !== access && useAuth.getState().token) ||
      (await refresh());
    if (replacement) response = await send(replacement);
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const details = problem?.errors
      ?.map(
        (error: { field: string; message: string }) =>
          `${error.field.replace(/^body\./, "")} — ${error.message}`,
      )
      .join(" ");
    throw new Error(
      details ||
        (typeof problem?.detail === "string"
          ? problem.detail
          : "Request failed. Try again."),
    );
  }
  return response;
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<T> {
  const response = await apiResponse(path, init, retry);
  if (response.status === 204) return undefined as T;
  return response.json();
}

export function json(method: string, data: unknown): RequestInit {
  return { method, body: JSON.stringify(data) };
}

export async function signIn(path: string, data: unknown) {
  const token = await api<Token>(path, json("POST", data), false);
  queries.clear();
  useAuth.getState().setToken(token.access_token);
  useAuth.getState().setUser(await api<User>("/auth/me"));
}

export async function signOut() {
  await api("/auth/logout", { method: "POST" }, false);
  const store = useAuth.getState();
  store.setUser(null);
  store.setToken(null);
  queries.clear();
}

export async function readEvents(
  response: Response,
  onEvent: (event: string, data: unknown) => void,
) {
  if (!response.body)
    throw new Error("The response stream could not be opened.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const kind = frame
          .split("\n")
          .find((line) => line.startsWith("event: "))
          ?.slice(7);
        const data = frame
          .split("\n")
          .find((line) => line.startsWith("data: "))
          ?.slice(6);
        if (kind && data) onEvent(kind, JSON.parse(data));
        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    await reader.cancel();
  }
}
