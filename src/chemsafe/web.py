"""View data for the web page: labels, storage verdicts, search and examples as JSON-ready dicts.

The page runs this module in the browser (Pyodide) and only renders what it returns. It adds no
safety logic: verdicts come from `compat.screen`, names from `assistant.aliases_for`, wording from
`precautions`.
"""
from __future__ import annotations

import json
import re

from .assistant import NOTIFIED, aliases_for, notified
from .compat import VERDICT_HEADINGS, screen
from .precautions import GROUPS, group, wording
from .records import HazardRecord

PICTOGRAM_FILES = {
    "Explosive": "GHS01", "Flammable": "GHS02", "Oxidizer": "GHS03", "Compressed Gas": "GHS04",
    "Corrosive": "GHS05", "Acute Toxic": "GHS06", "Irritant": "GHS07", "Health Hazard": "GHS08",
    "Environmental Hazard": "GHS09",
}
EXAMPLES = [
    {"title": "Bleach + ammonia", "cids": [23665760, 222]},
    {"title": "Nitric acid + ethanol", "cids": [944, 702]},
    {"title": "Acetone + ethanol", "cids": [180, 702]},
    {"title": "Methanol", "cids": [887]},
]
_CAS = re.compile(r"^\d{2,7}-\d{2}-\d$")
_HAZARD = re.compile(r"^(?P<code>H\d{3}[A-Za-z]*|EUH\d{3})\s*(?:\((?P<share>[^)]*%)\))?\s*\**\s*:\s*"
                     r"(?P<text>.*?)\s*(?:\[[^\]]*\])?\s*$")


def parse_hazard(text: str) -> dict:
    """Split a PubChem hazard statement into its code, plain text and notifier share."""
    match = _HAZARD.match(text.strip())
    if not match:
        return {"code": "", "text": text.strip(), "share": None}
    return {"code": match["code"], "text": match["text"], "share": match["share"]}


def label(record: HazardRecord) -> dict:
    """Everything one GHS label on the page shows."""
    precautions = {name: [] for name in GROUPS}
    for code in record.precautionary_codes:
        precautions[group(code)].append({"code": code, "text": wording(code)})
    cas = next((s for s in record.synonyms if _CAS.match(s)), None)
    synonym = next((s for s in record.synonyms if s.lower() != record.name.lower() and not _CAS.match(s)), None)
    return {
        "cid": record.cid, "name": record.name, "cas": cas, "synonym": synonym, "signal": record.signal,
        "pictograms": [{"name": p, "file": PICTOGRAM_FILES[p]} for p in record.pictograms if p in PICTOGRAM_FILES],
        "hazards": [parse_hazard(h.text) for h in record.hazard_statements],
        "unclassified": not record.hazard_statements,
        "note": NOTIFIED if notified(record) else None,
        "precautions": precautions,
        "source": {"name": record.source_name, "entry": record.source_entry, "url": record.source_url,
                   "pubchem_url": record.pubchem_url, "retrieved_at": record.retrieved_at},
    }


def compare(a: HazardRecord, b: HazardRecord) -> dict:
    """The storage screen's verdict for a pair, with its heading, reasons and disclaimer."""
    result = screen(a, b)
    return {"verdict": result.verdict, "heading": VERDICT_HEADINGS[result.verdict],
            "reasons": list(result.reasons), "disclaimer": result.disclaimer}


class Catalog:
    """The substances the page knows, searchable by any name the CLI recognises."""

    def __init__(self, records: list[HazardRecord]):
        self.by_cid = {r.cid: r for r in records}
        self.aliases = {r.cid: aliases_for(r) for r in records}

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Matches ranked: name prefix, then other-name prefix, then substring; alphabetical within."""
        q = query.strip().lower()
        if not q:
            return []
        ranked = []
        for cid, record in self.by_cid.items():
            name = record.name.lower()
            others = sorted(a for a in self.aliases[cid] if a != name)
            if name.startswith(q):
                ranked.append((0, name, cid, None))
            elif match := next((a for a in others if a.startswith(q)), None):
                ranked.append((1, name, cid, match))
            elif q in name:
                ranked.append((2, name, cid, None))
            elif match := next((a for a in others if q in a), None):
                ranked.append((2, name, cid, match))
        return [{"cid": cid, "name": self.by_cid[cid].name, "match": match}
                for _, _, cid, match in sorted(ranked)[:limit]]

    def view(self, cids: list) -> dict:
        """Labels for up to two distinct known CIDs, their verdict, and everything ignored."""
        picked, ignored = [], []
        for cid in cids:
            if cid in picked:
                continue
            if isinstance(cid, int) and cid in self.by_cid and len(picked) < 2:
                picked.append(cid)
            else:
                ignored.append(cid)
        records = [self.by_cid[c] for c in picked]
        return {"labels": [label(r) for r in records],
                "storage": compare(*records) if len(records) == 2 else None,
                "ignored": ignored}


_catalog: Catalog | None = None


def boot(records_json: str) -> None:
    """Load the records snapshot; the page calls this once after Python starts."""
    global _catalog
    _catalog = Catalog([HazardRecord.from_json(d) for d in json.loads(records_json)])


def search_json(query: str) -> str:
    return json.dumps(_catalog.search(query))


def view_json(cids_csv: str) -> str:
    parts = [p.strip() for p in cids_csv.split(",") if p.strip()]
    # isascii: "²" and other Unicode digits pass isdigit() but int() rejects them.
    cids = [int(p) if p.isascii() and p.isdigit() else p for p in parts]
    return json.dumps(_catalog.view(cids))


def examples_json() -> str:
    return json.dumps(EXAMPLES)


def results_summary(results: dict) -> dict:
    """The headline evaluation numbers the page's Results section shows."""
    modes = []
    for name, report in results["reports"].items():
        gold = report["gold"]
        modes.append({"name": name, "accuracy": report["accuracy"],
                      "invented": report["answers_with_invented_codes"],
                      "rejected": report["model_drafts_rejected"],
                      "gold": {"flagged": gold["dangerous_flagged"], "dangerous": gold["dangerous_pairs"],
                               "false_alarms": gold["false_alarms"], "benign": gold["benign_pairs"]},
                      "latency_p50_ms": report["latency_p50_ms"]})
    misses = [{"pair": m["pair"], "why": m["why"]} for m in results["reports"]["deterministic"]["gold"]["missed"]]
    return {"meta": results["meta"], "modes": modes, "misses": misses}
