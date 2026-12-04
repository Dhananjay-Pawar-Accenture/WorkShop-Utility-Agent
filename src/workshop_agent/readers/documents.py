from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader


def read_docx(path) -> str:
    doc = Document(str(path))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def read_pptx(path) -> str:
    prs = Presentation(str(path))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        out.append(f"--- Slide {i} ---")
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                out.append(shape.text_frame.text.strip())
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    out.append(" | ".join(c.text.strip() for c in row.cells))
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                out.append("[Picture/diagram on this slide]")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            out.append("Notes: " + slide.notes_slide.notes_text_frame.text.strip())
    return "\n".join(out)


def read_xlsx(path) -> str:
    wb = load_workbook(str(path), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"--- Sheet: {ws.title} ---")
        for row in ws.iter_rows(values_only=True):
            if any(c is not None for c in row):
                out.append(" | ".join("" if c is None else str(c) for c in row))
    wb.close()
    return "\n".join(out)


def read_pdf(path) -> str:
    reader = PdfReader(str(path))
    return "\n".join(
        f"--- Page {i} ---\n{(page.extract_text() or '').strip()}"
        for i, page in enumerate(reader.pages, 1)
    )


def decode_text(data: bytes) -> str:
    """UTF-8 (with or without BOM); otherwise Windows-1252, which is what Notepad/Word 'ANSI' files use."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def read_text(path) -> str:
    return decode_text(Path(path).read_bytes())


READERS = {
    ".docx": read_docx,
    ".pptx": read_pptx,
    ".xlsx": read_xlsx,
    ".pdf": read_pdf,
    ".txt": read_text,
    ".md": read_text,
    ".vtt": read_text,  # Teams / Zoom caption exports
    ".srt": read_text,
}


def read_any(path) -> str:
    """Read a supported file and return its text."""
    suffix = Path(path).suffix.lower()
    if suffix not in READERS:
        raise ValueError(f"Unsupported file type: {suffix} (supported: {', '.join(READERS)})")
    return READERS[suffix](path)