import { useEffect, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { search } from "./api/client";
import { hideBar, initShell } from "./shell";
import "./App.css";

const DEBOUNCE_MS = 120;

export default function App() {
  const [query, setQuery] = useState("");
  const [info, setInfo] = useState("");

  useEffect(() => {
    void initShell();
    // Dismiss the bar when it loses focus, like Spotlight.
    const unlisten = getCurrentWindow().onFocusChanged(({ payload: focused }) => {
      if (!focused) void hideBar();
    });
    return () => void unlisten.then((fn) => fn());
  }, []);

  // Connection check until the results list lands: show the hit count from the engine.
  useEffect(() => {
    if (!query.trim()) {
      setInfo("");
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(() => {
      search({ query }, abort.signal)
        .then((r) => setInfo(`${r.results.length} results · ${r.took_ms} ms`))
        .catch((e: unknown) => {
          if (!abort.signal.aborted) setInfo(e instanceof Error ? e.message : "error");
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [query]);

  return (
    <div className="bar">
      <input
        className="search"
        autoFocus
        spellCheck={false}
        placeholder="Type what you remember…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setQuery("");
            void hideBar();
          }
        }}
      />
      {info && <span className="info">{info}</span>}
    </div>
  );
}
