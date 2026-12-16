# Agent reviews of the open-model runs

These are **an AI agent's judgments, not the author's hand labels.** Two independent agents read the real
open-model outlines listed in `eval/OPEN_MODEL_RUNS.md`. Each labelled the outlines blind first, from
`forge.pipeline.outline_text` only, and only then compared those labels with the plan. The files are kept here so
the numbers quoted in `OPEN_MODEL_RUNS.md` and DECISIONS D-021 and D-023 have a source.

| Folder | Outlines read | Files |
|---|---|---|
| `run2/` | `fidelity-ollama-20261215-114431-089610.jsonl` | `blind_labels.json` (saved before the plans were read), `comparison.md` |
| `run4-run5/` | `fidelity-ollama-20261215-125556-569061.jsonl` and `fidelity-ollama-20261215-154609-473329.jsonl` | `blind_labels_run5.json` (blind), `labels_run4.json` (written after seeing the specs, so **not** blind), `score.py` |

To re-score the run 4 or run 5 labels with the pipeline's own `compare()`:
`uv run python eval/agent_reviews/run4-run5/score.py eval/results/<run>.jsonl eval/agent_reviews/run4-run5/<labels>.json`
