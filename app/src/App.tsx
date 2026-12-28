import { useEffect, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { openPdf } from "./api/client";
import { restartEngine, useEngineConnection } from "./api/engine";
import type { Result } from "./api/types";
import { Onboarding } from "./components/Onboarding";
import { PdfViewer } from "./components/PdfViewer";
import { listHeight, ResultList } from "./components/ResultList";
import { Settings } from "./components/Settings";
import { useEngineStatus } from "./hooks/useEngineStatus";
import { useSearch } from "./hooks/useSearch";
import { formatHotkey, statusText } from "./lib/format";
import { getPref, setPref } from "./lib/prefs";
import {
  autoHideSuspended,
  hideBar,
  initShell,
  openExternally,
  openPdfExternally,
  resizeBar,
  resizeForPanel,
  resizeForViewer,
  setTrayPaused,
  setTrayStatus,
  shellEvents,
  showBar,
  startedAtSignIn,
} from "./shell";
import "./App.css";

type Panel = "settings" | "onboarding" | null;

export default function App() {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const [viewing, setViewing] = useState<Result | null>(null);
  const [panel, setPanel] = useState<Panel>(getPref("onboarded") ? null : "onboarding");
  const { results, tookMs, error } = useSearch(query);
  const conn = useEngineConnection();
  const engine = useEngineStatus();
  const status =
    conn.status === "starting"
      ? "Starting engine…"
      : conn.status === "failed"
        ? "Engine stopped"
        : statusText(engine.status, engine.settings, engine.online);

  const message =
    conn.status === "failed"
      ? "The search engine stopped. Press Enter to restart it."
      : error
    ? error === "engine not reachable"
      ? conn.status === "external"
        ? "Engine not running. Start it with: uv run python -m engine.api"
        : "Engine not reachable"
      : error
    : query.trim() && tookMs !== null
      ? "No results"
      : null;

  useEffect(() => {
    void initShell().then(async () => {
      if (!getPref("onboarded") || !(await startedAtSignIn())) await showBar();
    });
    // Dismiss the bar when it loses focus, like Spotlight. A native dialog also steals focus.
    const unlisten = getCurrentWindow().onFocusChanged(({ payload: focused }) => {
      if (!focused && !autoHideSuspended()) void hideBar();
    });
    const openSettings = () => {
      setViewing(null);
      setPanel("settings");
    };
    shellEvents.addEventListener("settings", openSettings);
    return () => {
      void unlisten.then((fn) => fn());
      shellEvents.removeEventListener("settings", openSettings);
    };
  }, []);

  useEffect(() => setSelected(0), [results]);

  // Keep the tray in step with the engine.
  useEffect(() => setTrayStatus(status), [status]);
  useEffect(() => setTrayPaused(engine.settings?.paused ?? false), [engine.settings?.paused]);

  const height = listHeight(results.length, message !== null);
  useEffect(() => {
    if (panel) void resizeForPanel();
    else if (viewing) void resizeForViewer();
    else void resizeBar(height);
  }, [height, viewing, panel]);

  const open = (result: Result) => {
    const isPdf = result.path.toLowerCase().endsWith(".pdf");
    if (!isPdf || getPref("externalPdf")) {
      const opened = isPdf
        ? openPdfExternally(result.path, result.page, result.highlight?.quotes)
        : openExternally(result.path);
      void opened.catch(() => {});
      void hideBar();
      return;
    }
    void openPdf(result.path).catch(() => {}); // ask the engine to index this PDF deeply
    setViewing(result);
  };

  const finishOnboarding = () => {
    setPref("onboarded", true);
    setPanel(null);
    void hideBar();
  };

  if (panel === "onboarding") {
    return <Onboarding settings={engine.settings} refresh={engine.refresh} onDone={finishOnboarding} />;
  }
  if (panel === "settings") {
    return (
      <Settings
        settings={engine.settings}
        status={status}
        refresh={engine.refresh}
        onClose={() => setPanel(null)}
        onShowWelcome={() => setPanel("onboarding")}
      />
    );
  }
  if (viewing) {
    return <PdfViewer result={viewing} query={query} onClose={() => setViewing(null)} />;
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    const last = results.length - 1;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (last < 0) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      setSelected((i) => (i + step + last + 1) % (last + 1));
    } else if (e.key === "Enter") {
      if (conn.status === "failed") {
        void restartEngine();
        return;
      }
      const result = results[selected];
      if (result) open(result);
    } else if (e.key === "Escape") {
      setQuery("");
      void hideBar();
    } else if ((e.metaKey || e.ctrlKey) && e.key === ",") {
      e.preventDefault();
      setPanel("settings");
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
        <span className="info" title={conn.status === "failed" ? conn.message : status}>
          {tookMs !== null && query.trim() ? `${results.length} results · ${tookMs} ms` : status}
        </span>
        <button className="gear" onClick={() => setPanel("settings")} title={`Settings (${formatHotkey("CommandOrControl+,")})`}>
          ⚙
        </button>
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
