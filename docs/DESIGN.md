# Design decisions and limits

## Decisions

1. **Grounding over generation.** The model never answers from its own knowledge. Facts are assembled from a stored record; the model receives that record as JSON and may only rephrase it.
2. **Verify, then fall back.** `verify()` extracts every H-code, EUH-code, P-code (including combinations such as P305+P351+P338), GHS pictogram name and signal word from the model's draft and requires each to be in the evidence. Pictogram words such as "flammable" are allowed when a hazard statement already says them. For storage questions it also requires the draft to keep the screen's verdict: a warning where the screen warns, "no conflict found" where it found none, because a model that warns about everything trains people to ignore warnings. On failure the deterministic answer is served and the rejection is counted.
3. **One authoritative classification per substance.** PubChem lists several classifications, one per source. The parser prefers the EU harmonised classification (CLP Annex VI), then ECHA notifications, then any other source, and stores which one it used. Mixing sources would produce a list of codes no single authority published. An entry only counts if its name matches the substance or one of its synonyms: PubChem files some entries under a compound because the entry's definition mentions it (sodium chloride carries the EU entry for a polyazo dyestuff, which made table salt "Danger, corrosive" before this check).
4. **Refuse when unsure.** No matched substance means no answer. A storage question with one substance asks for the second.
5. **Conservative compatibility.** GHS codes cannot tell acids from bases or capture most specific reactions, so the screen only flags well-known class conflicts and always defers to the SDS and CAMEO Chemicals.
6. **Testable without the network.** Tests use fictional substances built in PubChem's exact JSON shape and mock HTTP transports, so no real chemical is ever given a hazard in test data.

7. **The web page runs the same code.** The public page loads this package into the browser with Pyodide instead of reimplementing the logic in JavaScript, so the page is covered by the same tests as the CLI. JavaScript only renders and handles input. The page has no language model, because a model needs a server; it serves the deterministic answers.

## Limits

- Coverage is whatever was fetched. Substance matching is by name and up to eight PubChem synonyms; misspellings and trade names may not match.
- The verifier checks facts that have identifiers (codes, pictograms, signal words). A model could still mis-describe a hazard in free text without using a code, for example by softening "fatal" to "harmful". The deterministic mode has no such risk.
- The storage screen misses hazards that GHS codes do not encode. On the independent gold set it misses potassium permanganate with glycerol (glycerol is unclassified) and alkali metals with chloroform (no GHS class captures the reaction). A short, sourced list of known dangerous pairs (`compat.KNOWN_PAIRS`: hypochlorite with ammonia or acids, nitric acid with organic solvents) covers some of this, matched by name; anything not on it still depends on GHS codes.
- "Hydrochloric acid" resolves to PubChem's hydrogen chloride record (CID 313), whose EU classification is for the gas (H331, compressed gas pictogram), not for the aqueous solution.
- Generated questions are scored against the records and against `screen()` itself, so for those questions the deterministic mode is 100% by construction. The gold set in `src/chemsafe/gold.py` is the check that does not depend on the screen.
- Questions are generated from templates, so the evaluation measures faithfulness to the record on known question shapes, not open-ended conversation quality.
- English only. Portuguese questions are partly recognised by the intent patterns but answers are in English.
- GHS classifications differ by jurisdiction and change over time; records carry their retrieval date.
- The web page downloads the Python runtime on first visit (about 1 s on a fast connection, longer on slow ones), and shows a snapshot of records retrieved on 2026-12-08 until it is refreshed deliberately.
