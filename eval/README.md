# Archetype Forge evaluation harness

Runs the evaluation plan (build prompt section 6) against real models and writes results you can audit.
Every command writes `<kind>-<provider>-<time>.summary.json` (plus `.jsonl` rows for runs that produce
outlines) into `--out` (default `eval/results/`). Each file records the provider, models, prompt versions,
seed, date and n. `table` turns the latest real summaries into `eval/RESULTS.md`.

Nothing here is hand-written or estimated. A table row shows a number only if a real run produced it.
Fake-provider runs (`--provider fake`) are offline smoke tests and never count as results.

## Before a real run

- Credentials: `ant auth login`, or set `ANTHROPIC_API_KEY`.
- Models come from `core/llm` (`FORGE_GENERATOR_MODEL`, default `claude-sonnet-5-5`; `FORGE_ANALYZER_MODEL`,
  default `claude-opus-5-5`).
- `--max-usd` (default 10) is a hard stop for each command. The run stops before the next call that could
  exceed it and records what finished. The eval does not use the app's $5/day server cap.
- `--workers` (default 4) sets how many specs run in parallel.
- Measure first: run any command with `--n 3`, then read `total_usd` in its summary.

## Commands (run from the repo root)

**All the Claude runs in one go:** `scripts/run_claude_evals.sh` runs fidelity, bias (adding the open-model
reader if Ollama is up), diversity, ab-kit and hand-kit with Claude, then rebuilds `RESULTS.md`. It asks before
spending; its caps add up to $33. The one-by-one commands:

```sh
uv run python -m eval.run fidelity  --n 50 --seed 1                 # fidelity before/after revision, cost, flags
uv run python -m eval.run bias      --n 20 --seed 2                 # self-agreement bias (Claude tiers)
uv run python -m eval.run bias      --n 20 --seed 2 --open-model ollama:qwen3:8b   # + an open model (needs Ollama)
uv run python -m eval.run diversity --n 10                          # Forge vs plain prompt, same spec
uv run python -m eval.run ab-kit    --n 20 --seed 3                 # writes eval/ab/ for blind judging
uv run python -m eval.run ab-score                                  # after the judges fill eval/ab/scores.csv
uv run python -m eval.run hand-kit  --n 20 --seed 4                 # writes eval/hand/ for the author
uv run python -m eval.run hand-score                                # after the author fills eval/hand/labels.csv
uv run python -m eval.run table                                     # writes eval/RESULTS.md
```

`uv run python -m eval.run <command> --help` lists every option with its default. Smoke test, offline:
`uv run python -m eval.run fidelity --provider fake --n 3 --out /tmp/evalsmoke`.

## Open-model runs (free, local, not the spec's results)
Any command can run fully on local open models through Ollama: real model text, no cost, no API key.
The results table never counts these runs. It reports them as "only an open-model run", so the Claude rows
stay honest.

```bash
docker run -d --name forge-ollama -p 127.0.0.1:11434:11434 -v forge-ollama:/root/.ollama ollama/ollama:0.40.22-rocm
docker exec forge-ollama ollama pull qwen2.5:3b && docker exec forge-ollama ollama pull llama3.2:3b
FORGE_GENERATOR_MODEL=ollama:qwen2.5:3b FORGE_ANALYZER_MODEL=ollama:llama3.2:3b \
  uv run python -m eval.run fidelity --provider ollama --n 4 --workers 1
```
On an 8-core CPU, one spec takes roughly 10 to 20 minutes. Results so far: `eval/OPEN_MODEL_RUNS.md`.

## What the author must do by hand

1. **Blind A/B judging (Quality).** After `ab-kit`, give `eval/ab/pair-XX.md` and `eval/ab/scores.csv` to the
   author, friend1 and friend2. Each judge writes `A`, `B` or `tie` in the `winner(A/B/tie)` column of their
   own rows. Nobody opens `eval/ab/KEY.json` until all scores are in. Both outlines are rendered the same way
   (title, logline, character names, beats), so character sheets are not judged. Then run `ab-score`.
2. **Hand labels (Hand check).** After `hand-kit`, the author reads `eval/hand/outline-XX.md` and fills
   `your_label` in `eval/hand/labels.csv` (allowed ids are in `eval/hand/HOW-TO-LABEL.md`), without opening
   `eval/hand/analyzer.json`. Then run `hand-score`.
3. **Originality flag review.** Each fidelity run writes `<run>.originality-review.csv`, one row per flag.
   For each row, read the flagged outline (`final_outline` of row `outline_i` in the matching `.jsonl`) and
   write `y` (false flag) or `n` (real problem) in `false_flag (y/n)`. `table` counts false flags only once
   every row is filled.
4. **Originality calibration review.** The threshold (0.0743) is calibrated on 20 near-copies and 20 originals
   in `forge/data/calibration/near_copies.jsonl`, all written by an AI agent (D-020). 70 reference plot summaries
   are loaded. Read the set, fix anything that isn't a fair near-copy or original, then run
   `uv run python scripts/calibrate_originality.py --reviewed-by-human --provenance "<who, when>"` and run
   fidelity again.

`ab-kit` and `hand-kit` refuse to write into a folder that already holds a kit, so filled sheets are never
overwritten. Move the old folder away first.

## Notes on the metrics

- **Fidelity "after"** is the best of the first draft and up to 2 revision rounds (`pipeline.revise` keeps the
  best), so after >= before by construction.
- **Cost and seconds** come from a meter wrapped around the provider. It counts every call in generation,
  checking and every revision round. Seconds are wall-clock per outline. With `--workers > 1`, calls share
  the rate limit, so seconds can run a little high.
- **Diversity distance** uses `forge.originality.vectorize`, a TF-IDF word+bigram stand-in, NOT a neural
  embedding. Its IDF comes from the reference summaries, so the numbers shift once those are fetched;
  compare Forge and baseline only within one run. distinct-n falls as text gets longer, so read it next to
  `mean_words_per_outline`. The Forge side is `generate()` drafts, without check or revise.
- **Baseline** (`eval/baseline.py`, `baseline-1`): one call with the system prompt "You are a helpful
  assistant." and "Write a story outline of 12 to 20 beats with these characters and archetypes: ...". No
  cast expansion, no encounter plan, no Forge rules.
- **Bias** is reported as a finding (mean scores per analyzer and the paired gap, self minus other), not a
  verdict.
- **Specs** are deterministic for a seed as long as `forge/data/famous_names.txt` is unchanged. Names that
  collide with it are re-rolled.

## Rough cost (an ESTIMATE, not a measurement)

Computed from the `PRICES` table in `core/llm` (Sonnet $2/$10, Opus $4/$20 per million input/output tokens)
with assumed token counts per call. The assumed counts are expand 1,000/800, draft 2,000/1,500,
check 2,500/1,000 and rewrite 2,500/500 (input/output), and baseline 150/1,500. Thinking tokens, if the models
emit any, bill as output and would raise these. Real costs are recorded in every summary (`total_usd`,
`cost_usd_per_outline`).

| Command | Estimate |
|---|---|
| Forge full pipeline, per outline | about $0.06 with no revision, about $0.14 with 2 rounds |
| `fidelity --n 50` | about $3 to $7 |
| `bias --n 20` (two Claude analyzers) | about $1.50 |
| `diversity --n 10` | about $0.45 |
| `ab-kit --n 20` | about $1.50 to $3 |
| `hand-kit --n 20` | about $1.20 |

Later cost optimization: these specs are synthetic, so the runs could use the Message Batches API
(discounted, asynchronous) instead of live calls. v1 keeps sequential or thread-pool calls for simplicity.
