# Design decisions and limits

## Decisions

1. **Grounding over generation.** The model never answers from its own knowledge. Facts are assembled from a stored record; the model receives that record as JSON and may only rephrase it.
2. **Verify, then fall back.** `verify()` extracts every H-code, EUH-code, P-code (including combinations such as P305+P351+P338), GHS pictogram name and signal word from the model's draft and requires each to be in the evidence. Pictogram words such as "flammable" are allowed when a hazard statement already says them. On failure the deterministic answer is served and the rejection is counted.
3. **One authoritative classification per substance.** PubChem lists several classifications, one per source. The parser prefers the EU harmonised classification (CLP Annex VI), then ECHA notifications, then any other source, and stores which one it used. Mixing sources would produce a list of codes no single authority published.
4. **Refuse when unsure.** No matched substance means no answer. A storage question with one substance asks for the second.
5. **Conservative compatibility.** GHS codes cannot tell acids from bases or capture most specific reactions, so the screen only flags well-known class conflicts and always defers to the SDS and CAMEO Chemicals.
6. **Testable without the network.** Tests use fictional substances built in PubChem's exact JSON shape and mock HTTP transports, so no real chemical is ever given a hazard in test data.

## Limits

- Coverage is whatever was fetched. Substance matching is by name and up to eight PubChem synonyms; misspellings and trade names may not match.
- The verifier checks facts that have identifiers (codes, pictograms, signal words). A model could still mis-describe a hazard in free text without using a code, for example by softening "fatal" to "harmful". The deterministic mode has no such risk.
- Questions are generated from templates, so the evaluation measures faithfulness to the record on known question shapes, not open-ended conversation quality.
- English only. Portuguese questions are partly recognised by the intent patterns but answers are in English.
- GHS classifications differ by jurisdiction and change over time; records carry their retrieval date.
