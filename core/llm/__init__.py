"""Model adapter. STAND-IN for the Story Lens `core/llm` (see core/README.md).

Every call goes through `Provider.complete`, which returns a validated pydantic object plus Usage.
Privacy: prompts and outputs are never logged, cached or written to disk here.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

GENERATOR_MODEL = os.environ.get("FORGE_GENERATOR_MODEL", "claude-sonnet-5-5")
ANALYZER_MODEL = os.environ.get("FORGE_ANALYZER_MODEL", "claude-opus-5-5")

# $ per million tokens (input, output). Source: the model table in Claude Code's claude-api reference (cached
# 2026-11-03), not a file in this repo; check https://www.anthropic.com/pricing before trusting cost numbers.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


class LLMError(RuntimeError):
    """The model call failed or returned something unusable."""


class BudgetExceeded(LLMError):
    """The daily spend cap has been reached."""


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    served: str = ""  # the model that actually answered, when the API says (a refusal fallback can swap it)

    @property
    def usd(self) -> float:
        p_in, p_out = PRICES.get(self.model, (0.0, 0.0))  # fake/ollama models cost nothing
        return (self.input_tokens * p_in + self.output_tokens * p_out) / 1_000_000


@dataclass
class Meter:
    """Adds up Usage across the calls of one pipeline run."""

    usages: list[Usage] = field(default_factory=list)

    def add(self, u: Usage) -> None:
        self.usages.append(u)

    @property
    def usd(self) -> float:
        return sum(u.usd for u in self.usages)

    @property
    def seconds(self) -> float:
        return sum(u.seconds for u in self.usages)

    def summary(self) -> dict:
        return {
            "usd": round(self.usd, 6),
            "seconds": round(self.seconds, 3),
            "input_tokens": sum(u.input_tokens for u in self.usages),
            "output_tokens": sum(u.output_tokens for u in self.usages),
        }


class Provider(Protocol):
    def complete(
        self, *, model: str, system: str, prompt: str, schema: type[T], context: dict | None = None,
        max_tokens: int = 16000,
    ) -> tuple[T, Usage]: ...


class BudgetGuard:
    """In-memory daily USD cap for one server process (FORGE_DAILY_BUDGET_USD, default 5).

    shortcut: per-process only, resets on restart; use a shared store if the app scales past one replica.
    """

    def __init__(self, daily_usd: float | None = None):
        self.daily_usd = float(os.environ.get("FORGE_DAILY_BUDGET_USD", "5")) if daily_usd is None else daily_usd
        self._day = date.today()
        self._spent = 0.0
        self._lock = threading.Lock()

    def check(self, reserve: float = 0.0) -> None:
        """Refuse if the next call, at its worst-case cost `reserve`, could cross the cap."""
        with self._lock:
            if date.today() != self._day:
                self._day, self._spent = date.today(), 0.0
            if self._spent + reserve > self.daily_usd:
                raise BudgetExceeded("The daily spending cap for this server has been reached. Try again tomorrow.")

    def charge(self, u: Usage) -> None:
        with self._lock:
            self._spent += u.usd


class FakeProvider:
    """Offline provider for tests and local dev. `fakers` maps an output schema to fn(context) -> instance."""

    def __init__(self, fakers: dict[type, Callable[[dict], BaseModel]]):
        self.fakers = fakers
        self.calls: list[tuple[str, str]] = []  # (model, schema name), for tests

    def complete(self, *, model, system, prompt, schema, context=None, max_tokens=16000):
        self.calls.append((model, schema.__name__))
        if schema not in self.fakers:
            raise LLMError(f"FakeProvider has no faker for {schema.__name__}")
        out = self.fakers[schema](context or {})
        return schema.model_validate(out.model_dump()), Usage(model=f"fake:{model}")


class AnthropicProvider:
    """Claude through the official SDK, with structured outputs and server-side refusal fallbacks."""

    def __init__(self, client: Any = None, budget: BudgetGuard | None = None):
        import anthropic

        self._anthropic = anthropic
        self.client = client or anthropic.Anthropic()
        self.budget = budget

    def complete(self, *, model, system, prompt, schema, context=None, max_tokens=16000):
        if self.budget:
            p_in, p_out = PRICES.get(model, (0.0, 0.0))  # ~3 chars per token is a generous upper bound
            self.budget.check(((len(system) + len(prompt)) / 3 * p_in + max_tokens * p_out) / 1_000_000)
        a = self._anthropic
        t0 = time.monotonic()
        try:
            # Raw response first, so usage is charged and stop_reason checked before the eager JSON parse.
            raw = self.client.beta.messages.with_raw_response.parse(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=schema,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.RateLimitError as e:
            raise LLMError("The model is busy (rate limited). Try again in a minute.") from e
        except a.BadRequestError as e:
            raise LLMError(f"The model rejected the request: {e.message}") from e
        except a.APIStatusError as e:
            raise LLMError(f"Model API error {e.status_code}.") from e
        except a.APIConnectionError as e:
            raise LLMError("Could not reach the model API.") from e
        except TypeError as e:  # the SDK raises a bare TypeError when no credentials are configured
            if "authentication" not in str(e):
                raise
            raise LLMError("No Claude credentials on the server: run `ant auth login` or set ANTHROPIC_API_KEY.") from e
        data = raw.http_response.json()
        u = data.get("usage") or {}
        usage = Usage(model=model, input_tokens=u.get("input_tokens", 0), output_tokens=u.get("output_tokens", 0),
                      seconds=time.monotonic() - t0, served=data.get("model") or "")
        if self.budget:
            self.budget.charge(usage)
        if data.get("stop_reason") == "refusal":
            raise LLMError("The model declined this request. Check that it has no real people or copyrighted characters.")
        unreadable = LLMError("The model's answer was cut off or unreadable. Try a smaller request.")
        if data.get("stop_reason") == "max_tokens":
            raise unreadable
        try:
            parsed = raw.parse().parsed_output
        except ValueError:
            raise unreadable from None  # never chain: the parse error's message contains the generated text
        if parsed is None:
            raise unreadable
        return parsed, usage


def _nonempty_strings(node):
    """Every string must have at least one character. Small models under grammar decoding leave required fields
    blank: Llama 3.2 3B gave "" for 18 of 19 evidence quotes (eval/OPEN_MODEL_RUNS.md, run 6). Ollama only: the
    Claude SDK would validate the same rule client-side and fail the whole call on one blank field."""
    if isinstance(node, dict):
        node = {k: _nonempty_strings(v) for k, v in node.items()}
        if node.get("type") == "string" and "minLength" not in node and "enum" not in node:
            node["minLength"] = 1
    elif isinstance(node, list):
        node = [_nonempty_strings(v) for v in node]
    return node


class OllamaProvider:
    """Optional small open model through a local Ollama server, for the cross-family check (section 5.3).

    Model names look like "ollama:qwen3:8b". OLLAMA_HOST defaults to http://localhost:11434.
    OLLAMA_NUM_CTX (default 16384) must hold prompt + answer: Ollama's own default is small and truncates silently.
    """

    def __init__(self, host: str | None = None):
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")

    def complete(self, *, model, system, prompt, schema, context=None, max_tokens=16000):
        name = model.removeprefix("ollama:")
        body = json.dumps({
            "model": name,
            "stream": False,
            "format": _nonempty_strings(schema.model_json_schema()),
            "options": {"num_predict": max_tokens, "num_ctx": int(os.environ.get("OLLAMA_NUM_CTX", "16384"))},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(f"{self.host}/api/chat", data=body, headers={"Content-Type": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:  # small models on CPU are slow
                data = json.loads(r.read())
        except OSError as e:
            raise LLMError(f"Could not reach Ollama at {self.host}.") from e
        try:
            out = schema.model_validate_json(data["message"]["content"])
        except (KeyError, ValueError) as e:
            raise LLMError("The open model returned output that doesn't match the schema.") from e
        return out, Usage(model=model, input_tokens=data.get("prompt_eval_count", 0),
                          output_tokens=data.get("eval_count", 0), seconds=time.monotonic() - t0)


class RoutingProvider:
    """Sends "ollama:*" models to Ollama and everything else to Claude."""

    def __init__(self, anthropic: Provider | None = None, ollama: Provider | None = None):
        self._anthropic, self._ollama = anthropic, ollama

    def complete(self, *, model, **kw):
        if model.startswith("ollama:"):
            self._ollama = self._ollama or OllamaProvider()
            return self._ollama.complete(model=model, **kw)
        self._anthropic = self._anthropic or AnthropicProvider(budget=BudgetGuard())
        return self._anthropic.complete(model=model, **kw)
