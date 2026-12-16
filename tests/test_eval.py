"""Eval harness smoke tests. Fake provider only: these check plumbing and math, never produce results."""
import csv
import json
import random
from pathlib import Path

import pytest

from core.llm import Usage
from core.taxonomy import PHASES
from eval import baseline, kits, run, specs, table
from eval.metrics import cohen_kappa, distinct_n
from eval.specs import fixed_spec, random_specs


def _rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_random_specs_are_deterministic_and_valid():
    dump = lambda ss: [s.model_dump() for s in ss]
    assert dump(random_specs(8, 1)) == dump(random_specs(8, 1))
    assert dump(random_specs(8, 1)) != dump(random_specs(8, 2))
    assert fixed_spec() == fixed_spec()
    phase_ids = [p["id"] for p in PHASES]
    for s in random_specs(30, 1):
        assert 3 <= len(s.cast) <= 7 and 4 <= len(s.arc.encounters) <= 8
        assert [c.archetype for c in s.cast].count("hero") == 1 and s.cast[0].function == "hero"
        firsts = [c.name.split()[0].casefold() for c in s.cast]
        assert len(set(firsts)) == len(firsts)
        arch = {c.id: c.archetype for c in s.cast}
        assert all(e.archetype == arch[e.character_id] for e in s.arc.encounters)
        if s.arc.skeleton == "campbell":
            idx = [phase_ids.index(e.phase) for e in s.arc.encounters]
            assert idx == sorted(idx)


def test_names_reroll_on_famous_name(monkeypatch):
    first = specs.random_spec(random.Random(5)).cast[0].name
    monkeypatch.setattr(specs, "famous_names", lambda: {first.casefold(): first, first.split()[0].casefold(): first})
    assert specs.random_spec(random.Random(5)).cast[0].name != first


def test_distinct_n_math():
    assert distinct_n(["a b a b"], 1) == 0.5
    assert distinct_n(["a b a b"], 2) == pytest.approx(2 / 3)
    assert distinct_n(["a b", "a b"], 2) == 0.5  # pooled over the set
    assert distinct_n(["a", "b"], 2) == 0.0  # n-grams never cross texts


def test_cohen_kappa_math():
    assert cohen_kappa(list("xxyy"), list("xyyy")) == pytest.approx(0.5)  # po .75, pe .5
    assert cohen_kappa(list("xy"), list("xy")) == 1.0
    assert cohen_kappa(list("xx"), list("xx")) is None  # chance agreement 1: undefined


def test_fidelity_fake(tmp_path, capsys):
    s = run.fidelity(n=3, provider="fake", out=tmp_path)
    assert s["n_completed"] == 3 and s["n_failed"] == 0 and not s["budget_stopped"]
    assert s["after"]["overall"] >= s["before"]["overall"]  # the fake drafter plants a miss that revision fixes
    on_disk = json.loads(Path(s["file"]).read_text())
    for k in ("provider", "generator_model", "analyzer_model", "prompt_version", "seed", "date", "n", "before",
              "after", "mean_revision_rounds", "cost_usd_per_outline", "seconds_per_outline", "originality"):
        assert k in on_disk
    stem = s["file"].removesuffix(".summary.json")
    rows = [json.loads(line) for line in Path(f"{stem}.jsonl").read_text().splitlines()]
    assert len(rows) == 3 and all(r["provider"] == "fake" and r["final_outline"] for r in rows)
    assert Path(f"{stem}.originality-review.csv").read_text().startswith("outline_i,kind,detail,false_flag (y/n)")
    run.main(["fidelity", "--provider", "fake", "--n", "1", "--out", str(tmp_path / "cli")])  # CLI wiring
    assert json.loads(capsys.readouterr().out)["n_completed"] == 1


class Pricey:
    """The fakes, but every call is billed like 1M Sonnet input tokens ($2)."""

    def __init__(self):
        self.inner = baseline.fake_eval_provider()

    def complete(self, **kw):
        out, _ = self.inner.complete(**kw)
        return out, Usage(model="claude-sonnet-5-5", input_tokens=1_000_000)


def test_budget_stops_before_the_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "make_provider", lambda name: Pricey())
    s = run.fidelity(n=3, provider="fake", out=tmp_path, max_usd=5, workers=1)
    assert s["budget_stopped"] and s["total_usd"] <= 5 and s["n_skipped_budget"] == 3
    assert s["before"]["overall"] is None  # nothing finished, nothing invented


def test_bias_fake(tmp_path):
    s = run.bias(n=2, provider="fake", out=tmp_path, open_model="ollama:qwen3:8b")
    assert set(s["gaps"]) == {"self_minus_other", "self_minus_open"}
    assert s["mean"]["self"]["n"] == 2 and s["gaps"]["self_minus_other"]["n_paired"] == 2
    assert len(s["per_outline"]) == 2 and "not a verdict" in s["finding"]


def test_diversity_fake(tmp_path):
    s = run.diversity(n=2, provider="fake", out=tmp_path)
    for side in ("forge", "baseline"):
        assert s[side]["n"] == 2 and 0 < s[side]["distinct_1"] <= 1 and s[side]["mean_pairwise_distance"] is not None
    assert "TF-IDF" in s["embedding"] and s["baseline_prompt_version"] == baseline.PROMPT_VERSION


