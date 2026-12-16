# Archetype Forge: generate, then verify (draft write-up)

> **Draft.** Every number below must come from a real run (`eval/RESULTS.md`). Until then each one is
> marked *not run yet*. Never fill one in by hand.

## The idea
Language models are good at producing stories that *sound* archetypal. Whether the archetypes a writer
asked for actually come through is a different question. Archetype Forge treats that as an engineering
problem: one model generates an outline from an explicit plan, a different model reads the result blind,
and code compares what was intended with what was detected.

## The loop
1. **Plan.** The writer picks 3–7 archetype cards (Jung) with plot functions (Propp). They lay out 4–8
   encounters for the hero, each with an intended reaction, such as "meets the Shadow → *projects*". They
   can order the encounters by Campbell's departure, initiation and return.
2. **Generate** with `claude-sonnet-5-5`. First the cast is expanded into specific characters, each with a
   desire, a wound and a persona/shadow contradiction. Then 12–20 beats are drafted, where every planned
   encounter must show the reaction *in action*. Code, not the model, owns the tags: beat numbers, the
   reaction each beat is meant to deliver, and the ids.
3. **Verify** with `claude-opus-5-5`, a different tier, on a *blind* rendering of the outline with no
   archetype, function or reaction labels. Every piece of evidence must be a quote that is actually in the
   text. If it isn't, it's dropped.
4. **Compare** in code. Archetype fidelity is the share of characters read as intended. Reaction fidelity
   is the share of encounters whose reaction is detected within ±1 beat of where it was planned. The
   fidelity score is the mean of the two.
5. **Revise** only the beats tied to misses, then re-check, for at most 2 rounds. The best version is kept.
6. **Originality check:** famous-name collisions, plus similarity to cached Wikipedia plot summaries.

## Findings (to be filled from real runs)
| Question | Result |
|---|---|
| Fidelity before → after revision (50 specs) | *not run yet* |
| Self-agreement gap (generator's own model minus a different tier, 20 outlines) | *not run yet* |
| Open-model check gap | *not run yet* |
| Agreement with the author's hand labels (20 outlines) | *not run yet* |
| Diversity vs. plain prompt (distinct-2, mean pairwise distance) | *not run yet* |
| Blind A/B win rate vs. plain prompt (20 specs, 3 judges) | *not run yet* |
| Originality flag rate / false flags | *not run yet* |
| Cost and time per outline, including checking and revision | *not run yet* |

### What the open-model runs showed (not the Claude results)
Small local models (Qwen 2.5 3B writing, Llama 3.2 3B reading) and two agent judges were used to test the loop.
Their findings matter for any model: the generate–verify loop can **grade its own instructions** instead of the
story. Twice the score was reading text the pipeline itself had put into the outline:
1. Revision instructions named the archetype ("act clearly as the Hero"), and the writer copied the label
   into the beats. The reader then just read the label (D-021, D-022).
2. Once labels were removed, the writer pasted the plan's behaviour descriptions, which paraphrase the reader's
   own definitions. Only the revised outlines gained reaction score (D-023).
Both are now refused in code and flagged in the report. Labels the writer chose on its own (a title like
"Shadow's Leap") are hidden from the reader in code (D-026), because a prompt can't reliably stop them. The lesson for the write-up is that a verifier has to be
blind not only to the plan's labels but to the plan's *wording*. Details and every number:
`eval/OPEN_MODEL_RUNS.md`.

## Design choices worth discussing
- **Blind analysis** (DECISIONS D-007). Without it, the check would just read the plan back.
- **Different tier, plus an optional open model** (section 5.3). Models from one family may share blind
  spots. The self-agreement gap is reported as a finding, not used to pick a winner.
- **Quote-verified evidence.** The analyzer can't invent support for a match.
- **Code owns structure, the model owns prose** (D-019). Beat count and which beat carries each encounter are
  decided in code; the model only writes.
- **The writer never sees a label** (D-022), the reader never sees one either (D-026), and text that copies the
  plan's wording is refused (D-023).
- **The writer's text wins.** Expansion only fills empty fields.

## Limits
- Archetypes are a lens to think with, not a recipe, and the tool makes no literary judgment.
- The reaction vocabulary and the analyzer are stand-ins until the Story Lens core exists (D-001, D-003).
- Plot similarity uses TF-IDF, not neural embeddings, so it misses paraphrase (D-006).
- Motif data comes from the Trilogy dataset (CC BY-SA 4.0), with sacred material excluded (D-014).

## Related work
- "AI Narrative Modeling: How Machines' Intelligence Reproduces Archetypal Storytelling", *Information*
  (MDPI), 2025. https://www.mdpi.com/2078-2489/16/4/319
- "Revisiting Northrop Frye's Four Myths Theory with Large Language Models", 2026. https://arxiv.org/abs/2602.15678
- Joseph Campbell, *The Hero with a Thousand Faces* (1949).
