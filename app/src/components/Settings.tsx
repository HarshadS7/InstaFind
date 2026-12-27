import { useEffect, useState } from "react";
import { saveSettings } from "../api/client";
import type { Settings as EngineSettings } from "../api/types";
import { useAutostart } from "../hooks/useAutostart";
import { useFolders } from "../hooks/useFolders";
import { formatHotkey } from "../lib/format";
import { getPref, setPref } from "../lib/prefs";
import { HOTKEY, isHotkeyTaken } from "../shell";

interface Props {
  settings: EngineSettings | null;
  status: string;
  refresh: () => Promise<void>;
  onClose: () => void;
  onShowWelcome: () => void;
}

export function Settings({ settings, status, refresh, onClose, onShowWelcome }: Props) {
  const { folders, error, add, remove } = useFolders(settings, refresh);
  const [external, setExternal] = useState(getPref("externalPdf"));
  const autostart = useAutostart();
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const togglePaused = async (paused: boolean) => {
    try {
      await saveSettings({ paused });
      setSaveError(null);
      await refresh();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Could not save");
    }
  };

  return (
    <div className="panel">
      <div className="viewer-head">
        <button className="back" onClick={onClose} title="Back (Esc)">
          ←
        </button>
        <span className="viewer-title">Settings</span>
        <span className="viewer-meta">{status}</span>
      </div>
      <div className="panel-body">
        <section>
          <h3>Folders to search</h3>
          {folders.length === 0 && <p className="hint">No folders yet.</p>}
          <ul className="folder-list">
            {folders.map((f) => (
              <li key={f}>
                <span title={f}>{f}</span>
                <button onClick={() => void remove(f)} title="Remove">
                  ×
                </button>
              </li>
            ))}
          </ul>
          <button className="primary" onClick={() => void add()}>
            Add folder…
          </button>
        </section>

        <section>
          <h3>Indexing</h3>
          <label className="check">
            <input
              type="checkbox"
              checked={settings?.paused ?? false}
              disabled={!settings}
              onChange={(e) => void togglePaused(e.target.checked)}
            />
            Pause indexing
          </label>
        </section>

        <section>
          <h3>Startup</h3>
          <label className="check">
            <input
              type="checkbox"
              checked={autostart.enabled ?? false}
              disabled={autostart.enabled === null}
              onChange={(e) => void autostart.set(e.target.checked)}
            />
            Start InstaFind when I sign in
          </label>
          {autostart.error && <p className="error">{autostart.error}</p>}
        </section>

        <section>
          <h3>Opening results</h3>
          <label className="check">
            <input
              type="checkbox"
              checked={external}
              onChange={(e) => {
                setExternal(e.target.checked);
                setPref("externalPdf", e.target.checked);
              }}
            />
            Open PDFs in my default PDF app instead of the built-in viewer
          </label>
        </section>

        <section>
          <h3>Shortcut</h3>
          <p>
            <kbd>{formatHotkey(HOTKEY)}</kbd> shows or hides the search bar from anywhere.
          </p>
          {isHotkeyTaken() && (
            <p className="error">
              Another program uses this shortcut. Open InstaFind from its tray icon instead.
            </p>
          )}
        </section>

        <section>
          <button onClick={onShowWelcome}>Show the welcome tour again</button>
        </section>

        {(error || saveError) && <p className="error">{error ?? saveError}</p>}
        {!settings && <p className="error">Engine not running. Settings can't be changed.</p>}
      </div>
    </div>
  );
}
