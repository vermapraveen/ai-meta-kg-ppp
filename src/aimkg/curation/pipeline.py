"""Ingestion and curation pipeline.

Deterministic run ids (hash of source contents + extraction config + model), idempotent staging, an ingest ledger
for incremental updates, quarantine for malformed records, rejection of unsupported citations, conflict flags,
SHACL validation of drafted cards, and learner-only promotion with rollback.
"""

import json
import shutil
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import yaml

from .. import cards_io
from ..compile import (
    CARD_META_KEYS,
    CONDITION_RELATIONS,
    EMPIRICAL_PREDICATES,
    ENTITY_TYPES,
    LIST_LITERAL_FIELDS,
    LITERAL_FIELDS,
    STRUCTURAL_RELATIONS,
    compile_workspace,
)
from ..inventory import label_index
from ..llm import LLMClient
from ..paths import ROOT, SEED, Workspace
from ..validate import validate
from . import prompts
from .normalize import normalize_label, parse_json, quote_supported, sha, similar, slug

CHUNK_CHARS = 6000
DUPLICATE_THRESHOLD = 0.88
CONDITION_THRESHOLD = 0.8
OPPOSITE = {"mayImprove": "mayDegrade", "mayDegrade": "mayImprove"}
RANGE_RULES = {"addresses": {"Problem", "Constraint", "Scenario"}, "measures": {"QualityAttribute"},
               "validated_by": {"TestPattern"}, "conforms_to": {"Standard", "Protocol"}}


@dataclass(frozen=True)
class CurationPaths:
    raw: Path = ROOT / "data" / "raw"
    ingest: Path = ROOT / "data" / "ingest"
    staging: Path = ROOT / "data" / "staging"
    workspace: Workspace = SEED
    dispositions: Path = ROOT / "inventory" / "dispositions.yaml"

    @property
    def ledger(self) -> Path:
        return self.ingest / "ledger.yaml"

    @property
    def runs(self) -> Path:
        return self.ingest / "runs"

    @property
    def promoted(self) -> Path:
        return self.workspace.cards_dir / "ingested"


@dataclass
class RawSource:
    id: str
    meta: dict
    text: str

    @property
    def sha(self) -> str:
        return sha(self.text)


@dataclass
class RunResult:
    run_id: str
    staging_dir: Path | None
    skipped: bool = False
    counts: dict = field(default_factory=dict)


def load_raw_sources(raw_dir: Path, ids: list[str] | None = None) -> list[RawSource]:
    out = []
    for d in sorted(p for p in raw_dir.iterdir() if p.is_dir()) if raw_dir.exists() else []:
        meta_file = d / "source.yaml"
        content = next((d / n for n in ("content.md", "content.txt") if (d / n).exists()), None)
        if not meta_file.exists() or content is None or (ids and d.name not in ids):
            continue
        meta = yaml.safe_load(meta_file.read_text(encoding="utf-8")) or {}
        out.append(RawSource(meta.get("id", d.name), meta, content.read_text(encoding="utf-8")))
    return out


def chunk(text: str, size: int = CHUNK_CHARS) -> list[str]:
    parts, cur = [], ""
    for para in text.split("\n\n"):
        if cur and len(cur) + len(para) > size:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n\n{para}" if cur else para
    return parts + ([cur] if cur.strip() else [])


def _camel_to_snake(key: str) -> str:
    return "".join(f"_{c.lower()}" if c.isupper() else c for c in key)


