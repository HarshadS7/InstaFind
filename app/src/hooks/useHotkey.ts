import { useSyncExternalStore } from "react";
import { getHotkey, subscribeHotkey } from "../hotkey";

/** The current global shortcut, kept up to date when it changes. */
export const useHotkey = () => useSyncExternalStore(subscribeHotkey, getHotkey);
