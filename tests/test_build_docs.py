from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from workshop_agent.outputs.build_docs import build_all
from workshop_agent.outputs.templates import KDD_COLUMNS

ACTION = {"id": "A1", "description": "Do it", "owner": "Priya", "due_date": "Fri", "timestamp": "00:07"}

WORKSHOP = {
    "mode": "workshop",
    "summary": {"title": "Test Workshop", "agenda": ["A"], "attendees": ["P"], "outcomes": ["O"]},
    "action_items": [ACTION],
    "kdds": [
        {"id": "K1", "process_area": "O2C", "title": "Credit check", "detail": "Use standard",
         "rationale": "No code", "alternatives": "Custom", "impact": "Low", "decided_by": "All",
         "status": "Agreed", "timestamp": "00:07"}
    ],
    "risks_dependencies": [{"id": "D1", "type": "Risk", "description": "x", "timestamp": "00:09"}],
}

MEETING = {
    "mode": "meeting",
    "summary": {
        "title": "Weekly Sync", "agenda": ["Status"], "attendees": ["P"],
        "key_points": ["Plan agreed"], "decisions": ["Go live in May"],
    },
    "action_items": [ACTION],
}


def test_workshop_outputs(tmp_path):
    docx_p, xlsx_p, pptx_p = build_all(WORKSHOP, "t", tmp_path)

    assert any("Test Workshop" in p.text for p in Document(docx_p).paragraphs)
    wb = load_workbook(xlsx_p)
    assert wb.sheetnames == ["Overview", "KDD Catalogue", "Action Items", "Risks & Dependencies"]
    assert wb["Action Items"]["B2"].value == "Do it"
    # KDD sheet follows the standard template exactly
    assert [c.value for c in wb["KDD Catalogue"][1]] == [h for h, _ in KDD_COLUMNS]
    assert wb["KDD Catalogue"]["D2"].value == "Use standard"
    assert len(Presentation(pptx_p).slides) >= 5


def test_meeting_outputs_are_mom_only(tmp_path):
    docx_p, xlsx_p, pptx_p = build_all(MEETING, "m", tmp_path)

    doc = Document(docx_p)
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Minutes of Meeting" in text and "Go live in May" in text and "Plan agreed" in text
    assert "KDD" not in text and "Risks" not in text
    assert load_workbook(xlsx_p).sheetnames == ["Overview", "Action Items"]
