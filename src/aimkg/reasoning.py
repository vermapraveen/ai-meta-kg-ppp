"""OWL 2 RL reasoning (owlrl) and consistency checking.

Scope (ADR 0005): taxonomy, domain/range typing, inverse/symmetric/sub-properties and disjointness.
Empirical assertions are never reasoned over here.
"""

from dataclasses import dataclass
from importlib.metadata import version

import owlrl
from rdflib import Graph
from rdflib.namespace import RDF

from .graphs import with_ontology
from .namespaces import ERR, bind_prefixes

PROFILE = "OWL 2 RL"
REASONER = f"owlrl {version('owlrl')}"


@dataclass
class ReasoningResult:
    closure: Graph
    inconsistencies: list[str]
    profile: str = PROFILE
    reasoner: str = REASONER

    @property
    def consistent(self) -> bool:
        return not self.inconsistencies


def closure(data: Graph, include_ontology: bool = True) -> Graph:
    g = with_ontology(data) if include_ontology else bind_prefixes(Graph()) + data
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics, rdfs_closure=False, axiomatic_triples=False,
                           datatype_axioms=False).expand(g)
    return g


def reason(data: Graph) -> ReasoningResult:
    g = closure(data)
    errors = sorted(str(m) for e in g.subjects(RDF.type, ERR.ErrorMessage) for m in g.objects(e, ERR.error))
    return ReasoningResult(closure=g, inconsistencies=errors)
