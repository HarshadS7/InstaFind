import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { useEffect, useState } from "react";
import { setEnginePort } from "./client";

/** What the Rust shell says about the engine process it started. */
export type EngineConnection =
  | { status: "starting" }
  | { status: "ready" | "external"; port: number }
  | { status: "failed"; message: string; log: string | null };

const apply = (state: EngineConnection): EngineConnection => {
  if (state.status === "ready" || state.status === "external") setEnginePort(state.port);
  return state;
};

export const restartEngine = () => invoke("restart_engine");

/** Follows the engine process. Outside Tauri (plain browser) it assumes a hand-started engine. */
export function useEngineConnection(): EngineConnection {
  const [state, setState] = useState<EngineConnection>({ status: "starting" });

  useEffect(() => {
    let alive = true;
    const set = (next: EngineConnection) => alive && setState(apply(next));
    invoke<EngineConnection>("engine_state").then(set, () => set({ status: "external", port: 8765 }));
    const unlisten = listen<EngineConnection>("engine-state", (e) => set(e.payload));
    return () => {
      alive = false;
      void unlisten.then((fn) => fn());
    };
  }, []);

  return state;
}
