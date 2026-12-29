import type { Settings, Status } from "../api/types";

const isMac = navigator.userAgent.includes("Mac");

const KEY_LABELS: Record<string, string> = {
  ArrowUp: "↑",
  ArrowDown: "↓",
  ArrowLeft: "←",
  ArrowRight: "→",
  Backquote: "`",
  Minus: "-",
  Equal: "=",
  BracketLeft: "[",
  BracketRight: "]",
  Backslash: "\\",
  Semicolon: ";",
  Quote: "'",
  Comma: ",",
  Period: ".",
  Slash: "/",
};
const PLATFORM_LABELS: Record<string, string> = isMac
  ? {
      Alt: "⌥",
      Shift: "⇧",
      Control: "⌃",
      CommandOrControl: "⌘",
      Super: "⌘",
      Enter: "⏎",
    }
  : { CommandOrControl: "Ctrl", Control: "Ctrl", Super: "Win" };

/** "CommandOrControl+F" shown the way the platform writes it: ⌘F or Ctrl+F. */
export function formatHotkey(hotkey: string): string {
  return hotkey
    .split("+")
    .map((part) => PLATFORM_LABELS[part] ?? KEY_LABELS[part] ?? part)
    .join(isMac ? "" : "+");
}

const TIER_LABELS: Record<string, string> = {
  files: "files",
  text: "text",
  meaning: "meaning",
  ocr: "scans",
  visual: "figures",
};

/** One line saying what the indexer is doing. Used in the bar and the tray. */
export function statusText(
  status: Status | null,
  settings: Settings | null,
  online: boolean,
): string {
  if (!online) return "Engine not running";
  if (!status) return "Connecting…";
  if (settings?.paused) return "Indexing paused";
  if (status.files === 0) return "Nothing indexed yet. Add folders in Settings.";
  const busy = status.tiers.find((t) => t.done < t.total);
  if (busy) {
    const label = TIER_LABELS[busy.name] ?? busy.name;
    return `Indexing ${label}: ${busy.done.toLocaleString()} / ${busy.total.toLocaleString()}`;
  }
  return `${status.pages.toLocaleString()} pages indexed`;
}

export const isPdf = (path: string) => path.toLowerCase().endsWith(".pdf");
