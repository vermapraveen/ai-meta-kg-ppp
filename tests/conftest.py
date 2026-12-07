from pathlib import Path

import pytest

from aimkg.compile import compile_workspace
from aimkg.graphs import with_ontology
from aimkg.paths import Workspace

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def cq_fixture():
    return compile_workspace(Workspace.at(FIXTURES / "cq"))


@pytest.fixture(scope="session")
def cq_graph(cq_fixture):
    return with_ontology(cq_fixture.proposed)