class Pipeline:
    def __init__(self, llm: LLMClient, paths: CurationPaths | None = None, draft: bool = True):
        self.llm, self.paths, self.draft = llm, paths or CurationPaths(), draft

    # ------------------------------------------------------------------ helpers
    def _context(self):
        result = compile_workspace(self.paths.workspace)
        ws = self.paths.workspace
        vocab = yaml.safe_load(ws.vocabulary_file.read_text(encoding="utf-8")) if ws.vocabulary_file.exists() else {}
        conds = yaml.safe_load(ws.conditions_file.read_text(encoding="utf-8")) if ws.conditions_file.exists() else {}
        srcs = yaml.safe_load(ws.sources_file.read_text(encoding="utf-8")) if ws.sources_file.exists() else {}
        return result.entities, {
            "domains": [d["id"] for d in vocab.get("domains", [])],
            "lifecycle": [d["id"] for d in vocab.get("lifecycle", [])],
        }, (conds or {}).get("conditions", []), {s["id"] for s in (srcs or {}).get("sources", [])}

    def config(self) -> dict:
        return {"prompt_hash": prompts.prompt_hash(), "model": self.llm.model, "chunk_chars": CHUNK_CHARS,
                "draft": self.draft}

    def _ledger(self) -> dict:
        p = self.paths.ledger
        return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}

    # ------------------------------------------------------------------ run
    def run(self, source_ids: list[str] | None = None, force: bool = False) -> RunResult:
        sources = load_raw_sources(self.paths.raw, source_ids)
        ledger = self._ledger()
        if not force:
            sources = [s for s in sources if ledger.get(s.id, {}).get("sha") != s.sha]
        if not sources:
            return RunResult("", None, skipped=True)
        config = self.config()
        run_id = "ingest-" + sha(json.dumps({"sources": [[s.id, s.sha] for s in sources], "config": config},
                                            sort_keys=True), 10)
        existing, vocab, conditions, known_sources = self._context()
        state = _RunState(run_id, existing, conditions)
        for src in sources:
            for n, text in enumerate(chunk(src.text)):
                self._extract(src, n, text, state)
        new_sources = [self._source_entry(s, run_id) for s in sources if s.id not in known_sources]
        if self.draft:
            for cand in list(state.candidates.values()):
                self._draft(cand, state, vocab, conditions)
            self._validate(state, new_sources)
        staging = self._stage(state, new_sources, sources, config)
        for s in sources:
            ledger[s.id] = {"sha": s.sha, "run": run_id}
        self.paths.ledger.parent.mkdir(parents=True, exist_ok=True)
        self.paths.ledger.write_text(yaml.safe_dump(ledger, sort_keys=True), encoding="utf-8", newline="\n")
        return RunResult(run_id, staging, counts=state.counts())

    def _source_entry(self, s: RawSource, run_id: str) -> dict:
        m = s.meta
        entry = {"id": s.id, "type": m.get("type", "Documentation"), "title": m.get("title", s.id),
                 "status": "lead", "notes": f"Registered by ingestion run {run_id}; verify before citing."}
        for k in ("authors", "year", "venue"):
            if m.get(k):
                entry[k] = m[k]
        return entry

    def _extract(self, src: RawSource, n: int, text: str, st: "_RunState"):
        resp = self.llm.chat([{"role": "system", "content": prompts.EXTRACT_SYSTEM},
                              {"role": "user", "content": f"Source id: {src.id}\n\n{text}"}], name="extract")
        try:
            data = parse_json(resp.text)
            if not isinstance(data, dict):
                raise TypeError("top-level JSON is not an object")
        except (ValueError, TypeError) as exc:
            st.quarantine.append({"kind": "extraction", "source": src.id, "chunk": n, "reason": str(exc),
                                  "raw": resp.text[:2000]})
            return
        for e in data.get("entities") or []:
            st.add_entity(e, src.id, n, text)
        for r in data.get("relations") or []:
            st.add_relation(r, src.id, text)
        for c in data.get("claims") or []:
            st.add_claim(c, src.id, n, text)

    def _draft(self, cand: dict, st: "_RunState", vocab: dict, conditions: list[dict]):
        known = {i: c.get("label", i) for i, c in st.existing.items()} | {
            i: c["label"] for i, c in st.candidates.items()}
        known.pop(cand["id"], None)
        user = prompts.draft_user(cand["label"], cand["type"], cand.get("definition"),
                                  cand.get("context_text") or "\n".join(cand["quotes"]), known, vocab,
                                  [c["id"] for c in conditions])
        resp = self.llm.chat([{"role": "system", "content": prompts.draft_system(cand["type"])},
                              {"role": "user", "content": user}], name="draft_card")
        try:
            draft = parse_json(resp.text)
            if not isinstance(draft, dict):
                raise TypeError("draft is not a JSON object")
        except (ValueError, TypeError) as exc:
            st.quarantine.append({"kind": "draft", "entity": cand["id"], "reason": str(exc), "raw": resp.text[:2000]})
            st.candidates.pop(cand["id"])
            return
        st.cards[cand["id"]] = st.build_card(cand, draft, set(known) | {cand["id"]}, vocab,
                                            {c["id"] for c in conditions})

    def _dedupe_distinctions(self, st: "_RunState"):
        """A distinction may be declared on one card only; drop later duplicates (existing cards win)."""
        seen = {tuple(sorted((eid, d["entity"]))) for eid, c in st.existing.items()
                for d in c.get("distinguished_from") or []}
        for cid, card in sorted(st.cards.items()):
            kept = []
            for d in card.get("distinguished_from") or []:
                pair = tuple(sorted((cid, d["entity"])))
                if pair not in seen:
                    seen.add(pair)
                    kept.append(d)
            if kept:
                card["distinguished_from"] = kept
            else:
                card.pop("distinguished_from", None)

    def _prune_references(self, st: "_RunState"):
        """Drop edges to unknown or quarantined entities and edges whose target type the shapes forbid, so one bad
        card does not cascade into quarantining every card that mentions it."""
        types = {i: c["type"] for i, c in st.existing.items()} | {i: c["type"] for i, c in st.cards.items()}
        for card in st.cards.values():
            dropped = []
            rels = card.get("relations") or {}
            for rel in list(rels):
                if rel in CONDITION_RELATIONS:
                    continue
                allowed = RANGE_RULES.get(rel)
                keep = [t for t in rels[rel] if t in types and (allowed is None or types[t] in allowed)
                        and not (rel == "motivates" and card["type"] != "Principle")]
                dropped += [f"{rel} -> {t}" for t in rels[rel] if t not in keep]
                if keep:
                    rels[rel] = keep
                else:
                    del rels[rel]
            if "relations" in card and not card["relations"]:
                del card["relations"]
            for key in ("prerequisites",):
                if card.get(key):
                    dropped += [f"{key} {t}" for t in card[key] if t not in types]
                    card[key] = [t for t in card[key] if t in types]
                    if not card[key]:
                        del card[key]
            if card.get("distinguished_from"):
                card["distinguished_from"] = [d for d in card["distinguished_from"] if d["entity"] in types]
                if not card["distinguished_from"]:
                    del card["distinguished_from"]
            if dropped:
                card.setdefault("provenance", {}).setdefault("flags", []).append(
                    "pruned references: " + ", ".join(sorted(set(dropped))))
        self._break_prerequisite_cycles(st)

    @staticmethod
    def _break_prerequisite_cycles(st: "_RunState"):
        """Add candidate prerequisite edges one by one (curated edges first); skip any edge that would close a cycle."""
        succ: dict[str, set[str]] = {}
        for eid, c in st.existing.items():
            for pre in c.get("prerequisites") or []:
                succ.setdefault(pre, set()).add(eid)

        def reaches(a: str, b: str) -> bool:
            stack, seen = [a], set()
            while stack:
                n = stack.pop()
                if n == b:
                    return True
                if n not in seen:
                    seen.add(n)
                    stack.extend(succ.get(n, ()))
            return False

        for cid, card in sorted(st.cards.items()):
            kept = []
            for pre in card.get("prerequisites") or []:
                if reaches(cid, pre):
                    card.setdefault("provenance", {}).setdefault("flags", []).append(
                        f"dropped prerequisite {pre} (would create a cycle)")
                    continue
                succ.setdefault(pre, set()).add(cid)
                kept.append(pre)
            if kept:
                card["prerequisites"] = kept
            else:
                card.pop("prerequisites", None)

    def _validate(self, st: "_RunState", new_sources: list[dict]):
        from ..compile import CompileError
        self._dedupe_distinctions(st)
        while st.cards:
            self._prune_references(st)
            extra = [(Path(f"staging/{i}.yaml"), c) for i, c in st.cards.items()]
            try:
                compiled = compile_workspace(self.paths.workspace, extra, new_sources)
            except CompileError as exc:
                cid = next((i for i in st.cards if f"staging/{i}.yaml" in str(exc).replace("\\", "/")
                            or f"{i}.yaml#" in str(exc)), None)
                if cid is None:
                    raise
                st.quarantine.append({"kind": "compile", "entity": cid, "reason": str(exc), "card": st.cards.pop(cid)})
                st.candidates.pop(cid, None)
                continue
            report = validate(compiled.proposed)
            bad: dict[str, list[str]] = {}
            for f in report.violations:
                cid = _candidate_for_focus(f.focus, st.cards)
                if cid:
                    bad.setdefault(cid, []).append(str(f))
            if not bad:
                return
            for cid, findings in bad.items():
                st.quarantine.append({"kind": "shacl", "entity": cid, "reason": "SHACL violations",
                                      "findings": findings, "card": st.cards.pop(cid)})
                st.candidates.pop(cid, None)

    def _stage(self, st: "_RunState", new_sources, sources, config) -> Path:
        out = self.paths.staging / st.run_id
        if out.exists():
            shutil.rmtree(out)
        (out / "cards").mkdir(parents=True)
        files = []
        for cid, card in sorted(st.cards.items()):
            path = out / "cards" / f"{cid}.yaml"
            path.write_text(f"# Staged by {st.run_id} (agent draft, review: proposed). Promote with "
                            f"`aimkg promote {st.run_id} --by <you>`.\n" + cards_io.dumps(card),
                            encoding="utf-8", newline="\n")
            files.append(path)
        for name, items in (("assertions.yaml", st.assertions), ("sources.yaml", new_sources),
                            ("rejected.yaml", st.rejected), ("quarantine.yaml", st.quarantine),
                            ("mentions.yaml", st.mentions)):
            p = out / name
            p.write_text(yaml.safe_dump({name.removesuffix(".yaml"): items}, sort_keys=False, allow_unicode=True,
                                        width=110), encoding="utf-8", newline="\n")
            files.append(p)
        manifest = {"run_id": st.run_id, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "config": config, "sources": [{"id": s.id, "sha256": s.sha, "meta": s.meta} for s in sources],
                    "counts": st.counts(), "files": [f.relative_to(out).as_posix() for f in files],
                    "promotions": [], "rolled_back": False}
        self.paths.runs.mkdir(parents=True, exist_ok=True)
        (self.paths.runs / f"{st.run_id}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8",
                                                           newline="\n")
        (out / "report.md").write_text(_report(manifest, st), encoding="utf-8", newline="\n")
        return out


