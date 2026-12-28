// Native shell behaviour: tray icon and menu, global hotkey, show/hide and size of the window.
import { defaultWindowIcon } from "@tauri-apps/api/app";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { CheckMenuItem, Menu, MenuItem, PredefinedMenuItem } from "@tauri-apps/api/menu";
import { TrayIcon } from "@tauri-apps/api/tray";
import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";
import { open } from "@tauri-apps/plugin-dialog";
import { openPath } from "@tauri-apps/plugin-opener";
import { exit } from "@tauri-apps/plugin-process";
import { saveSettings } from "./api/client";
import type { Quote } from "./api/types";
import { startGlass, stopGlass } from "./glass";
import { initHotkey } from "./hotkey";

/** Whether Windows started the app at sign-in, rather than the user opening it. */
export const startedAtSignIn = (): Promise<boolean> => invoke<boolean>("started_at_sign_in");

/** Fires "settings" when the tray asks for the settings screen, "refresh" after a tray change. */
export const shellEvents = new EventTarget();

const win = getCurrentWindow();

export const BAR_WIDTH = 680;
export const BAR_HEIGHT = 72;

/** Grow or shrink the pop-up to fit the results shown under the search bar. */
export const resizeBar = (listHeight: number): Promise<void> =>
  win.setSize(new LogicalSize(BAR_WIDTH, BAR_HEIGHT + listHeight));

export const VIEWER_WIDTH = 860;

/** Large window for reading a page: tall, but never taller than the screen. */
export async function resizeForViewer(): Promise<void> {
  const height = Math.min(1000, window.screen.availHeight - 80);
  await win.setSize(new LogicalSize(VIEWER_WIDTH, height));
  await win.center();
}

/** Medium window for settings and the first-run walkthrough. */
export async function resizeForPanel(): Promise<void> {
  await win.setSize(new LogicalSize(BAR_WIDTH, 460));
  await win.center();
}

export async function showBar(): Promise<void> {
  await win.center();
  if (!(await win.isVisible())) await startGlass();
  await win.show();
  await win.setFocus();
}

export async function hideBar(): Promise<void> {
  stopGlass();
  await win.hide();
}

export async function toggleBar(): Promise<void> {
  if (await win.isVisible()) await hideBar();
  else await showBar();
}

// While a native dialog is open the window loses focus, which would normally hide it.
let pickerOpen = false;
export const autoHideSuspended = (): boolean => pickerOpen;

/** Native folder picker. Returns the chosen folder, or null if cancelled. */
export async function pickFolder(): Promise<string | null> {
  pickerOpen = true;
  try {
    const chosen = await open({ directory: true, multiple: false, title: "Choose a folder" });
    return typeof chosen === "string" ? chosen : null;
  } finally {
    pickerOpen = false;
    await showBar();
  }
}

/** Open a file in the system's default app for its type. */
export const openExternally = (path: string): Promise<void> => openPath(path);

/** Open a PDF in the default app at `page`, highlighting `quotes`, as far as that app allows. */
export async function openPdfExternally(
  path: string,
  page: number | null,
  quotes: Quote[] = [],
): Promise<void> {
  const target = { path, page, quotes };
  if (page === null || !(await invoke<boolean>("open_pdf_at", { target }))) {
    await openExternally(path);
  }
}

// Tray items are created once; their text and state are updated as the engine reports in.
let statusItem: MenuItem | null = null;
let pauseItem: CheckMenuItem | null = null;
let tray: TrayIcon | null = null;
let lastStatus = "InstaFind";
let lastPaused = false;

/** Show the indexing status in the tray menu and tooltip. */
export function setTrayStatus(text: string): void {
  lastStatus = text;
  void statusItem?.setText(text);
  void tray?.setTooltip(`InstaFind: ${text}`);
}

export function setTrayPaused(paused: boolean): void {
  lastPaused = paused;
  void pauseItem?.setChecked(paused);
}

let started = false;

/** Register the hotkey and tray icon once per app run (guards against React StrictMode). */
export async function initShell(): Promise<void> {
  if (started) return;
  started = true;

  await initHotkey(() => void toggleBar());
  await listen("show", () => void showBar()); // the app was opened a second time

  statusItem = await MenuItem.new({ id: "status", text: lastStatus, enabled: false });
  pauseItem = await CheckMenuItem.new({
    id: "pause",
    text: "Pause indexing",
    checked: lastPaused,
    action: async () => {
      // The menu has already flipped the check mark; save that as the new setting.
      const paused = (await pauseItem?.isChecked()) ?? false;
      await saveSettings({ paused }).catch(() => {});
      shellEvents.dispatchEvent(new Event("refresh"));
    },
  });
  const separator = () => PredefinedMenuItem.new({ item: "Separator" });
  const menu = await Menu.new({
    items: [
      statusItem,
      await separator(),
      await MenuItem.new({ id: "open", text: "Open search", action: () => void showBar() }),
      await MenuItem.new({
        id: "settings",
        text: "Settings…",
        action: () => {
          void showBar();
          shellEvents.dispatchEvent(new Event("settings"));
        },
      }),
      pauseItem,
      await separator(),
      await MenuItem.new({ id: "quit", text: "Quit InstaFind", action: () => void exit(0) }),
    ],
  });
  tray = await TrayIcon.new({
    icon: (await defaultWindowIcon()) ?? undefined,
    tooltip: `InstaFind: ${lastStatus}`,
    menu,
    showMenuOnLeftClick: false,
    action: (event) => {
      if (event.type === "Click" && event.button === "Left" && event.buttonState === "Up") {
        void toggleBar();
      }
    },
  });
}
