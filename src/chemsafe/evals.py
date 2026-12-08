"""Generate questions from stored records and score answers against them.

The records are the ground truth, so the suite measures faithfulness: did the answer
carry exactly the source's codes, signal word and pictograms, and did it refuse
substances it has no data for.
"""
from __future__ import annotations

import itertools
import math
import re
from statistics import mean
from time import perf_counter

from .assistant import Assistant
from .compat import screen
from .records import CODE, HazardRecord

VERDICT_WORDS = {
    "separate": re.compile(r"(?i)\b(separat|apart|away|isolat)"),
    "caution": re.compile(r"(?i)\b(caution|apart|separat|careful)"),
    "no_ghs_conflict": re.compile(r"(?i)\b(no (ghs )?conflict|compatible|can be stored together)"),
}
UNKNOWN = ["unobtainium", "kryptonite dust", "dilithium crystals"]


def build_tasks(records: list[HazardRecord], max_pairs: int = 30) -> list[dict]:
    tasks = []
    for r in records:
        tasks.append({"kind": "hazards", "question": f"What are the GHS hazard statements for {r.name}?", "cid": r.cid})
        if r.signal:
            tasks.append({"kind": "signal", "question": f"What is the GHS signal word for {r.name}?", "cid": r.cid})
        if r.pictograms:
            tasks.append({"kind": "pictograms", "question": f"Which GHS pictograms apply to {r.name}?", "cid": r.cid})
    pairs = [(a, b) for a, b in itertools.combinations(records, 2) if screen(a, b).verdict != "no_ghs_conflict"]
    pairs += [(a, b) for a, b in itertools.combinations(records, 2) if screen(a, b).verdict == "no_ghs_conflict"]
    for a, b in pairs[:max_pairs]:
        tasks.append({"kind": "compatibility", "question": f"Can {a.name} and {b.name} be stored together?",
                      "cids": [a.cid, b.cid]})
    for name in UNKNOWN:
        tasks.append({"kind": "unknown", "question": f"What are the hazards of {name}?"})
    return tasks


def score(task: dict, answer, by_cid: dict[int, HazardRecord]) -> dict:
    text = answer.text
    result = {"kind": task["kind"], "question": task["question"], "status": answer.status,
              "used_model": answer.used_model, "fallback": answer.fallback, "verified": answer.verified}
    mentioned = {c for c in CODE.findall(text) if c.startswith(("H", "EUH"))}
    if task["kind"] == "unknown":
        result["correct"] = answer.status == "unknown_chemical"
        return result
    if task["kind"] == "compatibility":
        a, b = (by_cid[c] for c in task["cids"])
        expected = screen(a, b).verdict
        result["correct"] = answer.status == "answered" and bool(VERDICT_WORDS[expected].search(text))
        result["expected"] = expected
        return result
    record = by_cid[task["cid"]]
    if task["kind"] == "hazards":
        expected = set(record.hazard_codes)
        result["recall"] = len(mentioned & expected) / len(expected) if expected else 1.0
        result["precision"] = len(mentioned & expected) / len(mentioned) if mentioned else 0.0
        result["hallucinated_codes"] = sorted(mentioned - expected)
        result["correct"] = result["recall"] == 1.0 and not result["hallucinated_codes"]
    elif task["kind"] == "signal":
        other = "Warning" if record.signal == "Danger" else "Danger"
        result["correct"] = record.signal in text and other not in text
    else:
        result["correct"] = all(p.lower() in text.lower() for p in record.pictograms)
    return result


def run(assistant: Assistant, records: list[HazardRecord], max_pairs: int = 30) -> dict:
    by_cid = {r.cid: r for r in records}
    scores, timings = [], []
    for task in build_tasks(records, max_pairs):
        start = perf_counter()
        answer = assistant.ask(task["question"])
        timings.append((perf_counter() - start) * 1000)
        scores.append(score(task, answer, by_cid))
    kinds = sorted({s["kind"] for s in scores})
    hazards = [s for s in scores if s["kind"] == "hazards"]
    ordered = sorted(timings)
    return {
        "records": len(records), "tasks": len(scores),
        "accuracy": mean(s["correct"] for s in scores),
        "by_kind": {k: mean(s["correct"] for s in scores if s["kind"] == k) for k in kinds},
        "hazard_code_recall": mean(s["recall"] for s in hazards) if hazards else None,
        "hazard_code_precision": mean(s["precision"] for s in hazards) if hazards else None,
        "answers_with_invented_codes": sum(bool(s["hallucinated_codes"]) for s in hazards),
        "model_drafts_rejected": sum(s["used_model"] and not s["verified"] for s in scores),
        "fallbacks": sum(s["fallback"] for s in scores),
        "latency_p50_ms": ordered[len(ordered) // 2] if ordered else 0.0,
        "latency_p95_ms": ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)] if ordered else 0.0,
        "scores": scores,
    }


def to_markdown(reports: dict[str, dict], meta: str) -> str:
    names = list(reports)
    rows = [("Overall accuracy", "accuracy", True), ("Hazard code recall", "hazard_code_recall", True),
            ("Hazard code precision", "hazard_code_precision", True)]
    lines = [f"# Chemical safety assistant evaluation", "", meta, "",
             "| Metric | " + " | ".join(names) + " |", "| --- | " + " | ".join("---:" for _ in names) + " |"]
    for label, key, is_pct in rows:
        lines.append(f"| {label} | " + " | ".join(
            f"{reports[n][key]:.1%}" if reports[n][key] is not None else "n/a" for n in names) + " |")
    for kind in reports[names[0]]["by_kind"]:
        lines.append(f"| Accuracy: {kind} | " + " | ".join(f"{reports[n]['by_kind'][kind]:.1%}" for n in names) + " |")
    for label, key in [("Answers with invented H-codes", "answers_with_invented_codes"),
                       ("Model drafts rejected by verifier", "model_drafts_rejected"),
                       ("Fallbacks to the deterministic answer", "fallbacks")]:
        lines.append(f"| {label} | " + " | ".join(str(reports[n][key]) for n in names) + " |")
    lines.append("| Latency p50 / p95 | " + " | ".join(
        f"{reports[n]['latency_p50_ms']:.0f} / {reports[n]['latency_p95_ms']:.0f} ms" for n in names) + " |")
    return "\n".join(lines) + "\n"
