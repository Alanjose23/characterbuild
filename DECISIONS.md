# Decisions

One entry per decision that the build prompt didn't settle, or where the build departs from it.
Entries marked **ASK** need the owner's OK before they become permanent.

## D-001 Stand-in `core/`, because the Story Lens doesn't exist yet (ASK)
The prompt says to build the Story Lens first and to import its core, never copy or fork it. This repo
was empty, with no Story Lens and no Motif Atlas. To build the Forge without waiting, `core/` holds a
minimal stand-in with the same roles: taxonomy, LLM adapter, analyzer, `locate_quote` and library.
Nothing was copied from anywhere. `core/README.md` lists every name the Forge imports, so swapping in the
real core is a contained change. **Delete `core/` once the real one exists.**

## D-002 Repo layout = the monorepo root
`characterbuild/` is laid out like the `mythic-lens` monorepo: `core/` plus a `forge/` package, one
Python project (`pyproject.toml`, uv) and one container. To merge into `mythic-lens`, move `forge/`,
`eval/`, `scripts/` and `tests/` across and drop `core/`.

## D-003 Taxonomy contents (provisional until the Story Lens taxonomy exists)
Section 3 says new terms go in the shared taxonomy, with an entry here. All of these are stand-ins:
- **Archetypes (10):** hero, shadow, anima, animus, wise_old_man, great_mother, trickster, child, maiden, self.
  Persona is *not* a card, because every character already has a persona field.
- **Plot functions:** Propp's seven spheres of action (hero, villain, donor, helper, sought-for person,
  dispatcher, false hero).
- **Reactions (8, provisional):** projects, identifies, denies, resists, flees, confronts, accepts, integrates.
  Picked to cover the prompt's example ("projects early, integrates late") and the common Jungian ego
  responses. **Replace with the Story Lens reaction vocabulary.**
- **Phases:** Campbell's departure, initiation, return. **Skeletons:** `campbell` or `free`.
- **Emblems:** placeholder Unicode glyphs until the shared theme's SVG emblems exist.

## D-004 Worked straight through without stopping at checkpoints
Section 0 says to wait for an OK and to stop at each checkpoint. The owner asked for a single-prompt
build, so the agent worked straight through and logged its choices here. Checkpoint deliverables that need a
person, an API key or a deploy target are listed as pending in `PROGRESS.md`.

## D-005 Pinned versions (checked on PyPI and npm, 2026-12-15)
Python 3.12: anthropic 2.21.0, fastapi 0.168.1, pydantic 2.14.4, pyyaml 6.0.5, uvicorn 0.57.0;
dev: pytest 9.2.0, httpx 0.29.0. Frontend versions are in `forge/web/package.json`.

## D-006 "Embeddings" are TF-IDF for now (ASK)
Claude has no embeddings endpoint. A hosted embedding API such as Voyage is a paid service, and section 0.8
says to ask first. A local model such as sentence-transformers adds roughly 1 GB of torch to the image.
So the originality check and the diversity metric use TF-IDF word-and-bigram cosine (`forge/originality.py`,
marked `shortcut:`). It catches copied wording and named plot elements, but it misses paraphrase. **Pick an
embedding model, swap `vectorize`, and re-run calibration.**

## D-007 The analyzer reads a blind outline
`pipeline.outline_text` drops archetype, plot-function and reaction labels, and gives the sheet fields neutral
names ("Public face", "Hidden side"). Otherwise the check would only echo the plan back. The hero's name
*is* passed to the analyzer so it knows whose reactions to judge.

## D-008 "About the right place" means within ±1 beat
A planned reaction counts as matched if the analyzer detects it within ±1 beat of any beat tagged with
that encounter (`compare(..., tolerance=1)`). If no beat delivers the encounter, it's a miss.

## D-009 Code owns ids and tags, and the writer's text wins
The model never sets `intended_reaction`, beat numbers or ids. Code renumbers beats, copies each reaction
from the arc plan, and drops unknown character ids, encounter numbers and inspiration refs. In cast
expansion, any field the writer filled in is kept word for word.

## D-010 Revision keeps the best version
There are at most 2 revision rounds (section 5.5). Each round rewrites only the beats tied to misses, then
re-checks. The best-scoring version is returned, so a bad rewrite can't make things worse. It stops early
at 100%.

## D-011 Model call settings
- Generator `claude-sonnet-5-5`, analyzer `claude-opus-5-5`. Both can be changed with
  `FORGE_GENERATOR_MODEL` / `FORGE_ANALYZER_MODEL`. The optional open-model check uses `FORGE_OPEN_MODEL=ollama:<name>`.
