// The glass finish on Windows. src-tauri/src/glass.rs blurs the live desktop behind the window;
// on top of that, the edge bends a picture of the desktop taken just before the window opens.
import { invoke } from "@tauri-apps/api/core";
import { currentMonitor, getCurrentWindow } from "@tauri-apps/api/window";
import { GlassRenderer } from "./lib/glassRenderer";

const MARGIN = 40; // CSS pixels of desktop on each side of the widest window
const win = getCurrentWindow();

let renderer: GlassRenderer | null = null;
let radius = 0;
let backdrop = { x: 0, y: 0 };
let position = { x: 0, y: 0 };

const draw = () => renderer?.draw(position.x - backdrop.x, position.y - backdrop.y, radius);

export function initGlass(): void {
  // Only the Windows window is see-through; elsewhere the page keeps its own background.
  if (!navigator.userAgent.includes("Windows")) return;
  document.documentElement.classList.add("glass");
  const canvas = document.createElement("canvas");
  canvas.className = "glass-edge";
  document.body.prepend(canvas);
  renderer = GlassRenderer.create(canvas);
  radius = parseFloat(getComputedStyle(document.body).borderTopLeftRadius);
  window.addEventListener("resize", draw);
  void win.onMoved(({ payload }) => {
    position = payload;
    draw();
  });
}

/**
 * Take a new picture of the desktop, wide enough for a centred window of `maxWidth`. Call it while
 * the window is hidden, or the window would be in its own picture.
 */
export async function refreshGlass(maxWidth: number): Promise<void> {
  if (!renderer) return;
  try {
    const monitor = await currentMonitor();
    if (!monitor) return;
    const { size, scaleFactor } = monitor;
    const width = Math.min(size.width, Math.round((maxWidth + 2 * MARGIN) * scaleFactor));
    const x = monitor.position.x + Math.round((size.width - width) / 2);
    const area = { x, y: monitor.position.y, width, height: size.height };
    const pixels = new Uint8Array(await invoke<ArrayBuffer>("capture_backdrop", area));
    renderer.setBackdrop({ pixels, width, height: size.height });
    backdrop = area;
    position = await win.innerPosition();
    draw();
  } catch (error) {
    console.warn("no glass edge:", error); // the frosted window works without it
  }
}
