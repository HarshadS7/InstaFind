// Mirrors engine/contracts.py (contracts 4.1-4.3) and the JSON bodies of engine/api (contract 4.4).
// Change only by agreement with the engine side.

/** [x0, y0, x1, y1] in PDF points, page coordinates, origin top-left. */
export type BBox = [number, number, number, number];

export type ResultKind = "file" | "text" | "figure" | "image";

/** Matched words exactly as they stand on the page, with a few words from either side. */
export interface Quote {
  before: string;
  text: string;
  after: string;
}

export interface Highlight {
  boxes: BBox[];
  page_size: [number, number];
  /** Longest first. Empty for scans and figures, where other programs have no text to find. */
  quotes: Quote[];
}

export interface Result {
  path: string;
  title: string;
  score: number;
  kind: ResultKind;
  page: number | null;
  chapter: string | null;
  snippet: string;
  highlight: Highlight | null;
  /** Path on the engine API, e.g. "/thumb/7". */
  thumbnail: string | null;
  /** More matching pages of the same file, best first. */
  other_pages: number[];
  /** Debug scores per signal. */
  extra: Record<string, number>;
}

export interface Scope {
  folders?: string[];
  paths?: string[];
  exts?: string[];
}

export interface SearchRequest {
  query: string;
  scope?: Scope;
  /** 1 to 100, default 20. */
  limit?: number;
}

export interface SearchResponse {
  results: Result[];
  took_ms: number;
}

export interface TierProgress {
  name: string;
  done: number;
  total: number;
}

export interface Status {
  files: number;
  pages: number;
  tiers: TierProgress[];
}

export interface Settings {
  folders: string[];
  paused: boolean;
}
