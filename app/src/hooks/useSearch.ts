import { useEffect, useState } from "react";
import { search } from "../api/client";
import type { Result, Scope } from "../api/types";

// A search takes about 20 ms, so this wait is most of what the user feels.
const DEBOUNCE_MS = 60;

export interface SearchState {
  results: Result[];
  tookMs: number | null;
  error: string | null;
}

const EMPTY: SearchState = { results: [], tookMs: null, error: null };

export interface SearchOptions {
  scope?: Scope;
  limit?: number;
}

/** Debounced search that drops stale responses. An empty query clears the results. */
export function useSearch(query: string, options: SearchOptions = {}): SearchState {
  // Options are usually inline objects, so depend on their content, not their identity.
  const optionsKey = JSON.stringify(options);
  const [state, setState] = useState<SearchState>(EMPTY);

  useEffect(() => {
    if (!query.trim()) {
      setState(EMPTY);
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(() => {
      search({ query, ...(JSON.parse(optionsKey) as SearchOptions) }, abort.signal)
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
  }, [query, optionsKey]);

  return state;
}
