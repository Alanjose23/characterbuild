# Progress

Last updated 2026-12-15, after the first build (one autonomous session; see DECISIONS D-004). Everything is on
`main` and CI passes.

## Where things stand
The software for every phase is built and tested **offline**. What's left needs things the build machine
didn't have: an Anthropic credential, people (judges and hand labels), the real Story Lens core, and an
Azure account.

Verified on 2026-12-15: 82 backend tests and 15 frontend tests pass, the frontend builds, and the Docker image
builds and serves `/forge` (fake mode). An independent review found 10 defects; all are fixed (DECISIONS D-018).

## What's left for you, in order
Nothing below can be done without you: it needs a Claude credential, people, your decisions or your Azure account.

**1. Run it with Claude**
- [ ] `ant auth login` (or set `ANTHROPIC_API_KEY`), start the app (README), and make one real outline in the UI.
- [ ] Read the first real outputs and check the prompts: `forge/pipeline.py` (`forge-6`, history in D-019 to
  D-026) and `core/analyzer`. Bump `PROMPT_VERSION` whenever a prompt changes.
- [ ] CHECKPOINT 1: three outlines from different specs.
- [ ] CHECKPOINT 2: `uv run python -m eval.run fidelity --provider anthropic --n 10 --seed 1`.
- [ ] Every section 6 run: `scripts/run_claude_evals.sh` (fidelity 50, bias 20, diversity 10, A/B kit 20,
  hand-label kit 20, then the table). It asks before it starts and stops at about $33 in total.

**2. The human parts** (the kits come from step 1; how-to in `eval/README.md`)
- [ ] Hand-label 20 outlines: fill `eval/hand/labels.csv` without opening `analyzer.json`, then
  `eval.run hand-score`. An agent's reading isn't a substitute.
- [ ] Three judges (you and two friends) fill `eval/ab/scores.csv`, then `eval.run ab-score`.
- [ ] Review every originality flag in `eval/results/*.originality-review.csv`.
- [ ] Review the AI-written calibration set `forge/data/calibration/near_copies.jsonl`, then re-run
  `scripts/calibrate_originality.py --reviewed-by-human --provenance "<who, when>"` (D-020).
- [ ] Review the library filters `RELIGIOUS_WORDS` and `STEREOTYPE_WORDS` in `scripts/build_library.py` (D-025),
  and rebuild the library if you change them.
- [ ] Watch `docs/checkpoints/checkpoint0-cast-board.webm` and sign off CHECKPOINT 0.

**3. Decisions only you can make** (entries marked ASK in DECISIONS.md)
- [ ] D-001: the stand-in `core/`. When the real Story Lens core exists, swap it in (`core/README.md`), delete
  `core/` and re-run the evals.
- [ ] D-006: keep TF-IDF, or pick an embedding model (a paid API, or about 1 GB of local model in the image). If you
  switch, replace `vectorize` and recalibrate.
- [ ] D-013: accept that browsers may save `sessionStorage` to disk to restore a session, or switch to memory only.
- [ ] D-023: score each outline 2–3 times and keep the mean (2–3× the cost of each check), or keep one read.

**4. Ship**
- [ ] Deploy under `/forge` on Azure Container Apps with `infra/deploy-azure.sh` (never run; needs your Azure
  account and the API key stored as a secret).
- [ ] CHECKPOINT 3: the live link, plus `uv run python -m eval.run table` from the real runs.
- [ ] Finish `WRITEUP.md` with the real results.

Optional: re-running the open-model tests needs the Ollama setup in `eval/README.md` again (the container, image
and models were removed on 2026-12-15). The demo videos are about 5 MB each; an ffmpeg with a vp8 decoder can
shrink them (`FFMPEG=... node forge/web/scripts/record-demo.mjs`).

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

## Later (not v1)
Prose drafting for a single beat with a hard length cap; Message Batches for eval runs.

## 2026-12-15, later: real open-model runs and agent reviews
- [x] Real end-to-end runs with Qwen 2.5 3B and Llama 3.2 3B (free and local, not the Claude results), described in
  `eval/OPEN_MODEL_RUNS.md`. They led to D-019 (code-made beat plan) and D-021 (no labels in instructions; analyzer fixes).
- [x] `eval.run recheck --source <fidelity.jsonl>` re-scores saved outlines with the current analyzer.
- [x] An agent judged the real outlines (blind labels, then a comparison with the plan), with findings in D-021.
- [x] An agent evaluated the UI in a browser and fixed what it found: axe shows 0 issues in 7 states; a keyboard-only
  run works; mouse drop and phone layout fixed; a second-opinion reader selector added; demo videos in `docs/checkpoints/`.
- [x] Label leaks traced to the cast JSON and removed (D-022): run 5 had 0 leaks, against 3.67 per outline in run 4
  on the same specs.
- [x] A second agent judge found pasted plan wording ("echo"), now refused and flagged (D-023). Eval rows save the
  reader's raw answers.
- [x] Run 7 (forge-6) and the first real bias and diversity runs (open models, n=2 each): the harness works end to
  end. Run 7 found labels leaking through titles and sheets, so the reader's text now hides label words (D-026).
- The Claude runs, the hand labels and the D-023 call moved to *What's left for you* above.
