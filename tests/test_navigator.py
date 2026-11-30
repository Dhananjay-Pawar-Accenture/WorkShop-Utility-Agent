from workshop_agent.navigator import parse_scope_ids, scope_context
from workshop_agent.navigator.offline import OfflineNavigator, write_sample_export


def test_parse_scope_ids():
    assert parse_scope_ids("BD6, j45; 1EM bd6") == ["BD6", "J45", "1EM"]
    assert parse_scope_ids("") == []


def test_offline_lookup(tmp_path):
    nav = OfflineNavigator(write_sample_export(tmp_path / "export.xlsx"))
    item = nav.get_scope_item("bd6")
    assert item is not None and item.area == "Sales"
    assert len(item.l4_processes) == 2
    assert nav.get_scope_item("ZZZ") is None


def test_scope_context(tmp_path):
    nav = OfflineNavigator(write_sample_export(tmp_path / "export.xlsx"))
    text = scope_context(["BD6", "ZZZ"], nav)
    assert "BD6" in text and "Create Sales Order" in text and "ZZZ: NOT FOUND" in text

# ---------- Ookla OTC project scope list (built from OTC_BPD.docx) ----------
def _otc_nav(tmp_path):
    from workshop_agent.navigator import ookla_otc_scope

    return OfflineNavigator(ookla_otc_scope.write(tmp_path / "otc.xlsx"))


def test_otc_scope_has_every_id_named_in_the_bpd(tmp_path):
    nav = _otc_nav(tmp_path)
    in_bpd = ("7MI 1RM 2EQ I9I BD9 BKJ 7Z1 BLL 1ZQ 3G8 3FC 1EZ 1F1 BKL BDQ 1LQ 4Q2 78L 1K2 33J 33M J59 J58 40Y "
              "1EG 1MV BFC BKP BDD BDA BD6 1S2 2LZ 1B6 5SW 57Z BKA 2ET 7UA BDH BKK BKX 19M 7WP 1WO").split()
    assert len(in_bpd) == 45
    assert all(nav.get_scope_item(i) is not None for i in in_bpd)
    assert len(nav.list_scope_items()) == 45


def test_otc_scope_statuses(tmp_path):
    nav = _otc_nav(tmp_path)
    assert nav.get_scope_item("BD9").status == "In scope (Phase 1)"
    assert nav.get_scope_item("BD6").status == "Out of scope (Phase 1)"
    assert nav.get_scope_item("BFC").status == "Out of scope (Phase 1)"
    assert nav.get_scope_item("7Z1").status == "Open (fit-to-standard)"
    assert nav.get_scope_item("33J").status == "TBD"


def test_otc_item_in_two_processes_keeps_both(tmp_path):
    nav = _otc_nav(tmp_path)
    assert {s.name for s in nav.get_scope_item("BKJ").l3_processes} == {"Sales order management", "Accounts receivable"}
    assert {s.name for s in nav.get_scope_item("J59").l3_processes} == {"Accounts receivable", "Collections & disputes"}


def test_status_and_note_reach_the_prompt(tmp_path):
    nav = _otc_nav(tmp_path)
    text = scope_context(["BD6", "7Z1"], nav)
    assert "BD6: Credit management (Finance) [Out of scope (Phase 1)]" in text
    assert "Note: Credit is decided in Salesforce" in text
    assert "[Open (fit-to-standard)]" in text


def test_default_navigator_uses_project_scope_list():
    from workshop_agent.navigator import get_navigator

    nav = get_navigator()
    assert nav.get_scope_item("BD9") is not None  # not in the old dummy sample
