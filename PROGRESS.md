# Progress

Last updated 2026-12-15, after the first build (one autonomous session; see DECISIONS D-004).

## Where things stand
The software for every phase is built and tested **offline**. What's left needs things the build machine
didn't have: an Anthropic credential, people (judges and hand labels), the real Story Lens core, and an
Azure account.

Verified on 2026-12-15: 82 backend tests and 15 frontend tests pass, the frontend builds, and the Docker image
builds and serves `/forge` (fake mode). An independent review found 10 defects; all are fixed (DECISIONS D-018).

## Phase 0: package, taxonomy, fake provider, cast board ✅
- [x] `forge/` package next to a stand-in `core/` (D-001, D-002)
- [x] Shared taxonomy loaded from YAML, with a fake provider for offline use
- [x] Cast board UI (dnd-kit, keyboard alternatives for every drag)
- [x] **CHECKPOINT 0:** screen recording of the cast board: `docs/checkpoints/checkpoint0-cast-board.webm` (mouse and
  keyboard drags, sheet fields, removing a character; offline fake model). Re-record with `forge/web/scripts/record-demo.mjs`.
  *Needs you:* watch it and sign off.

## Phase 1: expansion, drafting, outline editor, Markdown export ✅ (code)
- [x] Cast expansion and outline drafting (`forge/pipeline.py`)
- [x] Outline editor with single-beat regenerate; Markdown export
- [ ] **CHECKPOINT 1:** three outlines from different specs, made with real Claude. *Needs a credential.*

## Phase 2: analysis, comparison, fidelity panel, revision loop ✅ (code)
- [x] Blind analysis with a different tier (`core/analyzer`, stand-in), and code comparison
- [x] Fidelity panel (each miss links to its beat); revision loop of up to 2 rounds
- [ ] **CHECKPOINT 2:** fidelity before and after revision on 10 specs:
  `uv run python -m eval.run fidelity --n 10 --seed 1`. *Needs a credential.*

## Phase 3: originality, eval harness, A/B kit, deploy, docs ✅ (code) / ⏳ (runs)
- [x] Originality check: name list plus similarity to cached Wikipedia plot summaries
- [~] Originality threshold calibrated (0.0743) on an **AI-written** set of 20 near-copies plus 20 originals
  (D-020). *Needs you:* review the set in `forge/data/calibration/near_copies.jsonl`, then re-run with
  `--reviewed-by-human`
- [x] Eval harness: fidelity, bias, diversity, A/B kit and scoring, hand-label kit and scoring, results table
- [x] Dockerfile (one image: API plus frontend at `/forge`)
- [x] CI workflow (`.github/workflows/ci.yml`) and an Azure deploy script (`infra/deploy-azure.sh`, not run)
- [x] Real open-model runs via Ollama (free, local; never counted as the Claude results): `eval/OPEN_MODEL_RUNS.md`
- [ ] Deploy under `/forge` on Azure Container Apps. *Needs your Azure account.*
- [x] README, DECISIONS, draft WRITEUP
- [ ] **CHECKPOINT 3:** live `/forge` link and the results table from real runs

## Definition of done (section 10)
- [x] Full flow works: cast, arc, outline, check, revise, export (offline; real-model run pending)
- [~] Fidelity uses a different Claude tier, plus the optional open-model check. Built; the self-agreement gaps
  are *not reported yet* (`eval.run bias`)
- [ ] Originality check calibrated, every flag reviewed
- [ ] Results table from real runs, including the A/B win rate
- [x] Attribution shown for every inspiration source (UI badges and Markdown export)
- [~] Deployed under `/forge` with cost caps (caps built; not deployed); the server stores nothing a writer types ✅
- [~] README ✅, DECISIONS ✅, write-up (draft; needs results)

## Next steps, in order
1. `ant auth login` (or set `ANTHROPIC_API_KEY`), then smoke-test one real outline in the UI.
2. Read the first real outputs. Check the prompts in `forge/pipeline.py` (version `forge-6`, history in D-019 to D-024) and the analyzer
   prompt in `core/analyzer`. Bump `PROMPT_VERSION` whenever a prompt changes.
3. Run `eval.run fidelity --n 10` (CHECKPOINT 2), then `--n 50`, `bias`, `diversity`, `ab-kit`, `hand-kit`.
   See `eval/README.md`.
4. Do the human parts: A/B judging with two friends, 20 hand labels, the flag review, and calibration data.
5. Decide the ASK items in DECISIONS (stand-in core D-001, embeddings D-006).
6. When the Story Lens core exists, swap it in (`core/README.md`), then re-run the evals.
7. Deploy, then run `eval.run table` and finish `WRITEUP.md`.

## Later (not v1)
Prose drafting for a single beat with a hard length cap; Message Batches for eval runs.

## 2026-12-15, later: real open-model runs and agent reviews
- [x] Real end-to-end runs with Qwen 2.5 3B and Llama 3.2 3B (free and local, not the Claude results), described in
  `eval/OPEN_MODEL_RUNS.md`. They led to D-019 (code-made beat plan) and D-021 (no labels in instructions; analyzer fixes).
- [x] `eval.run recheck --source <fidelity.jsonl>` re-scores saved outlines with the current analyzer.
- [x] An agent judged the real outlines (blind labels, then a comparison with the plan), with findings in D-021.
- [x] An agent evaluated the UI in a browser and fixed what it found: axe shows 0 issues in 7 states; a keyboard-only
  run works; mouse drop and phone layout fixed; a second-opinion reader selector added; demo videos in `docs/checkpoints/`.
- [ ] **Needs you:** the Claude runs (`--provider anthropic`) for every section 6 number. See `eval/README.md`.
- [ ] **Needs you:** hand-label 20 outlines (`eval.run hand-kit`). The agent's blind reading isn't a substitute.
- [x] Label leaks traced to the cast JSON and removed (D-022): run 5 had 0 leaks, against 3.67 per outline in run 4
  on the same specs.
- [x] A second agent judge found pasted plan wording ("echo"), now refused and flagged (D-023). Eval rows save the
  reader's raw answers.
- [ ] **Your call:** score each outline 2–3 times and keep the mean (costs 2–3× per check). See D-023.
- [x] Run 7 (forge-6) and the first real bias and diversity runs (open models, n=2 each): the harness works end to
  end. Run 7 found labels leaking through titles and sheets, so the reader's text now hides label words (D-026).
