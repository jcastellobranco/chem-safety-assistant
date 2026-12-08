import json
from pathlib import Path

from chemsafe.precautions import GROUPS, SOURCE, STATEMENTS, group, wording

SNAPSHOT = Path(__file__).parent.parent / "web" / "data" / "records.json"


def test_groups_by_first_code_family():
    assert [group(c) for c in ("P210", "P301+P330+P331", "P403+P233", "P501", "P101")] == [
        "prevention", "response", "storage", "disposal", "prevention"]
    assert GROUPS == ("prevention", "response", "storage", "disposal")


def test_combined_code_falls_back_to_joined_parts(monkeypatch):
    monkeypatch.setitem(STATEMENTS, "P998", "Do this.")
    monkeypatch.setitem(STATEMENTS, "P999", "Then that.")
    assert wording("P998+P999") == "Do this. Then that."
    assert wording("P998+P000") is None and wording("P000") is None


def test_known_wording_and_source():
    assert wording("P210").startswith("Keep away from heat")
    assert SOURCE.strip()


def test_every_code_in_the_snapshot_has_wording():
    codes = {c for r in json.loads(SNAPSHOT.read_text(encoding="utf-8")) for c in r["precautionary_codes"]}
    assert len(codes) == 63
    assert sorted(c for c in codes if wording(c) is None) == []
