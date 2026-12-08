"""Storage-compatibility screening from GHS hazard codes.

This is a conservative first screen, not a reactivity assessment. GHS codes do not
say whether a corrosive is an acid or a base, and they do not capture most specific
reactions. Every result points to SDS sections 7 and 10 and to CAMEO Chemicals.
"""
from __future__ import annotations

from dataclasses import dataclass

from .records import HazardRecord

CLASSES = {
    "explosive": {"H200", "H201", "H202", "H203", "H204", "H205", "H240", "H241"},
    "flammable": {"H220", "H221", "H222", "H223", "H224", "H225", "H226", "H228", "H242", "H250", "H251", "H252"},
    "oxidizer": {"H270", "H271", "H272"},
    "pyrophoric": {"H250"},
    "water_reactive": {"H260", "H261"},
    "corrosive": {"H290", "H314"},
    "acute_toxic": {"H300", "H301", "H310", "H311", "H330", "H331"},
}

# (class a, class b) -> verdict and reason. Order-insensitive.
RULES = {
    frozenset({"oxidizer", "flammable"}): ("separate", "Oxidizers intensify fires and can ignite flammables."),
    frozenset({"oxidizer", "pyrophoric"}): ("separate", "Pyrophoric materials ignite in air; oxidizers intensify the fire."),
    frozenset({"water_reactive", "corrosive"}): ("separate", "Many corrosives are aqueous; water-reactive materials release flammable gas with water."),
    frozenset({"oxidizer", "water_reactive"}): ("separate", "Water-reactive materials and oxidizers both escalate fires."),
    frozenset({"corrosive", "flammable"}): ("caution", "Corrosive vapours degrade containers; keep apart and check SDS section 10."),
    frozenset({"corrosive", "oxidizer"}): ("caution", "Some corrosive oxidizing acids react violently with other corrosives; check SDS section 10."),
    frozenset({"corrosive"}): ("caution", "GHS does not separate acids from bases; never store acids and bases together."),
}
VERDICT_HEADINGS = {"separate": "Store separately", "caution": "Store apart with caution",
                    "no_ghs_conflict": "No conflict found in GHS codes"}
RANK = {"separate": 2, "caution": 1, "no_ghs_conflict": 0}

# Well-documented dangerous pairs that GHS codes alone do not catch (for example, GHS
# cannot tell that bleach plus ammonia releases chloramine). Matched on record name.
# Keep this list short and sourced from SDS section 10 / CAMEO Chemicals reactivity data.
_HYPOCHLORITES = ("sodium hypochlorite", "calcium hypochlorite")
_CHLORINE_RELEASING_ACIDS = ("hydrochloric acid", "sulfuric acid", "acetic acid", "nitric acid",
                             "phosphoric acid")
KNOWN_PAIRS: dict[frozenset[str], str] = {
    **{frozenset({h, base}): "Hypochlorite bleach and ammonia release toxic chloramine gas."
       for h in _HYPOCHLORITES for base in ("ammonia", "ammonium hydroxide")},
    **{frozenset({h, acid}): "Acids can release toxic chlorine gas from hypochlorite bleach."
       for h in _HYPOCHLORITES for acid in _CHLORINE_RELEASING_ACIDS},
    **{frozenset({"nitric acid", fuel}): "Concentrated nitric acid reacts violently with organic solvents and can ignite or explode."
       for fuel in ("ethanol", "methanol", "isopropanol", "acetone")},
}
DISCLAIMER = ("Screening from GHS codes only. Confirm with SDS sections 7 and 10 and with "
              "CAMEO Chemicals (https://cameochemicals.noaa.gov) before storing.")


def classes_of(record: HazardRecord) -> set[str]:
    codes = set(record.hazard_codes)
    return {name for name, members in CLASSES.items() if codes & members}


@dataclass(frozen=True)
class Compatibility:
    verdict: str
    reasons: tuple[str, ...]
    classes: tuple[tuple[str, ...], tuple[str, ...]]
    disclaimer: str = DISCLAIMER


def screen(a: HazardRecord, b: HazardRecord) -> Compatibility:
    ca, cb = classes_of(a), classes_of(b)
    verdict, reasons = "no_ghs_conflict", []
    if "explosive" in ca or "explosive" in cb:
        verdict, reasons = "separate", ["Explosives are stored on their own."]
    for x in sorted(ca):  # sorted: set order changes between runs, the reasons must not
        for y in sorted(cb):
            rule = RULES.get(frozenset({x, y}))
            if rule:
                if RANK[rule[0]] > RANK[verdict]:
                    verdict = rule[0]
                if rule[1] not in reasons:
                    reasons.append(rule[1])
    known = KNOWN_PAIRS.get(frozenset({a.name.lower(), b.name.lower()}))
    if known:
        verdict = "separate"
        reasons.insert(0, known)
    if a.cid == b.cid:
        verdict, reasons = "no_ghs_conflict", ["Same substance."]
    return Compatibility(verdict, tuple(reasons), (tuple(sorted(ca)), tuple(sorted(cb))))
