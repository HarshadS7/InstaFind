import { useEffect, useState } from "react";
import { search } from "../api/client";
import type { Result } from "../api/types";

const DEBOUNCE_MS = 120;

export interface SearchState {
  results: Result[];
  tookMs: number | null;
  error: string | null;
}

const EMPTY: SearchState = { results: [], tookMs: null, error: null };

/** Debounced search that drops stale responses. An empty query clears the results. */
export function useSearch(query: string): SearchState {
  const [state, setState] = useState<SearchState>(EMPTY);

  useEffect(() => {
    if (!query.trim()) {
      setState(EMPTY);
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(() => {
      search({ query }, abort.signal)
        .then((r) => setState({ results: r.results, tookMs: r.took_ms, error: null }))
        .catch((e: unknown) => {
          if (abort.signal.aborted) return;
          setState({ results: [], tookMs: null, error: e instanceof Error ? e.message : "error" });
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [query]);

  return state;
}
