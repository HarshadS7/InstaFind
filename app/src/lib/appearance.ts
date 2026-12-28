// What the glass looks like: the settings, their limits, and a few ready-made looks.

/** Light is dark text on light glass. Auto takes whichever reads best on what is behind. */
export type Mode = "auto" | "light" | "dark";

export interface Sliders {
  /** Percent of the tint colour over the desktop. */
  tint: number;
  /** How strongly the background is kept away from the brightness of the text, in percent. */
  guard: number;
  /** How blurred the desktop is, in percent. */
  frost: number;
  /** Strength of the desktop's colours; 100 is as they are. */
  vividness: number;
  /** Corner radius in CSS pixels. */
  corners: number;
  /** Width of the bent edge in CSS pixels. */
  edge: number;
  /** How far the edge bends what is behind it, in percent. */
  bend: number;
  /** How far the edge splits colours, in percent. */
  rainbow: number;
  /** Light on the rim, in percent. */
  shine: number;
}

export interface Appearance extends Sliders {
  mode: Mode;
  /** `#rrggbb`, or null for white glass with dark text and black glass with light text. */
  color: string | null;
}

export const LIMITS: Record<keyof Sliders, [min: number, max: number]> = {
  tint: [0, 100],
  guard: [0, 100],
  frost: [0, 100],
  vividness: [0, 200],
  corners: [0, 36],
  edge: [0, 36],
  bend: [0, 200],
  rainbow: [0, 100],
  shine: [0, 200],
};

const AUTO = { mode: "auto", color: null } as const;

export const PRESETS: Record<string, Appearance> = {
  Frosted: { ...AUTO, tint: 24, guard: 70, frost: 45, vividness: 130, corners: 28, edge: 24, bend: 100, rainbow: 35, shine: 100 },
  Clear: { ...AUTO, tint: 12, guard: 60, frost: 12, vividness: 110, corners: 32, edge: 30, bend: 140, rainbow: 60, shine: 140 },
  Vivid: { ...AUTO, tint: 14, guard: 60, frost: 75, vividness: 190, corners: 28, edge: 20, bend: 100, rainbow: 50, shine: 120 },
  Calm: { ...AUTO, tint: 70, guard: 80, frost: 90, vividness: 90, corners: 24, edge: 14, bend: 60, rainbow: 0, shine: 60 },
};

export const DEFAULT_APPEARANCE = PRESETS.Frosted;

/** Settings from a saved string. Anything missing or out of range gets its default. */
export function parseAppearance(saved: string | null): Appearance {
  let values: Partial<Record<keyof Appearance, unknown>> = {};
  try {
    values = JSON.parse(saved ?? "{}") ?? {};
  } catch {
    // damaged: all defaults
  }
  const result: Appearance = { ...DEFAULT_APPEARANCE };
  for (const key of Object.keys(LIMITS) as (keyof Sliders)[]) {
    const value = values[key];
    const [min, max] = LIMITS[key];
    if (typeof value === "number" && value >= min && value <= max) result[key] = value;
  }
  const { mode, color } = values;
  if (mode === "light" || mode === "dark") result.mode = mode;
  if (typeof color === "string" && /^#[0-9a-f]{6}$/i.test(color)) result.color = color;
  return result;
}

export const isSameAppearance = (a: Appearance, b: Appearance): boolean =>
  (Object.keys(a) as (keyof Appearance)[]).every((key) => a[key] === b[key]);
