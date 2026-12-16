// pdf.js loads font, CMap and decoder data at runtime. Copy it next to the app so it works
// offline. Output goes to public/pdfjs (gitignored); runs on install, dev and build.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const pdfjs = dirname(createRequire(import.meta.url).resolve("pdfjs-dist/package.json"));
const out = join(root, "public", "pdfjs");

rmSync(out, { recursive: true, force: true });
for (const dir of ["standard_fonts", "cmaps", "wasm"]) {
  mkdirSync(join(out, dir), { recursive: true });
  cpSync(join(pdfjs, dir), join(out, dir), { recursive: true });
}
