import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.util import Inches, Pt as PPt

from workshop_agent.config import settings
from workshop_agent.outputs.templates import mode_config

PURPLE = "7500C0"
LONG_FIELDS = ("description", "detail", "rationale", "alternatives", "impact")


def build_word(data: dict, path: Path) -> None:
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10)
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width

    cfg = mode_config(data)
    s = data["summary"]
    doc.add_heading(s["title"], 0)
    doc.add_heading(cfg["heading"], 1)
    for label, key in cfg["sections"]:
        doc.add_heading(label, 2)
        for item in s.get(key, []):
            doc.add_paragraph(item, style="List Bullet")

    for name, key, cols in cfg["tables"]:
        doc.add_heading(name, 1)
        rows = data.get(key, [])
        if not rows:
            doc.add_paragraph("None recorded.")
            continue
        t = doc.add_table(rows=1, cols=len(cols))
        t.style = "Light Grid Accent 1"
        for cell, (h, _) in zip(t.rows[0].cells, cols):
            cell.text = h
        for r in rows:
            cells = t.add_row().cells
            for cell, (_, f) in zip(cells, cols):
                cell.text = str(r.get(f, ""))
    doc.save(path)


def build_excel(data: dict, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Overview"
    cfg = mode_config(data)
    s = data["summary"]
    ws["A1"] = s["title"]
    ws["A1"].font = Font(bold=True, size=14)
    row = 3
    for label, key in cfg["sections"]:
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        row += 1
        for item in s.get(key, []):
            ws.cell(row=row, column=1, value=item)
            row += 1
        row += 1
    ws.column_dimensions["A"].width = 100

    fill = PatternFill("solid", fgColor=PURPLE)
    for name, key, cols in cfg["tables"]:
        sh = wb.create_sheet(name[:31])
        sh.append([h for h, _ in cols])
        for c in sh[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = fill
        for r in data.get(key, []):
            sh.append([r.get(f, "") for _, f in cols])
        for i, (_, f) in enumerate(cols, 1):
            sh.column_dimensions[get_column_letter(i)].width = 60 if f in LONG_FIELDS else 18
        for rw in sh.iter_rows(min_row=2):
            for c in rw:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        sh.freeze_panes = "A2"
        sh.auto_filter.ref = sh.dimensions
    wb.save(path)


SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.5
CONTENT_W = SLIDE_W - 2 * MARGIN
TABLE_TOP = 1.45
TABLE_BOTTOM = SLIDE_H - 0.4

# Relative column widths by field: long free text gets more room than ids, status and time.
_WEIGHTS = {
    "id": 0.6, "time": 0.8, "timestamp": 0.8, "status": 0.9, "type": 1.0, "owner": 1.1,
    "due_date": 1.1, "decided_by": 1.2, "meeting_date": 1.1, "criticality": 0.9,
    "person_responsible": 1.3, "responsible_team": 1.3, "scope_item": 1.2, "process_area": 1.6, "title": 1.8,
    "description": 4.0, "detail": 3.0, "rationale": 2.6, "alternatives": 2.2, "impact": 2.2,
}


def _place(shape, left, top, width, height) -> None:
    """Set all four coordinates; setting only some leaves the rest at 0 for placeholders."""
    shape.left, shape.top, shape.width, shape.height = (
        Inches(left), Inches(top), Inches(width), Inches(height))


def _col_widths(cols) -> list[float]:
    w = [_WEIGHTS.get(f, 1.5) for _, f in cols]
    total = sum(w)
    return [CONTENT_W * x / total for x in w]


def _row_height(texts, widths, pt) -> float:
    """Estimated rendered height (inches) of a table row: the tallest wrapped cell."""
    chars_per_inch = 144 / pt  # average glyph is about half the point size wide
    lines = 1
    for text, w in zip(texts, widths):
        per_line = max(1, int((w - 0.2) * chars_per_inch))
        lines = max(lines, sum(max(1, -(-len(part) // per_line)) for part in str(text).splitlines() or [""]))
    return lines * pt * 1.25 / 72 + 0.14


def _paginate(rows, cols, widths, pt) -> list[list[dict]]:
    avail = TABLE_BOTTOM - TABLE_TOP - _row_height([h for h, _ in cols], widths, pt)
    pages, cur, used = [], [], 0.0
    for r in rows:
        h = _row_height([r.get(f, "") for _, f in cols], widths, pt)
        if cur and used + h > avail:
            pages.append(cur)
            cur, used = [], 0.0
        cur.append(r)
        used += h
    if cur:
        pages.append(cur)
    return pages or [[]]


def _set_font(cell, pt, bold=False) -> None:
    for p in cell.text_frame.paragraphs:
        p.font.size = PPt(pt)
        p.font.bold = bold
    cell.margin_left = cell.margin_right = Inches(0.06)
    cell.margin_top = cell.margin_bottom = Inches(0.03)


def build_ppt(data: dict, path: Path) -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    cfg = mode_config(data)
    s = data["summary"]

    sl = prs.slides.add_slide(prs.slide_layouts[0])  # title slide
    sl.shapes.title.text = s["title"]
    sl.placeholders[1].text = cfg["subtitle"]
    _place(sl.shapes.title, MARGIN, 2.2, CONTENT_W, 1.6)
    _place(sl.placeholders[1], MARGIN, 4.0, CONTENT_W, 1.0)
    for p in sl.shapes.title.text_frame.paragraphs:
        p.font.size = PPt(36)

    # Summary sections (outcomes / key points / decisions...) as bullet slides
    for label, key in cfg["sections"]:
        items = s.get(key) or []
        if not items or key in ("agenda", "attendees"):
            continue
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = label
        _place(sl.shapes.title, MARGIN, 0.3, CONTENT_W, 0.9)
        body = sl.placeholders[1]
        _place(body, MARGIN, 1.4, CONTENT_W, SLIDE_H - 1.9)
        tf = body.text_frame
        tf.word_wrap = True
        tf.text = str(items[0])
        for item in items[1:]:
            tf.add_paragraph().text = str(item)
        size = 20 if len(items) <= 6 else 16 if len(items) <= 10 else 13
        for p in tf.paragraphs:
            p.font.size = PPt(size)

    for name, key, cols in cfg["tables"]:
        rows = data.get(key, [])
        widths = _col_widths(cols)
        pt = 11 if len(cols) <= 5 else 10 if len(cols) <= 7 else 9 if len(cols) <= 10 else 8
        pages = _paginate(rows, cols, widths, pt)
        for n, chunk in enumerate(pages, 1):
            sl = prs.slides.add_slide(prs.slide_layouts[5])  # title only
            suffix = f" ({n}/{len(pages)})" if len(pages) > 1 else ""
            sl.shapes.title.text = name + suffix
            _place(sl.shapes.title, MARGIN, 0.3, CONTENT_W, 0.9)
            if not rows:
                tb = sl.shapes.add_textbox(Inches(MARGIN), Inches(1.5), Inches(CONTENT_W), Inches(0.8))
                tb.text_frame.text = "None recorded."
                tb.text_frame.paragraphs[0].font.size = PPt(18)
                continue
            gf = sl.shapes.add_table(len(chunk) + 1, len(cols), Inches(MARGIN), Inches(TABLE_TOP),
                                     Inches(CONTENT_W), Inches(0.4))
            tbl = gf.table
            for j, w in enumerate(widths):
                tbl.columns[j].width = Inches(w)
            for j, (h, _) in enumerate(cols):
                tbl.cell(0, j).text = h
                _set_font(tbl.cell(0, j), pt, bold=True)
            for i, r in enumerate(chunk, 1):
                for j, (_, f) in enumerate(cols):
                    tbl.cell(i, j).text = str(r.get(f, ""))
                    _set_font(tbl.cell(i, j), pt)
    prs.save(path)


def build_all(data: dict, stem: str, out_dir: Path | None = None) -> list[Path]:
    out_dir = Path(out_dir or settings.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [
        out_dir / f"{stem}_report.docx",
        out_dir / f"{stem}_catalogs.xlsx",
        out_dir / f"{stem}_summary.pptx",
    ]
    build_word(data, paths[0])
    build_excel(data, paths[1])
    build_ppt(data, paths[2])
    return paths


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m workshop_agent.outputs.build_docs <analysis.json>")
        sys.exit(1)
    src = Path(sys.argv[1])
    analysis = json.loads(src.read_text(encoding="utf-8"))
    stem = src.stem.replace("_analysis", "")
    for p in build_all(analysis, stem):
        print("Created:", p)