import pytest
from docx import Document
from openpyxl import Workbook
from pptx import Presentation

from workshop_agent.readers.documents import read_any


def test_docx(tmp_path):
    p = tmp_path / "notes.docx"
    d = Document()
    d.add_paragraph("Decision: use standard credit check")
    d.save(p)
    assert "standard credit check" in read_any(p)


def test_pptx(tmp_path):
    p = tmp_path / "deck.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Order to Cash"
    prs.save(p)
    text = read_any(p)
    assert "Slide 1" in text and "Order to Cash" in text


def test_xlsx(tmp_path):
    p = tmp_path / "scope.xlsx"
    wb = Workbook()
    wb.active.append(["Scope Item", "Name"])
    wb.active.append(["BD6", "Sales Order Processing"])
    wb.save(p)
    assert "BD6 | Sales Order Processing" in read_any(p)


def test_unsupported(tmp_path):
    with pytest.raises(ValueError):
        read_any(tmp_path / "x.zip")