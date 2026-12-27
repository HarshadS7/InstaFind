import { useEffect, useState } from "react";
import { useHotkey } from "../hooks/useHotkey";
import { changeHotkey, DEFAULT_HOTKEY, resumeHotkey, suspendHotkey } from "../hotkey";
import { formatHotkey } from "../lib/format";
import { heldModifiers, readPress } from "../lib/shortcut";

/** Shows the global shortcut. Click it, press new keys, then keep or drop them. */
export function ShortcutRecorder() {
  const { shortcut, taken } = useHotkey();
  const [recording, setRecording] = useState(false);
  const [held, setHeld] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!recording) return;
    const stop = () => setRecording(false);
    const onKey = (e: KeyboardEvent) => {
      // Nothing else may react to these keys, or Esc would also close Settings.
      e.preventDefault();
      e.stopImmediatePropagation();
      setHeld(heldModifiers(e).join("+"));
      if (e.type !== "keydown") return;
      if (e.key === "Escape" && !heldModifiers(e).length) return stop();
      const press = readPress(e);
      if (press.state === "unusable") setError(press.reason);
      if (press.state === "complete") {
        setPicked(press.shortcut);
        setError(null);
        stop();
      }
    };
    void suspendHotkey();
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("keyup", onKey, true);
    window.addEventListener("blur", stop); // the bar hides then, and the shortcut must work again
    return () => {
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("keyup", onKey, true);
      window.removeEventListener("blur", stop);
      void resumeHotkey();
    };
  }, [recording]);

  const record = () => {
    setPicked(null);
    setError(null);
    setHeld("");
    setRecording(true);
  };

  const keep = async (next: string) => {
    setPicked(null);
    const ok = await changeHotkey(next);
    setError(ok ? null : `${formatHotkey(next)} is already in use. Try another one.`);
  };

  const label = recording
    ? held
      ? `${formatHotkey(held)} + …`
      : "Press the new shortcut…"
    : formatHotkey(picked ?? shortcut);

  return (
    <>
      <div className="shortcut">
        <button className={recording ? "keys recording" : "keys"} onClick={record}>
          {label}
        </button>
        {picked && (
          <>
            <button className="primary" onClick={() => void keep(picked)}>
              Keep
            </button>
            <button onClick={() => setPicked(null)}>Cancel</button>
          </>
        )}
        {!picked && !recording && shortcut !== DEFAULT_HOTKEY && (
          <button className="link" onClick={() => void keep(DEFAULT_HOTKEY)}>
            Reset to {formatHotkey(DEFAULT_HOTKEY)}
          </button>
        )}
      </div>
      <p className="hint">
        {recording
          ? "Esc cancels."
          : "Shows or hides the search bar from anywhere. Click it to record a new one. Other programs won't receive these keys while InstaFind runs."}
      </p>
      {taken && !recording && (
        <p className="error">
          Another program uses this shortcut. Record a different one, or open InstaFind from its
          tray icon.
        </p>
      )}
      {error && <p className="error">{error}</p>}
    </>
  );
}
