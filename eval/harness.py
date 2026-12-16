"""Shared plumbing for eval commands: provider, hard USD stop, parallel runner, result files.

shortcut: calls run one by one (or in a small thread pool); the Message Batches API would cut cost for these
synthetic specs, switch to it once the v1 numbers exist.
"""
from __future__ import annotations

import json
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from core import analyzer
from core.llm import ANALYZER_MODEL, GENERATOR_MODEL, AnthropicProvider, Meter, RoutingProvider
from eval import baseline
from forge import pipeline


def make_provider(name: str):
    if name == "fake":
        return baseline.fake_eval_provider()
    if name == "ollama" and not (GENERATOR_MODEL.startswith("ollama:") and ANALYZER_MODEL.startswith("ollama:")):
        raise SystemExit("--provider ollama needs FORGE_GENERATOR_MODEL and FORGE_ANALYZER_MODEL set to ollama:<model>")
    if name == "anthropic" and (GENERATOR_MODEL.startswith("ollama:") or ANALYZER_MODEL.startswith("ollama:")):
        raise SystemExit("ollama:* models are set: use --provider ollama so the run isn't labeled as Claude")
    # No BudgetGuard: the app's per-server daily cap would cut runs short; --max-usd is the cap here.
    return RoutingProvider(anthropic=AnthropicProvider())


class BudgetStop(Exception):
    pass


class Budget:
    """Hard USD stop shared by all workers.

    Before each call it reserves the largest single-call cost seen so far for every call in flight, so the run
    stops before the cap instead of after it. shortcut: the reservation is an estimate (a call can cost more than
    any before it, and a call that fails after billing is not counted); upgrade if runs get close to the cap.
    """

    def __init__(self, max_usd: float):
        self.max_usd, self.spent, self.biggest, self.inflight, self.stopped = max_usd, 0.0, 0.0, 0, False
        self.lock = threading.Lock()


class Metered:
    """Wraps the provider for one item: meters every call (including revision rounds) and enforces the Budget."""

    def __init__(self, inner, budget: Budget):
        self.inner, self.budget, self.meter = inner, budget, Meter()
        self.analyses: list[dict] = []  # the reader's raw answers, before the quote check (synthetic specs only)
        self.substituted: list[str] = []  # "requested -> served" when a fallback answered instead (D-025)

    def complete(self, **kw):
        b = self.budget
        with b.lock:
            if b.stopped or b.spent + (b.inflight + 1) * b.biggest > b.max_usd:
                b.stopped = True
                raise BudgetStop(f"stopped before exceeding --max-usd {b.max_usd} (spent ${b.spent:.4f})")
            b.inflight += 1
        usage = None
        try:
            out, usage = self.inner.complete(**kw)
        finally:
            with b.lock:
                b.inflight -= 1
                if usage:
                    b.spent += usage.usd
                    b.biggest = max(b.biggest, usage.usd)
        self.meter.add(usage)
        if usage.served and not usage.served.startswith(usage.model):  # API ids can carry a date suffix
            self.substituted.append(f"{usage.model} -> {usage.served}")
        if type(out).__name__ == "Analysis":  # dumped now: analyze() filters the same object right after
            self.analyses.append(out.model_dump(mode="json"))
        return out, usage


def run_items(items: list, fn, provider, max_usd: float, workers: int) -> tuple[list[dict], Budget]:
    """fn(item, provider) -> dict. Returns one row per item, in order, with status, cost and wall-clock seconds."""
    budget = Budget(max_usd)

    def one(i: int) -> dict:
        p, t0 = Metered(provider, budget), time.monotonic()
        try:
            row = {"status": "ok", **fn(items[i], p)}
        except BudgetStop as e:
            row = {"status": "skipped_budget", "error": str(e)}
        except Exception as e:  # one bad item must not sink a paid run; its message goes in the summary
            row = {"status": "failed", "error": f"{type(e).__name__}: {e}"[:500]}
        m = p.meter.summary()
        return {"i": i, **row, **m, "api_seconds": m["seconds"], "seconds": round(time.monotonic() - t0, 3),
                "raw_analyses": p.analyses, "substituted_models": p.substituted}

    with ThreadPoolExecutor(max(1, workers)) as ex:
        return list(ex.map(one, range(len(items)))), budget


def tally(rows: list[dict], budget: Budget) -> dict:
    by = Counter(r["status"] for r in rows)
    return {"n_completed": by["ok"], "n_failed": by["failed"], "n_skipped_budget": by["skipped_budget"],
            "budget_stopped": budget.stopped, "total_usd": round(sum(r["usd"] for r in rows), 4),
            "errors": [{"i": r["i"], "error": r["error"]} for r in rows if r["status"] == "failed"],
            # a fallback model answered some calls in these rows: their "different tier" claim doesn't hold (D-025)
            "n_rows_with_substituted_model": sum(1 for r in rows if r.get("substituted_models"))}


def meta(kind: str, provider: str, n: int, seed: int | None, **extra) -> dict:
    return {"kind": kind, "provider": provider, "generator_model": GENERATOR_MODEL, "analyzer_model": ANALYZER_MODEL,
            "prompt_version": pipeline.PROMPT_VERSION, "analyzer_prompt_version": analyzer.PROMPT_VERSION,
            "seed": seed, "n": n, "date": datetime.now().isoformat(timespec="seconds"), **extra}


def write(out, m: dict, summary: dict, rows: list[dict] | None = None) -> dict:
    """Writes <kind>-<provider>-<time>.summary.json (and .jsonl rows); returns the summary plus its "file"."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{m['kind']}-{m['provider']}-{datetime.now():%Y%m%d-%H%M%S-%f}"
    if rows is not None:
        Path(f"{stem}.jsonl").write_text("".join(json.dumps({**m, **r}) + "\n" for r in rows), encoding="utf-8")
    Path(f"{stem}.summary.json").write_text(json.dumps({**m, **summary}, indent=1), encoding="utf-8")
    return {**m, **summary, "file": f"{stem}.summary.json"}
