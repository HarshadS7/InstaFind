// Native shell behaviour: tray icon, global hotkey, show/hide of the pop-up search bar.
import { defaultWindowIcon } from "@tauri-apps/api/app";
import { Menu } from "@tauri-apps/api/menu";
import { TrayIcon } from "@tauri-apps/api/tray";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { isRegistered, register } from "@tauri-apps/plugin-global-shortcut";
import { exit } from "@tauri-apps/plugin-process";

export const HOTKEY = "Alt+Shift+Space";

const win = getCurrentWindow();

export async function showBar(): Promise<void> {
  await win.center();
  await win.show();
  await win.setFocus();
}

export const hideBar = (): Promise<void> => win.hide();

export async function toggleBar(): Promise<void> {
  if (await win.isVisible()) await hideBar();
  else await showBar();
}

let started = false;

/** Register the hotkey and tray icon once per app run (guards against React StrictMode). */
export async function initShell(): Promise<void> {
  if (started) return;
  started = true;

  if (!(await isRegistered(HOTKEY))) {
    await register(HOTKEY, (event) => {
      if (event.state === "Pressed") void toggleBar();
    });
  }

  const menu = await Menu.new({
    items: [
      { id: "open", text: "Open search", action: () => void showBar() },
      { id: "quit", text: "Quit InstaFind", action: () => void exit(0) },
    ],
  });
  await TrayIcon.new({
    icon: (await defaultWindowIcon()) ?? undefined,
    tooltip: "InstaFind",
    menu,
    showMenuOnLeftClick: false,
    action: (event) => {
      if (event.type === "Click" && event.button === "Left" && event.buttonState === "Up") {
        void toggleBar();
      }
    },
  });
}
