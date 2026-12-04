"""Standard output templates.

KDD_COLUMNS is the single source of truth for the KDD catalogue: the AI schema, the Word table,
the Excel sheet and the PowerPoint table are all generated from it. To adopt the official KDD
template, edit this list only: (column header, field name).
"""

KDD_COLUMNS = [
    ("ID", "id"),
    ("Process Area", "process_area"),
    ("Decision Title", "title"),
    ("Decision", "detail"),
    ("Rationale", "rationale"),
    ("Alternatives Considered", "alternatives"),
    ("Impact", "impact"),
    ("Decided By", "decided_by"),
    ("Status", "status"),  # Agreed / Proposed / Open
    ("Meeting Date", "meeting_date"),  # calculated, see agent/enrich.py
    ("Person Responsible", "person_responsible"),  # only for Open KDDs; blank when not identified
    ("Criticality", "criticality"),  # Critical / High / Medium / Low
    ("Due Date", "due_date"),  # calculated: meeting date + 2/4/6/8 days
    ("Scope Item", "scope_item"),  # blank unless it can be determined reliably
]

ACTION_COLUMNS = [
    ("ID", "id"), ("Description", "description"), ("Responsible Team", "responsible_team"),
    ("Person Responsible", "person_responsible"), ("Due Date", "due_date"),
]

RISK_COLUMNS = [
    ("ID", "id"), ("Type", "type"), ("Description", "description"),
    ("Person Responsible", "person_responsible"), ("Criticality", "criticality"),
    ("Due Date", "due_date"),  # calculated: meeting date + 2/4/6/8 days
]

# Filled in by code (agent/enrich.py), so they are not part of the schema the AI is asked to fill.
CALCULATED = {"kdds": {"meeting_date", "due_date"}, "risks_dependencies": {"due_date"}}

MODES = {
    "workshop": {
        "label": "Workshop analysis",
        "heading": "Workshop Summary",
        "subtitle": "Workshop Analysis",
        "sections": [("Agenda", "agenda"), ("Attendees", "attendees"), ("Outcomes", "outcomes")],
        "tables": [
            ("KDD Catalogue", "kdds", KDD_COLUMNS),
            ("Action Items", "action_items", ACTION_COLUMNS),
            ("Risks & Dependencies", "risks_dependencies", RISK_COLUMNS),
        ],
    },
    "meeting": {
        "label": "General",
        "heading": "Minutes of Meeting",
        "subtitle": "Minutes of Meeting",
        "sections": [
            ("Agenda", "agenda"), ("Attendees", "attendees"),
            ("Key Discussion Points", "key_points"), ("Decisions", "decisions"),
        ],
        "tables": [("Action Items", "action_items", ACTION_COLUMNS)],
    },
}


def mode_config(data: dict) -> dict:
    return MODES[data.get("mode", "workshop")]
