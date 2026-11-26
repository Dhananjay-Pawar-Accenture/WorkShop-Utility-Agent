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
    ("Time", "timestamp"),
]

ACTION_COLUMNS = [
    ("ID", "id"), ("Description", "description"), ("Owner", "owner"),
    ("Due Date", "due_date"), ("Time", "timestamp"),
]

RISK_COLUMNS = [
    ("ID", "id"), ("Type", "type"), ("Description", "description"), ("Time", "timestamp"),
]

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
        "label": "Common meeting",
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
