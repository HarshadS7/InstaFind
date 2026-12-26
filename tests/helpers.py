"""Builders for test records."""

from __future__ import annotations

from engine.contracts import FileRecord, PageRecord


def make_file(path: str, size: int = 100, mtime: float = 1.0) -> FileRecord:
    name = path.rsplit("/", 1)[-1]
    folder = path.rsplit("/", 1)[0] if "/" in path else ""
    return FileRecord(
        path=path, name=name, ext=name.rsplit(".", 1)[-1], size=size, mtime=mtime, folder=folder
    )


def make_page(path: str, page_no: int, text: str, chapter: str | None = None) -> PageRecord:
    return PageRecord(
        doc_path=path, page_no=page_no, text=text, page_size=(612.0, 792.0), chapter=chapter
    )


def make_pdf(*pages: tuple[str, str], outline: list[tuple[str, int]] = ()) -> bytes:
    """A tiny PDF from (content stream, extra page entries) pairs. Font /F1 is Helvetica.

    `outline` lists (title, 0-based page). There is no xref table: PDFium rebuilds it.
    """
    first_page, first_mark = 10, 1000
    kids = " ".join(f"{first_page + 2 * i} 0 R" for i in range(len(pages)))
    objects = {
        1: "<< /Type /Catalog /Pages 2 0 R /Outlines 4 0 R >>",
        2: f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>",
        3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        4: f"<< /First {first_mark} 0 R /Last {first_mark + len(outline) - 1} 0 R >>"
        if outline
        else "<< >>",
    }
    for i, (content, extra) in enumerate(pages):
        number = first_page + 2 * i
        objects[number] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] {extra} "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {number + 1} 0 R >>"
        )
        objects[number + 1] = f"<< /Length {len(content)} >>\nstream\n{content}\nendstream"
    for i, (title, page) in enumerate(outline):
        after = f"/Next {first_mark + i + 1} 0 R" if i + 1 < len(outline) else ""
        dest = f"[{first_page + 2 * page} 0 R /Fit]"
        objects[first_mark + i] = f"<< /Title ({title}) /Parent 4 0 R /Dest {dest} {after} >>"
    body = "\n".join(f"{n} 0 obj\n{o}\nendobj" for n, o in objects.items())
    return f"%PDF-1.4\n{body}\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n".encode("latin-1")


def text_at(x: float, y: float, text: str, size: int = 12) -> str:
    """Content stream that writes `text` with its baseline starting at (x, y)."""
    return f"BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET\n"
