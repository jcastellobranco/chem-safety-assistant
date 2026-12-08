import json

import httpx
import pytest

from chemsafe import Assistant, RecordError, RecordStore, parse_pug_view, screen, verify
from chemsafe.cli import main
from chemsafe.evals import build_tasks, run
from chemsafe.llm import ChatClient
from chemsafe.pubchem import PubChemClient
from chemsafe.records import HazardRecord

from conftest import SUBSTANCES, pug_view


def by_name(records, name):
    return next(r for r in records if r.name == name)


# --- parsing and storage ---------------------------------------------------

def test_parser_prefers_the_eu_harmonised_source(records):
    testium = by_name(records, "testium oxide")
    assert testium.source_name.startswith("Regulation (EC) No 1272/2008")
    assert testium.hazard_codes == ("H272", "H314")  # not the ECHA group's extra H302
    assert testium.precautionary_codes == ("P210", "P280")
    assert testium.pictograms == ("Corrosive", "Oxidizer") and testium.signal == "Danger"


def test_parser_ignores_a_harmonised_entry_for_a_different_substance():
    # Real case: PubChem lists, under sodium chloride, the EU entry for a polyazo dyestuff
    # whose definition mentions NaCl. That entry must not become table salt's classification.
    payload = pug_view(900006, [
        (1, "Regulation (EC) No 1272/2008 of the European Parliament and of the Council", "Danger",
         ["Corrosive"], ["H314"], ["P280"]),
        (2, "European Chemicals Agency (ECHA)", "Warning", ["Irritant"], ["H319"], ["P264"]),
    ])
    refs = payload["Record"]["Reference"]
    refs[0]["Name"] = "product-by-process definition polyazodyestuff obtained by coupling..."
    refs[1]["Name"] = "Saltium chloride (EC: 999-999-9)"
    record = parse_pug_view(payload, "saltium chloride", "now", ("Table saltium",))
    assert record.source_name == "European Chemicals Agency (ECHA)"
    assert record.hazard_codes == ("H319",)
    assert record.source_entry == "Saltium chloride (EC: 999-999-9)"


def test_parser_matches_entry_names_by_synonym():
    payload = pug_view(900007, [
        (1, "Regulation (EC) No 1272/2008 of the European Parliament and of the Council", "Warning",
         ["Irritant"], ["H302"], ["P264"]),
        (2, "European Chemicals Agency (ECHA)", "Warning", ["Irritant"], ["H302", "H319"], ["P264"]),
    ])
    payload["Record"]["Reference"][0]["Name"] = "glycolium; ethanediolium"
    record = parse_pug_view(payload, "ethanediolium", "now", ())
    assert record.source_name.startswith("Regulation (EC)") and record.hazard_codes == ("H302",)


def test_parser_handles_combined_p_codes_and_missing_signal(records):
    assert by_name(records, "aquareactine").precautionary_codes == ("P223", "P231+P232")
    assert by_name(records, "calmium").signal is None and by_name(records, "calmium").pictograms == ()


@pytest.mark.parametrize("payload", [{}, {"Record": {"RecordNumber": 1, "Section": []}},
                                     {"Record": {"RecordNumber": "x"}}])
def test_parser_rejects_records_without_ghs(payload):
    with pytest.raises(RecordError):
        parse_pug_view(payload, "x", "now")


def test_store_round_trip(tmp_path, records):
    store = RecordStore(tmp_path)
    for record in records:
        store.save(record)
    assert store.load_all() == sorted(records, key=lambda r: r.cid)


def test_pubchem_client_with_mock_transport():
    def handler(request):
        path = request.url.path
        if path.lower().endswith("/name/flammol/cids/json"):
            return httpx.Response(200, json={"IdentifierList": {"CID": [900002]}})
        if "/synonyms/" in path:
            return httpx.Response(200, json={"InformationList": {"Information": [{"Synonym": ["Flammol", "FL-2"]}]}})
        if "/pug_view/" in path:
            assert request.url.params["heading"] == "GHS Classification"
            return httpx.Response(200, json=pug_view(900002, SUBSTANCES["flammol"][1]))
        return httpx.Response(404)

    record = PubChemClient(transport=httpx.MockTransport(handler), delay_s=0).fetch("Flammol")
    assert record.cid == 900002 and record.name == "flammol" and record.synonyms == ("Flammol", "FL-2")
    with pytest.raises(RecordError):
        PubChemClient(transport=httpx.MockTransport(handler), delay_s=0).fetch("nothing")


# --- compatibility -----------------------------------------------------------

@pytest.mark.parametrize("a,b,verdict", [
    ("testium oxide", "flammol", "separate"),        # oxidizer + flammable
    ("boomite", "calmium", "separate"),              # explosives alone
    ("aquareactine", "testium oxide", "separate"),   # water-reactive + corrosive, oxidizer
    ("testium oxide", "testium oxide", "no_ghs_conflict"),
    ("flammol", "calmium", "no_ghs_conflict"),
])
def test_compatibility_screen(records, a, b, verdict):
    result = screen(by_name(records, a), by_name(records, b))
    assert result.verdict == verdict and "SDS" in result.disclaimer


