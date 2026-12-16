"""Fetch the Plot section of each work in forge/data/reference_titles.txt from English Wikipedia.

Writes forge/data/reference_summaries.json: {meta: {source, license, retrieved}, works: [{title, url, summary}]}.
Uses the MediaWiki API (prop=extracts, explaintext) and keeps only the first section (any level, with its
subsections) named one of SECTION_NAMES, trimmed to MAX_CHARS. Sequential requests, DELAY seconds apart,
with retries on 429 and 5xx honouring Retry-After. Wikipedia text is CC BY-SA 4.0.
DELAY is 7 s, not 1 s: Wikimedia gives a User-Agent without contact details (we send none on purpose)
the "unidentified" limit of 10 requests/minute, and 1 s pacing gets 429s from the third request on.

Usage: uv run python scripts/fetch_reference_summaries.py
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "forge" / "data"
TITLES = DATA / "reference_titles.txt"
OUT = DATA / "reference_summaries.json"
API = "https://en.wikipedia.org/w/api.php"
UA = "ArchetypeForge/0.1 (educational research tool)"
DELAY = 7.0
MAX_CHARS = 6000
SECTION_NAMES = {"plot", "plot summary", "synopsis", "summary", "plot overview", "story", "contents"}
HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$")


def api_get(params: dict, tries: int = 5) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or attempt == tries - 1:
                raise
            wait = float(e.headers.get("Retry-After") or 0) or 2 ** (attempt + 1)
            print(f"  HTTP {e.code}, retrying in {wait:.0f}s", file=sys.stderr)
            time.sleep(min(wait, 60))
    raise RuntimeError("unreachable")


def plot_section(extract: str) -> str:
    """Text of the first plot-like section (its subsections included, their headings dropped)."""
    out, inside = [], 0  # inside = heading level of the section being kept, 0 = not in it yet
    for line in extract.splitlines():
        m = HEADING.match(line.strip())
        if m:
            level, name = len(m.group(1)), m.group(2).lower()
            if inside and level <= inside:
                break
            if not inside and name in SECTION_NAMES:
                inside = level
            continue
        if inside:
            out.append(line.strip())
    return re.sub(r"\n{2,}", "\n\n", "\n".join(out)).strip()


def trim(text: str, cap: int = MAX_CHARS) -> str:
    if len(text) <= cap:
        return text
    cut = text[:cap]
    end = max(cut.rfind(". "), cut.rfind(".\n"))
    return cut[: end + 1] if end > cap // 2 else cut.rsplit(" ", 1)[0]


def fetch(title: str) -> dict:
    data = api_get({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": title})
    page = data["query"]["pages"][0]
    if page.get("missing") or "extract" not in page:
        raise LookupError("no such article")
    summary = trim(plot_section(page["extract"]))
    if not summary:
        raise LookupError(f"no section named one of {sorted(SECTION_NAMES)}")
    real = page["title"]
    return {"title": real, "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(real.replace(" ", "_")), "summary": summary}


def main() -> int:
    titles = [t.strip() for t in TITLES.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]
    works, failed = [], []
    for i, title in enumerate(titles):
        if i:
            time.sleep(DELAY)
        try:
            w = fetch(title)
            works.append(w)
            print(f"ok   {title} ({len(w['summary'])} chars)")
        except Exception as e:  # one bad title must not lose the rest
            failed.append(title)
            print(f"FAIL {title}: {e}", file=sys.stderr)
    OUT.write_text(json.dumps({
        "meta": {"source": "English Wikipedia", "license": "CC BY-SA 4.0", "retrieved": date.today().isoformat()},
        "works": works,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"fetched {len(works)}/{len(titles)}; failed: {failed or 'none'}; wrote {OUT}")
    return 0 if works else 1


if __name__ == "__main__":
    sys.exit(main())
