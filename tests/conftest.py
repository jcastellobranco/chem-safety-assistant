"""Synthetic substances in PubChem's PUG-View shape. They are fictional on purpose:
no real chemical is given hazards here. Codes and phrases are the standard GHS ones."""
import pytest

from chemsafe import parse_pug_view

PHRASES = {
    "H201": "H201: Explosive; mass explosion hazard [Danger Explosives]",
    "H225": "H225: Highly Flammable liquid and vapor [Danger Flammable liquids]",
    "H260": "H260: In contact with water releases flammable gases which may ignite spontaneously [Danger Substances and mixtures which in contact with water, emit flammable gases]",
    "H272": "H272: May intensify fire; oxidizer [Danger Oxidizing liquids; Oxidizing solids]",
    "H302": "H302: Harmful if swallowed [Warning Acute toxicity, oral]",
    "H314": "H314: Causes severe skin burns and eye damage [Danger Skin corrosion/irritation]",
    "H319": "H319: Causes serious eye irritation [Warning Serious eye damage/eye irritation]",
    "H336": "H336: May cause drowsiness or dizziness [Warning Specific target organ toxicity, single exposure; Narcotic effects]",
    "H413": "H413: May cause long lasting harmful effects to aquatic life [Hazardous to the aquatic environment, long-term hazard]",
}


def info(ref, name, strings, markup=None):
    return {"ReferenceNumber": ref, "Name": name,
            "Value": {"StringWithMarkup": [{"String": s, **({"Markup": markup} if markup else {})} for s in strings]}}


def pug_view(cid, groups):
    """groups: list of (ref, source_name, signal, pictograms, h_codes, p_codes)."""
    information, references = [], []
    for ref, source, signal, pictos, h_codes, p_codes in groups:
        references.append({"ReferenceNumber": ref, "SourceName": source, "URL": f"https://example.org/{ref}"})
        if pictos:
            information.append(info(ref, "Pictogram(s)", ["  "],
                                    [{"Type": "Icon", "Extra": p, "URL": f"https://x/{p}.svg"} for p in pictos]))
        if signal:
            information.append(info(ref, "Signal", [signal]))
        information.append(info(ref, "GHS Hazard Statements", [PHRASES[c] for c in h_codes]))
        if p_codes:
            information.append(info(ref, "Precautionary Statement Codes", [", ".join(p_codes)]))
    return {"Record": {"RecordType": "CID", "RecordNumber": cid, "Section": [{
        "TOCHeading": "Safety and Hazards", "Section": [{"TOCHeading": "Hazards Identification", "Section": [{
            "TOCHeading": "GHS Classification", "Information": information}]}]}], "Reference": references}}


SUBSTANCES = {
    "testium oxide": (900001, [(2, "European Chemicals Agency (ECHA)", "Danger", ["Oxidizer", "Corrosive"],
                                 ["H272", "H314", "H302"], ["P210", "P220", "P280", "P305+P351+P338"]),
                                (1, "Regulation (EC) No 1272/2008 of the European Parliament and of the Council",
                                 "Danger", ["Oxidizer", "Corrosive"], ["H272", "H314"], ["P210", "P280"])]),
    "flammol": (900002, [(3, "NITE-CMC", "Danger", ["Flammable", "Irritant"], ["H225", "H319", "H336"],
                          ["P210", "P233", "P240"])]),
    "boomite": (900003, [(4, "European Chemicals Agency (ECHA)", "Danger", ["Explosive"], ["H201"], ["P210"])]),
    "aquareactine": (900004, [(5, "European Chemicals Agency (ECHA)", "Danger", ["Flammable", "Corrosive"],
                               ["H260", "H314"], ["P223", "P231+P232"])]),
    "calmium": (900005, [(6, "European Chemicals Agency (ECHA)", None, [], ["H413"], ["P273"])]),
}


@pytest.fixture
def records():
    return [parse_pug_view(pug_view(cid, groups), name, "2026-12-07T00:00:00+00:00",
                           ("test synonym " + name,) if name == "flammol" else ())
            for name, (cid, groups) in SUBSTANCES.items()]
