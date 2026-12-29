import { useEffect, useRef } from "react";
import { thumbUrl } from "../api/client";
import type { Result } from "../api/types";
import { isPdf } from "../lib/format";

export const ROW_HEIGHT = 64;
export const MESSAGE_HEIGHT = 48;
export const MAX_ROWS = 7;
const LIST_FRAME = 17; // .results in App.css: 8 px above and below, and the line on top

/** Height the list needs for `count` results, or for a one-line message when there are none. */
export function listHeight(count: number, hasMessage: boolean): number {
  if (count > 0) return Math.min(count, MAX_ROWS) * ROW_HEIGHT + LIST_FRAME;
  return hasMessage ? MESSAGE_HEIGHT : 0;
}

function folderOf(path: string): string {
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return cut > 0 ? path.slice(0, cut) : path;
}

function metaLine(r: Result): string {
  if (r.kind === "file") return folderOf(r.path);
  const parts: string[] = [];
  if (r.kind !== "text") parts.push(r.kind);
  if (r.page !== null) parts.push(`p. ${r.page}`);
  if (r.chapter) parts.push(r.chapter);
  return parts.join(" · ");
}

/** Buttons for the file's other matching pages. Only PDFs can be opened at a page. */
function OtherPages({ result, onOpen }: { result: Result; onOpen: (result: Result) => void }) {
  if (result.other_pages.length === 0 || !isPdf(result.path)) return null;
  return (
    <span className="other-pages">
      also
      {result.other_pages.map((page) => (
        <button
          key={page}
          title={`Open page ${page}`}
          onClick={(e) => {
            e.stopPropagation(); // the row would open its own page
            onOpen({ ...result, page, highlight: null });
          }}
        >
          {page}
        </button>
      ))}
    </span>
  );
}

interface Props {
  results: Result[];
  selected: number;
  message: string | null;
  onSelect: (index: number) => void;
  onOpen: (result: Result) => void;
}

export function ResultList({ results, selected, message, onSelect, onOpen }: Props) {
  const rows = useRef<(HTMLLIElement | null)[]>([]);

  useEffect(() => {
    rows.current[selected]?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  if (results.length === 0) {
    return message ? <div className="message">{message}</div> : null;
  }
  return (
    <ul className="results" role="listbox">
      {results.map((r, i) => (
        <li
          key={`${r.path}#${r.page ?? ""}#${i}`}
          ref={(el) => {
            rows.current[i] = el;
          }}
          role="option"
          aria-selected={i === selected}
          className={i === selected ? "row selected" : "row"}
          onMouseMove={() => i !== selected && onSelect(i)}
          onClick={() => onOpen(r)}
        >
          {r.thumbnail && (
            <img className="thumb" src={thumbUrl(r.thumbnail)} alt="" loading="lazy" />
          )}
          <div className="text">
            <div className="title">{r.title}</div>
            <div className="meta">
              {metaLine(r)}
              <OtherPages result={r} onOpen={onOpen} />
            </div>
            {r.snippet && <div className="snippet">{r.snippet}</div>}
          </div>
        </li>
      ))}
    </ul>
  );
}
