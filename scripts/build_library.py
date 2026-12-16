"""Build core/library/data/library.json from the Trilogy dataset (CC BY-SA 4.0).

Source: https://github.com/j-hagedorn/trilogy (aft.csv, atu_df.csv, tmi.csv, atu_seq.csv).
The CSVs are untrusted data: they are only parsed with the csv module, never executed.
Tale texts are never stored: we keep names, motif ids and attribution only (no plots are copied).

What goes in:
  tale_types  ATU types with at least one tale in aft.csv, minus the exclusions below.
              motifs = motif ids from atu_seq.csv (variant order, then motif order), deduped,
              limited to motifs that survive the exclusions. sources = up to 10 aft.csv tales
              (distinct cultures first): title, culture (provenance), collector (source, trimmed), data_source.
  motifs      TMI motifs referenced by an included tale type and present in tmi.csv, minus exclusions.

Sacred exclusions (spec sections 3 and 8: never present sacred narratives as material to borrow):
  1. TMI chapter A (Myths: creators, gods, cosmology) and chapter V (Religion) are dropped.
  2. ATU 750-849 (ATU's "Religious Tales" chapter: God rewards and punishes, The truth comes to light,
     Heaven, The Devil, Other religious tales) is dropped by tale-type number. atu_df.csv labels
     750-1199 all as "Religious Tales" (a parsing error: 850-999 are Realistic Tales and
     1000-1199 Tales of the Stupid Ogre in ATU), so matching that string exactly would wrongly
     drop ~370 secular types. So `chapter` is taken from ATU_CHAPTERS by number, not from the CSV.
  3. Any tale-type name, motif name or source-tale title matching RELIGIOUS_WORDS (whole words,
     case-insensitive) is dropped (for a source title: just that source).
     Deliberately NOT in the list: Devil, Satan, priest, church, clergy, Death. In ATU/TMI the Devil
     is mostly a folk ogre or dupe in comic tales (ATU 1000-1199, TMI G303) and clergy jokes
     (ATU 1725-1849) are secular anecdotes; dropping them would gut ordinary folktales, while the
     Devil's religious legends (ATU 810-826) are already gone by rule 2.

Usage:
  uv run python scripts/build_library.py                     # downloads into a fresh temp dir
  uv run python scripts/build_library.py --raw-dir DIR       # uses already-downloaded CSVs
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

BASE = "https://raw.githubusercontent.com/j-hagedorn/trilogy/master/data/"
FILES = ("aft", "atu_df", "tmi", "atu_seq")
OUT = Path(__file__).resolve().parent.parent / "core" / "library" / "data" / "library.json"
UA = "ArchetypeForge/0.1 (educational research tool)"

EXCLUDED_TMI_CHAPTERS = {"A": "Myths", "V": "Religion"}
RELIGIOUS_ATU_RANGE = (750, 849)
# ATU chapters by number (Uther 2004). atu_df.csv's chapter column is unreliable (see rule 2).
ATU_CHAPTERS = [
    (299, "Animal Tales"), (749, "Tales of Magic"), (849, "Religious Tales"), (999, "Realistic Tales (Novelle)"),
    (1199, "Tales of the Stupid Ogre (Giant, Devil)"), (1999, "Anecdotes and Jokes"), (2399, "Formula Tales"),
]
RELIGIOUS_WORDS = [
    "God", "Gods", "Goddess", "Goddesses", "deity", "deities", "divine", "Christ", "Jesus", "Saint", "Saints",
    "St.", "Virgin Mary", "Madonna", "Our Lady", "apostle", "apostles", "Allah", "prophet", "prophets",
    "Muhammad", "Mohammed", "Buddha", "Bodhisattva", "Moses", "Solomon", "Noah", "Adam", "Abraham",
    "Sabbath", "Heaven", "Hell", "angel", "angels", "Bible", "Biblical", "holy",
    "Christianity", "Judaism", "Islam", "Mohammedanism", "Hinduism", "Buddhism",
    # added after the spec audit (D-025): "Our Lord" legends and Buddhist canonical Jataka tales got through
    "Our Lord", "the Lord", "Jataka", "Jatakas", "Jesus Christ", "Bodhisatta", "Brahma", "Vishnu", "Shiva",
]
# Tales that make an ethnic or religious group the butt of the story ("The Jew in the Thorns", "The Heathen and
# the Jew") stereotype a culture, which the spec rules out. Whole words, case-insensitive. (D-025)
STEREOTYPE_WORDS = [
    "Jew", "Jews", "Jewess", "Jewish", "Heathen", "Heathens", "Gypsy", "Gypsies", "Gipsy", "Gipsies",
    "Negro", "Negroes", "Nigger", "Niggers", "Savage", "Savages", "Hottentot", "Hottentots", "Chinaman",
    "Redskin", "Redskins", "Squaw", "Turk", "Turks", "Infidel", "Infidels", "Pagan", "Pagans",
]
# \b fails after the dot in "St.", so the right edge is "not followed by a word character".
RELIGIOUS_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in RELIGIOUS_WORDS) + r")(?!\w)", re.IGNORECASE)
STEREOTYPE_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in STEREOTYPE_WORDS) + r")(?!\w)", re.IGNORECASE)
MAX_SOURCES = 10


def clean(s: str | None, cap: int = 200) -> str:
    """Fix double-encoded UTF-8 ("HausmÃ¤rchen"), drop replacement chars, collapse spaces, cap length."""
    s = (s or "").strip()
    if s in ("NA", "NULL"):
        return ""
    if any(m in s for m in ("\u00c3", "\u00c2", "\u00e2\u20ac", "\u00ef\u00bf\u00bd")):  # mojibake markers: Ã Â â€ ï¿½
        for enc in ("latin-1", "cp1252"):
            try:
                s = s.encode(enc).decode("utf-8")
                break
            except UnicodeError:
                pass
    s = re.sub(r"\s+", " ", s.replace("\u00ef\u00bf\u00bd", "").replace("\ufffd", "")).strip()
    return s if len(s) <= cap else s[: cap - 1].rsplit(" ", 1)[0] + "…"


def atu_number(atu_id: str) -> int | None:
    m = re.match(r"\d+", atu_id)
    return int(m.group()) if m else None


def rows(raw: Path, name: str):
    with open(raw / f"{name}.csv", encoding="utf-8", errors="replace", newline="") as f:
        yield from csv.DictReader(f)


def download(dest: Path) -> None:
    for name in FILES:
        req = urllib.request.Request(BASE + f"{name}.csv", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r, open(dest / f"{name}.csv", "wb") as f:
            f.write(r.read())
        print(f"downloaded {name}.csv")


def build(raw: Path) -> dict:
    csv.field_size_limit(1 << 30)  # aft.csv has whole tale texts in one field
    dropped = defaultdict(set)  # rule -> ids dropped by it

    tmi = {r["id"].strip(): r for r in rows(raw, "tmi")}
    tales = defaultdict(list)
    for r in rows(raw, "aft"):
        tales[r["atu_id"].strip()].append(r)
    seq = defaultdict(list)
    for r in rows(raw, "atu_seq"):
        try:
            key = (int(r["tale_variant"]), int(r["motif_order"]))
        except ValueError:
            key = (1 << 30, 1 << 30)
        seq[r["atu_id"].strip()].append((key, r["motif"].strip()))

    def motif_ok(mid: str) -> bool:
        r = tmi.get(mid)
        if r is None:
            dropped["motif_not_in_tmi"].add(mid)
        elif r["chapter_id"] in EXCLUDED_TMI_CHAPTERS or mid[:1] in EXCLUDED_TMI_CHAPTERS:
            dropped[f"motif_tmi_chapter_{mid[:1]}"].add(mid)
        elif RELIGIOUS_RE.search(clean(r["motif_name"])):
            dropped["motif_religious_name"].add(mid)
        elif STEREOTYPE_RE.search(clean(r["motif_name"])):
            dropped["motif_stereotype_name"].add(mid)
        else:
            return True
        return False

    tale_types, used = [], set()
    for r in rows(raw, "atu_df"):
        tid = r["atu_id"].strip()
        if tid not in tales:
            continue
        n, name = atu_number(tid), clean(r["tale_name"])
        if n is not None and RELIGIOUS_ATU_RANGE[0] <= n <= RELIGIOUS_ATU_RANGE[1]:
            dropped["atu_religious_range"].add(tid)
            continue
        if RELIGIOUS_RE.search(name):
            dropped["atu_religious_name"].add(tid)
            continue
        if STEREOTYPE_RE.search(name):
            dropped["atu_stereotype_name"].add(tid)
            continue
        chapter = next((c for top, c in ATU_CHAPTERS if n is not None and n <= top), clean(r["chapter"]))
        motifs = list(dict.fromkeys(mid for _, mid in sorted(seq.get(tid, [])) if motif_ok(mid)))
        candidates, seen = [], set()
        for t in tales[tid]:
            s = {
                "title": clean(t["tale_title"]),
                "culture": clean(t["provenance"]),
                "collector": clean(t["source"]),
                "data_source": clean(t["data_source"]),
            }
            if RELIGIOUS_RE.search(" ".join((s["title"], s["culture"], s["collector"]))):  # canon named anywhere
                dropped["source_religious_title"].add(f"{tid}: {s['title']}")
            elif STEREOTYPE_RE.search(s["title"]):
                dropped["source_stereotype_title"].add(f"{tid}: {s['title']}")
            elif (s["title"], s["culture"]) not in seen:
                seen.add((s["title"], s["culture"]))
                candidates.append(s)
        sources, cultures = [], set()
        for s in candidates:  # first pass: one tale per culture, so the 10 show the type's spread
            if s["culture"] not in cultures and len(sources) < MAX_SOURCES:
                cultures.add(s["culture"])
                sources.append(s)
        sources += [s for s in candidates if s not in sources][: MAX_SOURCES - len(sources)]
        if not sources:
            dropped["atu_no_sources_left"].add(tid)
            continue
        used.update(motifs)
        tale_types.append({"id": tid, "name": name, "chapter": chapter, "motifs": motifs, "sources": sources})

    motifs = [{"id": m, "name": clean(tmi[m]["motif_name"]), "chapter": clean(tmi[m]["chapter_name"])} for m in sorted(used)]
    return {
        "meta": {
            "source": "Trilogy dataset, https://github.com/j-hagedorn/trilogy",
            "license": "CC BY-SA 4.0",
            "built": date.today().isoformat(),
            "counts": {"tale_types": len(tale_types), "motifs": len(motifs), "dropped": {k: len(v) for k, v in sorted(dropped.items())}},
            "exclusions": [
                {"rule": "tmi_chapters", "detail": "TMI chapters dropped: A (Myths) and V (Religion)", "chapters": EXCLUDED_TMI_CHAPTERS},
                {"rule": "atu_religious_range", "detail": "ATU 750-849 (ATU's Religious Tales chapter) dropped by number; atu_df.csv labels 750-1199 'Religious Tales', so 850-1199 are kept and every type's chapter is set from its ATU number", "range": list(RELIGIOUS_ATU_RANGE)},
                {"rule": "religious_words", "detail": "tale types, motifs and source tales whose name contains one of these whole words (case-insensitive) are dropped; for source tales the title, culture and collector are all checked", "words": RELIGIOUS_WORDS},
                {"rule": "stereotype_words", "detail": "tale types, motifs and source-tale titles that name an ethnic or religious group as a stock figure are dropped (whole words, case-insensitive)", "words": STEREOTYPE_WORDS},
                {"rule": "not_excluded", "detail": "Devil, Satan, priests, churches, clergy and Death are kept: in folktales the Devil is mostly a dupe or ogre (ATU 1000-1199, TMI G303) and clergy jokes (ATU 1725-1849) are secular anecdotes; the Devil's religious legends (ATU 810-826) are already dropped by number"},
                {"rule": "no_texts", "detail": "tale texts are never stored, only names, motif ids and attribution"},
            ],
        },
        "tale_types": tale_types,
        "motifs": motifs,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw-dir", type=Path, help="directory holding aft.csv, atu_df.csv, tmi.csv, atu_seq.csv")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    if args.raw_dir is None:
        with tempfile.TemporaryDirectory(prefix="trilogy_raw_") as tmp:  # fresh empty dir for untrusted downloads
            download(Path(tmp))
            lib = build(Path(tmp))
    else:
        missing = [n for n in FILES if not (args.raw_dir / f"{n}.csv").is_file()]
        if missing:
            print(f"missing in {args.raw_dir}: {', '.join(m + '.csv' for m in missing)}", file=sys.stderr)
            return 1
        lib = build(args.raw_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(lib, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    c = lib["meta"]["counts"]
    print(f"tale_types={c['tale_types']} motifs={c['motifs']} dropped={c['dropped']}")
    print(f"wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