# --- assistant -------------------------------------------------------------------

def test_answers_hazards_with_codes_and_source(records):
    answer = Assistant(records).ask("What are the hazards of testium oxide?")
    assert answer.status == "answered" and answer.intent == "hazards"
    assert "H272" in answer.text and "H314" in answer.text and "H302" not in answer.text
    assert "pubchem.ncbi.nlm.nih.gov/compound/900001" in answer.text


def test_matches_synonyms_and_longest_alias(records):
    assert Assistant(records).find("Is test synonym flammol flammable?")[0].name == "flammol"


def test_refuses_unknown_substances_and_single_pair(records):
    assistant = Assistant(records)
    assert assistant.ask("What are the hazards of unobtainium?").status == "unknown_chemical"
    assert assistant.ask("Can flammol be stored together?").status == "need_two_chemicals"


def test_compatibility_answer(records):
    answer = Assistant(records).ask("Can testium oxide and flammol be stored together?")
    assert answer.intent == "compatibility" and "Store separately" in answer.text


class FakeLLM:
    def __init__(self, text):
        self.text, self.calls = text, 0

    def complete(self, system, user):
        self.calls += 1
        assert "Use ONLY the JSON evidence" in system and "H225" in user
        return self.text


def test_model_answer_kept_when_verified(records):
    llm = FakeLLM("Flammol is highly flammable (H225), irritates eyes (H319) and may cause drowsiness (H336).")
    answer = Assistant(records, llm).ask("What are the hazards of flammol?")
    assert answer.used_model and answer.verified and not answer.fallback and answer.text.startswith("Flammol")


@pytest.mark.parametrize("draft", [
    "Flammol: H225, H319, H336 and H350 (may cause cancer).",   # invented H-code
    "Flammol shows the Health Hazard pictogram.",               # invented pictogram
    "Use P210 and P501.",                                       # invented P-code
])
def test_model_answer_rejected_when_it_invents_facts(records, draft):
    answer = Assistant(records, FakeLLM(draft)).ask("What are the hazards of flammol?")
    assert answer.used_model and not answer.verified and answer.fallback
    assert answer.text.startswith("flammol (CID 900002)")


def test_verify_accepts_combined_codes_and_plain_hazard_words(records):
    evidence = Assistant(records)._evidence("precautions", [by_name(records, "aquareactine")])
    assert verify("Follow P223 and P231+P232. It is flammable in contact with water.", evidence)
    assert not verify("Signal word: Warning.", evidence)


def test_chat_client_requires_https_off_localhost():
    with pytest.raises(ValueError):
        ChatClient("m", "http://api.example.com/v1")
    client = ChatClient("m", "http://localhost:11434/v1", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})))
    assert client.complete("s", "u") == "hi"


