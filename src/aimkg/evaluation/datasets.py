"""BEIR-format corpora: download with checksum pinning, and load corpus/queries/qrels."""

import hashlib
import json
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from ..paths import EXPERIMENTS_DIR

BEIR_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{name}.zip"
LOCK_FILE = EXPERIMENTS_DIR / "fixtures" / "datasets.lock.yaml"
DOWNLOADS = EXPERIMENTS_DIR / "fixtures" / "downloads"
SMOKE_DIR = EXPERIMENTS_DIR / "fixtures" / "smoke"


@dataclass
class Corpus:
    name: str
    doc_ids: list[str]
    texts: list[str]
    queries: dict[str, str]
    qrels: dict[str, set[str]]
    sha256: str | None = None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_beir(name: str) -> tuple[Path, str]:
    """Download a BEIR dataset once; pin its sha256 in datasets.lock.yaml (trust on first use, then verify)."""
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    archive = DOWNLOADS / f"{name}.zip"
    if not archive.exists():
        url = BEIR_URL.format(name=name)
        print(f"downloading {url}")
        with urllib.request.urlopen(url, timeout=120) as resp, archive.open("wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
    digest = _sha256(archive)
    lock = (yaml.safe_load(LOCK_FILE.read_text(encoding="utf-8")) or {}) if LOCK_FILE.exists() else {}
    pinned = lock.get(name, {}).get("sha256")
    if pinned and pinned != digest:
        raise ValueError(f"{archive} sha256 {digest} does not match pinned {pinned}; delete it or investigate")
    if not pinned:
        lock[name] = {"url": BEIR_URL.format(name=name), "sha256": digest}
        LOCK_FILE.write_text(yaml.safe_dump(lock, sort_keys=True), encoding="utf-8", newline="\n")
        print(f"pinned {name} sha256={digest} in {LOCK_FILE} (commit this file)")
    target = DOWNLOADS / name
    if not (target / "corpus.jsonl").exists():
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                if ".." in Path(member).parts or Path(member).is_absolute():
                    raise ValueError(f"unsafe path in archive: {member}")
            z.extractall(DOWNLOADS)
    return target, digest


def load_beir_dir(path: Path, name: str, split: str = "test", sha256: str | None = None) -> Corpus:
    doc_ids, texts = [], []
    with (path / "corpus.jsonl").open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            doc_ids.append(str(d["_id"]))
            texts.append(f"{d.get('title', '')} {d.get('text', '')}".strip())
    qrels: dict[str, set[str]] = {}
    with (path / "qrels" / f"{split}.tsv").open(encoding="utf-8") as f:
        next(f)
        for line in f:
            qid, did, score = line.rstrip("\n").split("\t")
            if int(score) > 0:
                qrels.setdefault(qid, set()).add(did)
    queries = {}
    with (path / "queries.jsonl").open(encoding="utf-8") as f:
        for line in f:
            q = json.loads(line)
            if str(q["_id"]) in qrels:
                queries[str(q["_id"])] = q["text"]
    return Corpus(name, doc_ids, texts, dict(sorted(queries.items())), qrels, sha256)


def load(source: str, name: str, split: str = "test") -> Corpus:
    if source == "smoke":
        return load_beir_dir(SMOKE_DIR, "smoke", split)
    if source == "beir":
        path, digest = fetch_beir(name)
        return load_beir_dir(path, name, split, digest)
    raise ValueError(f"unknown dataset source {source!r}")
