from pathlib import Path

from rdflib import Graph

from .compile import CompileResult, compile_workspace
from .namespaces import bind_prefixes
from .paths import ONTOLOGY_DIR, SHAPES_DIR, Workspace


def load_turtle_dir(directory: Path) -> Graph:
    g = bind_prefixes(Graph())
    for path in sorted(directory.glob("*.ttl")):
        g.parse(path, format="turtle")
    return g


def ontology() -> Graph:
    return load_turtle_dir(ONTOLOGY_DIR)


def shapes() -> Graph:
    return load_turtle_dir(SHAPES_DIR)


def with_ontology(data: Graph) -> Graph:
    merged = ontology()
    for triple in data:
        merged.add(triple)
    return merged


def layer(ws: Workspace, name: str, result: CompileResult | None = None) -> Graph:
    """Return the compiled `proposed` or `approved` graph for a workspace."""
    result = result or compile_workspace(ws)
    return {"proposed": result.proposed, "approved": result.approved}[name]
