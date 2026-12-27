// Look of the window: how much of the desktop shows through, and the system accent colour.
// The blur behind the window is drawn by src-tauri/src/glass.rs.
import { invoke } from "@tauri-apps/api/core";
import { getValue, setValue } from "./prefs";

const DEFAULT_TRANSPARENCY = 50;
// Some of the window's own colour always stays, or text could not be read on a busy desktop.
const LEAST_SOLID = 25;
const root = document.documentElement;

/** How see-through the window is, from 0 (solid) to 100 (mostly the blurred desktop). */
export function getTransparency(): number {
  const saved = Number(getValue("transparency") ?? DEFAULT_TRANSPARENCY);
  return saved >= 0 && saved <= 100 ? saved : DEFAULT_TRANSPARENCY;
}

function applyTransparency(percent: number): void {
  root.style.setProperty("--solid", `${100 - (percent * (100 - LEAST_SOLID)) / 100}%`);
}

export function setTransparency(percent: number): void {
  setValue("transparency", String(percent));
  applyTransparency(percent);
}

/** Black or white, whichever is easier to read on `color` (#rrggbb). */
function textOn(color: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
  return r * 0.299 + g * 0.587 + b * 0.114 > 150 ? "#000" : "#fff";
}

/** Read the accent colour again; it can change while the app sits in the tray. */
export async function refreshAccent(): Promise<void> {
  const accent = await invoke<string | null>("accent_color").catch(() => null);
  if (!accent) return; // the stylesheet has a fallback
  root.style.setProperty("--accent", accent);
  root.style.setProperty("--on-accent", textOn(accent));
}

export function initTheme(): void {
  // Only the Windows window is see-through; elsewhere the page needs its own background.
  root.classList.toggle("glass", navigator.userAgent.includes("Windows"));
  applyTransparency(getTransparency());
  void refreshAccent();
}
