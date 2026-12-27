// Turning key presses into a shortcut such as "Ctrl+Shift+K", in the form the hotkey plugin reads.

const MODIFIER_KEYS = new Set(["Control", "Alt", "AltGraph", "Shift", "Meta"]);
const RESERVED = new Set(["Alt+F4", "Alt+Tab"]); // Windows itself needs these

/** The modifier keys held down during `e`. */
export function heldModifiers(e: KeyboardEvent): string[] {
  const held: [boolean, string][] = [
    [e.ctrlKey, "Control"],
    [e.altKey, "Alt"],
    [e.shiftKey, "Shift"],
    [e.metaKey, "Super"],
  ];
  return held.filter(([down]) => down).map(([, name]) => name);
}

export type Press =
  | { state: "incomplete" }
  | { state: "unusable"; reason: string }
  | { state: "complete"; shortcut: string };

/** What a key press means while recording a shortcut. */
export function readPress(e: KeyboardEvent): Press {
  if (MODIFIER_KEYS.has(e.key)) return { state: "incomplete" };
  const key = e.code.replace(/^(Key|Digit)(?=.$)/, "");
  if (!key) return { state: "unusable", reason: "That key can't be used." };
  const held = heldModifiers(e);
  // A bare letter as a global shortcut would make it impossible to type.
  if (!held.some((name) => name !== "Shift") && !/^F\d+$/.test(key)) {
    return { state: "unusable", reason: "Hold Ctrl, Alt or Win together with another key." };
  }
  const shortcut = [...held, key].join("+");
  if (RESERVED.has(shortcut)) return { state: "unusable", reason: "Windows uses that shortcut." };
  return { state: "complete", shortcut };
}
