import { useEffect, useState } from "react";
import type { Settings } from "../api/types";
import { useAutostart } from "../hooks/useAutostart";
import { useFolders } from "../hooks/useFolders";
import { useHotkey } from "../hooks/useHotkey";
import { formatHotkey } from "../lib/format";

interface Props {
  settings: Settings | null;
  refresh: () => Promise<void>;
  onDone: () => void;
}

const LAST_STEP = 2;

/** Three short steps shown the first time the app starts. */
export function Onboarding({ settings, refresh, onDone }: Props) {
  const [step, setStep] = useState(0);
  const { folders, error, add, remove } = useFolders(settings, refresh);
  const key = formatHotkey(useHotkey().shortcut);
  const autostart = useAutostart();
  const [startAtLogin, setStartAtLogin] = useState(true); // shown ticked; applied on Done

  const finish = () => {
    if (startAtLogin && autostart.enabled === false) void autostart.set(true);
    onDone();
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target instanceof HTMLButtonElement)) {
        if (step < LAST_STEP) setStep(step + 1);
        else finish();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div className="panel onboarding">
      <div className="panel-body">
        <div className="dots">
          {[0, 1, 2].map((i) => (
            <span key={i} className={i === step ? "dot on" : "dot"} />
          ))}
        </div>

        {step === 0 && (
          <>
            <h2>Welcome to InstaFind</h2>
            <p>
              Find any file, or any page inside a big PDF, by describing what you remember. It all
              runs on this computer. Nothing leaves it.
            </p>
            <p>
              Press <kbd>{key}</kbd> anywhere to open the search bar.
            </p>
          </>
        )}

        {step === 1 && (
          <>
            <h2>Choose folders to search</h2>
            <p>Pick where your documents live. You can change this later in Settings.</p>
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
            <button className="primary" onClick={() => void add()} disabled={!settings}>
              Add folder…
            </button>
            {!settings && <p className="error">Engine not running yet. You can skip this step.</p>}
            {error && <p className="error">{error}</p>}
          </>
        )}

        {step === 2 && (
          <>
            <h2>You're set</h2>
            <p>
              Press <kbd>{key}</kbd> and type what you remember, for example “diagram showing
              deadlock between two processes”.
            </p>
            <p>InstaFind lives in the system tray, next to the clock. Use its icon for Settings or to quit.</p>
            {autostart.enabled !== null && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={startAtLogin}
                  onChange={(e) => setStartAtLogin(e.target.checked)}
                />
                Start InstaFind when I sign in
              </label>
            )}
          </>
        )}
      </div>

      <div className="panel-foot">
        <button className="link" onClick={onDone}>
          Skip
        </button>
        <span className="spacer" />
        {step > 0 && <button onClick={() => setStep(step - 1)}>Back</button>}
        {step < LAST_STEP ? (
          <button className="primary" onClick={() => setStep(step + 1)}>
            Next
          </button>
        ) : (
          <button className="primary" onClick={finish}>
            Done
          </button>
        )}
      </div>
    </div>
  );
}