- Structured outputs via `client.beta.messages.parse(output_format=<pydantic model>)`; `max_tokens` 16000.
- Thinking and effort are left at each model's defaults (adaptive thinking on both).
- **Refusal fallbacks are on** (`fallbacks="default"`, beta `server-side-fallback-2026-07-01`). If the model
  declines, the API reruns the request on a fallback model. Known limit: cost is priced at the requested model,
  and a fallback could blur the self-agreement comparison. Turn it off in `core/llm` for the bias eval if
  that matters.

## D-012 Cost caps
Each server process has a daily USD cap (`FORGE_DAILY_BUDGET_USD`, default 5; returns 429 when reached). Every
writer text field has a size limit, `max_tokens` caps each call, and revision stops after 2 rounds. Shortcut:
the cap is in memory per process, so with more than one replica the effective cap multiplies.

## D-013 Privacy
The server stores nothing. It uses no database and no response cache, and API responses carry
`Cache-Control: no-store`. It never logs prompts or outputs, and it uses no Message Batches for writer
content. The workspace lives in the tab's `sessionStorage`, and project files are made and opened in the browser. The
container runs uvicorn with `--no-access-log`, because inspiration search text arrives in the query string.
Since D-025, a middleware turns any uncaught exception into a plain 500 and logs only the exception's type, because
a traceback can quote the writer's text or the model's.
**ASK:** browsers may write `sessionStorage` to disk to restore a crashed or closed session. That's the browser's
copy on the writer's own machine, not the server's, and the spec places the workspace in the tab. Confirm that's
acceptable, or switch to memory only (the work is then lost on reload).

## D-014 Sacred and cultural exclusions in the library
See `core/library/data/ATTRIBUTION.md` (written by `scripts/build_library.py`). In short, Thompson chapter A
(mythological motifs) and chapter V (religion) are excluded, along with ATU "Religious Tales" and tale types
with explicitly religious names. Every inspiration source shows its culture and collector.

## D-015 Not in v1
- The Message Batches API for eval runs (allowed for synthetic specs). It's a later cost saver.
- A CHECKPOINT 0 screen recording, which needs a person at a screen. *(Superseded: an agent recorded it with the
  offline fake model, `docs/checkpoints/checkpoint0-cast-board.webm`; it still needs your sign-off.)*
- Azure deployment itself. The Dockerfile is ready, but deploying is an outward-facing step that needs the
  owner's Azure account.

## D-016 Fake provider for offline use
`FORGE_FAKE=1` swaps in deterministic fakes (`forge/fakes.py`). The fake drafter deliberately leaves the last
encounter's reaction out of the first draft, so the offline app and the tests exercise check → revise.
Fake output is never used in results; `eval table` refuses it.

## D-017 Data quirks found while building the library and reference set
- In `atu_df.csv`, the chapter column says "Religious Tales" for everything from ATU 750 to 1199 (it should
  stop at 849). Matching that string would have dropped about 370 ordinary tale types, so religious tales
  are excluded **by ATU number (750–849)**, and each chapter is derived from the number.
- Some tale-type names are cut off in the dataset itself (e.g. 47A). They are left as is rather than guessed.
- Wikimedia rate-limits User-Agents that carry no contact details, so `scripts/fetch_reference_summaries.py`
  waits 7 s between requests (about 8 minutes for 70 titles). No personal contact details are sent.
- `famous_names.txt` leaves out folklore and myth figures (Cinderella, Robin Hood), which are shared
  tradition, and characters based on real people.

## D-018 Fixes from the independent review (2026-12-15)
An independent review agent found 10 defects, and all are fixed and tested:
- **The model call reads the raw response first** (`with_raw_response.parse`). Usage is charged and
  `stop_reason` is checked *before* the JSON is parsed. A cut-off or invalid answer becomes a 502 that
  contains no generated text, since the parse error is never chained. Before the fix, it was a 500 whose
  traceback held the writer's text, and the call was never charged.
- **The budget check reserves the worst case** of the next call (prompt size plus `max_tokens`), not just what's
  already spent.
- **Names:** cast names must be unique and may not contain an archetype or plot-function label. Otherwise a card
  left named "Shadow" tells the blind analyzer the answer. The UI starts names empty. The generator is told
  never to write Jungian labels into sheets or beats.
- **Reaction matching also requires the right character** (this extends D-008): the detected reaction must be
  toward the encounter's character, within ±1 beat. Short names ("Ira" for "Ira Vell") still match.
- **A draft must deliver every planned encounter**, or it's rejected with "try again". Character names the model
  returns instead of ids are mapped to the ids.
