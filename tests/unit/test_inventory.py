from aimkg import inventory
from aimkg.compile import compile_workspace
from aimkg.paths import SEED


def test_spec_inventory_parses_every_section():
    items = inventory.parse_spec()
    sections = {i.section for i in items}
    assert {"Principles", "Foundations", "Anti-patterns", "Research"} <= sections
    assert len(items) > 400
    assert len({i.key for i in items}) == len(items)


def test_committed_manifest_is_current():
    expected = inventory.to_csv(inventory.build(compile_workspace(SEED).entities))
    assert inventory.MANIFEST.read_text(encoding="utf-8") == expected, "run `uv run aimkg build`"
