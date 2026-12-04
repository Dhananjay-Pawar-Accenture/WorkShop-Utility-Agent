"""Post-processing of the AI result: meeting date, criticality and the calculated due dates.

The AI only *identifies* facts (criticality, people, teams, scope item). Dates are calculated here,
in code, so the rule is exact and can be re-applied whenever the meeting date or criticality changes:
    Critical = meeting date + 2 days, High = +4, Medium = +6, Low = +8 (calendar days).
"""
import re
from datetime import date, datetime, timedelta

from workshop_agent.outputs.templates import ACTION_COLUMNS, KDD_COLUMNS, RISK_COLUMNS

CRITICALITY_DAYS = {"Critical": 2, "High": 4, "Medium": 6, "Low": 8}
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%B %d, %Y", "%b %d, %Y")
_NOT_STATED = {"not stated", "n/a", "na", "none", "unknown", "tbd", "-", "--"}


def parse_date(value) -> date | None:
    """Accepts an ISO date or the display format; returns None for anything else (never guesses)."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    text = re.sub(r"[T ]\d{1,2}:\d{2}.*$", "", text)  # drop any time part
    for fmt in _FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def format_date(d: date | None) -> str:
    """10-Dec-2026 (no time, no locale dependence)."""
    return f"{d.day:02d}-{_MONTHS[d.month - 1]}-{d.year}" if d else ""


def normalise_criticality(value) -> str:
    v = str(value or "").strip().lower()
    for name in CRITICALITY_DAYS:
        if v == name.lower():
            return name
    return ""


def due_date(meeting_date, criticality) -> str:
    """Formatted due date, or '' when the meeting date or the criticality is missing/invalid."""
    d, c = parse_date(meeting_date), normalise_criticality(criticality)
    return format_date(d + timedelta(days=CRITICALITY_DAYS[c])) if d and c else ""


def _blank_if_unstated(value) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in _NOT_STATED else text


def _ordered(row: dict, columns) -> dict:
    """Row with exactly the template's fields, in template order (drops legacy fields like timestamp)."""
    return {field: row.get(field, "") for _, field in columns}


def enrich(analysis: dict, meeting_date=None) -> dict:
    """Apply the KDD / action / risk rules. meeting_date (user supplied) wins over the AI-extracted one."""
    md = parse_date(meeting_date) or parse_date(analysis.get("meeting_date"))
    analysis["meeting_date"] = md.isoformat() if md else ""

    people_fields = ("person_responsible", "responsible_team", "scope_item", "decided_by")

    kdds = []
    for r in analysis.get("kdds", []) or []:
        r = dict(r)
        for f in people_fields:
            if f in r:
                r[f] = _blank_if_unstated(r[f])
        r["criticality"] = normalise_criticality(r.get("criticality"))
        if str(r.get("status", "")).strip().lower() != "open":
            r["person_responsible"] = ""  # only Open KDDs have a person responsible
        r["meeting_date"] = format_date(md)
        r["due_date"] = due_date(md, r["criticality"])
        kdds.append(_ordered(r, KDD_COLUMNS))
    if "kdds" in analysis:
        analysis["kdds"] = kdds

    actions = []
    for r in analysis.get("action_items", []) or []:
        r = dict(r)
        for f in ("person_responsible", "responsible_team", "due_date"):
            r[f] = _blank_if_unstated(r.get(f))
        actions.append(_ordered(r, ACTION_COLUMNS))
    if "action_items" in analysis:
        analysis["action_items"] = actions

    risks = []
    for r in analysis.get("risks_dependencies", []) or []:
        r = dict(r)
        r["person_responsible"] = _blank_if_unstated(r.get("person_responsible"))
        r["criticality"] = normalise_criticality(r.get("criticality"))
        r["due_date"] = due_date(md, r["criticality"])
        risks.append(_ordered(r, RISK_COLUMNS))
    if "risks_dependencies" in analysis:
        analysis["risks_dependencies"] = risks
    return analysis
