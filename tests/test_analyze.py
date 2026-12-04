from workshop_agent.agent.analyze import SYSTEMS, TOOLS, build_user_message
from workshop_agent.outputs.templates import ACTION_COLUMNS, CALCULATED, KDD_COLUMNS, RISK_COLUMNS


def test_workshop_schema_sections():
    schema = TOOLS["workshop"]["input_schema"]
    assert set(schema["required"]) == {"summary", "meeting_date", "kdds", "action_items", "risks_dependencies"}


def test_kdd_schema_follows_template():
    kdd_props = TOOLS["workshop"]["input_schema"]["properties"]["kdds"]["items"]["properties"]
    # calculated fields (meeting date, due date) are filled by code, not requested from the AI
    assert list(kdd_props) == [f for _, f in KDD_COLUMNS if f not in CALCULATED["kdds"]]
    assert kdd_props["criticality"]["enum"] == ["Critical", "High", "Medium", "Low"]


def test_columns_match_the_requested_template():
    heads = lambda cols: [h for h, _ in cols]
    assert "Time" not in heads(KDD_COLUMNS) + heads(ACTION_COLUMNS) + heads(RISK_COLUMNS)
    assert heads(KDD_COLUMNS)[-5:] == ["Meeting Date", "Person Responsible", "Criticality", "Due Date", "Scope Item"]
    assert "Owner" not in heads(ACTION_COLUMNS)
    assert {"Responsible Team", "Person Responsible"} <= set(heads(ACTION_COLUMNS))
    assert heads(RISK_COLUMNS)[-3:] == ["Person Responsible", "Criticality", "Due Date"]


def test_meeting_schema_sections():
    schema = TOOLS["meeting"]["input_schema"]
    assert set(schema["required"]) == {"summary", "action_items"}
    summary = schema["properties"]["summary"]["properties"]
    assert {"key_points", "decisions", "attendees", "agenda"} <= set(summary)


def test_each_mode_has_a_prompt():
    assert set(SYSTEMS) == set(TOOLS) == {"workshop", "meeting"}


def test_user_message_contains_inputs():
    msg = build_user_message("[00:01] hi", "BD6", "deck text")
    assert "BD6" in msg and "deck text" in msg and "[00:01] hi" in msg