- **Outlines get the same cross-checks as specs.** Every list has a size limit, and request bodies over 512 kB
  are refused (413). `revise` ignores report entries that don't fit the outline.
- **Stale results are dropped in the UI:** any edit to the outline clears fidelity and originality, so no score
  is ever shown for text it didn't measure.
- **The UI credits the Trilogy dataset.** Sources are re-fetched after a project file is opened, and a damaged
  project file can no longer blank the page (field defaults plus an error boundary).
- **The eval hand-check uses the pipeline's name matching**, and the results table shows runs skipped by the budget.

## D-019 Code makes the beat plan (prompt `forge-2`)
A real open-model run (prompt `forge-1`, `eval/results/fidelity-ollama-20261215-105028-*`) failed on all 4
specs: given "12 to 20 beats", Qwen 2.5 3B wrote 4 to 8, about one beat per encounter. Now code decides the
beat count (2 × encounters + 4, kept within 12–20) and which numbered beat delivers each encounter, spread
evenly and grouped by Campbell phase when that skeleton is chosen (`pipeline.beat_plan`). The model gets a
line for every beat to fill. A short draft gets one corrective retry before it's rejected. Encounter tags
now come entirely from code. With the plan, the same model produced the right 12 beats on the first try,
though it still drifts on *which* beat holds which encounter. Catching that drift is the check's job.

## D-020 Originality threshold calibrated on an AI-written set (ASK: human review)
`forge/data/calibration/near_copies.jsonl` holds 20 disguised retellings (7 light, 7 medium, 6 heavy) and
20 originals, all written by an AI agent on 2026-12-15. The calibration script now puts the threshold
halfway into the gap below the best cut: **0.0743**. Precision is 1.0 in sample and held out; held-out
recall is 0.95–0.99. The margin between originals (max 0.064) and near-copies (min 0.085) is thin, and
TF-IDF matches surface props rather than plot structure (`FINDINGS.md`), which is more evidence for D-006.
The threshold file records `reviewed_by_human: false`, and reports carry a note until a person reviews the set.

## D-021 Instructions describe behaviour, never labels (prompt `forge-3`, analyzer `analyzer-standin-2`)
An agent read the real open-model outlines (`eval/OPEN_MODEL_RUNS.md`) and found that revision instructions like
"act clearly as the Hero (…)" were being copied into beats. This is worse with strong models, because a reader
can just read the label. Changes:
- The beat plan, the encounter list and revision instructions use `pipeline.IN_ACTION`, which describes what the
  hero *does* (e.g. flees → "{hero} leaves, hides from or runs away from {figure}"). They name no labels.
- `pipeline.LEAK` finds archetype, role and reaction labels (case-sensitive, so "a long shadow" is prose and "the
  Shadow" is a label) and the word "archetype". A rewritten beat that leaks is refused and keeps its old text. A new
  draft gets one repair pass for leaked labels and for encounter beats that don't name their figure. Every fidelity
  report lists the leaks it finds (`label_leaks`), and a note warns that leaked matches may be inflated.
- Archetype misses rewrite that character's own encounter beat, not their first two appearances. One round rewrites
  at most `MAX_TARGETS` = 8 beats.
- Analyzer: `character_name` → `figure_name` (the small reader often named the hero); quotes match by the same words
  in order, ignoring punctuation (`locate_quote`); `dropped_evidence` counts claims thrown away for having no real quote.
- Eval specs: archetypes get plausible plot roles, and reactions run from avoiding to taking in. This is the eval's
  own judgment of "plausible", stated in `eval/specs.py`, not taken from a source.

## D-022 The writer model is never shown a label (prompt `forge-4`)
In run 4 (`eval/OPEN_MODEL_RUNS.md`), outlines still averaged 3.67 leaked labels even though D-021 had removed
labels from the *instructions*. They came from the cast JSON, which showed the model `"archetype": "Wise Old Man"`
in every sheet, draft and rewrite prompt. The repair pass couldn't remove them either: a repaired beat that still
leaked was refused, so the old leaky beat stayed. Now `_cast_json` describes each character by the taxonomy
summaries (`what_they_are`, `role_in_plot`), and two leftover "Hero" lines say "Protagonist". The ban list in
`SYSTEM` still names the labels; that's the one place they're needed. `test_prompts_give_the_model_no_labels`
fails if any writer prompt carries a label. The reader's (analyzer's) prompt uses labels by design.

