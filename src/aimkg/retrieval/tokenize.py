import re

TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens. No stemming or stopwords: keep the baseline transparent and reproducible."""
    return TOKEN.findall(text.lower())
