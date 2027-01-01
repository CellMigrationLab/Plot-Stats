"""The panels: what they offer, what they refuse, and what they forget."""

import pandas as pd
import pytest

from plotstats import ui


def _loaded(text: str) -> ui.DataPanel:
    data = ui.DataPanel(["Cell migration"])
    data.source.value = "Paste cells"
    data.pasted.value = text
    return data


def _example(name: str) -> ui.DataPanel:
    data = ui.DataPanel([name])
    data.source.value = "Example data"
    return data


def test_pasting_is_the_first_choice():
    data = ui.DataPanel(["Cell migration"])
    assert data.source.value == "Paste cells" and data.pasted in data.controls.children
    data.pasted.value = "Condition\tspeed\na\t1,5\nb\t2,5"  # a decimal comma, as in Excel
    data.load()
    assert data.table["speed"].tolist() == [1.5, 2.5] and data.example_name is None


@pytest.mark.parametrize(
    "value",
    [
        {"t.csv": {"content": b"a\n1"}},  # ipywidgets 7
        ({"name": "t.csv", "content": memoryview(b"a\n1")},),  # ipywidgets 8
    ],
)
def test_an_uploaded_file_is_read_in_both_versions_of_ipywidgets(value):
    assert ui.uploaded(value) == ("t.csv", b"a\n1")
    assert ui.uploaded({}) is None and ui.uploaded(()) is None


def test_no_choice_is_made_for_the_user_s_own_table():
    data = _loaded("Condition\tRepeat\tspeed\na\t1\t2\nb\t1\t3")
    table = ui.DeclarePanel(data)
    data.load()
    chosen = (table.condition, table.control, table.design, table.repeat)
    assert [c.value for c in chosen] == [None] * 4 and table.features.value == ()
    table.check()
    assert table.declared is None


def test_a_new_table_forgets_the_earlier_choices():
    data = _example("Cell migration")
    table = ui.DeclarePanel(data)
    data.load()
    table.check()
    assert table.declared is not None
    data.source.value = "Paste cells"
    data.pasted.value = "x\ty\n1\t2"
    data.load()
    assert table.declared is None and table.condition.value is None


def test_a_choice_changed_after_the_check_forgets_the_check():
    data = _example("Cell migration")
    table = ui.DeclarePanel(data)
    data.load()
    table.check()
    table.control.value = "Drug A"
    assert table.declared is None


def test_the_sheets_of_a_file_are_offered(tmp_path):
    path = tmp_path / "two.xlsx"
    with pd.ExcelWriter(path) as book:
        for name in ("one", "two"):
            pd.DataFrame({name: [1]}).to_excel(book, sheet_name=name, index=False)
    data = ui.DataPanel(["Cell migration"])
    data.source.value = "File on this computer (path)"
    data.path.value = f'"{path}"'  # as Windows copies a path
    assert data.sheet in data.controls.children
    data.sheet.value = "two"
    data.load()
    assert list(data.table) == ["two"]


def test_names_from_a_file_are_shown_as_text(monkeypatch):
    shown = []
    monkeypatch.setattr(ui, "display", lambda item: shown.append(item.data))
    ui.note("<script>alert(1)</script>")
    ui.show_table(pd.DataFrame({"<b>x</b>": ["<img src=x>"]}))
    assert not any("<script>" in s or "<img" in s or "<b>" in s for s in shown)


def test_a_panel_without_its_step_above_says_so(monkeypatch):
    said = []
    monkeypatch.setattr(ui, "note", lambda text, kind="info": said.append((kind, text)))
    table = ui.DeclarePanel(ui.DataPanel(["Cell migration"]))
    comparison = ui.ComparePanel(table)
    comparison.analyse()
    ui.SavePanel(comparison, folder="x", archive="y").save()
    assert [kind for kind, _ in said if kind == "error"] == ["error"] * 2
    assert comparison.button.disabled is False


def test_there_is_no_report_of_independent_samples():
    data = _example("Mouse weights")
    table = ui.DeclarePanel(data)
    report = ui.ReportPanel(table, folder="unused")
    data.load()
    table.check()
    assert report.button.disabled
    table.design.value = "none"
    table.check()
    assert table.declared is not None and not report.button.disabled
