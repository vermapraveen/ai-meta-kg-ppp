"""Learner-only entity merges that never break identifiers (spec Phase 8)."""

from datetime import date
from pathlib import Path

from ruamel.yaml.comments import CommentedMap

from .. import cards_io
from ..compile import REDIRECTS_FILE
from ..paths import SEED, Workspace


def remove_card(entity_id: str, cards_dir: Path) -> Path:
    path, doc, _card = cards_io.locate(entity_id, cards_dir)
    if "cards" in doc:
        doc["cards"] = [c for c in doc["cards"] if c.get("id") != entity_id]
        cards_io.dump(doc, path)
    else:
        path.unlink()
    return path


def merge(old: str, new: str, by: str, reason: str = "", ws: Workspace = SEED) -> dict:
    """Fold `old` into `new`: labels/aliases, assertions, distinctions, relations and prerequisites move over,
    the old card is removed and a redirect old -> new is recorded so the old IRI stays resolvable."""
    by = cards_io._human(by)
    if old == new:
        raise ValueError("cannot merge an entity into itself")
    _, _, old_card = cards_io.locate(old, ws.cards_dir)
    old_card = dict(old_card)
    new_path, new_doc, new_card = cards_io.locate(new, ws.cards_dir)
    aliases = list(new_card.get("aliases") or [])
    for a in [old_card.get("label"), *(old_card.get("aliases") or [])]:
        if a and a not in aliases and a != new_card.get("label"):
            aliases.append(a)
    new_card["aliases"] = aliases
    moved = {"assertions": 0, "distinctions": 0, "relations": 0}
    for a in old_card.get("assertions") or []:
        new_card.setdefault("assertions", []).append(a)
        moved["assertions"] += 1
    for d in old_card.get("distinguished_from") or []:
        if d.get("entity") != new:
            new_card.setdefault("distinguished_from", []).append(d)
            moved["distinctions"] += 1
    for rel, targets in (old_card.get("relations") or {}).items():
        current = new_card.setdefault("relations", CommentedMap()).setdefault(rel, [])
        for t in targets if isinstance(targets, list) else [targets]:
            if t not in current and t != new:
                current.append(t)
                moved["relations"] += 1
    for pre in old_card.get("prerequisites") or []:
        if pre != new and pre not in (new_card.get("prerequisites") or []):
            new_card.setdefault("prerequisites", []).append(pre)
    # after the redirect, references from `new` to `old` would become self-references: drop them
    for rel, targets in list((new_card.get("relations") or {}).items()):
        kept = [t for t in (targets if isinstance(targets, list) else [targets]) if t != old]
        if kept:
            new_card["relations"][rel] = kept
        else:
            del new_card["relations"][rel]
    if new_card.get("prerequisites"):
        new_card["prerequisites"] = [x for x in new_card["prerequisites"] if x != old]
        if not new_card["prerequisites"]:
            del new_card["prerequisites"]
    if new_card.get("distinguished_from"):
        new_card["distinguished_from"] = [d for d in new_card["distinguished_from"] if d.get("entity") != old]
        if not new_card["distinguished_from"]:
            del new_card["distinguished_from"]
    cards_io.dump(new_doc, new_path)
    remove_card(old, ws.cards_dir)
    redirects_path = ws.cards_dir.parent / REDIRECTS_FILE
    doc = cards_io.load(redirects_path) if redirects_path.exists() else CommentedMap()
    if not doc.get("redirects"):
        doc["redirects"] = CommentedMap()
    doc["redirects"][old] = CommentedMap(replaced_by=new, reason=reason or f"merged into {new}", by=by,
                                         date=date.today().isoformat())
    cards_io.dump(doc, redirects_path)
    return {"old": old, "new": new, **moved}
