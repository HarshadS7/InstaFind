// Preferences that only the app cares about, kept in the webview's local storage so the engine
// settings contract (folders, paused) stays small.
const PREFIX = "instafind.";

type Flag = "onboarded" | "externalPdf" | "stillGlass";
type Value = "hotkey" | "appearance";

export const getValue = (name: Value): string | null => localStorage.getItem(PREFIX + name);

export const setValue = (name: Value, value: string): void =>
  localStorage.setItem(PREFIX + name, value);

export const getPref = (name: Flag): boolean => localStorage.getItem(PREFIX + name) === "1";

export const setPref = (name: Flag, value: boolean): void =>
  localStorage.setItem(PREFIX + name, value ? "1" : "0");
