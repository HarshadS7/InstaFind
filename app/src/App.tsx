import { useEffect, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { openPdf } from "./api/client";
import type { Result } from "./api/types";
import { PdfViewer } from "./components/PdfViewer";
import { listHeight, ResultList } from "./components/ResultList";
import { useSearch } from "./hooks/useSearch";
import { hideBar, initShell, resizeBar, resizeForViewer } from "./shell";
import "./App.css";

export default function App() {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const [viewing, setViewing] = useState<Result | null>(null);
  const { results, tookMs, error } = useSearch(query);

  const message = error
    ? error === "engine not reachable"
      ? "Engine not running. Start it with: uv run python -m engine.api"
      : error
    : query.trim() && tookMs !== null
      ? "No results"
      : null;

  useEffect(() => {
    void initShell();
    // Dismiss the bar when it loses focus, like Spotlight.
    const unlisten = getCurrentWindow().onFocusChanged(({ payload: focused }) => {
      if (!focused) void hideBar();
    });
    return () => void unlisten.then((fn) => fn());
  }, []);

  useEffect(() => setSelected(0), [results]);

  const height = listHeight(results.length, message !== null);
  useEffect(() => {
    if (viewing) void resizeForViewer();
    else void resizeBar(height);
  }, [height, viewing]);

  const open = (result: Result) => {
    if (!result.path.toLowerCase().endsWith(".pdf")) return; // other file types open later
    void openPdf(result.path).catch(() => {}); // ask the engine to index this PDF deeply
    setViewing(result);
  };

  if (viewing) return <PdfViewer result={viewing} query={query} onClose={() => setViewing(null)} />;

  const onKeyDown = (e: React.KeyboardEvent) => {
    const last = results.length - 1;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (last < 0) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      setSelected((i) => (i + step + last + 1) % (last + 1));
    } else if (e.key === "Enter") {
      const result = results[selected];
      if (result) open(result);
    } else if (e.key === "Escape") {
      setQuery("");
      void hideBar();
    }
  };

  return (
    <div className="app">
      <div className="bar">
        <input
          className="search"
          autoFocus
          spellCheck={false}
          placeholder="Type what you remember…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
        />
        {tookMs !== null && (
          <span className="info">
            {results.length} results · {tookMs} ms
          </span>
        )}
      </div>
      <ResultList
        results={results}
        selected={selected}
        message={message}
        onSelect={setSelected}
        onOpen={open}
      />
    </div>
  );
}
