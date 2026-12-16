import json
import re
from pathlib import Path

import pytest

import core.library as library
from scripts.calibrate_originality import pick_threshold

BUILT = Path(library.__file__).parent / "data" / "library.json"
SRC = {"title": "Ashey Pelt", "culture": "Ireland", "collector": "Kennedy", "data_source": "Ashliman's Folktexts"}
SRC2 = {"title": "Rashin-Coatie", "culture": "Scotland", "collector": "", "data_source": "Ashliman's Folktexts"}
TINY = {
    "meta": {},
    "tale_types": [
        {"id": "510A", "name": "Cinderella", "chapter": "Tales of Magic", "motifs": ["B211.3", "N711.4"], "sources": [SRC]},
        {"id": "333", "name": "Little Red Riding Hood", "chapter": "Tales of Magic", "motifs": ["B211.3"], "sources": [SRC, SRC2]},
    ],
    "motifs": [
        {"id": "B211.3", "name": "Speaking Bird", "chapter": "Animals"},
        {"id": "N711.4", "name": "Prince Sees Maiden At Church", "chapter": "Chance and Fate"},
    ],
}


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    p = tmp_path / "library.json"
    p.write_text(json.dumps(TINY), encoding="utf-8")
    monkeypatch.setattr(library, "_PATH", p)
    return p


def test_entry_shapes(tiny):
    for e in library.search():
        assert set(e) == {"kind", "id", "name", "sources"}
        for s in e["sources"]:
            assert set(s) == {"title", "culture", "collector", "data_source"}


def test_search(tiny):
    assert [e["id"] for e in library.search("CINDER")] == ["510A"]
    assert [e["id"] for e in library.search("b211")] == ["B211.3"]
    assert [e["kind"] for e in library.search("", kind="motif")] == ["motif", "motif"]
    assert len(library.search(limit=3)) == 3
    assert library.search("riding", kind="motif") == []
    assert library.search(kind="nonsense") == []


def test_get_and_resolve(tiny):
    t = library.get("tale_type", "510A")
    assert t == {"kind": "tale_type", "id": "510A", "name": "Cinderella", "sources": [SRC]}
    assert library.resolve("tale_type:510A") == t
    assert library.resolve("motif:N711.4")["name"] == "Prince Sees Maiden At Church"
    assert library.get("motif", "nope") is None
    assert library.resolve("B211.3") is None
    assert library.resolve("ghost:510A") is None


def test_motif_sources_come_from_tale_types_deduped(tiny):
    assert library.get("motif", "B211.3")["sources"] == [SRC, SRC2]
    assert library.get("motif", "N711.4")["sources"] == [SRC]


def test_returns_copies(tiny):
    library.get("tale_type", "510A")["sources"].clear()
    library.search("cinder")[0]["name"] = "changed"
    assert library.get("tale_type", "510A") == {"kind": "tale_type", "id": "510A", "name": "Cinderella", "sources": [SRC]}


def test_missing_file_is_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "_PATH", tmp_path / "absent.json")
    assert library.search() == []
    assert library.get("motif", "B211.3") is None
    assert library.resolve("tale_type:510A") is None


@pytest.mark.skipif(not BUILT.is_file(), reason="library.json not built")
def test_built_library_has_no_sacred_material():
    lib = json.loads(BUILT.read_text(encoding="utf-8"))
    assert lib["tale_types"] and lib["motifs"]
    assert lib["meta"]["license"] == "CC BY-SA 4.0" and lib["meta"]["exclusions"]
    for m in lib["motifs"]:
        assert not m["id"].startswith(("A", "V")), m
        assert m["chapter"] not in ("Myths", "Religion"), m
    motif_ids = {m["id"] for m in lib["motifs"]}
    for t in lib["tale_types"]:
        assert t["chapter"] != "Religious Tales", t["id"]
        assert not 750 <= int(re.match(r"\d+", t["id"]).group()) <= 849, t["id"]
        assert set(t["motifs"]) <= motif_ids, t["id"]
        assert 1 <= len(t["sources"]) <= 10
        assert "text" not in t and all("text" not in s for s in t["sources"])


def test_pick_threshold_separable():
    scored = [(0.9, True), (0.8, True), (0.4, False), (0.3, False)]
    # the cut is at 0.8; the threshold sits halfway into the gap down to 0.4
    assert pick_threshold(scored) == {"threshold": pytest.approx(0.6), "precision": 1.0, "recall": 1.0, "f1": 1.0}


def test_pick_threshold_overlap_and_ties():
    # 0.6 (P 0.5, R 1) and 0.9 (P 1, R 0.5) both give F1 = 2/3; the tie goes to the higher threshold.
    scored = [(0.9, True), (0.8, False), (0.7, False), (0.6, True)]
    best = pick_threshold(scored)
    assert best["threshold"] == pytest.approx(0.85)  # halfway down to the 0.8 original: still unflagged
    assert best["precision"] == 1.0 and best["recall"] == 0.5 and best["f1"] == pytest.approx(2 / 3)
    with pytest.raises(ValueError):
        pick_threshold([])


def test_plot_section_cut():
    from scripts.fetch_reference_summaries import plot_section, trim

    extract = "Intro.\n\n== Plot ==\nA hero leaves.\n\n=== Part two ===\nShe returns.\n== Cast ==\nNobody."
    assert plot_section(extract) == "A hero leaves.\n\nShe returns."
    assert plot_section("== Reception ==\nGood.") == ""
    nested = "== Narrative ==\n=== Characters ===\nBilbo.\n=== Plot ===\nA quest.\n== Themes ==\nGreed."
    assert plot_section(nested) == "A quest."
    assert trim("One. Two. Three.", 10) == "One. Two."


def test_library_has_no_stereotyping_or_sacred_sources():
    """D-025: the shipped data must pass the build script's own filters (rebuild with scripts/build_library.py)."""
    from scripts.build_library import RELIGIOUS_RE, STEREOTYPE_RE
    import json
    lib = json.loads((Path(__file__).parent.parent / "core/library/data/library.json").read_text(encoding="utf-8"))
    names = [t["name"] for t in lib["tale_types"]] + [m["name"] for m in lib["motifs"]]
    titles = [s["title"] for t in lib["tale_types"] for s in t["sources"]]
    canon = [" ".join((s["title"], s["culture"], s["collector"])) for t in lib["tale_types"] for s in t["sources"]]
    assert not [x for x in names + titles if STEREOTYPE_RE.search(x)]
    assert not [x for x in names + canon if RELIGIOUS_RE.search(x)]
