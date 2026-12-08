# ChemSafe web page: design

Date: 2026-12-08. Status: approved in conversation, pending review of this document.

## Intent

The project is a command-line tool today. Two people should be able to use it without installing anything:

- **A portfolio visitor** (recruiter, hiring engineer) who clicks a link on a CV, tries it in under a minute, and sees what makes the project different: answers taken from official data, never invented, with honest published results.
- **A lab user** (student, technician, small lab or school) who wants a quick look at a chemical's hazards, or a first storage check, before opening the full Safety Data Sheet (SDS).

Success: someone opens the link, picks bleach and ammonia, and within seconds sees two recognisable hazard labels and a clear storage verdict, with the source, on a phone or a laptop. It should feel like a polished safety tool, not a chatbot demo.

## Goals

1. A public web page, hosted free on GitHub Pages, that runs the project's own tested Python code in the browser.
2. Results shown as **GHS safety labels**, the way they appear on a bottle: product name, official pictograms, signal word (DANGER / WARNING), hazard statements.
3. People **pick chemicals** from a type-ahead that only offers the bundled substances (and common names such as "bleach"). One chemical shows its label. Two show both labels plus the storage verdict.
4. **Essentials first**: hazard statements always visible. Precautionary statements folded into the four official GHS groups (Prevention, Response, Storage, Disposal), each opened with a tap, showing the official wording, not only the code.
5. The honesty that makes the project worth showing stays visible: the "not a substitute for the SDS" note, the source of every label, and a "How it works · Results" section with the evaluation numbers and known misses.

## Non-goals

- AI-phrased answers on the public page. The model needs a server (Ollama) and about 9 s per answer. The page uses the deterministic answers, which carry the same facts. A local "AI wording" mode may come later on the same page; nothing in this design should block it, and nothing in this design builds it.
- Free-text questions, conversation or chat.
- More than the bundled substances, live PubChem fetching from the browser, accounts, saved history.
- Languages other than English.

## Anti-goals (failure even if it technically works)

- Anything that reads as "safe": no green "compatible" verdict. "No conflict found in GHS codes" is neutral grey and always comes with the SDS reminder.
- A second copy of the safety logic that the test suite does not cover.
- A blank or frozen screen while Python loads.
- Facts on the page that did not come from the bundled records or from official GHS wording tables.
- Colour as the only signal (the verdict and signal word must be readable in greyscale and by screen readers).

## Constraints

