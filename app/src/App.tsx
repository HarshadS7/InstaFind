import { useEffect, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { hideBar, initShell } from "./shell";
import "./App.css";

export default function App() {
  const [query, setQuery] = useState("");

  useEffect(() => {
    void initShell();
    // Dismiss the bar when it loses focus, like Spotlight.
    const unlisten = getCurrentWindow().onFocusChanged(({ payload: focused }) => {
      if (!focused) void hideBar();
    });
    return () => void unlisten.then((fn) => fn());
  }, []);

  return (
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
  );
}
