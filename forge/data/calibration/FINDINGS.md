# Originality calibration: findings (2026-12-15)

**Provenance: the calibration set was written by an AI agent (claude-opus-5-5) on 2026-12-15 and has not been
reviewed by a human. Review it before trusting it.** The README asks for human judgement, and the Forge
analyzes with the same model (`ANALYZER_MODEL` default `claude-opus-5-5`) and generates with a sibling model
(`claude-sonnet-5-5`). So this set tests the checker against one model's idea of a near-copy and of an
original. It does not yet test it against a person's.

## What was done

- `near_copies.jsonl` holds 40 outlines in the Forge's shape: a one-sentence logline plus 14-16 beats, each
  beat one or two sentences, 257-442 words.
  - **20 near-copies**, each a disguised retelling of a different reference work (films, novels, children's
    stories): 7 `light` (renamed, same events and order), 7 `medium` (renamed, setting moved, e.g. ocean to
    sky, Middle-earth-style to desert caravans) and 6 `heavy` (renamed, new setting, some minor events
    changed or reordered, core plot kept). The strength is in an extra `strength` field. The script reads
    only `text`, `label` and `of`, so it ignores the field (checked in `load()`).
  - **20 originals** with `of` empty. They use the same archetypal material as the references (a mentor's
    death, a trickster companion, a shadow figure, a quest, a dragon, a desert crossing, a space station, an
    only-the-true-owner-can-play-it test), but no reference work's plot.
- The plots were written from memory, not from the cached summaries, so the summaries' wording could not
  leak in. Check: the longest run of consecutive words any item shares with any summary is 8 words, all
  stock phrases (e.g. "knocks him down in the first round"). Two near-copies had kept parts of source names
  ("Ben Gunner" and "Isaac Hands" in Treasure Island, and "Wilmore", one of the Count's own aliases). These
  were renamed before the final run. That lowered their scores from 0.283 to 0.272 and from 0.142 to 0.139.
- `uv run python scripts/calibrate_originality.py` fails as documented (see "Code issues"). The real run used
  `PYTHONPATH=. uv run python scripts/calibrate_originality.py`. Per-strength and held-out numbers come from
  throwaway scripts that call the same `forge.originality.nearest` and `pick_threshold`. Those scripts weren't
  kept, so the leave-one-out and 2-fold numbers can't be re-run from the repo as it stands. (An audit agent
  re-derived the leave-one-out result, 20/20, but not the 2-fold one.)

## Results (in-sample, from the script)

`threshold=0.0849 precision=1.000 recall=1.000 f1=1.000`, written to `forge/data/originality_threshold.json`.

The two classes do not overlap, but the gap is small. The highest original scores **0.0637** and the lowest
near-copy **0.0849**. The script puts the threshold exactly on that lowest near-copy (Toy Story, heavy), so it
leaves no room on the recall side.

| Strength | n | Right work ranked 1st | Flagged at 0.0849 | Top similarity min / median / max | Median lead over 2nd-best work |
|---|---|---|---|---|---|
| light | 7 | 7 | 7 | 0.171 / 0.272 / 0.351 | 0.220 |
| medium | 7 | 7 | 7 | 0.103 / 0.163 / 0.181 | 0.104 |
| heavy | 6 | 6 | 6 | 0.085 / 0.114 / 0.178 | 0.059 |
| original | 20 | n/a | 0 | 0.037 / 0.051 / 0.064 | n/a |

Lowest-scoring near-copies: Toy Story (heavy) 0.0849, with a lead over its 2nd-best work of only 0.0149;
The Hunger Games (heavy) 0.0927; Finding Nemo (medium) 0.1034; Gladiator (heavy) 0.1075.

## Held-out estimate (how optimistic the in-sample number is)

| Method | Precision | Recall | Notes |
|---|---|---|---|
| In-sample (script) | 1.000 | 1.000 | threshold fitted on the same 40 items |
| Leave-one-out | 1.000 | 0.950 | 19/20; the miss is Toy Story (heavy). Thresholds used 0.0849-0.0927 |
| Stratified 2-fold, 500 random splits (seed 0) | 1.000 (5th pct 1.000) | mean 0.905 (5th pct 0.750, 95th pct 0.950) | |

By strength under leave-one-out, light caught 7/7, medium 7/7 and heavy 5/6. Read the in-sample recall of 1.0
as about 0.9-0.95 on new near-copies of this kind. Precision stayed at 1.0 in every split, but only 20
originals, all by one author, back it.

## What TF-IDF catches and misses

- It matches **surface nouns and named plot props**, not plot structure. Light near-copies are carried by
  words like slipper, godmother, stepsisters, shark, beaches, pirates, stockade, hyenas and stampede. Heavy
  near-copies only scraped over the line on a few props that survived the disguise: firework and strapped
  (Toy Story), petal and mob (Beauty and the Beast), poster, hammer and solitary (Shawshank), lightning and
  dance (Back to the Future). For each near-copy the six strongest words make up 17-39% of its score.
