#!/usr/bin/env bash
# Runs every section 6 command that needs Claude, then rebuilds eval/RESULTS.md. This SPENDS MONEY.
# Each command has its own hard --max-usd stop; the caps below add up to $33 and the estimates (eval/README.md)
# to about $8-$13. Credentials: `ant auth login`, or set ANTHROPIC_API_KEY.
#
#   scripts/run_claude_evals.sh          # asks before starting
#   scripts/run_claude_evals.sh --yes    # no prompt
#
# The open-model reader for the bias run is used only if Ollama answers on OLLAMA_URL (default localhost:11434).
# The hand labels and the A/B judging still need people afterwards (eval/README.md, "What the author must do").
set -euo pipefail
cd "$(dirname "$0")/.."
# For testing the script offline only: EVAL_PROVIDER=fake EVAL_DIR=/some/tmp scripts/run_claude_evals.sh --yes
PROVIDER="${EVAL_PROVIDER:-anthropic}"
DIR="${EVAL_DIR:-}"

if [[ "${FORGE_GENERATOR_MODEL:-}" == ollama:* || "${FORGE_ANALYZER_MODEL:-}" == ollama:* ]]; then
  echo "FORGE_GENERATOR_MODEL / FORGE_ANALYZER_MODEL point at Ollama; unset them for the Claude runs." >&2
  exit 2
fi

OPEN=()
if [[ "$PROVIDER" == anthropic ]] && curl -sf "${OLLAMA_URL:-http://localhost:11434}/api/tags" >/dev/null 2>&1; then
  OPEN=(--open-model "${FORGE_OPEN_MODEL:-ollama:llama3.2:3b}")
fi

cat <<EOF
About to run, with Claude (generator ${FORGE_GENERATOR_MODEL:-claude-sonnet-5-5}, analyzer ${FORGE_ANALYZER_MODEL:-claude-opus-5-5}):
  fidelity  --n 50   (cap \$12)
  bias      --n 20   (cap \$6)  ${OPEN[*]:-without an open model (Ollama not reachable)}
  diversity --n 10   (cap \$3)
  ab-kit    --n 20   (cap \$6)
  hand-kit  --n 20   (cap \$6)
  table
EOF
if [[ "${1:-}" != "--yes" ]]; then
  read -r -p "Spend up to \$33 on these runs? [y/N] " ok
  [[ "$ok" == [yY]* ]] || { echo "Nothing run."; exit 1; }
fi

run() { echo; echo "== $*"; uv run python -m eval.run "$@" --provider "$PROVIDER" ${DIR:+--out "$DIR/results"}; }
run fidelity  --n 50 --seed 1 --max-usd 12
run bias      --n 20 --seed 2 --max-usd 6 "${OPEN[@]}"
run diversity --n 10 --max-usd 3
run ab-kit    --n 20 --seed 3 --max-usd 6 ${DIR:+--kit "$DIR/ab"}
run hand-kit  --n 20 --seed 4 --max-usd 6 ${DIR:+--kit "$DIR/hand"}
echo; echo "== table"; uv run python -m eval.run table ${DIR:+--out "$DIR/results" --md "$DIR/RESULTS.md"}
echo
echo "Done. Next, by hand: label eval/hand/ (then hand-score), have 3 judges fill eval/ab/scores.csv (then ab-score),"
echo "review eval/results/*.originality-review.csv, then run the table again."
