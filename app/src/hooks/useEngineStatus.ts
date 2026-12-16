import { useCallback, useEffect, useState } from "react";
import { getSettings, getStatus } from "../api/client";
import type { Settings, Status } from "../api/types";
import { shellEvents } from "../shell";

const POLL_MS = 3000;

interface EngineState {
  status: Status | null;
  settings: Settings | null;
  online: boolean;
}

/** Polls the engine for indexing progress and settings. Call `refresh` after changing either. */
export function useEngineStatus() {
  const [state, setState] = useState<EngineState>({ status: null, settings: null, online: true });

  const refresh = useCallback(async () => {
    try {
      const [status, settings] = await Promise.all([getStatus(), getSettings()]);
      setState({ status, settings, online: true });
    } catch {
      setState((s) => ({ ...s, online: false }));
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_MS);
    const onRefresh = () => void refresh();
    shellEvents.addEventListener("refresh", onRefresh);
    return () => {
      clearInterval(timer);
      shellEvents.removeEventListener("refresh", onRefresh);
    };
  }, [refresh]);

  return { ...state, refresh };
}
