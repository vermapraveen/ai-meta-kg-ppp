"""Round-trip editing of card YAML files (comments and layout preserved) for promotion, review and the UI."""

import io
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.util import load_yaml_guess_indent

from .compile import AGENT_NAMES
from .paths import SEED


def _yaml(sequence: int = 4, offset: int = 2) -> YAML:
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    y.indent(mapping=2, sequence=sequence, offset=offset)
    return y


def _style(path: Path) -> tuple[int, int]:
    """Keep each file's own list indentation (PyYAML-style `- x` at column 0 vs indented `  - x`)."""
    if not path.exists():
        return 4, 2
    _, _indent, offset = load_yaml_guess_indent(path.read_text(encoding="utf-8"))
    offset = offset or 0
    return (offset + 2, offset) if offset else (2, 0)


def load(path: Path):
    return _yaml().load(path.read_text(encoding="utf-8"))


def dump(doc, path: Path) -> None:
    buf = io.StringIO()
    _yaml(*_style(path)).dump(doc, buf)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="\n")


def dumps(data) -> str:
    buf = io.StringIO()
    _yaml().dump(data, buf)
    return buf.getvalue()


def _cards(doc) -> list:
    if doc is None:
        return []
    return list(doc["cards"]) if "cards" in doc else ([doc] if "id" in doc else [])


def locate(entity_id: str, cards_dir: Path = SEED.cards_dir) -> tuple[Path, object, CommentedMap]:
    for path in sorted(cards_dir.rglob("*.yaml")):
        doc = load(path)
        for card in _cards(doc):
            if card.get("id") == entity_id:
                return path, doc, card
    raise KeyError(f"no card with id {entity_id!r} under {cards_dir}")


def _human(name: str | None) -> str:
    if not name or name.strip().lower() in AGENT_NAMES:
        raise PermissionError("this action is learner-owned: give your own name, not 'agent'")
    return name.strip()


def set_review(entity_id: str, status: str, reviewer: str, date: str, notes: str | None = None,
               assertion_id: str | None = None, cards_dir: Path = SEED.cards_dir) -> Path:
    """Set the review block of a card (or of one of its assertions). Approval requires a human reviewer."""
    if status == "approved":
        _human(reviewer)
    path, doc, card = locate(entity_id, cards_dir)
    target = card
    if assertion_id:
        target = next((a for a in card.get("assertions") or [] if a.get("id") == assertion_id), None)
        if target is None:
            raise KeyError(f"{entity_id} has no assertion {assertion_id!r}")
    review = CommentedMap(status=status, reviewer=reviewer, date=date)
    if notes:
        review["notes"] = notes
    target["review"] = review
    dump(doc, path)
    return path


def set_learning(entity_id: str, status: str | None, notes: str | None = None, learner: str | None = None,
                 cards_dir: Path = SEED.cards_dir) -> Path:
    _human(learner)
    path, doc, card = locate(entity_id, cards_dir)
    learning = CommentedMap()
    if status:
        learning["status"] = status
    if notes:
        learning["notes"] = notes
    card["learning"] = learning
    dump(doc, path)
    return path


def add_assertion(entity_id: str, assertion: dict, cards_dir: Path = SEED.cards_dir) -> Path:
    path, doc, card = locate(entity_id, cards_dir)
    existing = card.setdefault("assertions", [])
    if any(a.get("id") == assertion["id"] for a in existing):
        return path
    existing.append(assertion)
    dump(doc, path)
    return path


def remove_assertion(entity_id: str, assertion_id: str, cards_dir: Path = SEED.cards_dir) -> bool:
    path, doc, card = locate(entity_id, cards_dir)
    items = card.get("assertions") or []
    keep = [a for a in items if a.get("id") != assertion_id]
    if len(keep) == len(items):
        return False
    if keep:
        card["assertions"] = keep
    else:
        del card["assertions"]
    dump(doc, path)
    return True