- **Hosting:** static files only (GitHub Pages). No backend.
- **Runtime:** [Pyodide](https://pyodide.org) runs the `chemsafe` package in the browser. First visit loads the Python runtime (roughly 3–5 s on a good connection; must be measured); later visits use the browser cache.
- **Network imports:** `assistant.py` imports `llm.py`, which imports `httpx` at module load; `pubchem.py` does too. The browser build must not need `httpx`. Make those imports lazy (inside the functions that use them) or otherwise keep them off the browser path; the CLI and tests must behave exactly as before.
- **Data:** the 30 records are about 120 KB. `data/records/` is git-ignored, so the page needs a committed snapshot: the same records the published evaluation used (retrieved 2026-12-08), so the page and the README results describe the same data.
- **Precaution wording:** records hold codes only (63 distinct codes, combined forms like `P301+P330+P331`, and recent ones such as P203, P316–P319, P354 from GHS Rev. 10). The wording table must come from an official source that includes them (UN GHS Rev. 10 Annex 3, or EU CLP Annex IV as amended), with the source cited. A code without wording is shown as the bare code, never with made-up text.
- **Pictograms:** the 9 official GHS pictograms (the data uses 8: Flammable, Oxidizer, Compressed Gas, Corrosive, Acute Toxic, Irritant, Health Hazard, Environmental Hazard; Explosive also exists). Use freely licensed SVGs (UNECE GHS pictograms or the public-domain Wikimedia Commons set), with the licence noted.
- **Licensing and attribution:** footer credits PubChem, the EU CLP Regulation (CC BY 4.0) and ECHA (ECHA's legal notice requires acknowledgement and non-commercial use). The page is non-commercial.
- **Accessibility:** WCAG 2.2 AA. The picker follows the ARIA combobox pattern (keyboard: type, arrows, Enter, Backspace removes the last chip, Escape closes). Pictograms have text alternatives ("Flammable"). Verdict and signal word carry text, not only colour. Visible focus.
- **Responsive:** two labels side by side on wide screens, stacked on phones.

## Approaches considered

| | Approach | Trade-off | Decision |
| --- | --- | --- | --- |
| A | Static page running the real Python package in the browser (Pyodide) | One code path, covered by the existing tests; free hosting; ~3–5 s first load; no AI wording online | **Chosen**: keeps the "verified and measured" story true on the public page |
| B | Static page with the logic rewritten in JavaScript | Instant load; two implementations, the web one untested by the suite | Rejected: undercuts the project's main claim |
| C | Local web server with the AI model | Shows AI wording and verifier live; not public | Rejected for now; possible later local mode |

Visual direction (chosen from mockups): **safety-label style**, over a search-and-answer card and a chat layout. Input: **chemical picker**, over free text and a free-text box with suggestions. Label density: **essentials first, precautions folded**, over the full label text.

## The page

```
┌──────────────────────────────────────────────────────┐
│ ⚗ ChemSafe   GHS hazard labels & storage check        │
│ ┌──────────────────────────────────────────────────┐ │
│ │ [Sodium hypochlorite ✕] [Ammonia ✕]  type…       │ │
│ └──────────────────────────────────────────────────┘ │
│ Try: bleach · methanol · nitric acid + ethanol        │
│ ┌────────────────┐ ┌────────────────┐                 │
│ │ SODIUM HYPO... │ │ AMMONIA        │                 │
│ │ ◇ ◇   DANGER   │ │ ◇ ◇ ◇  DANGER  │                 │
│ │ H314 ...       │ │ H314 ...       │                 │
│ │ 🧤 Prevention ▸ │ │ 🧤 Prevention ▸ │                 │
│ └────────────────┘ └────────────────┘                 │
│ ⚠ STORE APART WITH CAUTION: reasons · SDS §7, §10     │
│ ───────────────────────────────────────────────────── │
│ Not a substitute for the SDS · How it works · Results │
└──────────────────────────────────────────────────────┘
```

**Header:** name and one line saying what it does.

**Picker:** type-ahead over the bundled substances, matching name, synonyms and common names ("bleach" → sodium hypochlorite), showing the matched alias ("Sodium hypochlorite (bleach)"). Up to two chips. Typing something unknown shows "Not in this demo's 30 chemicals" plus a link to search PubChem, never an empty list. Below it, "Try" examples, including bleach + ammonia and one benign pair.

**Label (one per chemical):** black-bordered card like a real GHS label. Name in capitals, CID and one synonym in small text; official pictograms; signal word as a badge (red DANGER, amber WARNING, "No signal word" when none); hazard statements as plain text with the code in small monospace beside it. For unclassified substances (glycerol): "Not classified as hazardous under GHS by this source". For ECHA-notified data with percentages (sodium chloride): the short note the CLI already gives. Precautions: four folded groups with counts (Prevention P2xx, Response P3xx, Storage P4xx, Disposal P5xx), each listing code and official wording. Footer of the label: source (EU harmonised classification or ECHA notifications), retrieval date, link to the PubChem page.

**Storage verdict (two chemicals):** a band under the labels: red "Store separately", amber "Store apart with caution", neutral grey "No conflict found in GHS codes"; the reasons the screen gives; always the SDS sections 7 and 10 and CAMEO Chemicals reminder.

**Loading:** while Pyodide starts, the picker is visible but disabled with "Loading the verified safety engine…" and a progress indicator. If loading fails, say so with a retry button; do not leave a blank page.

**Below the fold:** "How it works" (facts from data, never from a model; the verifier; why the public page is deterministic) and "Results" (the README's results table and the three known misses), linking to the repository.

**Footer:** "Educational tool. It does not replace the Safety Data Sheet, a risk assessment or a safety professional." Attribution and licences.

**Shareable state:** the URL carries the selection (for example `?c=23665760,222`), so a link opens the same labels. Use CIDs, which are stable.

## How it fits the code

- The page asks Python for structured data, not for prose to parse. Add a small, tested Python function (for example in `chemsafe/web.py`) that takes one or two record identifiers and returns JSON-ready data: per substance the label fields and precautions grouped with wording; for a pair, the `screen()` verdict, reasons and disclaimer. It reuses `records`, `compat` and the `Assistant` alias matching (including `COMMON_NAMES`); it adds no safety logic of its own.
- The picker's list of names and aliases comes from the same Python data, so the page and the CLI recognise the same names.
- The JavaScript side only renders and handles input.

## Testing

- pytest for the new Python function: label fields, grouping by P-code family, combined codes (`P301+P330+P331` goes to Response), a code missing from the wording table shown bare, unclassified substance, pair verdicts. Same fictional-substance fixtures as today, no network.
- A test that every P-code in the committed snapshot has wording in the table, so a data refresh cannot silently drop wording.
- A browser smoke test (Playwright or similar) that loads the built page, picks bleach and ammonia, and sees two labels and the caution verdict. It may run in CI on demand rather than on every push if it is slow.
- The existing 42 tests and the CLI stay green and unchanged in behaviour.

## Calls made during review (check these)

- **Where it lives:** the page in `web/`, deployed by a GitHub Actions workflow to GitHub Pages at `https://jcastellobranco.github.io/chem-safety-assistant/` (the repository is public, so Pages is free).
- **Data snapshot:** `web/data/records.json`, produced by a small script from `data/records/` and committed. Refreshing it is a deliberate step, followed by re-running the evaluation.
- **Results section:** rendered from the committed `evals/results/results.json`, so the page and the README never disagree.
- **Try examples:** bleach + ammonia (caution), nitric acid + ethanol (separate), acetone + ethanol (no conflict), and methanol alone.
- **Picker details:** a chemical already picked is not offered again; picking a third replaces nothing and shows "Remove one to compare another".

## Left to the builder

- Front-end tooling: plain HTML/CSS/JS is enough and preferred for a page this size; a framework only if it clearly earns its weight.
- Exact visual styling within the label style shown in the mockups (typography, spacing, colours meeting AA contrast).
- Self-hosting Pyodide versus loading it from its CDN.
- How the `chemsafe` package reaches the browser (wheel built in CI, or the source files fetched and imported).
- The GitHub Pages deployment workflow.
