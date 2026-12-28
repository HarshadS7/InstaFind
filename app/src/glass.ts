// The glass finish on Windows: a live picture of whatever is behind the window, seen through a pane
// that looks the way the user set it, with text that can be read on it.
import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { type Appearance, parseAppearance } from "./lib/appearance";
import { luminance, mix, parseHex, type Rgb, wantsDarkText } from "./lib/color";
import { type Backdrop, GlassRenderer, MOST_BLUR } from "./lib/glassRenderer";
import { getPref, getValue, setPref, setValue } from "./lib/prefs";

const MARGIN = MOST_BLUR; // CSS pixels around the window that blurring can reach
const SHARE_TIMEOUT = 2000; // milliseconds
const CALM_WAIT = 40; // milliseconds between looks while nothing behind the window changes
const SAMPLE_STEP = 12; // every how many pixels the colour behind the window is read
const LIGHT_GLASS: Rgb = [1, 1, 1];
const DARK_GLASS: Rgb = [0.07, 0.07, 0.08];

const win = getCurrentWindow();
const root = document.documentElement;

let renderer: GlassRenderer | null = null;
let screen: Promise<ArrayBuffer>; // shared with src-tauri/src/backdrop.rs, which writes the pictures
let origin = { x: 0, y: 0 }; // of the backdrop on the screen
let position = { x: 0, y: 0 }; // of the window on the screen
let behind: Rgb | null = null; // average colour behind the window; null without a backdrop
let isDarkText = false;
let run = 0; // counts openings of the window, so that the feed of an earlier one ends

let look = parseAppearance(getValue("appearance"));
const listeners = new Set<() => void>();

export const getAppearance = (): Appearance => look;

export function subscribeAppearance(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setAppearance(change: Partial<Appearance>): void {
  look = { ...look, ...change };
  setValue("appearance", JSON.stringify(look));
  apply();
  listeners.forEach((listener) => listener());
}

/** Whether the window can be glass here. Elsewhere the page keeps its own background. */
export const hasGlass = (): boolean => renderer !== null;

/** Dark text if that reads better on the glass as it will look. */
function chooseText(): boolean {
  if (look.mode !== "auto") return look.mode === "light";
  const seen = behind ?? DARK_GLASS;
  const glass = look.color ? mix(seen, parseHex(look.color), look.tint / 100) : seen;
  return wantsDarkText(luminance(glass), isDarkText);
}

function draw(): void {
  if (!renderer || !behind) return;
  const plain = isDarkText ? LIGHT_GLASS : DARK_GLASS;
  renderer.draw(position.x - origin.x, position.y - origin.y, look, plain);
}

/** Bring the page's colours and the pane in line with the settings and the backdrop. */
function apply(): void {
  if (!renderer) return;
  isDarkText = chooseText();
  root.classList.toggle("see-through", behind !== null);
  root.style.colorScheme = isDarkText ? "light" : "dark";
  root.style.setProperty("--window-radius", `${look.corners}px`);
  draw();
}

export function initGlass(): void {
  if (!navigator.userAgent.includes("Windows")) return; // only that window is see-through
  const canvas = document.createElement("canvas");
  canvas.className = "pane";
  renderer = GlassRenderer.create(canvas);
  if (!renderer) return;
  document.body.prepend(canvas);
  root.classList.add("glass");
  void leaveOutOfCaptures();
  screen = shareScreen();
  screen.catch(() => {}); // reported when the window opens
  apply();
  window.addEventListener("resize", draw);
  void win.onMoved(({ payload }) => {
    position = payload;
    draw();
  });
}

/** Whether the glass follows the screen, rather than keeping the picture from when it opened. */
export const isLive = (): boolean => !getPref("stillGlass");

export function setLive(live: boolean): void {
  setPref("stillGlass", !live);
  void leaveOutOfCaptures().then(() => follow(++run));
}

/** A live pane must not see itself, so Windows leaves the window out of every screen capture. */
const leaveOutOfCaptures = (): Promise<void> => win.setContentProtected(isLive());

function averageColor({ pixels, width, height }: Backdrop): Rgb {
  const sum: Rgb = [0, 0, 0];
  let count = 0;
  for (let y = 0; y < height; y += SAMPLE_STEP) {
    for (let x = 0; x < width; x += SAMPLE_STEP) {
      const i = (y * width + x) * 4;
      sum[0] += pixels[i + 2];
      sum[1] += pixels[i + 1];
      sum[2] += pixels[i];
      count += 255;
    }
  }
  return sum.map((total) => total / count) as Rgb;
}

interface SharedBufferHost {
  addEventListener(
    type: "sharedbufferreceived",
    listener: (event: Event & { getBuffer(): ArrayBuffer }) => void,
    options: { once: true },
  ): void;
}

/** The memory that the pictures of the screen are written to. */
function shareScreen(): Promise<ArrayBuffer> {
  return new Promise((resolve, reject) => {
    const { webview } = (window as unknown as { chrome: { webview: SharedBufferHost } }).chrome;
    webview.addEventListener("sharedbufferreceived", (e) => resolve(e.getBuffer()), { once: true });
    invoke("share_backdrop").catch(reject);
    setTimeout(() => reject(new Error("no shared memory")), SHARE_TIMEOUT);
  });
}

/** Bring the pane up to date with the screen. Returns whether anything behind it had changed. */
async function update(): Promise<boolean> {
  const scale = window.devicePixelRatio;
  const margin = Math.round(MARGIN * scale);
  const area = {
    x: position.x - margin,
    y: position.y - margin,
    width: Math.round(window.innerWidth * scale) + 2 * margin,
    height: Math.round(window.innerHeight * scale) + 2 * margin,
  };
  const memory = await screen;
  if (!(await invoke<boolean>("capture_backdrop", { area }))) return false;
  const { width, height } = area;
  const backdrop = { pixels: new Uint8Array(memory, 0, width * height * 4), width, height };
  renderer?.setBackdrop(backdrop);
  behind = averageColor(backdrop);
  origin = area;
  apply();
  return true;
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
const nextFrame = () => new Promise(requestAnimationFrame);

/** Keep the pane up to date until the window closes or `current` is no longer the latest run. */
async function follow(current: number): Promise<void> {
  try {
    while (isLive() && current === run) {
      await ((await update()) ? nextFrame() : pause(CALM_WAIT));
    }
  } catch (error) {
    console.warn("the glass stopped following the screen:", error);
  }
}

/** Call just before the window is shown: it opens with the right picture, then follows the screen. */
export async function startGlass(): Promise<void> {
  if (!renderer || matchMedia("(prefers-reduced-transparency: reduce)").matches) return;
  const current = ++run;
  try {
    position = await win.innerPosition();
    await update();
    void follow(current);
  } catch (error) {
    console.warn("no picture of the screen:", error);
    behind = null; // a plain window
    apply();
  }
}

/** Call when the window is hidden. */
export function stopGlass(): void {
  run++;
}
