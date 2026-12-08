"""Parse PubChem PUG-View "GHS Classification" JSON into hazard records, and store them locally.

PubChem lists several classifications per compound, one per source. We keep the one
from the most authoritative source available (EU harmonised classification, then ECHA
notifications, then any other) and record which source it was.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

CODE = re.compile(r"\b(H\d{3}[A-Za-z]*|EUH\d{3}|P\d{3}(?:\+P\d{3})*)\b")
SOURCE_PRIORITY = ("Regulation (EC) No 1272/2008", "European Chemicals Agency", "ECHA")


class RecordError(ValueError):
    pass


@dataclass(frozen=True)
class HazardStatement:
    code: str
    text: str


@dataclass(frozen=True)
class HazardRecord:
    cid: int
    name: str
    signal: str | None
    pictograms: tuple[str, ...]
    hazard_statements: tuple[HazardStatement, ...]
    precautionary_codes: tuple[str, ...]
    source_name: str
    source_url: str | None
    retrieved_at: str
    synonyms: tuple[str, ...] = field(default_factory=tuple)
    source_entry: str = ""  # the source's own name for the entry, e.g. "n-hexane" or "Sodium chloride (EC: ...)"

    @property
    def hazard_codes(self) -> tuple[str, ...]:
        return tuple(h.code for h in self.hazard_statements)

    @property
    def pubchem_url(self) -> str:
        return f"https://pubchem.ncbi.nlm.nih.gov/compound/{self.cid}#section=GHS-Classification"

    def to_json(self) -> dict:
        data = asdict(self)
        data["hazard_statements"] = [asdict(h) for h in self.hazard_statements]
        return data

    @classmethod
    def from_json(cls, data: dict) -> "HazardRecord":
        return cls(
            cid=int(data["cid"]), name=data["name"], signal=data.get("signal"),
            pictograms=tuple(data["pictograms"]),
            hazard_statements=tuple(HazardStatement(**h) for h in data["hazard_statements"]),
            precautionary_codes=tuple(data["precautionary_codes"]), source_name=data["source_name"],
            source_url=data.get("source_url"), retrieved_at=data["retrieved_at"],
            synonyms=tuple(data.get("synonyms", ())), source_entry=data.get("source_entry", ""),
        )


def _find_section(sections: list[dict], heading: str) -> dict | None:
    for section in sections:
        if section.get("TOCHeading") == heading:
            return section
        found = _find_section(section.get("Section", []), heading)
        if found:
            return found
    return None


def _strings(info: dict) -> list[dict]:
    return info.get("Value", {}).get("StringWithMarkup", [])


def _priority(source_name: str) -> int:
    for rank, prefix in enumerate(SOURCE_PRIORITY):
        if prefix.lower() in source_name.lower():
            return rank
    return len(SOURCE_PRIORITY)


def _about(entry_name: str, names: set[str]) -> bool:
    """Does a source entry describe this substance? Entries without a name are trusted.

    PubChem sometimes files an entry under a compound only because the entry's definition
    mentions it (sodium chloride carries the EU entry for a polyazo dyestuff), so an entry
    must name the substance or one of its synonyms.
    """
    if not entry_name:
        return True
    text = entry_name.lower()
    return any(re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", text) for n in names)


def parse_pug_view(payload: dict, name: str, retrieved_at: str, synonyms: tuple[str, ...] = ()) -> HazardRecord:
    try:
        record = payload["Record"]
        cid = int(record["RecordNumber"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RecordError("Not a PUG-View compound record") from exc
    section = _find_section(record.get("Section", []), "GHS Classification")
    if section is None:
        raise RecordError(f"No GHS classification for CID {cid}")
    references = {ref.get("ReferenceNumber"): ref for ref in record.get("Reference", [])}

    groups: dict[int, dict] = {}
    for info in section.get("Information", []):
        groups.setdefault(info.get("ReferenceNumber"), {}).setdefault(info.get("Name"), []).append(info)
    usable = {ref: g for ref, g in groups.items() if "GHS Hazard Statements" in g}
    if not usable:
        raise RecordError(f"No hazard statements for CID {cid}")
    names = {n.lower() for n in (name, *synonyms) if len(n) >= 3}

    def rank(ref):
        reference = references.get(ref, {})
        return (not _about(reference.get("Name", ""), names), _priority(reference.get("SourceName", "")), ref or 0)

    best = min(usable, key=rank)
    group, reference = usable[best], references.get(best, {})

    statements, seen = [], set()
    for info in group["GHS Hazard Statements"]:
        for item in _strings(info):
            text = item.get("String", "").strip()
            match = CODE.match(text)
            if match and match.group(1) not in seen:
                seen.add(match.group(1))
                statements.append(HazardStatement(match.group(1), text))
    pictograms = sorted({m.get("Extra") for info in group.get("Pictogram(s)", []) for item in _strings(info)
                         for m in item.get("Markup", []) if m.get("Type") == "Icon" and m.get("Extra")})
    signal = next((item.get("String", "").strip() for info in group.get("Signal", []) for item in _strings(info)
                   if item.get("String", "").strip()), None)
    p_codes = []
    for info in group.get("Precautionary Statement Codes", []):
        for item in _strings(info):
            for code in CODE.findall(item.get("String", "")):
                if code.startswith("P") and code not in p_codes:
                    p_codes.append(code)
    return HazardRecord(cid, name, signal, tuple(pictograms), tuple(statements), tuple(p_codes),
                        reference.get("SourceName", "unknown"), reference.get("URL"), retrieved_at,
                        tuple(synonyms), reference.get("Name", ""))


class RecordStore:
    """One JSON file per compound under a directory."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def save(self, record: HazardRecord) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{record.cid}.json"
        path.write_text(json.dumps(record.to_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def load_all(self) -> list[HazardRecord]:
        if not self.directory.exists():
            return []
        return [HazardRecord.from_json(json.loads(p.read_text(encoding="utf-8")))
                for p in sorted(self.directory.glob("*.json"))]
