# `core/` is a stand-in

The build prompt says to import the Jungian Story Lens core (Claude adapter, taxonomy YAML, analyzer
pipeline, `locate_quote`, folktale library) and the Motif Atlas data from the `mythic-lens` monorepo.
Neither existed when the Forge was built, so this folder holds the **smallest stand-in with the same
roles**, so the Forge runs and is tested end to end. Nothing was copied from a real Story Lens. See `DECISIONS.md` D-001.

The Forge imports only these names. When the real core exists, delete this folder and make sure each
name resolves to the real implementation, or add a thin shim if the real names differ:

| Forge imports | Stand-in here | Replace with |
|---|---|---|
| `core.taxonomy`: `ARCHETYPES`, `PLOT_FUNCTIONS`, `REACTIONS`, `PHASES`, `SKELETONS`, `ArchetypeId`, `FunctionId`, `ReactionId`, `PhaseId`, `SkeletonId`, `label`, `as_dict` | YAML files plus loader; **the reaction vocabulary is provisional** | Story Lens taxonomy files, unchanged |
| `core.llm`: `Provider`, `FakeProvider`, `AnthropicProvider`, `OllamaProvider`, `RoutingProvider`, `Usage` (with `served`, the model that answered), `Meter`, `BudgetGuard`, `LLMError`, `BudgetExceeded`, `GENERATOR_MODEL`, `ANALYZER_MODEL`, `PRICES` | Claude via `anthropic` SDK structured outputs | Story Lens `core/llm` |
| `core.analyzer`: `analyze(text, hero_name, provider, model)`, `Analysis`, `DetectedCharacter`, `DetectedEncounter`, `PROMPT_VERSION` (eval metadata); optional `Analysis._dropped` (read with a default of 0) | One structured call plus quote verification. `DetectedEncounter.figure_name` is the character met | Story Lens analyzer pipeline |
| `core.locate.locate_quote` | The quote's words in order; case, spacing and punctuation may differ | Story Lens `locate_quote` |
| `core.library`: `search`, `get`, `resolve` | Built from the Trilogy dataset by `scripts/build_library.py` | Story Lens library / Motif Atlas |

If the real analyzer returns a different shape, adapt it in **one** place: `forge.pipeline.check`
(which calls `analyze`) and `forge.pipeline.compare` (which reads `Analysis`).
