import pytest

from workshop_agent.agent.enrich import due_date, enrich, format_date, parse_date


@pytest.mark.parametrize("crit,expected", [
    ("Critical", "12-Dec-2026"), ("High", "14-Dec-2026"), ("Medium", "16-Dec-2026"), ("Low", "18-Dec-2026"),
    ("critical", "12-Dec-2026"), (" LOW ", "18-Dec-2026"),
])
def test_due_date_rules_from_the_spec_example(crit, expected):
    assert due_date("2026-12-10", crit) == expected


def test_due_date_uses_calendar_days_across_month_and_year_end():
    assert due_date("2026-12-30", "Medium") == "05-Jan-2027"
    assert due_date("2028-02-27", "Critical") == "29-Feb-2028"  # leap year


@pytest.mark.parametrize("md,crit", [("", "High"), ("2026-12-10", ""), ("2026-12-10", "Urgent"), ("garbage", "High"), (None, None)])
def test_due_date_blank_when_input_missing_or_invalid(md, crit):
    assert due_date(md, crit) == ""


def test_parse_and_format_date():
    assert format_date(parse_date("2026-12-10")) == "10-Dec-2026"
    assert parse_date("10-Dec-2026") == parse_date("2026-12-10T09:30:00") == parse_date("10/12/2026")
    assert parse_date("next Tuesday") is None and format_date(None) == ""


def _analysis(**over):
    a = {
        "meeting_date": "",
        "kdds": [
            {"id": "K1", "title": "t", "status": "Open", "person_responsible": "Priya", "criticality": "High",
             "scope_item": "BD9", "timestamp": "00:07"},
            {"id": "K2", "title": "t", "status": "Agreed", "person_responsible": "Raj", "criticality": "bogus",
             "scope_item": "Not stated"},
        ],
        "action_items": [{"id": "A1", "description": "d", "owner": "Priya", "responsible_team": "Not stated",
                          "person_responsible": "", "due_date": "Not stated", "timestamp": "00:01"}],
        "risks_dependencies": [{"id": "D1", "type": "Risk", "description": "d", "person_responsible": "Sam",
                                "criticality": "Critical"}],
    }
    a.update(over)
    return a


def test_enrich_fills_dates_and_applies_blanking_rules():
    a = enrich(_analysis(), "2026-12-10")
    k1, k2 = a["kdds"]
    assert (k1["meeting_date"], k1["due_date"], k1["person_responsible"]) == ("10-Dec-2026", "14-Dec-2026", "Priya")
    assert k2["criticality"] == "" and k2["due_date"] == ""  # invalid criticality -> blank, not guessed
    assert k2["person_responsible"] == ""  # only Open KDDs carry a person
    assert k2["scope_item"] == ""  # "Not stated" is never shown
    assert a["risks_dependencies"][0]["due_date"] == "12-Dec-2026"
    assert a["risks_dependencies"][0]["person_responsible"] == "Sam"


def test_enrich_removes_timestamp_and_owner_and_keeps_template_order():
    a = enrich(_analysis(), "2026-12-10")
    assert "timestamp" not in a["kdds"][0]
    act = a["action_items"][0]
    assert "owner" not in act and "timestamp" not in act
    assert list(act) == ["id", "description", "responsible_team", "person_responsible", "due_date"]
    assert act["responsible_team"] == "" and act["due_date"] == ""


def test_user_date_wins_over_ai_date_and_missing_date_leaves_due_blank():
    a = enrich(_analysis(meeting_date="2026-01-01"), "2026-12-10")
    assert a["meeting_date"] == "2026-12-10"
    a = enrich(_analysis(meeting_date="2026-01-01"))
    assert a["kdds"][0]["meeting_date"] == "01-Jan-2026" and a["kdds"][0]["due_date"] == "05-Jan-2026"
    a = enrich(_analysis(meeting_date="not a date"))
    assert a["kdds"][0]["meeting_date"] == "" and a["kdds"][0]["due_date"] == ""
    assert a["risks_dependencies"][0]["due_date"] == ""


def test_enrich_is_idempotent_and_recalculates_when_inputs_change():
    a = enrich(_analysis(), "2026-12-10")
    again = enrich(a, "2026-12-10")
    assert again["kdds"] == a["kdds"]
    a["kdds"][0]["criticality"] = "Low"
    assert enrich(a)["kdds"][0]["due_date"] == "18-Dec-2026"  # changed criticality -> recalculated
    assert enrich(a, "2026-12-20")["kdds"][0]["due_date"] == "28-Dec-2026"  # changed date -> recalculated


def test_meeting_mode_has_no_kdds_or_risks_added():
    a = enrich({"summary": {}, "action_items": []}, "2026-12-10")
    assert "kdds" not in a and "risks_dependencies" not in a