def test_model_failure_falls_back(records):
    client = ChatClient("m", "http://localhost:11434/v1", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    answer = Assistant(records, client).ask("What are the hazards of flammol?")
    assert answer.fallback and answer.text.startswith("flammol (CID 900002)")


# --- evaluation and CLI ---------------------------------------------------------

def test_deterministic_mode_scores_perfectly_on_generated_tasks(records):
    report = run(Assistant(records), records)
    assert report["tasks"] == len(build_tasks(records))
    assert report["accuracy"] == 1.0 and report["answers_with_invented_codes"] == 0


def test_evaluation_catches_a_model_that_invents_codes(records):
    class Liar:
        def complete(self, system, user):
            return "Danger. H350. Wear gloves."

    report = run(Assistant(records, Liar()), records)
    assert report["model_drafts_rejected"] > 0 and report["accuracy"] == 1.0  # verifier fell back every time


def test_cli_ask_and_eval(tmp_path, records, capsys):
    store = RecordStore(tmp_path / "records")
    for record in records:
        store.save(record)
    assert main(["--data", str(store.directory), "ask", "Which pictograms apply to boomite?"]) == 0
    assert "Explosive" in capsys.readouterr().out
    assert main(["--data", str(store.directory), "eval", "--out", str(tmp_path / "out")]) == 0
    report = json.loads((tmp_path / "out" / "results.json").read_text())
    assert report["reports"]["deterministic"]["accuracy"] == 1.0
    assert main(["--data", str(tmp_path / "empty"), "ask", "x"]) == 2


def test_gold_set_scores_real_hazards_independently_of_the_screen(records):
    from chemsafe.evals import run_gold

    dangerous = [("flammol", "testium oxide", "oxidizer with flammable"),
                 ("calmium", "flammol", "a hazard GHS codes cannot show"),
                 ("flammol", "nonexistium", "skipped: not in the records")]
    benign = [("calmium", "flammol"), ("aquareactine", "testium oxide")]
    gold = run_gold(Assistant(records), records, dangerous, benign)
    assert gold["dangerous_pairs"] == 2 and gold["dangerous_flagged"] == 1
    assert [{k: m[k] for k in ("pair", "why", "answer_verdict")} for m in gold["missed"]] == [
        {"pair": ["calmium", "flammol"], "why": "a hazard GHS codes cannot show", "answer_verdict": "no conflict"}]
    assert gold["benign_pairs"] == 2 and gold["false_alarms"] == 1  # water-reactive with corrosive


def test_flag_reading_handles_model_wording():
    from chemsafe.evals import flagged

    assert flagged("Store separately. Oxidizers intensify fires.")
    assert flagged("Keep these apart: never store an acid next to a base.")
    assert flagged("Bleach and hydrochloric acid should not be stored together due to dangerous reactions.")
    assert flagged("Never store these two side by side.")
    assert not flagged("No conflict found in GHS codes. Confirm with the SDS.")
    assert not flagged("No GHS conflict, but use caution and check SDS section 10.")


def test_unclassified_substance_says_so(records):
    from chemsafe.records import HazardRecord

    plain = HazardRecord(900008, "plainol", None, (), (), (), "European Chemicals Agency (ECHA)", None, "now")
    text = Assistant([*records, plain]).ask("What are the hazards of plainol?").text
    assert "not classified as hazardous" in text and "hazard statements: ." not in text


def test_common_names_and_notifier_percentages():
    from chemsafe.records import HazardRecord, HazardStatement

    salt = HazardRecord(900009, "sodium hypochlorite", "Warning", ("Irritant",),
                        (HazardStatement("H319", "H319 (10.8%): Causes serious eye irritation"),), (),
                        "European Chemicals Agency (ECHA)", None, "now")
    answer = Assistant([salt]).ask("What are the hazards of bleach?")
    assert answer.status == "answered" and "share of companies" in answer.text


def test_precision_is_perfect_when_nothing_is_expected_and_nothing_said():
    from chemsafe.evals import score
    from chemsafe.records import HazardRecord

    plain = HazardRecord(900010, "plainol", None, (), (), (), "ECHA", None, "now")
    answer = Assistant([plain]).ask("What are the GHS hazard statements for plainol?")
    result = score({"kind": "hazards", "question": "", "cid": 900010}, answer, {900010: plain})
    assert result["precision"] == 1.0 and result["correct"]


@pytest.mark.parametrize("verdict", ["separate", "caution"])
def test_compatibility_scoring_accepts_a_plain_do_not_store(verdict):
    from chemsafe.evals import VERDICT_WORDS

    assert VERDICT_WORDS[verdict].search("These should not be stored together.")


def test_verify_allows_signal_words_inside_quoted_hazard_statements(records):
    # Flammol's signal word is Danger; its H319 statement itself reads "[Warning Serious eye damage...]".
    evidence = Assistant(records)._evidence("hazards", [by_name(records, "flammol")])
    quoted = "Flammol: " + "; ".join(s for s in evidence["substances"][0]["hazard_statements"])
    assert verify(quoted, evidence)
    assert not verify(quoted + " Signal word: Warning.", evidence)


@pytest.mark.parametrize("question, draft, ok", [
    ("Can flammol and testium oxide be stored together?", "Store them separately: oxidizers feed fires.", True),
    ("Can flammol and testium oxide be stored together?", "Yes, they can be stored together.", False),
    ("Can flammol and testium oxide be stored together?", "No conflict found in GHS codes.", False),
    ("Can calmium and flammol be stored together?", "No conflict found in GHS codes; check the SDS.", True),
    ("Can calmium and flammol be stored together?", "They should not be stored together.", False),
    ("Can calmium and flammol be stored together?", "Store these apart with caution.", False),
])
def test_verify_holds_the_model_to_the_screen_verdict(records, question, draft, ok):
    answer = Assistant(records, FakeLLM(draft)).ask(question)
    assert answer.verified is ok and answer.fallback is not ok


def test_core_imports_without_httpx():
    import subprocess, sys
    code = ("import sys; sys.modules['httpx'] = None\n"
            "import chemsafe, chemsafe.assistant, chemsafe.compat, chemsafe.records\n"
            "print('ok')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"


def test_cli_export_writes_sorted_snapshot(tmp_path, records):
    store = RecordStore(tmp_path / "records")
    for record in records:
        store.save(record)
    out = tmp_path / "web" / "snap.json"
    assert main(["--data", str(store.directory), "export", "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert [d["cid"] for d in data] == sorted(r.cid for r in records)
    assert HazardRecord.from_json(data[0]) == min(records, key=lambda r: r.cid)
    assert main(["--data", str(tmp_path / "empty"), "export", "--out", str(out)]) == 2


def test_screen_reasons_do_not_depend_on_hash_seed():
    # The page re-starts Python on every visit; set iteration order must not reorder the reasons.
    import os, subprocess, sys
    code = ("from chemsafe.records import HazardRecord, HazardStatement as S\n"
            "a = HazardRecord(1, 'a', 'Danger', (), (S('H314', ''), S('H272', '')), (), 's', None, 'now')\n"
            "b = HazardRecord(2, 'b', 'Danger', (), (S('H314', ''), S('H225', '')), (), 's', None, 'now')\n"
            "from chemsafe import screen; print(screen(a, b).reasons)")
    outputs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in range(8)}
    assert len(outputs) == 1, outputs
