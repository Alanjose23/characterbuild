"""locate_quote: STAND-IN for the Story Lens helper. Finds a quote's exact words, in order, in a text.

Case, spacing and punctuation may differ (models swap curly quotes and drop commas); the words may not.
"""
import re


def locate_quote(text: str, quote: str) -> tuple[int, int] | None:
    """Return (start, end) character offsets of `quote` in `text`, or None if it isn't there."""
    words = re.findall(r"\w+", quote)
    if not words:
        return None
    pattern = r"\b" + r"\W+".join(re.escape(w) for w in words) + r"\b"
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return (m.start(), m.end()) if m else None
