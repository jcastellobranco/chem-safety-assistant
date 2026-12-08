import json
from pathlib import Path

from chemsafe.assistant import NOTIFIED
from chemsafe.records import HazardRecord, HazardStatement
from chemsafe.web import (EXAMPLES, Catalog, boot, compare, label, parse_hazard, results_summary,
                          view_json)

ROOT = Path(__file__).parent.parent


def load_snapshot() -> list[HazardRecord]:
    data = json.loads((ROOT / "web" / "data" / "records.json").read_text(encoding="utf-8"))
    return [HazardRecord.from_json(d) for d in data]


def by_name(records, name):
    return next(r for r in records if r.name == name)


def test_parse_hazard_shapes():
    assert parse_hazard("H225: Highly Flammable liquid and vapor [Danger Flammable liquids]") == {
        "code": "H225", "text": "Highly Flammable liquid and vapor", "share": None}
    assert parse_hazard("H361f ***: Suspected of damaging fertility [Warning Reproductive toxicity]") == {
        "code": "H361f", "text": "Suspected of damaging fertility", "share": None}
    assert parse_hazard("H319 (10.8%): Causes serious eye irritation [Warning Serious eye damage/eye irritation]")["share"] == "10.8%"
    assert parse_hazard("H302 (> 99.9%): Harmful if swallowed [Warning Acute toxicity, oral]")["share"] == "> 99.9%"
    assert parse_hazard("Not Classified") == {"code": "", "text": "Not Classified", "share": None}


def test_label_fields_and_grouped_precautions(records):
    lab = label(by_name(records, "testium oxide"))
    assert lab["signal"] == "Danger" and [p["file"] for p in lab["pictograms"]] == ["GHS05", "GHS03"]
    assert list(lab["precautions"]) == ["prevention", "response", "storage", "disposal"]
    assert [p["code"] for p in lab["precautions"]["prevention"]] == ["P210", "P280"]
    assert lab["source"]["pubchem_url"].endswith("#section=GHS-Classification")


def test_label_unclassified_and_notified():
    plain = HazardRecord(1, "plainol", None, (), (), (), "European Chemicals Agency (ECHA)", None, "now")
    assert label(plain)["unclassified"] and label(plain)["hazards"] == []
    salty = HazardRecord(2, "saltol", "Warning", ("Irritant",),
                         (HazardStatement("H319", "H319 (10.8%): Causes serious eye irritation"),), (),
                         "European Chemicals Agency (ECHA)", None, "now")
    assert label(salty)["note"] == NOTIFIED and label(salty)["hazards"][0]["share"] == "10.8%"


def test_unknown_precaution_code_is_shown_bare():
    odd = HazardRecord(3, "oddol", None, (), (), ("P210", "P999"), "ECHA", None, "now")
    shown = {p["code"]: p["text"] for g in label(odd)["precautions"].values() for p in g}
    assert shown["P999"] is None and shown["P210"].startswith("Keep away from heat")


def test_compare_uses_screen_and_headings(records):
    result = compare(by_name(records, "flammol"), by_name(records, "testium oxide"))
    assert result["verdict"] == "separate" and result["heading"] == "Store separately"
    assert "SDS sections 7 and 10" in result["disclaimer"]


def test_search_cas_case_and_unknown():
    cat = Catalog(load_snapshot())
    assert cat.search("BLEACH")[0] == {"cid": 23665760, "name": "sodium hypochlorite", "match": "bleach"}
    assert cat.search("7664-93-9")[0]["cid"] == 1118
    assert [r["name"] for r in cat.search("meth")][:2] == ["methane", "methanol"]
    assert cat.search("unobtainium") == [] and cat.search("  ") == []


def test_view_ignores_unknown_and_extra_cids():
    cat = Catalog(load_snapshot())
    view = cat.view([999999, 180, 702, 887])
    assert [lab["cid"] for lab in view["labels"]] == [180, 702]
    assert view["ignored"] == [999999, 887] and view["storage"]["verdict"] == "no_ghs_conflict"
    boot((ROOT / "web" / "data" / "records.json").read_text(encoding="utf-8"))
    assert json.loads(view_json("abc,180"))["ignored"] == ["abc"]


def test_view_dedupes_cids():
    view = Catalog(load_snapshot()).view([180, 180])
    assert len(view["labels"]) == 1 and view["storage"] is None


def test_examples_have_the_verdicts_the_spec_names():
    cat = Catalog(load_snapshot())
    verdicts = [cat.view(e["cids"])["storage"] for e in EXAMPLES]
    assert [v and v["verdict"] for v in verdicts] == ["separate", "separate", "no_ghs_conflict", None]  # bleach + ammonia: known chloramine pair


def test_results_summary_picks_headline_numbers():
    summary = results_summary(json.loads((ROOT / "evals" / "results" / "results.json").read_text()))
    assert summary["modes"][0]["name"] == "deterministic"
    assert summary["modes"][0]["gold"] == {"flagged": 22, "dangerous": 25, "false_alarms": 0, "benign": 12}
    assert "potassium permanganate" in {m["pair"][0] for m in summary["misses"]}
    assert summary["meta"].startswith("30 substances")


def test_label_shows_cas_separately_from_synonym():
    lab = label(by_name(load_snapshot(), "sodium hypochlorite"))
    assert lab["cas"] == "7681-52-9"
    assert lab["synonym"] == "Antiformin"


def test_view_json_survives_non_ascii_digits():
    boot((ROOT / "web" / "data" / "records.json").read_text(encoding="utf-8"))
    view = json.loads(view_json("180,²"))
    assert [lab["cid"] for lab in view["labels"]] == [180] and view["ignored"] == ["²"]