- The heavier the disguise, the lower the score. Medians fall from 0.272 (light) to 0.163 (medium) to 0.114
  (heavy), and the lead over the 2nd-best work shrinks too. The one held-out miss is a heavy disguise.
- Not measured, so this is an inference: a retelling that also swaps those few surviving props (a balloon for
  the firework, a candle for the petal) keeps the same plot and would probably drop into the originals'
  range (0.037-0.064). This set has no such "very heavy" items, so it cannot show how many would slip through.
- The calibrated range holds for outlines of about 250-450 words. The test suite's fake outline (113 words)
  scores 0.030 and is not flagged. How much outline length moves the score was not measured.
- **Update (2026-12-15):** 12 real open-model outlines now exist (runs 2 and 4–6 in `eval/OPEN_MODEL_RUNS.md`).
  None is flagged. Their nearest-work similarity is 0.039–0.063 against the 0.0743 threshold, the same thin
  margin as the originals here (max 0.064). They are small-model outlines, not Claude's.
- **(Original note) The false-flag rate on real Forge output is untested.** No real generated outlines exist yet: all 4 drafts
  in the latest eval run (`eval/results/fidelity-ollama-20261215-105028-*`) failed the beat count. The
  originals here are a stand-in for real output. Once real outlines exist, the `*.originality-review.csv` the
  eval writes is where to check for false flags.

## Recommendation (evidence for D-006, not a decision)

- **For TF-IDF:** on this set it ranked the right work first 20/20 times, and no original crossed the line,
  even at disguise level "heavy" as written here.
- **Against relying on it:** the gap between the classes is 0.021. Held-out recall is 0.905-0.95, and heavy
  disguises are the weak spot. The scores come from shared props, which a determined or unlucky paraphrase
  removes. The set is small, has one author, and that author is the same model family the Forge uses.
- **What would settle D-006:** (1) a human reviews this set (or writes another); (2) add some very heavy
  near-copies that share no distinctive nouns with the source; (3) score that set with TF-IDF and with a
  candidate embedding model, then compare held-out recall at equal precision. If TF-IDF misses most of the
  very heavy items and the embedding does not, that is the case for the embedding.

## Code issues found (both fixed since, 2026-12-15)
Status: the script now puts the repo root on `sys.path`, takes `--provenance` and `--reviewed-by-human`, and
writes `provenance`, `reviewed_by_human` and `input_sha256` itself. The midpoint rule is adopted (see the update
at the end). The notes below are the original report.

1. **The documented command fails.** `uv run python scripts/calibrate_originality.py` stops with
   `ModuleNotFoundError: No module named 'forge'`, because `pyproject.toml` has `package = false` and Python
   puts `scripts/`, not the repo root, on `sys.path`. Either `uv run python -m scripts.calibrate_originality`
   (tested, it works) or `PYTHONPATH=.` gets around it. Fix: change the documented usage to `-m`, or add
   `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))` before the lazy import.
2. **No provenance in the threshold file.** The script writes no provenance field, so `provenance` and
   `input_sha256` were added to `originality_threshold.json` by hand, and the next run will erase them.
   Suggested change: `ap.add_argument("--provenance", default="unspecified")` plus
   `"provenance": args.provenance,` in `out`.
3. **The threshold sits on the lowest near-copy.** Putting it halfway between that score and the highest
   score below it was measured on this set: in-sample 0.0743, leave-one-out precision 1.000 and recall 1.000,
   2-fold recall mean 0.987 (5th pct 0.950) with precision 1.000. That is a better held-out result, at the
   cost of a lower line that a real Forge outline is more likely to cross.
4. **`calibrated: true` now marks every report calibrated** and drops the "treat plot flags as rough" note,
   although the set is unreviewed. Consider tying `calibrated` to human review.
5. Minor: the README says to put titles from `reference_titles.txt` in `of`, but `nearest()` returns the
   titles in `reference_summaries.json`, and 4 of them differ (The Wizard of Oz, Snow White, Jurassic Park,
   The Princess Bride). None of them is used in this set, and the script does not check `of`.

## Update: midpoint rule adopted (2026-12-15)
`scripts/calibrate_originality.py` now puts the threshold halfway into the gap below the best F1 cut, the
"put it halfway" option above. The in-sample result is unchanged. On this set the threshold is **0.0743**,
with leave-one-out recall 1.000 and 2-fold recall 0.987 (from the analysis above). Precision stays 1.000.
The threshold file now records `provenance` and `reviewed_by_human: false`. Until a person reviews the set,
originality reports add a note saying the line comes from an unreviewed, AI-written set.
