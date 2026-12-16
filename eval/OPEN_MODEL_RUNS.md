# Open-model runs (not the Claude results)

These runs use two small local models through Ollama: **Qwen 2.5 3B** writes and **Llama 3.2 3B** reads. They run
on a CPU, so they're slow and free. They are here to test the pipeline end to end and find its weak spots. They are
**not** the section 6 results. The eval table (`eval/RESULTS.md`) counts only runs with `--provider anthropic`.
Each run is small (3–4 specs), so treat the numbers as signs of problems, not measurements.

How to repeat a run (needs the `forge-ollama` container, see `eval/README.md`):

```bash
FORGE_GENERATOR_MODEL=ollama:qwen2.5:3b FORGE_ANALYZER_MODEL=ollama:llama3.2:3b \
  uv run python -m eval.run fidelity --provider ollama --n 3 --seed 1 --workers 1
```

## The runs, in order

| Run file (`eval/results/`) | Prompts | Completed | Fidelity before → after revision | Notes |
|---|---|---|---|---|
| `fidelity-ollama-20261215-105028-825616` | forge-1, analyzer-standin-1 | 0 of 4 | none | Every draft had too few beats (4, 8, 8, 5) instead of 12–20 |
| `fidelity-ollama-20261215-114431-089610` | forge-2, analyzer-standin-1 | 3 of 3 | overall 0.067 → 0.150 (archetype 0.133 → 0.300, reaction 0.000 → 0.000) | Code-made beat plan (D-019); about 16 min per outline |
| `recheck-ollama-20261215-115810-383552` | (no generation) analyzer-standin-2 | 3 of 3 | the run above's final outlines: 0.150 → **0.351** (archetype 0.300 → 0.411, reaction 0.000 → 0.292) | Same outlines; only the reader changed |
| `fidelity-ollama-20261215-125556-569061` | forge-3, analyzer-standin-2 | 3 of 3 | overall 0.319 → 0.367 (archetype 0.429 → 0.484, reaction 0.208 → 0.250) | New specs (D-021 sampler), so not directly comparable with run 2. Still 3.67 leaked labels per outline and 5.7–8 dropped quotes per check |
| `fidelity-ollama-20261215-154609-473329` | forge-4, analyzer-standin-2 | 3 of 3 | overall 0.246 → 0.374 (archetype 0.492 → 0.540, reaction 0.000 → 0.208) | **Same specs as run 4.** 0 leaked labels (run 4: 3.67); 2–7 dropped quotes per check; about 14 min per outline |
| `fidelity-ollama-20261215-165515-473989` | forge-5, analyzer-standin-2 | 3 of 3 | overall 0.293 → **0.449** (archetype 0.460 → 0.524, reaction 0.125 → 0.375) | Same specs as runs 4–5. 0 leaked labels; first run that saves the reader's raw answers; about 20 min per outline |
| `fidelity-ollama-20261215-204750-637742` | forge-6, analyzer-standin-2 | 3 of 3 | overall 0.093 → 0.409 (archetype 0.103 → 0.484, reaction 0.083 → 0.333) | Same specs as runs 4–6; non-empty strings (D-024) on. 0.67 leaked labels per outline, all in a title or a sheet; dropped quotes 9.0 → 2.0 per check (run 6: 8.67 → 6.67); about 19 min per outline |
| `recheck-ollama-20261215-214601-111168` | (no generation) analyzer-standin-2, label words hidden (D-026) | 3 of 3 | run 7's final outlines: 0.409 → 0.225 | The two outlines with a leak fell (0.458 → 0.229, 0.393 → 0.071); the one without stayed at 0.375 |

## What each run taught us

1. **A 3B model doesn't count beats** (run 1). Code now decides how many beats an outline has and which beat carries
   which encounter, then rejects or retries a draft that doesn't fit. See D-019.
2. **The analyzer was throwing away real matches** (run 2, then the recheck). The old schema field `character_name`
   was ambiguous: the small reader often named the hero instead of the figure the hero met. Exact quote matching also
   dropped quotes that differed only in punctuation. After both were fixed (`figure_name`, and quotes that must have
   the same words in order), the same outlines scored 0.150 → 0.351. Analyzer claims are still
   dropped when the model paraphrases its evidence; the fidelity report now counts them (`dropped_evidence`).
3. **An agent's independent reading** of run 2's three final outlines (blind first, then compared with the plan; labels in `eval/agent_reviews/run2/`;
   *an agent's judgment, not the author's hand labels*) found archetypes 10/14 and reactions 6/16 delivered
   (4/16 by a strict reading). So the outlines carry more than even the fixed small reader sees, and the generator
   delivers well under half of the planned reactions.
