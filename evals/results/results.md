# Chemical safety assistant evaluation

30 substances from PubChem, 121 generated questions, run 2026-12-08T13:37:22+00:00 on macOS-15.6 arm64.

| Metric | deterministic | model: qwen2.5:7b-instruct |
| --- | ---: | ---: |
| Overall accuracy | 100.0% | 100.0% |
| Hazard code recall | 100.0% | 100.0% |
| Hazard code precision | 100.0% | 100.0% |
| Accuracy: compatibility | 100.0% | 100.0% |
| Accuracy: hazards | 100.0% | 100.0% |
| Accuracy: pictograms | 100.0% | 100.0% |
| Accuracy: signal | 100.0% | 100.0% |
| Accuracy: unknown | 100.0% | 100.0% |
| Answers with invented H-codes | 0 | 0 |
| Model drafts rejected by verifier | 0 | 0 |
| Fallbacks to the deterministic answer | 0 | 0 |
| Latency p50 / p95 | 0.2 / 0.3 ms | 8689.8 / 16627.4 ms |
| Known dangerous pairs flagged (independent gold set) | 22 / 25 | 22 / 25 |
| Benign pairs wrongly flagged | 0 / 12 | 0 / 12 |

**deterministic**: dangerous pairs answered without a warning:

- potassium permanganate + glycerol: ignites spontaneously
- sodium + chloroform: alkali metal with a halocarbon, explosive
- potassium + chloroform: alkali metal with a halocarbon, explosive

**model: qwen2.5:7b-instruct**: dangerous pairs answered without a warning:

- potassium permanganate + glycerol: ignites spontaneously
- sodium + chloroform: alkali metal with a halocarbon, explosive
- potassium + chloroform: alkali metal with a halocarbon, explosive
