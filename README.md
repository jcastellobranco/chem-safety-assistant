# Chemical Safety Assistant

**[Try it in your browser →](https://jcastellobranco.github.io/chem-safety-assistant/)** Pick a chemical to see its GHS label, or two to check if they can be stored together.

Answers questions about chemical hazards, pictograms, precautions and storage compatibility from **official GHS classifications in PubChem**, and cites the source. An optional language model phrases the answer, but it never supplies facts: a verifier checks every hazard code, precautionary code, pictogram and signal word against the source record and falls back to a deterministic answer when the model invents one.

> Educational tool. It does not replace the Safety Data Sheet (SDS), a site risk assessment or a safety professional. Storage compatibility is a conservative screen from GHS codes, not a reactivity analysis.

## Why it is built this way

Safety information is a domain where a fluent wrong answer is worse than no answer. So:

- **Facts come from data, not from the model.** Each answer is assembled from a PubChem record: hazard statements, signal word, pictograms and precautionary codes, with the classification source (EU harmonised classification first, then ECHA, then others) and a link.
- **The model only writes.** In model mode the assistant sends the record as JSON evidence and asks for a short explanation. `verify()` rejects any code or pictogram that is not in the evidence; the deterministic answer is returned instead, and the run records the rejection.
- **It says "I don't know".** Unknown substances get a pointer to the SDS, not a guess.
- **Every claim is measurable.** The evaluation generates questions from the stored records, so the records are the ground truth for code recall, precision and invented codes.

```mermaid
flowchart LR
  Q[Question] --> L[Find substances<br/>names + synonyms]
  L -->|none found| U[Refuse: check the SDS]
  L --> E[Evidence from PubChem record<br/>+ compatibility screen]
  E --> T[Deterministic answer]
  E -->|optional| M[Model drafts answer]
  M --> V{Verifier: every code,<br/>pictogram, signal in evidence?}
  V -->|yes| A[Model answer + source]
  V -->|no| T
  T --> A2[Answer + source]
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
chemsafe fetch                      # downloads 30 common chemicals from PubChem (needs internet)
chemsafe ask "What are the hazards of acetone?"
chemsafe ask "Can hydrogen peroxide and acetone be stored together?"
```

With a local model (free, through [Ollama](https://ollama.com)):

```bash
ollama pull qwen2.5:7b-instruct
chemsafe ask "Explain the hazards of sodium hypochlorite" --model qwen2.5:7b-instruct
chemsafe eval --model qwen2.5:7b-instruct     # compares deterministic and model-phrased answers
```

Hosted endpoints work too: set `CHEMSAFE_API_KEY` and pass `--base-url https://...`.

## Web page

The [web page](https://jcastellobranco.github.io/chem-safety-assistant/) runs this package's own Python code in the browser with [Pyodide](https://pyodide.org), on a committed snapshot of the 30 records (`web/data/records.json`, the same data as the published results). It shows each chemical as a GHS label: official pictograms, signal word, hazard statements, and precautionary statements grouped the GHS way with their official UN GHS Rev. 10 wording. Two chemicals add the storage verdict. Links are shareable (`?c=23665760,222` is bleach and ammonia). It has no backend and no language model: answers are the deterministic ones, which carry the same facts.

First load measured at about 1 s on a fast connection (cold cache, 2026-12-08); slower connections take longer while the Python runtime downloads. Accessibility: Lighthouse 100 on desktop and mobile.

Run it locally:

```bash
python scripts/build_site.py && python -m http.server -d _site 8000   # then open http://localhost:8000
```

Browser tests (Playwright, real Pyodide) are opt-in:

```bash
pip install -e '.[dev,e2e]' && playwright install chromium
pytest -m e2e tests/e2e
```

Refreshing the page's data is deliberate: `chemsafe fetch && chemsafe export`, then re-run `chemsafe eval` so the page and the results describe the same records.

## Evaluation

`chemsafe eval` builds questions from every stored record (hazard statements, signal word, pictograms), up to 30 storage pairs (incompatible pairs first), substances that do not exist, and an independent gold set of 25 known-dangerous and 12 benign storage pairs. It reports:

| Metric | Meaning |
| --- | --- |
| Accuracy by question type | Answer carries the source's facts |
| Hazard code recall and precision | Exactly the record's H-codes, no more, no less |
| Answers with invented H-codes | Codes that are not in the record |
| Model drafts rejected by verifier | How often the model tried to add an unsupported fact |
| Fallbacks | Answers served by the deterministic path |
| Latency p50 / p95 | Per question |
| Gold-set pairs flagged / false alarms | Whether the storage screen catches hazards labelled from chemistry, not from GHS codes |

Results are written to `evals/results/results.md` and `.json`.

### Results

Run on 2026-12-08: 30 substances fetched from PubChem, 121 generated questions plus the 37-pair gold set, `qwen2.5:7b-instruct` through Ollama 0.40 on a MacBook Air M4 (16 GB). Full output with every answer: [`evals/results/results.md`](evals/results/results.md) and [`results.json`](evals/results/results.json).

| Metric | Deterministic | Model: qwen2.5:7b-instruct |
| --- | ---: | ---: |
| Accuracy on generated questions (121) | 100% | 100% |
| Hazard code recall / precision | 100% / 100% | 100% / 100% |
| Answers with invented H-codes | 0 | 0 |
| Model drafts rejected by verifier | n/a | 0 of 118 |
| **Known dangerous pairs flagged (gold set)** | **22 / 25** | **22 / 25** |
| **Benign pairs wrongly flagged (gold set)** | **0 / 12** | **0 / 12** |
| Latency p50 / p95 | 0.2 / 0.3 ms | 8.7 / 16.6 s |

How to read it:

- **Generated questions are a faithfulness check, not a quality score.** They are built from the records, so the deterministic mode scores 100% by construction. For the model they show it reproduced every code, signal word and pictogram without inventing any.
- **The gold set is the independent check.** Pairs labelled from chemistry ([`src/chemsafe/gold.py`](src/chemsafe/gold.py): CAMEO Chemicals and standard lab storage charts), not from GHS codes. The screen misses three real hazards that GHS codes do not encode: **potassium permanganate + glycerol** (spontaneous ignition; glycerol is unclassified) and **sodium or potassium + chloroform** (alkali metal with a halocarbon). In that run some pairs were caught for a generic reason (bleach + ammonia as "two corrosives"); a short list of well-documented dangerous pairs added since (`compat.KNOWN_PAIRS`) now names the real hazard, toxic chloramine gas.
- **The model adds no safety; it only rephrases.** Its storage verdicts match the screen exactly because the verifier now enforces that.

What running it found and fixed (before these numbers):

| Problem found on real data | Fix |
| --- | --- |
| Table salt classified as *Danger, corrosive (H318)*: PubChem files the EU entry for a polyazo dyestuff under sodium chloride | A source entry only counts if it names the substance or a synonym |
| The model told users not to store acetone with ethanol, flagging 11 of 12 benign pairs | Verifier rejects drafts that make the storage verdict stricter or looser; prompt says so |
| All 6 rejected drafts were correct: quoted statements like `H226 ... [Warning Flammable liquids]` read as a wrong signal word | Verifier ignores category words inside quoted hazard statements |
| Unclassified substances answered `hazard statements: .`; "bleach" not recognised; ECHA percentages unexplained | Plain "not classified" answer, common-name aliases, a note on notifier percentages |
| Calcium carbide has no usable PubChem record | Replaced by potassium (same water-reactive class) |

Still open: the verifier checks identifiers, not free text. In one answer the model wrote that bleach and ammonia release "toxic gases": true, but not in the evidence. See [docs/DESIGN.md](docs/DESIGN.md) for this and other limits.

## Storage compatibility screen

Substances are mapped to GHS classes from their H-codes (explosive, flammable, oxidizer, pyrophoric, water-reactive, corrosive, acutely toxic). Pairs are flagged **separate** (for example oxidizer with flammable, water-reactive with corrosive, any explosive) or **caution** (for example two corrosives, because GHS does not say which is an acid and which a base). Everything else is "no conflict found in GHS codes", which is not the same as compatible: every answer points to SDS sections 7 and 10 and to [CAMEO Chemicals](https://cameochemicals.noaa.gov).

## Project layout

| Path | Contents |
| --- | --- |
| `src/chemsafe/pubchem.py` | PubChem PUG REST and PUG-View client, rate-limited |
| `src/chemsafe/records.py` | Parser that picks the most authoritative classification, local JSON store |
| `src/chemsafe/compat.py` | GHS-class storage screen |
| `src/chemsafe/assistant.py` | Substance matching, intents, deterministic answers, model drafting and `verify()` |
| `src/chemsafe/evals.py` | Question generation and scoring |
| `src/chemsafe/gold.py` | Storage pairs labelled from chemistry, independent of GHS codes |
| `src/chemsafe/precautions.py` | Official GHS Rev. 10 precautionary statement wording and grouping |
| `src/chemsafe/web.py` | View data for the web page: labels, verdicts, search, examples |
| `web/` | The static page (HTML, CSS, JS), GHS pictograms and the records snapshot |
| `scripts/build_site.py` | Assembles `_site/` for GitHub Pages |
| `tests/` | 95 tests on fictional substances and the committed snapshot, no network or model needed; 15 opt-in browser tests in `tests/e2e/` |

See [docs/DESIGN.md](docs/DESIGN.md) for decisions and limits.

## Data and licensing

Data comes from PubChem, which aggregates classifications from sources such as the EU CLP Regulation, ECHA and NITE. Each source has its own terms; check them before redistributing. Fetched records are stored in `data/records/` and are not committed.
