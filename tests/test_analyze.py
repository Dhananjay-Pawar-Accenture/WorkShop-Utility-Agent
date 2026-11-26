from workshop_agent.agent.analyze import SYSTEMS, TOOLS, build_user_message
from workshop_agent.outputs.templates import KDD_COLUMNS


def test_workshop_schema_sections():
    schema = TOOLS["workshop"]["input_schema"]
    assert set(schema["required"]) == {"summary", "kdds", "action_items", "risks_dependencies"}


def test_kdd_schema_follows_template():
    kdd_props = TOOLS["workshop"]["input_schema"]["properties"]["kdds"]["items"]["properties"]
    assert list(kdd_props) == [field for _, field in KDD_COLUMNS]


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