4. **The revision step was writing labels into the story.** Revision instructions said things like
   "act clearly as the Hero (…)" and the model copied them into beats; in one outline, 9 of 12 beats came out
   like that. Because a reader can just read the label, this makes scores look better than the writing is. Fixed in
   `forge-3` (D-021). The fix: instructions describe behaviour, not labels; a rewrite that uses a label is
   refused; drafts get one repair pass; the fidelity report lists every leaked label it finds (`label_leaks`).
5. **The random eval specs were sometimes contradictory**: they paired, for example, a Shadow with a Helper, or
   asked a hero to integrate before fleeing. The spec sampler now picks plausible archetype and role pairs, and orders
   reactions from avoiding to taking in (D-021).

6. **Run 4 (forge-3, with every fix above)** scored 0.319 → 0.367. The specs differ from run 2's, so this is not a
   like-for-like comparison. Outlines still averaged **3.67 leaked labels**, so the instructions alone don't stop a
   3B model from writing labels; the report now flags them. The checker threw away 5.7–8 claims per check because
   their quotes weren't in the text. Next: find out where the leaks come from (character sheets, or beats the repair
   pass didn't reach), and whether the reader should be told to ignore labels.
7. **Run 5 (forge-4: the writer model is never shown a label, D-022)** used the same 3 specs as run 4. Leaked
   labels fell from 3.67 per outline to **0**, and the final score held level (0.367 → 0.374). Reaction fidelity
   *before* revision fell from 0.208 to 0.000, which suggests some of run 4's reaction matches came from the
   labels rather than the writing. With 3 outlines and sampling noise, that's a pointer, not proof.
8. **Run 6 (forge-5: pasted plan wording refused, D-023)**, same specs again, scored 0.449 after revision (runs 4
   and 5: 0.367 and 0.374). It was the first run to save the reader's raw answers, and they showed the next
   bottleneck: the reader often found the right encounter (outline 0: beat 3, Thube, "denies", exactly as
   planned) but left the evidence quote **blank**. 18 of 19 encounter claims on outline 0 were thrown away for
   that reason alone. Ollama schemas now require every string to be non-empty, which grammar decoding enforces
   while the model writes (`core.llm._nonempty_strings`; not applied to Claude, whose SDK would fail the whole
   call instead). Re-checking that outline once (a one-off probe; its output was printed, not saved), dropped claims fell from 8 to 1, with the score about the same
   (0.27 → 0.29, a single noisy read). Two outlines still had first-draft beats that echoed the plan, so the draft
   repair pass now fixes echoes too (forge-6).
9. **Run 7 (forge-6)**, same specs again, scored 0.409 after revision (run 6: 0.449) and 0.093 before (run 6:
   0.293). With 3 outlines, one read each, and sampling in both models, that's within the noise these runs show
   (round 2 often scored below round 1 on the same outline); it is not evidence that forge-6 is worse. Dropped
   quotes after revision fell from 6.67 to 2.0 per check. The first reads still dropped 9.0: the reader now fills
   every quote, but it paraphrases ("he flees.") instead of quoting, and a 3B model can't be prompted out of that.
   Two outlines **leaked a label outside the beats**, where the repair pass doesn't reach: the title "Shadow's
   Leap", and "archetypal" in a character sheet. The fix is in code, not prompts: the text the reader sees now has
   every label word hidden (`outline_text`, D-026), and the report still lists the leaks for the writer.
   Re-reading run 7's final outlines with the words hidden: the two outlines that leaked fell from 0.458 to 0.229
   and from 0.393 to 0.071, and the one that didn't leak stayed at 0.375. Two causes are mixed here: the hidden
   label, and the fact that a saved score is the best of up to 3 reads, so any single re-read tends to come out
   lower. That fits the label having propped up the score, but it doesn't prove it.

## First bias and diversity runs (open models, n=2: tests of the harness, not findings)

- **Bias** (`bias-ollama-20261215-210828-148818`): the same 2 outlines read by the writer's own model (Qwen 2.5 3B)
  and by the other model (Llama 3.2 3B). Mean overall 0.35 vs 0.25, a gap of +0.10 (per outline 0.2 vs 0.0 and
  0.5 vs 0.5). Both readers scored reactions 0. The gap is probably about quoting, not self-agreement: Qwen's claims
  lost 0.5 quotes per check and Llama's lost 8.5. With Claude both readers are expected to quote word for word, so
  the real bias run measures what it is meant to.
- **Diversity** (`diversity-ollama-20261215-212212-776008`): 2 Forge drafts against 2 one-shot baseline outlines
  for the same spec. distinct-2 0.786 vs 0.768 and mean pairwise distance 0.818 vs 0.807, but the Forge drafts
  were shorter (279 vs 450 words) and distinct-n rises as text gets shorter, so these numbers can't be compared.
- Both ran on forge-6 before D-026. The harness ran each step to the end with no failures.