def _candidate_for_focus(focus: str, cards: dict) -> str | None:
    key = focus.removeprefix("ent:")
    if key in cards:
        return key
    for prefix in ("distinction/", "assertion/"):
        if key.startswith(prefix):
            rest = key.removeprefix(prefix)
            for cid, card in cards.items():
                if prefix == "distinction/" and cid in rest.split("--"):
                    return cid
                if prefix == "assertion/" and any(a["id"] == rest for a in card.get("assertions") or []):
                    return cid
    return None


class _RunState:
    def __init__(self, run_id: str, existing: dict, conditions: list[dict]):
        self.run_id, self.existing, self.conditions = run_id, existing, conditions
        self.index = label_index(existing)
        self.candidates: dict[str, dict] = {}
        self.cards: dict[str, dict] = {}
        self.assertions: list[dict] = []
        self.rejected: list[dict] = []
        self.quarantine: list[dict] = []
        self.mentions: list[dict] = []

    def counts(self) -> dict:
        return {"cards": len(self.cards), "candidates": len(self.candidates),
                "assertions_on_existing": len(self.assertions),
                "assertions_on_new": sum(len(c.get("assertions") or []) for c in self.cards.values()),
                "rejected": len(self.rejected), "quarantined": len(self.quarantine), "mentions": len(self.mentions)}

    def resolve(self, label: str) -> str | None:
        key = normalize_label(label or "")
        if key in self.index:
            return self.index[key]
        return next((cid for cid, c in self.candidates.items()
                     if normalize_label(c["label"]) == key or key in map(normalize_label, c["aliases"])), None)

    def type_of(self, entity_id: str) -> str | None:
        return (self.existing.get(entity_id) or self.candidates.get(entity_id) or {}).get("type")

    def add_entity(self, e: dict, source: str, n: int, text: str):
        label, etype = (e.get("label") or "").strip(), e.get("type")
        if not label or etype not in ENTITY_TYPES:
            self.quarantine.append({"kind": "entity", "source": source, "chunk": n, "record": e,
                                    "reason": f"missing label or unknown type {etype!r}"})
            return
        supported = quote_supported(e.get("evidence_quote"), text)
        resolved = self.resolve(label)
        if resolved and resolved in self.existing:
            self.mentions.append({"entity": resolved, "label": label, "source": source, "chunk": n,
                                  "aliases_proposed": [a for a in [label, *(e.get("aliases") or [])]
                                                       if normalize_label(a) not in self.index]})
            return
        cid = resolved or slug(label)
        if cid in self.candidates:
            cand = self.candidates[cid]
            cand["aliases"] = sorted(set(cand["aliases"]) | set(e.get("aliases") or []))
        else:
            best = max(((similar(label, c.get("label", i)), i) for i, c in self.existing.items()), default=(0, None))
            cand = self.candidates[cid] = {
                "id": cid, "label": label, "type": etype, "definition": (e.get("definition") or "").strip(),
                "aliases": sorted(set(e.get("aliases") or [])), "quotes": [], "sources": [], "flags": [],
                "assertions": [], "chunk": n}
            if best[0] >= DUPLICATE_THRESHOLD:
                cand["flags"].append(f"possible duplicate of {best[1]} (similarity {best[0]:.2f})")
        if supported:
            cand["quotes"].append(e["evidence_quote"].strip())
        else:
            cand["flags"].append("definition quote not found verbatim in source")
        if source not in cand["sources"]:
            cand["sources"].append(source)

    def add_relation(self, r: dict, source: str, text: str):
        pred = _camel_to_snake(r.get("predicate") or "")
        s, o = self.resolve(r.get("subject")), self.resolve(r.get("object"))
        reason = None
        if pred not in STRUCTURAL_RELATIONS:
            reason = f"unknown structural relation {r.get('predicate')!r}"
        elif not (s and o):
            reason = "subject or object does not resolve to a known or candidate entity"
        elif not quote_supported(r.get("evidence_quote"), text):
            reason = "unsupported citation: quote not found verbatim in source"
        if reason:
            self.rejected.append({"kind": "relation", "source": source, "record": r, "reason": reason})
            return
        if s in self.candidates:
            self.candidates[s].setdefault("relations", {}).setdefault(pred, [])
            if o not in self.candidates[s]["relations"][pred]:
                self.candidates[s]["relations"][pred].append(o)
        else:
            self.mentions.append({"entity": s, "proposed_relation": {pred: o}, "source": source,
                                  "quote": r["evidence_quote"]})

    def _condition_ids(self, texts: list[str]) -> tuple[list[str], list[str]]:
        ids, unmapped = [], []
        for t in texts or []:
            best = max(((similar(t, c["label"]), c["id"]) for c in self.conditions), default=(0, None))
            (ids if best[0] >= CONDITION_THRESHOLD else unmapped).append(best[1] if best[0] >= CONDITION_THRESHOLD else t)
        return sorted(set(ids)), unmapped

    def add_claim(self, c: dict, source: str, n: int, text: str):
        pred = c.get("predicate")
        s, o = self.resolve(c.get("subject")), self.resolve(c.get("object"))
        reason = None
        if pred not in EMPIRICAL_PREDICATES:
            reason = f"unknown empirical predicate {pred!r}"
        elif not (s and o):
            reason = "subject or object does not resolve to a known or candidate entity"
        elif pred in OPPOSITE and self.type_of(o) != "QualityAttribute":
            reason = f"{pred} must target a QualityAttribute, got {self.type_of(o)}"
        elif pred == "mayCause" and self.type_of(o) != "Problem":
            reason = f"mayCause must target a Problem, got {self.type_of(o)}"
        elif not quote_supported(c.get("evidence_quote"), text):
            reason = "unsupported citation: quote not found verbatim in source"
        if reason:
            self.rejected.append({"kind": "claim", "source": source, "record": c, "reason": reason})
            return
        cond_ids, unmapped = self._condition_ids(c.get("conditions") or [])
        aid = slug(f"{s}-{pred}-{o}-{source}")
        assertion = {"id": aid, "predicate": pred, "object": o,
                     "evidence": [{"source": source, "locator": f'chunk {n}, quote: "{c["evidence_quote"].strip()}"',
                                   "stance": "supports"}],
                     "drafted_by": "agent", "created": date.today().isoformat(), "review": {"status": "proposed"}}
        if cond_ids:
            assertion["conditions"] = cond_ids
        if unmapped:
            assertion["rationale"] = "Conditions stated in source (not yet mapped to condition ids): " + "; ".join(unmapped)
        if s in self.existing:
            conflicts = [a["id"] for a in self.existing[s].get("assertions") or []
                         if a.get("object") == o and a.get("predicate") == OPPOSITE.get(pred)]
            if any(a["assertion"]["id"] == aid for a in self.assertions):
                return
            self.assertions.append({"entity": s, "assertion": assertion,
                                    "flags": [f"conflicts with existing assertion {x}" for x in conflicts]})
        else:
            if all(a["id"] != aid for a in self.candidates[s]["assertions"]):
                self.candidates[s]["assertions"].append(assertion)

    def build_card(self, cand: dict, draft: dict, known: set[str], vocab: dict, condition_ids: set[str]) -> dict:
        allowed = (CARD_META_KEYS | LITERAL_FIELDS | LIST_LITERAL_FIELDS) - {
            "id", "type", "assertions", "review", "learning", "drafted_by", "created", "version", "provenance",
            "sources", "evidence_status", "implementation_maturity"}
        card = {"id": cand["id"], "type": cand["type"]}
        dropped = []
        for k, v in draft.items():
            if k not in allowed or v in (None, "", [], {}):
                continue
            if k == "relations":
                rels = {}
                for rel, targets in (v or {}).items():
                    rel = _camel_to_snake(rel)
                    valid = condition_ids if rel in CONDITION_RELATIONS else known
                    if rel not in STRUCTURAL_RELATIONS | CONDITION_RELATIONS:
                        dropped.append(f"relation {rel}")
                        continue
                    keep = [t for t in (targets if isinstance(targets, list) else [targets]) if t in valid and t != cand["id"]]
                    dropped += [f"{rel} -> {t}" for t in (targets if isinstance(targets, list) else [targets]) if t not in keep]
                    if keep:
                        rels[rel] = keep
                v = rels
            elif k == "prerequisites":
                dropped += [f"prerequisite {t}" for t in v if t not in known]
                v = [t for t in v if t in known and t != cand["id"]]
            elif k == "distinguished_from":
                dropped += [f"distinction {d.get('entity')}" for d in v if d.get("entity") not in known]
                v = [d for d in v if d.get("entity") in known and d.get("entity") != cand["id"] and d.get("criterion")]
            elif k == "domains":
                v = [d for d in v if d in vocab["domains"]]
            elif k == "lifecycle":
                v = [d for d in v if d in vocab["lifecycle"]]
            if v not in (None, "", [], {}):
                card[k] = v
        card.setdefault("label", cand["label"])
        if cand["aliases"]:
            card["aliases"] = sorted(set(card.get("aliases") or []) | set(cand["aliases"]))
        card["sources"] = list(cand["sources"])
        if cand["assertions"]:
            card["assertions"] = cand["assertions"]
        card |= {"evidence_status": "source-cited" if cand["quotes"] else "unsupported",
                 "implementation_maturity": "discovered", "drafted_by": "agent",
                 "created": date.today().isoformat(), "review": {"status": "proposed"},
                 "provenance": {"run": self.run_id, "sources": list(cand["sources"]), "flags": cand["flags"]
                                + ([f"dropped unresolved references: {', '.join(dropped)}"] if dropped else [])}}
        return card


