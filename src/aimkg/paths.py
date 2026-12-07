from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ONTOLOGY_DIR = ROOT / "ontology"
SHAPES_DIR = ROOT / "shapes"
QUERIES_DIR = ROOT / "queries"
COMPETENCY_FILE = ROOT / "competency" / "questions.yaml"
INVENTORY_DIR = ROOT / "inventory"
SPEC_FILE = ROOT / "ai-mkg-spec.md"
EXPERIMENTS_DIR = ROOT / "experiments"
REPORTS_DIR = ROOT / "reports"
ADR_DIR = ROOT / "docs" / "adr"


@dataclass(frozen=True)
class Workspace:
    """A set of authored inputs that compile into a graph (the seed, or a test fixture)."""

    cards_dir: Path
    conditions_file: Path
    vocabulary_file: Path
    sources_file: Path
    proposed_out: Path
    approved_out: Path

    @classmethod
    def at(cls, root: Path, out_root: Path | None = None) -> "Workspace":
        out_root = out_root or root
        return cls(
            cards_dir=root / "cards",
            conditions_file=root / "conditions.yaml",
            vocabulary_file=root / "vocabulary.yaml",
            sources_file=root / "sources.yaml",
            proposed_out=out_root / "proposed.ttl",
            approved_out=out_root / "approved.ttl",
        )


SEED = Workspace(
    cards_dir=ROOT / "data" / "seed" / "cards",
    conditions_file=ROOT / "data" / "seed" / "conditions.yaml",
    vocabulary_file=ROOT / "data" / "seed" / "vocabulary.yaml",
    sources_file=ROOT / "sources" / "sources.yaml",
    proposed_out=ROOT / "data" / "proposed" / "graph.ttl",
    approved_out=ROOT / "data" / "approved" / "graph.ttl",
)
