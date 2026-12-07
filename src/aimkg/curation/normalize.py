import difflib
import hashlib
import json
import re
import unicodedata

from ..inventory import normalize as normalize_label

_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})


_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")


def slug(label: str) -> str:
    text = unicodedata.normalize("NFKD", label.translate(_DASHES)).encode("ascii", "ignore").decode()
    text = text.replace("@", "-at-")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def sha(text: str, n: int = 64) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def canonical_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_QUOTES)).strip().lower()


def quote_supported(quote: str | None, source_text: str, min_len: int = 12) -> bool:
    """A citation is supported only if its quote appears verbatim (modulo whitespace/quote style) in the source."""
    if not quote or len(quote.strip()) < min_len:
        return False
    return canonical_text(quote).strip(" .\"'") in canonical_text(source_text)


def parse_json(text: str):
    """Parse the first JSON object/array in an LLM response (tolerates ```json fences and prose around it)."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    start = min((i for i in (candidate.find("{"), candidate.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise ValueError("no JSON object in response")
    obj, _ = json.JSONDecoder().raw_decode(candidate[start:])
    return obj


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize_label(a), normalize_label(b)).ratio()


__all__ = ["canonical_text", "normalize_label", "parse_json", "quote_supported", "sha", "similar", "slug"]