def _report(manifest: dict, st: _RunState) -> str:
    c = manifest["counts"]
    lines = [f"# Ingestion run {manifest['run_id']}", "",
             f"Model `{manifest['config']['model']}`, prompts `{manifest['config']['prompt_hash']}`.", "",
             "| staged cards | assertions on existing | rejected | quarantined | mentions of existing |",
             "|---|---|---|---|---|",
             f"| {c['cards']} | {c['assertions_on_existing']} | {c['rejected']} | {c['quarantined']} | {c['mentions']} |",
             "", "## Staged cards", ""]
    for cid, card in sorted(st.cards.items()):
        flags = (card.get("provenance") or {}).get("flags") or []
        lines.append(f"- `{cid}` ({card['type']}){' - ' + '; '.join(flags) if flags else ''}")
    lines += ["", "## Rejected", ""] + [f"- {r['kind']}: {r['reason']}" for r in st.rejected]
    lines += ["", "## Quarantined", ""] + [f"- {q['kind']} {q.get('entity', '')}: {q['reason']}" for q in st.quarantine]
    lines += ["", "Nothing here is trusted: promotion adds cards as `proposed`; approval is a separate learner step.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------- promotion and rollback

def _manifest(paths: CurationPaths, run_id: str) -> tuple[Path, dict]:
    p = paths.runs / f"{run_id}.json"
    if not p.exists():
        raise KeyError(f"unknown run {run_id}")
    return p, json.loads(p.read_text(encoding="utf-8"))


def promote(run_id: str, by: str, ids: list[str] | None = None, paths: CurationPaths | None = None) -> dict:
    """Learner action: move staged cards (and assertions/sources) into the curated card set, still `proposed`."""
    paths = paths or CurationPaths()
    by = cards_io._human(by)
    mpath, manifest = _manifest(paths, run_id)
    staging = paths.staging / run_id
    existing = compile_workspace(paths.workspace).entities
    done = {"by": by, "at": datetime.now(UTC).isoformat(timespec="seconds"), "cards": [], "assertions": [],
            "sources": [], "skipped": []}
    for card_file in sorted((staging / "cards").glob("*.yaml")):
        cid = card_file.stem
        if ids and cid not in ids:
            continue
        if cid in existing:
            done["skipped"].append(f"{cid}: already curated")
            continue
        target = paths.promoted / run_id / card_file.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(card_file.read_text(encoding="utf-8").replace(
            "(agent draft, review: proposed)", f"(agent draft, promoted by {by}; review: proposed)"),
            encoding="utf-8", newline="\n")
        done["cards"].append(target.relative_to(paths.workspace.cards_dir).as_posix())
    staged = yaml.safe_load((staging / "assertions.yaml").read_text(encoding="utf-8"))["assertions"] or []
    for item in staged:
        if ids and item["assertion"]["id"] not in ids and item["entity"] not in ids:
            continue
        cards_io.add_assertion(item["entity"], item["assertion"], paths.workspace.cards_dir)
        done["assertions"].append([item["entity"], item["assertion"]["id"]])
    new_sources = yaml.safe_load((staging / "sources.yaml").read_text(encoding="utf-8"))["sources"] or []
    if new_sources:
        doc = cards_io.load(paths.workspace.sources_file)
        known = {s["id"] for s in doc["sources"]}
        for s in new_sources:
            if s["id"] not in known:
                doc["sources"].append(s)
                done["sources"].append(s["id"])
        cards_io.dump(doc, paths.workspace.sources_file)
    disp_file = staging / "dispositions.yaml"
    if disp_file.exists() and not ids:
        from ruamel.yaml.comments import CommentedMap
        DISPOSITIONS = paths.dispositions
        proposed = yaml.safe_load(disp_file.read_text(encoding="utf-8")).get("dispositions") or {}
        doc = cards_io.load(DISPOSITIONS) if DISPOSITIONS.exists() else None
        doc = doc if isinstance(doc, CommentedMap) else CommentedMap(doc or {})
        added = [k for k in proposed if k not in doc]
        for k in added:
            doc[k] = proposed[k]
        if added:
            cards_io.dump(doc, DISPOSITIONS)
        done["dispositions"] = sorted(added)
    manifest["promotions"].append(done)
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8", newline="\n")
    return done


def rollback(run_id: str, paths: CurationPaths | None = None) -> dict:
    """Undo a run: remove its promoted cards, assertions and sources, its staging area and its ledger entries."""
    paths = paths or CurationPaths()
    mpath, manifest = _manifest(paths, run_id)
    undone = {"cards": 0, "assertions": 0, "sources": 0}
    for p in manifest["promotions"]:
        for rel in p["cards"]:
            f = paths.workspace.cards_dir / rel
            if f.exists():
                f.unlink()
                undone["cards"] += 1
        for entity, aid in p["assertions"]:
            try:
                undone["assertions"] += cards_io.remove_assertion(entity, aid, paths.workspace.cards_dir)
            except KeyError:
                pass
        if p["sources"]:
            doc = cards_io.load(paths.workspace.sources_file)
            keep = [s for s in doc["sources"] if s["id"] not in p["sources"]]
            undone["sources"] += len(doc["sources"]) - len(keep)
            doc["sources"] = keep
            cards_io.dump(doc, paths.workspace.sources_file)
        if p.get("dispositions"):
            doc = cards_io.load(paths.dispositions)
            for k in p["dispositions"]:
                doc.pop(k, None)
            cards_io.dump(doc, paths.dispositions)
    run_dir = paths.promoted / run_id
    if run_dir.exists() and not any(run_dir.iterdir()):
        run_dir.rmdir()
    if (paths.staging / run_id).exists():
        shutil.rmtree(paths.staging / run_id)
    if paths.ledger.exists():
        ledger = yaml.safe_load(paths.ledger.read_text(encoding="utf-8")) or {}
        ledger = {k: v for k, v in ledger.items() if v.get("run") != run_id}
        paths.ledger.write_text(yaml.safe_dump(ledger, sort_keys=True), encoding="utf-8", newline="\n")
    manifest["rolled_back"] = True
    manifest["promotions"] = []
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8", newline="\n")
    return undone


def list_runs(paths: CurationPaths | None = None) -> list[dict]:
    paths = paths or CurationPaths()
    if not paths.runs.exists():
        return []
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(paths.runs.glob("*.json"))]
