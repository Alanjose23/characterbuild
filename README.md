# Archetype Forge

A writing workshop that helps you **build** original characters and beat outlines from Jungian archetypes,
then **checks** that the archetypes and hero reactions you planned actually come through. It is a spin-off
of the Jungian Story Lens, served under `/forge`.

> Outlines are drafts: you own and edit the result. Archetypes are a lens to think with, not a recipe.
> Nothing you type is stored on the server.

**Status:** the full flow works end to end: cast → arc → outline → check → revise → originality → export.
It runs offline with a fake model and is covered by tests. **No Claude evaluation has been run yet** (no API key
on the build machine). It has been run end to end with two small free local models through Ollama. Those runs
found and fixed real problems, and agents judged the outlines and the UI. They are written up in
[`eval/OPEN_MODEL_RUNS.md`](eval/OPEN_MODEL_RUNS.md) and are not the spec's results. See
[`PROGRESS.md`](PROGRESS.md) for what's done and what's left, and [`DECISIONS.md`](DECISIONS.md) for every
choice and every open question.

## Quick start

```bash
uv sync                                   # Python deps (pinned in pyproject.toml / uv.lock)
(cd forge/web && npm ci && npm run build) # frontend → forge/web/dist

# Offline, with deterministic fakes (no API calls, no cost):
FORGE_FAKE=1 uv run uvicorn forge.api:app --port 8000 --no-access-log
# open http://localhost:8000/forge/

# With Claude (generator claude-sonnet-5-5, analyzer claude-opus-5-5):
ant auth login   # or set ANTHROPIC_API_KEY
uv run uvicorn forge.api:app --port 8000 --no-access-log   # access logs would record search text
scripts/run_claude_evals.sh               # every section 6 eval run with Claude (asks first; caps total $33)
```

Frontend dev with hot reload: run the API as above, then `cd forge/web && npm run dev` (it proxies `/forge/api`).

| Env var | Default | What |
|---|---|---|
| `FORGE_FAKE` | unset | `1` = offline fakes |
| `FORGE_GENERATOR_MODEL` | `claude-sonnet-5-5` | writes cast sheets, beats and revisions |
| `FORGE_ANALYZER_MODEL` | `claude-opus-5-5` | the check, on a different tier from the generator |
| `FORGE_OPEN_MODEL` | unset | e.g. `ollama:qwen3:8b`, enables the optional cross-family check |
| `OLLAMA_HOST` | `http://localhost:11434` | |
| `OLLAMA_NUM_CTX` | `16384` | context window for Ollama models (its own default truncates silently) |
| `FORGE_DAILY_BUDGET_USD` | `5` | per-process spending cap; returns 429 when reached |

## Tests

CI (`.github/workflows/ci.yml`) runs all of the following, plus an offline eval smoke run and the Docker build.

```bash
uv run pytest -q                 # backend, library, eval harness
(cd forge/web && npm test)       # frontend logic
```

## How it works

```
spec (cast cards + arc plan + optional motif)
  → expand cast        claude-sonnet-5-5   fills empty sheet fields; the writer's text always wins
  → draft outline      claude-sonnet-5-5   code plans the beats (count, which beat carries which encounter);
                                           the model is never shown a label, and one repair pass follows
  → analyze (blind)    claude-opus-5-5     no labels in the text; evidence must be a real quote
  → compare (code)     archetype fidelity, reaction fidelity (±1 beat), score = mean
  → revise misses      ≤ 2 rounds, only the beats tied to misses, keeps the best version; a rewrite that
                       writes a label or pastes the plan's wording is refused (the report flags both)
  → originality        famous-name list + similarity to cached Wikipedia plot summaries
  → export             Markdown (server renders) or project .json (browser only)
```

## Layout

| Path | What |
|---|---|
| `core/` | **Stand-in** for the Story Lens core: taxonomy, LLM adapter, analyzer, `locate_quote`, library. See [`core/README.md`](core/README.md) for how to swap in the real one. |
| `forge/models.py` | Data models, which are also the API contract |
| `forge/pipeline.py` | Generation, checking and revision (section 5) |
| `forge/originality.py`, `forge/export.py` | Originality check; Markdown export |
| `forge/api.py` | FastAPI app: `/forge/api/*` plus the static frontend at `/forge` |
| `forge/fakes.py` | Offline fakes, never used for results |
| `forge/web/` | React + Vite + dnd-kit frontend |
| `forge/data/` | Famous-names list, reference plot summaries, originality calibration |
| `core/library/data/` | Motif and tale-type library built from the Trilogy dataset (CC BY-SA 4.0) |
| `eval/` | Evaluation harness (section 6); see [`eval/README.md`](eval/README.md) |
| `scripts/` | Data builders: library, reference summaries, originality calibration |

API docs: `http://localhost:8000/forge/api/docs`.

## Deploy

`docker build -t archetype-forge .` builds one image that serves both the API and the frontend on port 8000.
For Azure Container Apps, route `/forge` of the shared app to it, set the model env vars and an
`ANTHROPIC_API_KEY` secret, and keep `FORGE_DAILY_BUDGET_USD` set. The container runs without an access log
for privacy. `infra/deploy-azure.sh` holds the `az` commands (not run yet). Deployment itself has not been done (see `PROGRESS.md`).

## Data and credits
- Motifs and tale types: [Trilogy dataset](https://github.com/j-hagedorn/trilogy), CC BY-SA 4.0. Sacred
  material is excluded (see `core/library/data/ATTRIBUTION.md`).
- Reference plot summaries: English Wikipedia, CC BY-SA 4.0, cached as public data.
- Joseph Campbell, *The Hero with a Thousand Faces* (1949); Vladimir Propp, *Morphology of the Folktale* (1928).