def test_ab_kit_is_blind_and_scores(tmp_path):
    kit, out = tmp_path / "ab", tmp_path / "r"
    assert kits.ab_kit(n=2, provider="fake", out=out, kit=kit)["n_pairs"] == 2
    text = (kit / "pair-01.md").read_text().lower()
    assert "outline a" in text and "outline b" in text
    assert not any(leak in text for leak in ("forge", "baseline", "claude", "fidelity", "sonnet", "opus"))
    with pytest.raises(SystemExit, match="no winners"):
        kits.ab_score(kit=kit, out=out)
    key = json.loads((kit / "KEY.json").read_text())
    rows = _rows(kit / "scores.csv")
    assert len(rows) == 6 and {r["judge"] for r in rows} == set(kits.JUDGES)
    for r in rows:  # author always picks Forge, friend1 never does, friend2 ties one pair and skips the other
        forge = key["pairs"][r["pair"]]["forge"]
        r[kits.WIN] = {"author": forge, "friend1": "B" if forge == "A" else "A",
                       "friend2": "tie" if r["pair"] == "pair-01" else ""}[r["judge"]]
    _write_rows(kit / "scores.csv", rows)
    s = kits.ab_score(kit=kit, out=out)
    assert s["per_judge"] == {"author": {"forge_win_rate": 1.0, "n": 2}, "friend1": {"forge_win_rate": 0.0, "n": 2},
                              "friend2": {"forge_win_rate": 0.5, "n": 1}}
    assert s["n_judged"] == 5 and s["forge_win_rate"] == pytest.approx(0.5) and s["provider"] == "fake"
    with pytest.raises(SystemExit, match="already holds"):  # never overwrite a filled kit
        kits.ab_kit(n=1, provider="fake", out=out, kit=kit)


def test_hand_kit_and_score(tmp_path):
    kit, out = tmp_path / "hand", tmp_path / "r"
    s = kits.hand_kit(n=2, provider="fake", out=out, kit=kit)
    assert s["n_outlines"] == 2 and (kit / "outline-02.md").exists() and (kit / "HOW-TO-LABEL.md").exists()
    with pytest.raises(SystemExit, match="no labels"):
        kits.hand_score(kit=kit, out=out)
    an = json.loads((kit / "analyzer.json").read_text())
    rows = _rows(kit / "labels.csv")
    assert {r["item_type"] for r in rows} == {"character", "encounter"}
    for r in rows:  # agree with the analyzer everywhere, writing one id in its label form
        r["your_label"] = an["labels"][r["outline"]][r["item_type"]][r["item"]]
    rows[0]["your_label"] = "Hero"
    _write_rows(kit / "labels.csv", rows)
    s = kits.hand_score(kit=kit, out=out)
    assert s["character"]["percent_agreement"] == 1.0 and s["encounter"]["percent_agreement"] == 1.0
    rows[0]["your_label"] = "dragon"
    _write_rows(kit / "labels.csv", rows)
    with pytest.raises(SystemExit, match="can't use 'dragon'"):
        kits.hand_score(kit=kit, out=out)


def test_table_never_shows_fake_results(tmp_path):
    out, md = tmp_path / "r", tmp_path / "RESULTS.md"
    assert set(table.table(out=out, md=md)["rows"].values()) == {"not run yet"}
    s = run.fidelity(n=2, provider="fake", out=out)
    rows = table.table(out=out, md=md)["rows"]
    assert rows["Fidelity"] == rows["Cost"] == rows["Originality"] == "not run yet (only a fake smoke test)"
    assert rows["Quality"] == "not run yet"
    assert f"{s['before']['overall']:.2f}" not in md.read_text()  # no fake number leaks into the file
    # the same summary relabelled as a real run (test-only file) does appear
    real = json.loads(Path(s["file"]).read_text()) | {"provider": "anthropic"}
    (out / "fidelity-anthropic-test.summary.json").write_text(json.dumps(real))
    rows = table.table(out=out, md=md)["rows"]
    assert rows["Fidelity"].startswith("before: archetype") and "false flags" in rows["Originality"]


def test_table_never_shows_open_model_runs_as_results(tmp_path):
    out, md = tmp_path / "r", tmp_path / "RESULTS.md"
    s = run.fidelity(n=2, provider="fake", out=out)
    relabelled = json.loads(Path(s["file"]).read_text()) | {"provider": "ollama"}
    (out / "fidelity-ollama-test.summary.json").write_text(json.dumps(relabelled))
    assert table.table(out=out, md=md)["rows"]["Fidelity"].startswith("not run yet with Claude")


def test_recheck_rescores_saved_outlines(tmp_path):
    s = run.fidelity(n=2, provider="fake", out=tmp_path)
    r = run.recheck(source=s["file"].removesuffix(".summary.json") + ".jsonl", provider="fake", out=tmp_path)
    assert r["n_completed"] == 2 and r["now"]["overall"] == s["after"]["overall"]  # same fake analyzer, same score



def test_substituted_models_are_counted(tmp_path):
    from core.llm import Usage
    from eval.harness import Budget, Metered
    from forge.fakes import fake_provider

    class Swapped:
        def complete(self, **kw):
            out, u = fake_provider().complete(**kw)
            return out, Usage(model="claude-opus-5-5", served="claude-opus-4-8")
    m = Metered(Swapped(), Budget(1.0))
    from core.analyzer import analyze
    analyze("Beat 1: Ira walks.", hero_name="Ira", provider=m, model="claude-opus-5-5")
    assert m.substituted == ["claude-opus-5-5 -> claude-opus-4-8"]
