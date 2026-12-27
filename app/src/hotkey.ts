// The global shortcut that shows and hides the search bar: registering, changing and saving it.
import { isRegistered, register, unregister } from "@tauri-apps/plugin-global-shortcut";
import { getValue, setValue } from "./lib/prefs";

export const DEFAULT_HOTKEY = "Alt+Shift+Space";

export interface HotkeyState {
  shortcut: string;
  /** Another program owns the shortcut, so only the tray icon opens the bar. */
  taken: boolean;
}

let state: HotkeyState = { shortcut: getValue("hotkey") ?? DEFAULT_HOTKEY, taken: false };
let onPress = () => {};
const listeners = new Set<() => void>();

export const getHotkey = (): HotkeyState => state;

export function subscribeHotkey(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function setState(next: HotkeyState): void {
  state = next;
  listeners.forEach((listener) => listener());
}

// Registering is asynchronous, so changes run one after another to end in the order they were made.
let queue: Promise<unknown> = Promise.resolve();
function inTurn<T>(task: () => Promise<T>): Promise<T> {
  const run = queue.then(task);
  queue = run.catch(() => {});
  return run;
}

async function release(shortcut: string): Promise<void> {
  if (await isRegistered(shortcut)) await unregister(shortcut);
}

/** Claim a shortcut from Windows. False when another program has it or the key is not allowed. */
async function claim(shortcut: string): Promise<boolean> {
  try {
    await release(shortcut); // left over from before a page reload
    await register(shortcut, (event) => {
      if (event.state === "Pressed") onPress();
    });
    return true;
  } catch {
    return false;
  }
}

const claimCurrent = () =>
  inTurn(async () => setState({ ...state, taken: !(await claim(state.shortcut)) }));

export function initHotkey(handler: () => void): Promise<void> {
  onPress = handler;
  return claimCurrent();
}

/** Let go of the shortcut while a new one is recorded, so that pressing it does not hide the bar. */
export const suspendHotkey = () => inTurn(() => release(state.shortcut));
export const resumeHotkey = claimCurrent;

/** Switch to a new shortcut and save it. On failure the old one stays, and this returns false. */
export const changeHotkey = (shortcut: string): Promise<boolean> =>
  inTurn(async () => {
    const previous = state.shortcut;
    await release(previous);
    if (await claim(shortcut)) {
      setValue("hotkey", shortcut);
      setState({ shortcut, taken: false });
      return true;
    }
    setState({ shortcut: previous, taken: !(await claim(previous)) });
    return false;
  });
