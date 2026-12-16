import { useEffect, useRef, useState } from "react";
// The legacy build runs on older webviews (macOS WebKit lacks Map.getOrInsertComputed).
import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { fileUrl } from "../api/client";
import type { Result } from "../api/types";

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
  onClose: () => void;
}

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready" };

/** One page of a PDF, with the engine's highlight boxes drawn over the matched words. */
export function PdfViewer({ result, onClose }: Props) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [pageNo, setPageNo] = useState(result.page ?? 1);
  const [pageCount, setPageCount] = useState(0);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [width, setWidth] = useState(0);
  const stage = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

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

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowRight" || e.key === "PageDown") setPageNo((p) => Math.min(p + 1, pageCount));
      else if (e.key === "ArrowLeft" || e.key === "PageUp") setPageNo((p) => Math.max(p - 1, 1));
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, pageCount]);

  // Boxes are in PDF points on the result's page; place them as fractions of that page.
  const highlight = pageNo === result.page ? result.highlight : null;

  return (
    <div className="viewer">
      <div className="viewer-head">
        <button className="back" onClick={onClose} title="Back to results (Esc)">
          ←
        </button>
        <span className="viewer-title">{result.title}</span>
        <span className="viewer-meta">
          {result.chapter && <>{result.chapter} · </>}
          {pageCount > 0 ? `page ${pageNo} / ${pageCount}` : ""}
        </span>
      </div>
      <div className="viewer-body">
        {load.state === "error" && <div className="message">{load.message}</div>}
        <div ref={stage} className="stage" hidden={load.state === "error"}>
            <div className="page" style={size ? { width: size.width, height: size.height } : undefined}>
              <canvas ref={canvas} style={size ? { width: size.width, height: size.height } : undefined} />
              {highlight?.boxes.map((b, i) => (
                <div
                  key={i}
                  className="hit"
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
