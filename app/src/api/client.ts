import type { SearchRequest, SearchResponse, Settings, Status } from "./types";

let engineUrl = "http://127.0.0.1:8765";

/** The app learns the engine's port at start-up (see `engine.ts`). Dev default is 8765. */
export function setEnginePort(port: number) {
  engineUrl = `http://127.0.0.1:${port}`;
}

export class EngineError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(engineUrl + path, {
      ...init,
      signal,
      headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new EngineError("engine not reachable", null);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new EngineError(body?.error ?? response.statusText, response.status);
  return body as T;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const search = (req: SearchRequest, signal?: AbortSignal) =>
  request<SearchResponse>("/search", post(req), signal);

export const getStatus = () => request<Status>("/status");

export const getSettings = () => request<Settings>("/settings");

export const saveSettings = (settings: Partial<Settings>) =>
  request<Settings>("/settings", post(settings));

export const openPdf = (path: string) =>
  request<{ queued: boolean }>("/open-pdf", post({ path }));

/** Absolute URL for a result's `thumbnail` path. */
export const thumbUrl = (thumbnail: string) => engineUrl + thumbnail;

/** URL the pdf.js viewer loads a result's file from. The engine serves indexed files only. */
export const fileUrl = (path: string) => `${engineUrl}/file?path=${encodeURIComponent(path)}`;
