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