## D-023 Writing must not paste the plan's wording (prompt `forge-5`)
A second agent judge, comparing runs 4 and 5 on the same specs, found that every revised final outline pasted
`IN_ACTION` templates into its beats (for example "Peshith blames or idolizes Zailadroul for a trait that is
really Peshith's own."). Only those revised outlines gained reaction score. `IN_ACTION` paraphrases the reader's
own reaction definitions, so the score was partly measuring echo, not story. Sheets also restated the taxonomy
summaries and copied "the hero" 14 times. Changes:
- `pipeline.echoes()` flags text that shares 5 or more words in a row with `IN_ACTION` or a taxonomy summary. A
  rewritten beat that echoes is refused, as leaked labels already are, and the fidelity report names echoing beats.
  (Shortcut: templates under 5 words slip through.)
- The beat plan and revision instructions ask for "one concrete act, line of dialogue or choice, in your own words";
  the sheet prompt asks for this particular person and says not to repeat the descriptions.
- `_cast_json` puts the protagonist's name where the summaries say "the hero".
- Eval rows now keep the reader's raw answers (`raw_analyses`, taken before the quote check), so a miss can be
  traced to the writer, the reader or the quote check. This holds only synthetic specs and changes no privacy rule.
Not done, from the same report: score each outline 2–3 times and keep the mean. `revise` keeps the best of up to
3 noisy reads, so "after" leans optimistic (this is already stated in the run summary's note). That costs 2–3× per
check with Claude, so it's your call. Asking the reader one beat at a time would help only tiny models, and the
real Story Lens analyzer isn't ours to redesign.

## D-024 Small open models must fill every string (Ollama only)
Run 6's saved raw answers showed Llama 3.2 3B leaving `evidence` as "" for most claims, so the quote check threw
away correct readings. `OllamaProvider` now adds `minLength: 1` to every non-enum string in the schema it sends,
and Ollama's grammar decoding enforces it. This is not applied to Claude: the SDK moves the rule into the
description and validates replies client-side, so one blank field would fail the whole check. It's better to
drop that one claim, as now. The draft repair pass also fixes first-draft beats that echo the plan (forge-6).

## D-025 Spec audit fixes
An agent audited the repo against the build prompt, requirement by requirement. Its findings and the fixes:
- **Privacy.** An over-long model output raised an unhandled `ValidationError`, and uvicorn's error log printed a
  traceback that quoted the generated text. Fixed in two places: model output is validated in `expand_cast`,
  `draft_outline` and `_rewrite` and fails as a normal model error (`from None`, so the text isn't chained in), and
  an API middleware turns any uncaught exception into a plain 500 and logs only its type. Tests in `test_api.py`.
- **Stereotyping and sacred sources in the library.** "The Jew in the Thorns", "The Heathen and the Jew", an
  "Our Lord" legend, and Jataka tales (Buddhist canon, named in the culture and collector fields) had passed the
  D-014 filters. `scripts/build_library.py` now adds `STEREOTYPE_WORDS` (an ethnic or religious group named as a
  stock figure) and more sacred terms, and it checks the culture and collector fields as well as the title.
  Rebuilt: 171 tale types and 784 motifs as before, sources 1133 → 1113. `test_library.py` fails if the shipped
  data doesn't pass the filters. The word lists are this build's own judgment, so please review them.
- **Fallbacks and "a different tier".** `fallbacks="default"` can let another model answer a refused request.
  `Usage.served` now records the model that answered. Eval rows list substitutions, summaries count them
  (`n_rows_with_substituted_model`), and the bias row in the table warns when any happened.
- **Fake mode** no longer stamps real model names on outlines and exports (`fake:` prefix).
- Stale docs fixed (test counts, prompt version, 20 hand-labelled outlines, the calibration notes, the eval
  README's originality step, RESULTS.md's threshold note, which is now built from the threshold file). Pinned
  `python:3.12.16-slim`. The README's uvicorn commands now use `--no-access-log`. The agent label files behind the
  open-model numbers are now in `eval/agent_reviews/`.

## D-026 The reader's text hides label words
Run 7 showed label words reaching the reader through the parts of an outline that the draft repair pass doesn't
rewrite: a title ("Shadow's Leap") and a character sheet ("archetypal"). Asking a small model not to write a word
it chose on its own doesn't work reliably, and repairing every field with more model calls costs more and can
still fail. So `outline_text`, the only text any reader sees (the check, the bias run, the hand-label kit), now
replaces every `LEAK` match with "[…]". The check stays blind wherever the writer put a label. The writer's own
outline is unchanged, and the report still lists the leaks with a note to reword them. The fake model's sheets now
mark archetypes with a code ("carries mark no. 3") instead of the label, so the offline pipeline still scores.
