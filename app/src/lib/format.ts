import type { Settings, Status } from "../api/types";

const isMac = navigator.userAgent.includes("Mac");

/** "CommandOrControl+F" shown the way the platform writes it: ⌘F or Ctrl+F. */
export function formatHotkey(hotkey: string): string {
  const parts = hotkey.split("+");
  if (!isMac) return hotkey.replace("CommandOrControl", "Ctrl");
  const symbols: Record<string, string> = {
    Alt: "⌥",
    Shift: "⇧",
    Control: "⌃",
    CommandOrControl: "⌘",
    Command: "⌘",
    Enter: "⏎",
  };
  return parts.map((p) => symbols[p] ?? p).join("");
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
