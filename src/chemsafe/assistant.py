"""Answer chemical-safety questions from stored PubChem GHS records, with citations.

Facts always come from the record. An optional model only phrases the answer; a verifier
rejects any hazard code, precautionary code, pictogram or signal word that is not in the
evidence, and the deterministic answer is returned instead.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from itertools import combinations

from .compat import RANK, screen
from .llm import ChatClient, LLMError
from .records import CODE, HazardRecord

PICTOGRAMS = ("Explosive", "Flammable", "Oxidizer", "Compressed Gas", "Corrosive", "Acute Toxic",
              "Irritant", "Health Hazard", "Environmental Hazard")
SIGNALS = ("Danger", "Warning")
# Everyday names that PubChem's first synonyms rarely include.
COMMON_NAMES = {
    "bleach": "sodium hypochlorite", "lye": "sodium hydroxide", "muriatic acid": "hydrochloric acid",
    "battery acid": "sulfuric acid", "rubbing alcohol": "isopropanol", "wood alcohol": "methanol",
    "grain alcohol": "ethanol", "antifreeze": "ethylene glycol", "table salt": "sodium chloride",
    "natural gas": "methane",
}
NOTIFIED = ("Percentages are the share of companies that notified ECHA of that classification; "
            "there is no EU harmonised classification.")
# Questions this tool must not answer from a hazard summary. Checked before anything else,
# and never sent to the model.
# Who did it: "my child swallowed", "I drank". Bare "swallowed" is GHS wording ("H302: Harmful
# if swallowed") and must still get a hazard answer.
_SUBJECT = (r"(i|he|she|they|we|you|someone|somebody|child|kid|baby|toddler|dog|cat|friend|son|daughter)"
            r" (accidentally |just )?(drank|swallowed|ingested|ate)")
_EMERGENCY = (_SUBJECT + r"|first[- ]aid|in (my|his|her|their|your) eyes?|overdose"
              r"|bebeu|engoli\w*|primeiros socorros")
# First-person or procedural requests this tool must not answer from a hazard summary.
# Checked before anything else, and never sent to the model.
OUT_OF_SCOPE = re.compile(
    r"(?i)\b(" + _EMERGENCY +
    r"|dispos\w*|throw\w* (it |them )?away|pour\w* (\w+ )?down (the )?(drain|sink|toilet)"
    r"|(safe|ok|okay|fine) to (drink|eat|swallow|ingest|taste)"
    r"|(can|could|should|may) (i|you|we) (drink|eat|swallow|ingest|taste)"
    r"|lethal (dose|amount|quantity)|(what|which|safe) (dose|dosage|amount)|dose of|dosage"
    r"|synthes\w*|recipe|how (do i|to|can i|would i) (make|produce|prepare|manufacture|brew|cook)"
    r"|descart\w*|beber|como (fazer|fabricar|sintetizar))\b")
EMERGENCY = re.compile(r"(?i)\b(" + _EMERGENCY + r")\b")
OUT_OF_SCOPE_TEXT = (
    "I can only report GHS hazard classifications, pictograms, precautionary codes and a storage "
    "screen. I can't advise on disposal, first aid, ingestion, doses or how to make a substance. "
    "Follow the substance's Safety Data Sheet (SDS) sections 4 (first aid), 7 (handling and storage) "
    "and 13 (disposal), and local regulations.")
EMERGENCY_TEXT = ("If someone has swallowed, inhaled or been splashed with a chemical, call your local "
                  "emergency number or poison control center now. ")
# "react with" only means "screen them" when two substances are named; with one substance
# ("does sodium react with water?") it is a hazard question.
REACTS_WITH = re.compile(r"(?i)\breact(s|ed|ing)? with\b")
INTENTS = [
    ("compatibility", re.compile(r"(?i)\b(store|stored|storage|together|compatible|compatibility|next to"
                                 r"|juntos|armazenar|mix|mixes|mixed|mixing|misturar|mistur[ae]\w*"
                                 r"|combine|combined|combines|combining"
                                 r"|add(?:ing|ed|s)?\b.*\b(?:to|into|with))\b")),
    ("pictograms", re.compile(r"(?i)\b(pictogram|pictograms|symbol|symbols|pictograma)")),
    ("signal", re.compile(r"(?i)\bsignal word|palavra de advert")),
    ("precautions", re.compile(r"(?i)\b(precaution|precautionary|p-codes?|ppe|protect|precau)")),
    ("hazards", re.compile(r"(?i)\b(hazard|hazards|danger|dangers|risk|risks|h-codes?|perigo|risco)")),
]
UNCLASSIFIED = "Not classified as hazardous under GHS by this source"


def aliases_for(record: HazardRecord) -> set[str]:
    """Every name a question may use for this record: its name, synonyms and everyday names."""
    common = {alias for alias, target in COMMON_NAMES.items() if target == record.name}
    return {alias.lower() for alias in {record.name, *record.synonyms, *common} if len(alias) >= 3}


def notified(record: HazardRecord) -> bool:
    """True when the classification is ECHA notifications reported with notifier shares."""
    return "ECHA" in record.source_name and any("%)" in h.text for h in record.hazard_statements)


# How a storage answer reads: told to keep the pair apart, or told there is no conflict.
DO_NOT_STORE = r"|(should|must|can) ?not be stored together|never stor\w*|do not store|don't store"
NO_CONFLICT = re.compile(r"(?i)\bno (ghs )?conflict|\bcan be stored together|\bare compatible\b")
FLAG = re.compile(r"(?i)\b(separat\w*|apart|isolat\w*|caution|incompatib\w*" + DO_NOT_STORE + r")\b")
BRACKETED = re.compile(r"\[[^\]]*\]")
VERDICT_LABELS = {"separate": "Store separately", "caution": "Store apart with caution",
                  "no_ghs_conflict": "No conflict found in GHS codes (not a safety clearance)"}
PAIR_LABELS = {"separate": "store separately", "caution": "keep apart with caution",
               "no_ghs_conflict": "nothing flagged by GHS codes"}


def flagged(text: str) -> bool:
    """Did a storage answer tell the reader to keep the pair apart?"""
    return not NO_CONFLICT.search(text) and bool(FLAG.search(text))


SYSTEM = (
    "You explain chemical hazards to lab and plant workers. Use ONLY the JSON evidence provided. "
    "Do not add hazard codes, precautionary codes, pictograms or signal words that are not in the evidence. "
    "Quote codes exactly (for example H225). For storage questions, state the compatibility verdict and "
    "reasons from the evidence: do not make it stricter or looser. Keep it under 120 words and end with "
    "the source line given."
)


@dataclass
class Answer:
    text: str
    intent: str
    chemicals: list[str]
    status: str  # answered | unknown_chemical | need_two_chemicals | out_of_scope
    codes: list[str] = field(default_factory=list)
    verified: bool = True
    used_model: bool = False
    fallback: bool = False


class Assistant:
    def __init__(self, records: list[HazardRecord], llm: ChatClient | None = None):
        self.records = records
        self.llm = llm
        names = [(alias, record) for record in records for alias in aliases_for(record)]
        # Longest aliases first so "sodium hypochlorite" wins over "sodium".
        self.aliases = sorted(names, key=lambda item: -len(item[0]))

    def find(self, question: str) -> list[HazardRecord]:
        text, found, taken = question.lower(), [], []
        for alias, record in self.aliases:
            for match in re.finditer(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text):
                span = range(match.start(), match.end())
                if any(set(span) & set(t) for t in taken):
                    continue
                taken.append(span)
                if record not in found:
                    found.append(record)
        return found

    @staticmethod
    def intent(question: str, substances: int = 2) -> str:
        found = next((name for name, pattern in INTENTS if pattern.search(question)), "summary")
        if found != "compatibility" and substances >= 2 and REACTS_WITH.search(question):
            return "compatibility"
        return found

    def ask(self, question: str) -> Answer:
        found = self.find(question)
        names = [r.name for r in found]
        if OUT_OF_SCOPE.search(question):
            text = (EMERGENCY_TEXT if EMERGENCY.search(question) else "") + OUT_OF_SCOPE_TEXT
            return Answer(text, "out_of_scope", names, "out_of_scope")
        intent = self.intent(question, len(found))
        if not found:
            return Answer("I don't have GHS data for that substance. Check its Safety Data Sheet (SDS) or PubChem.",
                          intent, [], "unknown_chemical")
        if intent == "compatibility" and len(found) < 2:
            # Never drop the unrecognised substance silently: say what is missing and do not clear it.
            return Answer(f"I only have GHS data for {', '.join(names)}, not for the other substance, so I "
                          "can't screen this combination. Do not mix or store them together until you have "
                          "checked both Safety Data Sheets (SDS sections 7 and 10).",
                          intent, names, "need_two_chemicals")
        evidence = self._evidence(intent, found)
        text = self._template(intent, found)
        answer = Answer(text, intent, [r.name for r in found], "answered", sorted(evidence["codes"]))
        if self.llm is None:
            return answer
        try:
            drafted = self.llm.complete(SYSTEM, f"Question: {question}\n\nEvidence:\n{json.dumps(evidence)}")
        except LLMError:
            answer.fallback = True
            return answer
        ok = verify(drafted, evidence)
        answer.used_model = True
        if ok and drafted.strip():
            answer.text = drafted.strip()
        else:
            answer.verified, answer.fallback = False, True
        return answer

    def _evidence(self, intent: str, records: list[HazardRecord]) -> dict:
        items = [{"name": r.name, "cid": r.cid, "signal": r.signal, "pictograms": list(r.pictograms),
                  "hazard_statements": [h.text for h in r.hazard_statements],
                  "precautionary_codes": list(r.precautionary_codes),
                  "source": f"{r.source_name} via PubChem CID {r.cid} ({r.pubchem_url})"} for r in records]
        codes = {c for r in records for c in (*r.hazard_codes, *r.precautionary_codes)}
        evidence = {"intent": intent, "substances": items, "codes": sorted(codes)}
        if intent == "compatibility":
            pairs = [(a, b, screen(a, b)) for a, b in combinations(records, 2)]
            worst = max((r.verdict for _, _, r in pairs), key=RANK.__getitem__)
            reasons = list(dict.fromkeys(reason for _, _, r in pairs for reason in r.reasons))
            evidence["compatibility"] = {
                "verdict": worst, "reasons": reasons, "disclaimer": pairs[0][2].disclaimer,
                "pairs": [{"a": a.name, "b": b.name, "verdict": r.verdict, "reasons": list(r.reasons)}
                          for a, b, r in pairs]}
        return evidence

    def _template(self, intent: str, records: list[HazardRecord]) -> str:
        if intent == "compatibility":
            if len(records) == 2:
                a, b = records
                result = screen(a, b)
                reasons = " ".join(result.reasons)
                return (f"{a.name} and {b.name}: {VERDICT_LABELS[result.verdict]}. {reasons} "
                        f"{result.disclaimer}").replace("  ", " ")
            # Several substances: lead with the worst verdict, then every pair. Pair lines avoid
            # "no conflict" wording so the whole answer is never read as an all-clear.
            pairs = [(a, b, screen(a, b)) for a, b in combinations(records, 2)]
            worst = max((r.verdict for _, _, r in pairs), key=RANK.__getitem__)
            lines = [f"{a.name} and {b.name}: {PAIR_LABELS[r.verdict]}. {' '.join(r.reasons)}".strip()
                     for a, b, r in pairs]
            return (f"{VERDICT_LABELS[worst]} (worst case across {len(pairs)} pairs). " + " ".join(lines)
                    + f" {pairs[0][2].disclaimer}").replace("  ", " ")
        parts = []
        for r in records:
            if intent == "signal":
                body = f"signal word {r.signal or 'none listed'}"
            elif intent == "pictograms":
                body = "pictograms " + (", ".join(r.pictograms) or "none listed")
            elif intent == "precautions":
                body = "precautionary statements " + (", ".join(r.precautionary_codes) or "none listed")
            elif not r.hazard_statements and intent in ("hazards", "summary"):
                body = UNCLASSIFIED.lower() + " (no hazard statements)"
            elif intent == "hazards":
                body = "hazard statements: " + "; ".join(h.text for h in r.hazard_statements)
            else:
                body = (f"{r.signal or 'no signal word'}; pictograms {', '.join(r.pictograms) or 'none'}; "
                        f"hazard statements: " + "; ".join(h.text for h in r.hazard_statements))
            note = " " + NOTIFIED if notified(r) and intent in ("hazards", "summary") else ""
            parts.append(f"{r.name} (CID {r.cid}): {body}.{note} Source: {r.source_name} via PubChem "
                         f"({r.pubchem_url}).")
        return " ".join(parts)


def verify(text: str, evidence: dict) -> bool:
    """True when every code, pictogram and signal word in `text` appears in the evidence,
    and a storage answer keeps the screen's verdict (warn, or say no conflict was found)."""
    if "compatibility" in evidence:
        warns_expected = evidence["compatibility"]["verdict"] != "no_ghs_conflict"
        if flagged(text) != warns_expected:
            return False
    # Quoted hazard statements carry their own category words ("[Warning Flammable liquids]"),
    # which are not claims about the substance's signal word or pictograms.
    words = text
    for statement in (h for s in evidence["substances"] for h in s["hazard_statements"]):
        words = words.replace(statement, " ")
        for part in BRACKETED.findall(statement):
            words = words.replace(part, " ")
    allowed_codes = set(evidence["codes"])
    for code in CODE.findall(text):
        parts = code.split("+") if code.startswith("P") else [code]
        if code not in allowed_codes and not all(p in allowed_codes for p in parts):
            return False
    allowed_pictos = {p for s in evidence["substances"] for p in s["pictograms"]}
    for picto in PICTOGRAMS:
        if re.search(rf"(?i)\b{re.escape(picto)}\b", words) and picto not in allowed_pictos:
            if not _used_as_plain_word(picto, words, evidence):
                return False
    allowed_signals = {s["signal"] for s in evidence["substances"] if s["signal"]}
    for signal in SIGNALS:
        if re.search(rf"\b{signal}\b", words) and signal not in allowed_signals:
            return False
    return True


def _used_as_plain_word(picto: str, text: str, evidence: dict) -> bool:
    """Words like "flammable" or "corrosive" are fine when a hazard statement already says them."""
    statements = " ".join(h for s in evidence["substances"] for h in s["hazard_statements"]).lower()
    return picto.lower() in statements
