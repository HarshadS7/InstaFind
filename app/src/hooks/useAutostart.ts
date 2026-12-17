import { disable, enable, isEnabled } from "@tauri-apps/plugin-autostart";
import { useCallback, useEffect, useState } from "react";

/** Whether InstaFind starts when the user signs in (Windows Run key, macOS LaunchAgent). */
export function useAutostart() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    isEnabled().then(setEnabled, () => setEnabled(null)); // null: not available (plain browser)
  }, []);

  const set = useCallback(async (on: boolean) => {
    try {
      await (on ? enable() : disable());
      setEnabled(on);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the start-up setting");
    }
  }, []);

  return { enabled, error, set };
}
