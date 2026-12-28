import { useEffect, useMemo, useRef, useState } from "react";
// The legacy build runs on older webviews (macOS WebKit lacks Map.getOrInsertComputed).
import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { fileUrl } from "../api/client";
import type { Result } from "../api/types";
import { useSearch } from "../hooks/useSearch";
import { formatHotkey } from "../lib/format";
import { openPdfExternally } from "../shell";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

// Font, CMap and decoder data, copied to public/pdfjs by scripts/copy-pdfjs-assets.mjs.
const ASSETS = {
  standardFontDataUrl: "/pdfjs/standard_fonts/",
  cMapUrl: "/pdfjs/cmaps/",
  cMapPacked: true,
  wasmUrl: "/pdfjs/wasm/",
};

interface Props {
  result: Result;
  /** The query that found `result`; it pre-fills the find box. */
  query: string;
  onClose: () => void;
}

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready" };

/** Page numbers (ascending) of the matches, for next / previous stepping. */
export function stepTo(pages: number[], from: number, dir: 1 | -1): number | null {
  if (pages.length === 0) return null;
  if (dir === 1) return pages.find((p) => p > from) ?? pages[0];
  return [...pages].reverse().find((p) => p < from) ?? pages[pages.length - 1];
}

/** One page of a PDF, with find-in-document and the engine's highlight boxes drawn on top. */
export function PdfViewer({ result, query, onClose }: Props) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [pageNo, setPageNo] = useState(result.page ?? 1);
  const [pageCount, setPageCount] = useState(0);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [width, setWidth] = useState(0);
  const [find, setFind] = useState(query);
  const stage = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const findInput = useRef<HTMLInputElement>(null);

  // Matches inside this document only, one per page, in page order.
  const found = useSearch(find, { scope: { paths: [result.path] }, limit: 100 });
  const matches = useMemo(
    () =>
      found.results
        .filter((r) => r.path === result.path && r.page !== null)
        .sort((a, b) => (a.page as number) - (b.page as number)),
    [found.results, result.path],
  );
  const matchPages = useMemo(() => matches.map((m) => m.page as number), [matches]);
  const here = matches.findIndex((m) => m.page === pageNo);
  // Until the find search answers, show the result that was opened.
  const onPage = matches.length > 0 ? matches[here] : pageNo === result.page ? result : undefined;

  // Open the document. Ranges mean only the pages we look at are fetched, not the whole book.
  useEffect(() => {
    let alive = true;
    const task = pdfjs.getDocument({ url: fileUrl(result.path), disableAutoFetch: true, ...ASSETS });
    task.promise
      .then((d) => {
        if (!alive) return;
        setDoc(d);
        setPageCount(d.numPages);
        setPageNo(Math.min(Math.max(result.page ?? 1, 1), d.numPages));
        setLoad({ state: "ready" });
      })
      .catch((e: unknown) => {
        if (!alive) return; // this attempt was replaced (e.g. React's dev double-run)
        const name = e instanceof Error ? e.name : "";
        setLoad({
          state: "error",
          message:
            name === "MissingPDFException"
              ? "This file is not available on disk."
              : e instanceof Error
                ? e.message
                : "Could not open the PDF.",
        });
      });
    return () => {
      alive = false;
      void task.destroy();
    };
  }, [result.path, result.page]);

  // The window grows after the viewer opens, so follow the stage width instead of reading it once.
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setWidth(Math.floor(el.clientWidth)));
    observer.observe(el);
    setWidth(Math.floor(el.clientWidth));
    return () => observer.disconnect();
  }, []);

  // Draw the current page, fitted to the width of the stage.
  useEffect(() => {
    if (!doc || !canvas.current || !width) return;
    let cancelled = false;
    let renderTask: ReturnType<Awaited<ReturnType<PDFDocumentProxy["getPage"]>>["render"]> | null =
      null;
    void doc.getPage(pageNo).then((page) => {
      if (cancelled || !canvas.current) return;
      const base = page.getViewport({ scale: 1 });
      const scale = width / base.width;
      const ratio = window.devicePixelRatio || 1;
      const viewport = page.getViewport({ scale: scale * ratio });
      const el = canvas.current;
      el.width = Math.floor(viewport.width);
      el.height = Math.floor(viewport.height);
      setSize({ width: viewport.width / ratio, height: viewport.height / ratio });
      renderTask = page.render({ canvas: el, viewport });
      renderTask.promise.catch((e: unknown) => {
        if (e instanceof pdfjs.RenderingCancelledException) return; // fast page flips cancel renders
        setLoad({
          state: "error",
          message: `Could not draw this page: ${e instanceof Error ? e.message : String(e)}`,
        });
      });
    });
    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [doc, pageNo, width]);

  const step = (dir: 1 | -1) => {
    const next = stepTo(matchPages, pageNo, dir);
    if (next !== null) setPageNo(next);
  };

  // Pull the latest step() into the key handler without re-binding it on every render.
  const stepRef = useRef(step);
  stepRef.current = step;

  // A new find text jumps to the first match at or after the current page.
  useEffect(() => {
    if (matchPages.length === 0) return;
    setPageNo((p) => matchPages.find((m) => m >= p) ?? matchPages[0]);
  }, [matchPages]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLInputElement;
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "f") {
        findInput.current?.focus();
        findInput.current?.select();
      } else if (mod && e.key.toLowerCase() === "g") {
        stepRef.current(e.shiftKey ? -1 : 1);
      } else if (typing) {
        if (e.key === "Enter") stepRef.current(e.shiftKey ? -1 : 1);
        else if (e.key === "Escape") findInput.current?.blur();
        else return; // arrows and letters belong to the text box
      } else if (e.key === "Escape") onClose();
      else if (e.key === "ArrowRight" || e.key === "PageDown")
        setPageNo((p) => Math.min(p + 1, pageCount));
      else if (e.key === "ArrowLeft" || e.key === "PageUp") setPageNo((p) => Math.max(p - 1, 1));
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, pageCount]);

  const highlight = onPage?.highlight ?? null;
  const isFigure = onPage?.kind === "figure";
  const counter = !find.trim()
    ? ""
    : matches.length > 0
      ? `${here >= 0 ? here + 1 : "–"} / ${matches.length}`
      : found.tookMs !== null
        ? "No matches"
        : "";

  return (
    <div className="viewer">
      <div className="viewer-head">
        <button className="back" onClick={onClose} title="Back to results (Esc)">
          ←
        </button>
        <span className="viewer-title">{result.title}</span>
        <div className="find">
          <input
            ref={findInput}
            value={find}
            spellCheck={false}
            placeholder={`Find in document (${formatHotkey("CommandOrControl+F")})`}
            onChange={(e) => setFind(e.target.value)}
          />
          <span className="find-count">{counter}</span>
          <button onClick={() => step(-1)} disabled={matches.length === 0} title={`Previous (${formatHotkey("Shift+Enter")})`}>
            ↑
          </button>
          <button onClick={() => step(1)} disabled={matches.length === 0} title={`Next (${formatHotkey("Enter")})`}>
            ↓
          </button>
        </div>
        <span className="viewer-meta">
          {pageCount > 0 ? `page ${pageNo} / ${pageCount}` : ""}
        </span>
        <button
          className="ext"
          onClick={() => void openPdfExternally(result.path, pageNo, highlight?.quotes).catch(() => {})}
          title="Open this page in your default PDF app"
        >
          Open in app
        </button>
      </div>
      <div className="viewer-body">
        {load.state === "error" && <div className="message">{load.message}</div>}
        <div ref={stage} className="stage" hidden={load.state === "error"}>
          <div className="page" style={size ? { width: size.width, height: size.height } : undefined}>
            <canvas ref={canvas} style={size ? { width: size.width, height: size.height } : undefined} />
            {highlight?.boxes.map((b, i) => (
              <div
                key={i}
                className={isFigure ? "hit figure" : "hit"}
                style={{
                  left: `${(b[0] / highlight.page_size[0]) * 100}%`,
                  top: `${(b[1] / highlight.page_size[1]) * 100}%`,
                  width: `${((b[2] - b[0]) / highlight.page_size[0]) * 100}%`,
                  height: `${((b[3] - b[1]) / highlight.page_size[1]) * 100}%`,
                }}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
