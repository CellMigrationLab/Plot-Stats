"""The notebooks: LabConstrictor's rules, and a run of every cell and button."""

import ast
import json
import re
from pathlib import Path

import nbformat
import pytest
import yaml
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = sorted((ROOT / "notebooks").glob("*/*.ipynb"))
# What a user clicks after running every cell with the example data, and what must follow.
CLICKS = {
    "Prepare_data": """
data.source.value = "Example data"
data.button.click(); tidy.button.click(); tidy.folder.value = FOLDER; tidy.save_button.click()
assert tidy.copy.value.startswith("Condition\\tRepeat\\tValue"), tidy.output.outputs
assert (Path(FOLDER) / "tidy_dataset.csv").is_file()
""",
    "Compare_conditions": """
data.source.value = "Example data"; data.example.value = "Mouse weights"
data.button.click(); table.button.click(); comparison.button.click()
saving.folder.value = FOLDER; saving.button.click()
assert comparison.results is not None and saving.saved.is_file()
assert report.button.disabled  # one row per mouse
data.example.value = "Cell migration"; data.button.click()
assert table.declared is None and comparison.results is None  # nothing stale is left
table.features.value = ("speed",); table.button.click()
report.folder.value = FOLDER + "/report"; report.button.click()
assert report.saved.is_file(), report.output.outputs
""",
    "Explore_features": """
data.source.value = "Example data"
data.button.click(); table.button.click(); exploration.button.click()
saving.folder.value = FOLDER; saving.button.click()
assert "groups" in exploration.results.tables and saving.saved.is_file()
""",
}


def _code(path: Path) -> list[str]:
    return [c.source for c in nbformat.read(path, 4).cells if c.cell_type == "code"]


def test_there_are_three_notebooks():
    assert [p.stem for p in NOTEBOOKS] == sorted(CLICKS)


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_a_notebook_follows_the_labconstrictor_rules(path):
    cells = _code(path)
    assert f'notebook_name = "{path.stem}"' in cells[0]
    version = re.search(r'current_version = "(.+?)"', cells[0]).group(1)
    listed = yaml.safe_load((ROOT / "notebooks/notebook_latest_versions.yaml").read_text())
    assert version in json.dumps(listed, default=str)
    setup = cells[1]
    assert setup.index("google.colab") < setup.index("%pip install")
    for source in cells[1:]:
        assert "@param" not in source and "!pip" not in source and "/content" not in source
    for source in cells[2:]:
        ast.parse(source)


def test_the_notebooks_install_the_locked_morphocoverage():
    pins = set()
    for path in NOTEBOOKS:
        needs = yaml.safe_load((path.parent / "requirements.yaml").read_text())["dependencies"]
        for text in (_code(path)[1], *needs, (ROOT / "requirements.lock.txt").read_text()):
            pins |= set(re.findall(r"MorphoCoverage(?:\.git)?@([\w.]+)", text))
    assert len(pins) == 1


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_a_notebook_runs_from_start_to_end(path, tmp_path):
    book = nbformat.read(path, 4)
    clicks = f"from pathlib import Path\nFOLDER = {str(tmp_path)!r}\n{CLICKS[path.stem]}"
    book.cells.append(nbformat.v4.new_code_cell(clicks))
    client = NotebookClient(book, timeout=240, resources={"metadata": {"path": str(tmp_path)}})
    client.execute()
