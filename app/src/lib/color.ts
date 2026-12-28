// Brightness of colours as the eye sees it, to choose text that can be read on them.

export type Rgb = [red: number, green: number, blue: number]; // each 0 to 1

export function parseHex(color: string): Rgb {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255);
  return [r, g, b];
}

export const mix = (a: Rgb, b: Rgb, share: number): Rgb =>
  a.map((value, i) => value + (b[i] - value) * share) as Rgb;

/** Relative luminance as in the WCAG contrast formula, 0 (black) to 1 (white). */
export function luminance(color: Rgb): number {
  const [r, g, b] = color.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/**
 * Whether black text reads better than white on this luminance. Even contrast is at 0.18; around
 * it the answer stays as it was, so text does not flicker while the background moves.
 */
export const wantsDarkText = (value: number, before: boolean): boolean =>
  value > (before ? 0.13 : 0.27);
