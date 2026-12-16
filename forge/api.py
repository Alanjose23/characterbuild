"""HTTP API under /forge/api, plus the built frontend at /forge.

Stateless by design: nothing a writer sends is stored, cached or logged (Story Lens privacy rules).
Run: `uv run uvicorn forge.api:app` (FORGE_FAKE=1 for the offline fake provider).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core import library, taxonomy
from core.llm import ANALYZER_MODEL, GENERATOR_MODEL, AnthropicProvider, BudgetExceeded, BudgetGuard, LLMError, RoutingProvider
from forge import pipeline
from forge.export import to_markdown
from forge.models import Beat, CastMember, Cost, FidelityReport, OriginalityReport, Outline, Spec
from forge.originality import check_originality

FAKE = os.environ.get("FORGE_FAKE") == "1"
OPEN_MODEL = os.environ.get("FORGE_OPEN_MODEL")  # e.g. "ollama:qwen3:8b"; enables the optional open-model check

if FAKE:
    from forge.fakes import fake_provider
    provider = fake_provider()
else:
    provider = RoutingProvider(anthropic=AnthropicProvider(budget=BudgetGuard()))

app = FastAPI(title="Archetype Forge", docs_url="/forge/api/docs", openapi_url="/forge/api/openapi.json")


MAX_BODY = 512_000  # a full 20-beat outline with sheets and reports is well under 100 kB


@app.middleware("http")
async def no_store(request: Request, call_next):
    # shortcut: trusts Content-Length; a chunked body without it is still bounded by the model field limits
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "That request is too large."}, status_code=413)
    try:
        response = await call_next(request)
    except Exception as e:  # noqa: BLE001
        # An exception's text can quote what the writer typed or what the model wrote, and uncaught ones reach
        # uvicorn's error log with a traceback. Only the type name is logged; nothing the writer typed is.
        logging.getLogger("forge").error("unhandled %s on %s", type(e).__name__, request.url.path)
        response = JSONResponse({"detail": "Something went wrong on the server. Nothing you typed was kept."},
                                status_code=500)
    if request.url.path.startswith("/forge/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(BudgetExceeded)
async def _budget(_, e: BudgetExceeded):
    return JSONResponse({"detail": str(e)}, status_code=429)


@app.exception_handler(LLMError)
async def _llm(_, e: LLMError):
    return JSONResponse({"detail": str(e)}, status_code=502)


class SpecIn(BaseModel):
    spec: Spec


class ExpandOut(BaseModel):
    cast: list[CastMember]
    cost: Cost


class OutlineIn(BaseModel):
    outline: Outline


class CheckIn(OutlineIn):
    analyzer_model: str | None = None  # must be ANALYZER_MODEL or the configured open model


class ReviseIn(OutlineIn):
    report: FidelityReport


class ReviseOut(BaseModel):
    outline: Outline
    report: FidelityReport
    rounds: list[dict]


class BeatIn(OutlineIn):
    n: int
    note: str = Field(default="", max_length=500)


class ExportIn(OutlineIn):
    fidelity: FidelityReport | None = None
    originality: OriginalityReport | None = None


def _m(model: str) -> str:
    """In fake mode, outlines and exports must not claim a real model wrote or read them."""
    return f"fake:{model}" if FAKE else model


@app.get("/forge/api/health")
def health():
    return {"provider": "fake" if FAKE else "anthropic", "generator_model": _m(GENERATOR_MODEL),
            "analyzer_model": _m(ANALYZER_MODEL), "open_model": OPEN_MODEL}


@app.get("/forge/api/taxonomy")
def get_taxonomy():
    return taxonomy.as_dict()


@app.get("/forge/api/inspiration")
def inspiration(q: str = Query("", max_length=100), kind: str | None = Query(None, pattern="^(motif|tale_type)$")):
    return library.search(q, kind=kind, limit=25)


@app.post("/forge/api/expand", response_model=ExpandOut)
def expand(body: SpecIn):
    cast, cost = pipeline.expand_cast(body.spec, provider, _m(GENERATOR_MODEL))
    return ExpandOut(cast=cast, cost=cost)


@app.post("/forge/api/outline", response_model=Outline)
def outline(body: SpecIn):
    return pipeline.draft_outline(body.spec, provider, _m(GENERATOR_MODEL))


@app.post("/forge/api/check", response_model=FidelityReport)
def check(body: CheckIn):
    model = body.analyzer_model or ANALYZER_MODEL
    if model not in {ANALYZER_MODEL, _m(ANALYZER_MODEL), OPEN_MODEL}:
        raise HTTPException(422, "Unknown analyzer model.")
    return pipeline.check(body.outline, provider, model if model == OPEN_MODEL else _m(ANALYZER_MODEL))


@app.post("/forge/api/revise", response_model=ReviseOut)
def revise(body: ReviseIn):
    o, r, rounds = pipeline.revise(body.outline, body.report, provider, _m(GENERATOR_MODEL), _m(ANALYZER_MODEL))
    return ReviseOut(outline=o, report=r, rounds=rounds)


@app.post("/forge/api/beat", response_model=Beat)
def beat(body: BeatIn):
    try:
        return pipeline.regenerate_beat(body.outline, body.n, provider, note=body.note, model=_m(GENERATOR_MODEL))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/forge/api/originality", response_model=OriginalityReport)
def originality(body: OutlineIn):
    return check_originality(body.outline)


@app.post("/forge/api/export/markdown", response_class=PlainTextResponse)
def export_markdown(body: ExportIn):
    return PlainTextResponse(to_markdown(body.outline, body.fidelity, body.originality), media_type="text/markdown")


DIST = Path(__file__).parent / "web" / "dist"
if DIST.exists():
    app.mount("/forge", StaticFiles(directory=DIST, html=True), name="web")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/forge/")
