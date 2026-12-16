// Preferences that only the app cares about, kept in the webview's local storage so the engine
// settings contract (folders, paused) stays small.
const KEYS = {
  onboarded: "instafind.onboarded",
  externalPdf: "instafind.externalPdf",
} as const;

type Pref = keyof typeof KEYS;

export const getPref = (name: Pref): boolean => localStorage.getItem(KEYS[name]) === "1";

export const setPref = (name: Pref, value: boolean): void => {
  localStorage.setItem(KEYS[name], value ? "1" : "0");
};
