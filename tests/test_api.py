import importlib
import json

import pytest
from fastapi.testclient import TestClient

from forge import originality
from forge.export import to_markdown
from forge.fakes import fake_provider
from forge import pipeline


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FORGE_FAKE", "1")
    import forge.api
    return TestClient(importlib.reload(forge.api).app)


def test_end_to_end_over_http(client, spec):
    assert client.get("/forge/api/health").json()["provider"] == "fake"
    tax = client.get("/forge/api/taxonomy").json()
    assert {a["id"] for a in tax["archetypes"]} >= {"hero", "shadow"}

    body = {"spec": json.loads(spec.model_dump_json())}
    r = client.post("/forge/api/expand", json=body)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body["spec"]["cast"] = r.json()["cast"]
    outline = client.post("/forge/api/outline", json=body).json()
    report = client.post("/forge/api/check", json={"outline": outline}).json()
    assert report["reaction_fidelity"] == 0.75
    rev = client.post("/forge/api/revise", json={"outline": outline, "report": report}).json()
    assert rev["report"]["fidelity_score"] == 1.0
    beat = client.post("/forge/api/beat", json={"outline": outline, "n": 3}).json()
    assert beat["n"] == 3
    orig = client.post("/forge/api/originality", json={"outline": rev["outline"]}).json()
    assert "flagged" in orig
    md = client.post("/forge/api/export/markdown", json={"outline": rev["outline"], "fidelity": rev["report"],
                                                         "originality": orig})
    assert md.headers["content-type"].startswith("text/markdown") and md.text.startswith("# ")


def test_api_rejects_bad_input(client, spec):
    bad = json.loads(spec.model_dump_json())
    bad["cast"][0]["archetype"] = "dragon"
    assert client.post("/forge/api/expand", json={"spec": bad}).status_code == 422
    outline = json.loads(pipeline.generate(spec, fake_provider()).model_dump_json())
    assert client.post("/forge/api/check", json={"outline": outline, "analyzer_model": "gpt-x"}).status_code == 422
    assert client.post("/forge/api/beat", json={"outline": outline, "n": 99}).status_code == 422


def test_name_collision_and_similarity(spec, monkeypatch):
    monkeypatch.setattr(originality, "famous_names", lambda: {"ira vell": "Ira Vell"})
    report = originality.check_originality(pipeline.generate(spec, fake_provider()))
    assert [c.character_id for c in report.name_collisions] == ["h"] and report.flagged
    assert report.explanations


def test_tfidf_similarity_ranks_identical_text_first():
    a, b = originality._weigh(originality.Counter(originality._tokens("a boy finds a magic ring and a dark lord")), {}), \
        originality._weigh(originality.Counter(originality._tokens("cooking pasta in a small kitchen")), {})
    assert originality.cosine(a, a) == pytest.approx(1.0)
    assert originality.cosine(a, b) == 0.0


def test_markdown_lists_cast_beats_and_limits(spec):
    md = to_markdown(pipeline.generate(spec, fake_provider()))
    assert "## Cast" in md and "Oren Dask" in md and "## Beats" in md and "lens to" in md


def test_oversized_request_is_refused(client):
    r = client.post("/forge/api/originality", content=b"x" * 600_000, headers={"content-type": "application/json"})
    assert r.status_code == 413



def test_unhandled_errors_never_echo_or_log_writer_text(monkeypatch, caplog, client, spec):
    def boom(*a, **k):
        raise RuntimeError("SECRET-WRITER-TEXT")
    monkeypatch.setattr(pipeline, "draft_outline", boom)
    with caplog.at_level("DEBUG"):
        r = client.post("/forge/api/outline", json={"spec": spec.model_dump(mode="json")})
    assert r.status_code == 500 and "SECRET" not in r.text
    assert "SECRET" not in caplog.text and "RuntimeError" in caplog.text


def test_overlong_model_output_is_a_model_error_not_a_crash(spec):
    from core.llm import FakeProvider
    from forge.fakes import fake_draft, fake_provider
    from forge.pipeline import DraftOut
    p = FakeProvider({**fake_provider().fakers,
                      DraftOut: lambda ctx: fake_draft(ctx).model_copy(update={"title": "SECRET " * 100})})
    from core.llm import LLMError
    with pytest.raises(LLMError) as e:
        pipeline.draft_outline(spec, p)
    assert "SECRET" not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__



def test_fake_mode_never_claims_a_real_model(client, spec):
    o = client.post("/forge/api/outline", json={"spec": spec.model_dump(mode="json")}).json()
    r = client.post("/forge/api/check", json={"outline": o}).json()
    md = client.post("/forge/api/export/markdown", json={"outline": o, "fidelity": r}).text
    assert o["model"].startswith("fake:") and r["analyzer_model"].startswith("fake:")
    assert "fake:claude" in md
