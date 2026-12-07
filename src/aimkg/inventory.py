"""Inventory manifest: every term in spec section 6, mapped to a canonical entity id or a disposition."""

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .paths import INVENTORY_DIR, SPEC_FILE

MANIFEST = INVENTORY_DIR / "inventory.csv"
DISPOSITIONS = INVENTORY_DIR / "dispositions.yaml"
COLUMNS = ["section", "term", "canonical_id", "disposition", "note"]


@dataclass
class InventoryItem:
    section: str
    term: str
    canonical_id: str = ""
    disposition: str = "pending"
    note: str = ""

    @property
    def key(self) -> str:
        return f"{self.section}::{self.term}"


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9@]+", "", text.lower())


def parse_spec(spec: Path = SPEC_FILE) -> list[InventoryItem]:
    text = spec.read_text(encoding="utf-8")
    body = text.split("## 6. Full expansion inventory", 1)[1].split("\n## ", 1)[0]
    items = []
    for line in body.splitlines():
        m = re.match(r"^- ([^:]+): (.+)$", line.strip())
        if not m:
            continue
        section = m.group(1).strip()
        for term in re.split(r"[;,]\s*", m.group(2).rstrip(".")):
            term = term.strip()
            if term:
                items.append(InventoryItem(section, term))
    return items


def label_index(entities: dict[str, dict]) -> dict[str, str]:
    index = {}
    for entity_id, card in entities.items():
        for name in [entity_id, card.get("label", ""), *(card.get("aliases") or [])]:
            if name:
                index.setdefault(normalize(name), entity_id)
    return index


def build(entities: dict[str, dict], spec: Path = SPEC_FILE) -> list[InventoryItem]:
    overrides = (yaml.safe_load(DISPOSITIONS.read_text(encoding="utf-8")) or {}) if DISPOSITIONS.exists() else {}
    index = label_index(entities)
    items = parse_spec(spec)
    for item in items:
        override = overrides.get(item.key)
        if override:
            item.canonical_id = override.get("canonical_id", "")
            item.disposition = override.get("disposition", "mapped" if item.canonical_id else "excluded")
            item.note = override.get("note", "")
        elif normalize(item.term) in index:
            item.canonical_id = index[normalize(item.term)]
            item.disposition = "mapped"
            item.note = "auto-mapped by label/alias"
    return items


def to_csv(items: list[InventoryItem]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(COLUMNS)
    for i in items:
        writer.writerow([i.section, i.term, i.canonical_id, i.disposition, i.note])
    return buf.getvalue()


def summary(items: list[InventoryItem]) -> dict[str, int]:
    counts: dict[str, int] = {"total": len(items)}
    for i in items:
        counts[i.disposition] = counts.get(i.disposition, 0) + 1
    return counts
