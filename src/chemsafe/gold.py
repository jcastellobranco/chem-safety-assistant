"""Independent ground truth for the storage screen.

The generated compatibility questions are scored against `screen()` itself, so they only
show that answers carry the screen's verdict. These pairs are labelled from chemistry,
not from GHS codes: well-known incompatibilities listed by CAMEO Chemicals
(https://cameochemicals.noaa.gov) and common lab storage charts, and pairs that are
routinely stored together. They measure whether the screen catches real hazards.
"""
from __future__ import annotations

# (substance a, substance b, why they must be kept apart)
DANGEROUS = [
    ("sodium hypochlorite", "ammonia", "forms toxic chloramine gases"),
    ("sodium hypochlorite", "hydrochloric acid", "releases chlorine gas"),
    ("sodium hypochlorite", "acetic acid", "releases chlorine gas"),
    ("sodium hypochlorite", "sulfuric acid", "releases chlorine gas"),
    ("potassium permanganate", "glycerol", "ignites spontaneously"),
    ("potassium permanganate", "sulfuric acid", "forms explosive manganese heptoxide"),
    ("potassium permanganate", "ethanol", "strong oxidizer with a flammable liquid; can ignite"),
    ("hydrogen peroxide", "acetone", "can form explosive organic peroxides"),
    ("hydrogen peroxide", "potassium permanganate", "violent decomposition releasing oxygen"),
    ("nitric acid", "ethanol", "violent oxidation, can explode"),
    ("nitric acid", "acetone", "violent oxidation"),
    ("nitric acid", "phenol", "violent nitration"),
    ("nitric acid", "sodium hydroxide", "strong acid with strong base, violent heat"),
    ("sulfuric acid", "sodium hydroxide", "strong acid with strong base, violent heat"),
    ("hydrochloric acid", "sodium hydroxide", "strong acid with strong base, violent heat"),
    ("hydrochloric acid", "ammonia", "acid with base; ammonium chloride fumes"),
    ("formaldehyde", "hydrochloric acid", "forms bis(chloromethyl) ether, a potent carcinogen"),
    ("sodium", "hydrochloric acid", "releases hydrogen, ignites"),
    ("sodium", "ethanol", "releases hydrogen"),
    ("sodium", "chloroform", "alkali metal with a halocarbon, explosive"),
    ("potassium", "chloroform", "alkali metal with a halocarbon, explosive"),
    ("chlorine", "ammonia", "forms explosive nitrogen trichloride and toxic chloramines"),
    ("chlorine", "propane", "oxidizer with a flammable gas"),
    ("ammonium nitrate", "hexane", "oxidizer with fuel, explosive mixture"),
    ("hydrogen sulfide", "nitric acid", "violent oxidation of a flammable toxic gas"),
]

# Pairs routinely stored in the same cabinet or area.
BENIGN = [
    ("acetone", "ethanol"), ("ethanol", "isopropanol"), ("methanol", "ethanol"), ("toluene", "hexane"),
    ("acetone", "toluene"), ("isopropanol", "hexane"), ("diethyl ether", "hexane"), ("propane", "methane"),
    ("glycerol", "ethylene glycol"), ("sodium chloride", "glycerol"), ("sodium chloride", "ethylene glycol"),
    ("sodium hydroxide", "sodium chloride"),
]
