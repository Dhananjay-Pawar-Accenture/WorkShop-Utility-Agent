"""Find the meeting date when the user did not type one.

Order used by the pipeline (first hit wins):
  1. date typed by the user                      ("entered")
  2. date stated inside the transcript/material  ("stated in the material", found by Claude)
  3. date in a file name, e.g. Teams "Recording_20261210"            ("file name")
  4. recording metadata (creation_time of the audio/video container) ("recording metadata")
  5. transcript document properties (created date of a .docx/.pdf)   ("document properties")
Steps 3-5 are best-effort hints: a copied or re-exported file can carry a later date than the meeting.
Dates in the future or before 2000 are ignored.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from workshop_agent.agent.enrich import parse_date

_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_NAME_PATTERNS = [
    (re.compile(r"(?<!\d)(20\d{2})[-_.](\d{2})[-_.](\d{2})(?!\d)"), "ymd"),       # 2026-12-10, 2026_12_10
    (re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)"), "ymd"),                  # 20261210
    (re.compile(rf"(?<!\d)(\d{{1,2}})[-_ .]({_MON})[-_ .,]*(20\d{{2}})", re.I), "dmy_text"),  # 10-Dec-2026
    (re.compile(rf"({_MON})[-_ .]+(\d{{1,2}})[-_ .,]+(20\d{{2}})", re.I), "mdy_text"),        # Dec 10, 2026
]


def _valid(d: date | None) -> date | None:
    return d if d and date(2000, 1, 1) <= d <= date.today() + timedelta(days=1) else None


def from_filename(name: str) -> date | None:
    stem = Path(name).stem
    for rx, kind in _NAME_PATTERNS:
        m = rx.search(stem)
        if not m:
            continue
        try:
            if kind == "ymd":
                d = date(int(m[1]), int(m[2]), int(m[3]))
            elif kind == "dmy_text":
                d = parse_date(f"{m[1]} {m[2][:3]} {m[3]}")
            else:
                d = parse_date(f"{m[2]} {m[1][:3]} {m[3]}")
        except ValueError:
            continue
        if _valid(d):
            return d
    return None


def from_recording(path) -> date | None:
    try:
        import av

        with av.open(str(path)) as c:
            raw = (c.metadata or {}).get("creation_time") or ""
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
        return _valid(date(int(m[1]), int(m[2]), int(m[3]))) if m else None
    except Exception:
        return None


def from_document(path) -> date | None:
    suffix = Path(path).suffix.lower()
    try:
        if suffix in (".docx", ".pptx", ".xlsx"):
            if suffix == ".docx":
                from docx import Document as Doc
                created = Doc(str(path)).core_properties.created
            elif suffix == ".pptx":
                from pptx import Presentation
                created = Presentation(str(path)).core_properties.created
            else:
                from openpyxl import load_workbook
                created = load_workbook(str(path), read_only=True).properties.created
            return _valid(created.date()) if isinstance(created, datetime) else None
        if suffix == ".pdf":
            from pypdf import PdfReader

            created = PdfReader(str(path)).metadata.creation_date
            return _valid(created.date()) if created else None
    except Exception:
        return None
    return None


def detect(recording=None, transcript_file=None, notes_files=()) -> tuple[date | None, str]:
    """Best guess from file names and metadata; (None, "") when nothing reliable is found."""
    files = [f for f in (recording, transcript_file, *notes_files) if f]
    for f in files:
        d = from_filename(Path(f).name)
        if d:
            return d, "file name"
    if recording and (d := from_recording(recording)):
        return d, "recording metadata"
    if transcript_file and (d := from_document(transcript_file)):
        return d, "document properties"
    return None, ""
