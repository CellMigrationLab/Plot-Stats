"""The notebooks' panels. Each cell shows one panel; a later panel reads the earlier ones, so
a choice made above is used below without running the cells again.

The panels work with ipywidgets 7 (Google Colab) and 8 (JupyterLab)."""

from __future__ import annotations

import html
import io
import traceback
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import ipywidgets as widgets
import pandas as pd
from IPython.display import HTML, Image, display
from matplotlib.figure import Figure

from .analysis import DESIGNS, INDEPENDENT, PAIRED, UNPAIRED, Results, compare, counts, declare
from .examples import DECLARED, EXAMPLES
from .explore import explore
from .loading import SUFFIXES, cleaned, read_table, read_text, sheet_names
from .report import NO_REPORT, make_report
from .reshape import CONDITION, REPEAT, split_names, uneven_repeats, wide_to_tidy
from .saving import save_results, to_clipboard_text

STYLE = {"description_width": "170px"}
WIDE = widgets.Layout(width="620px", max_width="98%")
PREVIEW_ROWS = 8


def in_colab() -> bool:
    """Whether the notebook runs in Google Colab."""
    try:
        import google.colab  # noqa: F401
    except ImportError:
        return False
    return True


def figure_png(figure: Figure, dpi: int = 110) -> bytes:
    """The figure as PNG bytes: displayed the same in every notebook front end."""
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=dpi)
    return buffer.getvalue()


def note(text: str, kind: str = "info") -> None:
    """A line of text for the user, escaped: names from a file are never read as HTML."""
    mark = {"info": "ℹ️", "ok": "✅", "warning": "⚠️", "error": "❌"}[kind]
    display(HTML(f"<div style='margin:4px 0'>{mark} {html.escape(text)}</div>"))


def show_text(text: str) -> None:
    """A text of MorphoCoverage, its columns kept, escaped."""
    display(HTML(f"<pre style='white-space:pre-wrap'>{html.escape(text)}</pre>"))


def show_table(table: pd.DataFrame, *, rows: int | None = None, index: bool = False) -> None:
    """The table, its first ``rows`` only when it is longer."""
    shown = table if rows is None else table.head(rows)
    display(HTML(shown.to_html(index=index, float_format=lambda x: f"{x:.4g}", na_rep="")))
    if rows is not None and len(table) > rows:
        note(f"The first {rows} of {len(table)} rows")


def uploaded(value: Any) -> tuple[str, bytes] | None:
    """The file held by a FileUpload widget (a dict in ipywidgets 7, a tuple in 8)."""
    if not value:
        return None
    if isinstance(value, dict):
        name, held = list(value.items())[-1]
        return name, bytes(held["content"])
    return value[-1]["name"], bytes(value[-1]["content"])


class Panel:
    """A box of controls above an output. ``run`` does the panel's work in the output, and a
    refused input is shown as one line there."""

    def __init__(self) -> None:
        self.output = widgets.Output()
        self.listeners: list[Callable[[], None]] = []

    def on_change(self, listener: Callable[[], None]) -> None:
        """Call ``listener`` each time this panel's result changes."""
        self.listeners.append(listener)

    def changed(self) -> None:
        for listener in self.listeners:
            listener()

    def run(self, work: Callable[[], Any], *, busy: str | None = None) -> Any:
        """``work()`` with what it displays in the output; ``None`` when it was refused."""
        self.output.clear_output()
        with self.output:
            if busy:
                note(busy)
            try:
                result = work()
            except (ValueError, OSError) as error:
                self.output.clear_output(wait=True)
                note(str(error), "error")
                return None
            except Exception as error:  # noqa: BLE001 (shown to the user, with its traceback)
                self.output.clear_output(wait=True)
                note(f"Unexpected problem: {type(error).__name__}: {error}", "error")
                note("Please report it at https://github.com/CellMigrationLab/Plot-Stats/issues")
                display(HTML(f"<pre>{html.escape(traceback.format_exc())}</pre>"))
                return None
        return result

    def box(self) -> widgets.Widget:
        """The panel's controls and output."""
        raise NotImplementedError

    def show(self) -> None:
        display(self.box())


class DataPanel(Panel):
    """Choose a table: pasted cells, an uploaded file, a file by its path or an example."""

    PASTE, UPLOAD, PATH = "Paste cells", "Upload a file", "File on this computer (path)"
    EXAMPLE = "Example data"
    SOURCES = (PASTE, UPLOAD, PATH, EXAMPLE)

    def __init__(self, examples: Sequence[str]) -> None:
        super().__init__()
        self.table: pd.DataFrame | None = None
        self.example_name: str | None = None
        self.source = widgets.Dropdown(
            options=self.SOURCES, description="Data from", style=STYLE, layout=WIDE
        )
        self.example = widgets.Dropdown(
            options=list(examples), description="Example", style=STYLE, layout=WIDE
        )
        self.path = widgets.Text(
            placeholder="/path/to/table.csv", description="File path", style=STYLE, layout=WIDE
        )
        self.upload = widgets.FileUpload(
            accept=",".join(SUFFIXES), multiple=False, description="Choose a file"
        )
        self.pasted = widgets.Textarea(
            placeholder="Copy cells in Excel, header row included, and paste them here",
            layout=widgets.Layout(width="620px", max_width="98%", height="140px"),
        )
        self.sheet = widgets.Dropdown(
            options=[], description="Sheet or Prism table", style=STYLE, layout=WIDE
        )
        self.button = widgets.Button(description="Load the table", button_style="primary")
        self.inputs = {
            self.PASTE: self.pasted,
            self.UPLOAD: self.upload,
            self.PATH: self.path,
            self.EXAMPLE: self.example,
        }
        self.controls = widgets.VBox()
        self.source.observe(lambda _: self._arrange(), names="value")
        self.path.observe(lambda _: self._sheets(), names="value")
        self.upload.observe(lambda _: self._sheets(), names="value")
        self.button.on_click(lambda _: self.load())
        self._arrange()

    def _arrange(self) -> None:
        self._sheets()

    def _file(self) -> tuple[str | bytes, str | None] | None:
        """The file chosen: a path, or an uploaded file's bytes and name."""
        if self.source.value == self.PATH and self.path.value.strip():
            return self.path.value.strip().strip("\"'"), None
        if self.source.value == self.UPLOAD and (file := uploaded(self.upload.value)):
            return file[1], file[0]
        return None

    def _sheets(self) -> None:
        """Offer the sheets of the file chosen, when it has several."""
        names: list[str] = []
        if file := self._file():
            try:
                names = sheet_names(file[0], name=file[1])
            except (ValueError, OSError):
                names = []  # said by load, when the user asks for the file
        self.sheet.options = names
        several = [self.sheet] if len(names) > 1 else []
        self.controls.children = [
            self.source,
            self.inputs[self.source.value],
            *several,
            self.button,
        ]

    def _read(self) -> pd.DataFrame:
        if self.source.value == self.EXAMPLE:
            return EXAMPLES[self.example.value]()
        if self.source.value == self.PASTE:
            return cleaned(read_text(self.pasted.value))
        if (file := self._file()) is None:
            raise ValueError("Choose a file first")
        return read_table(file[0], name=file[1], sheet=self.sheet.value)

    def load(self) -> None:
        """Read the table chosen and show its first rows."""

        def work() -> pd.DataFrame:
            table = self._read()
            if table.empty:
                raise ValueError("The table has no rows")
            if self.source.value == self.EXAMPLE:
                note("Simulated example data: choose another source above for your own.")
            note(f"{len(table)} rows and {table.shape[1]} columns", "ok")
            show_table(table, rows=PREVIEW_ROWS)
            return table

        self.table = self.run(work)
        example = self.source.value == self.EXAMPLE
        self.example_name = self.example.value if example else None
        self.changed()

    def box(self) -> widgets.Widget:
        return widgets.VBox([self.controls, self.output])


def numeric_columns(table: pd.DataFrame) -> list[str]:
    """The columns that hold numbers, which may be measurements; the user chooses."""
    return [
        c
        for c in table
        if pd.api.types.is_numeric_dtype(table[c]) and not pd.api.types.is_bool_dtype(table[c])
    ]


# MorphoCoverage's exploratory test, as shown; the saved table holds every column.
# The figure shows the shares: ``share`` in the table is that of one repeat, the middle one.
SHARES = ["feature", "condition", "repeats", "higher", "lower", "p_paired"]
EXPLORATORY = ["feature", "condition", "d", "p_cells"]


class DeclarePanel(Panel):
    """Say what the table's columns are. Nothing is guessed for the user's own table."""

    CHOOSE = "Choose…"

    def __init__(self, data: DataPanel, *, min_features: int = 1) -> None:
        super().__init__()
        self.data, self.min_features = data, min_features
        self.declared = None

        def dropdown(label: str) -> widgets.Dropdown:
            return widgets.Dropdown(options=[], description=label, style=STYLE, layout=WIDE)

        self.condition = dropdown("Condition column")
        self.control = dropdown("Control condition")
        self.design = widgets.Dropdown(
            options=[(self.CHOOSE, None), *DESIGNS.items()],
            description="Repeats",
            style=STYLE,
            layout=WIDE,
        )
        self.repeat = dropdown("Repeat column")
        self.unit = widgets.Text(
            value="row",
            description="One row is one…",
            placeholder="cell, mouse, well, sample",
            style=STYLE,
            layout=WIDE,
        )
        self.features = widgets.SelectMultiple(
            options=[],
            description="Measurements",
            rows=8,
            style=STYLE,
            layout=WIDE,
        )
        self.button = widgets.Button(description="Check the table", button_style="primary")
        self.repeat_row = widgets.VBox()
        self.condition.observe(lambda _: self._conditions(), names="value")
        self.design.observe(lambda _: self._repeats(), names="value")
        choices = (self.condition, self.control, self.design, self.repeat, self.unit, self.features)
        for control in choices:
            control.observe(lambda _: self._outdated(), names="value")
        self.button.on_click(lambda _: self.check())
        data.on_change(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        """Offer the columns of the table loaded above; an example comes with its choices."""
        table = self.data.table
        self.declared = None
        self.output.clear_output()
        columns = [] if table is None else list(table)
        choices = [(self.CHOOSE, None), *((c, c) for c in columns)]
        self.condition.options, self.repeat.options = choices, choices
        self.features.options = [] if table is None else numeric_columns(table)
        self.features.value = ()
        self.condition.value = self.repeat.value = self.design.value = None
        self.unit.value = "row"
        if known := DECLARED.get(self.data.example_name or ""):
            self.condition.value = known["condition"]
            self.control.value = known["control"]
            self.design.value = known["design"]
            self.repeat.value = known["repeat"]
            self.unit.value = known["unit"]
            self.features.value = tuple(known["features"])
        self._repeats()
        self.changed()

    def _outdated(self) -> None:
        """Forget the check, and what was made from it, once a choice differs from it."""
        if self.declared is not None:
            self.declared = None
            self.output.clear_output()
            self.changed()

    def _conditions(self) -> None:
        """Offer the conditions of the column chosen as the control."""
        table, column = self.data.table, self.condition.value
        held: list[Any] = []
        if table is not None and column is not None:
            values = table[column].dropna()
            if not pd.api.types.is_numeric_dtype(values):
                values = values.astype(str).str.strip()
            held = sorted((v for v in values.unique() if v != ""), key=str)
        # A column of measurements has too many values to be the conditions.
        held = held if len(held) <= 200 else []
        self.control.options = [(self.CHOOSE, None), *((str(v), v) for v in held)]
        self.control.value = None

    def _repeats(self) -> None:
        needed = self.design.value in (PAIRED, UNPAIRED)
        self.repeat_row.children = [self.repeat] if needed else []

    def check(self) -> None:
        """Declare the table with these choices, and show what each condition holds."""

        def work() -> Any:
            table = self.data.table
            if table is None:
                raise ValueError("Load a table first, in the step above")
            wanted = {
                "the condition column": self.condition.value,
                "the control condition": self.control.value,
                "how the repeats are organised": self.design.value,
            }
            if self.design.value in (PAIRED, UNPAIRED):
                wanted["the repeat column"] = self.repeat.value
            if missing := [name for name, value in wanted.items() if value is None]:
                raise ValueError(f"Choose {', '.join(missing)}")
            if len(self.features.value) < self.min_features:
                raise ValueError(f"Choose at least {self.min_features} measurement(s) to analyse")
            declared = declare(
                table,
                features=self.features.value,
                condition=self.condition.value,
                control=self.control.value,
                design=self.design.value,
                repeat=self.repeat.value,
                unit=self.unit.value.strip() or "row",
            )
            note(f"Number of {declared.measured.units} per condition", "ok")
            show_table(counts(declared), index=True)
            for line in declared.notes:
                note(line)
            return declared

        self.declared = self.run(work)
        self.changed()

    def box(self) -> widgets.Widget:
        hint = widgets.HTML("<small>Ctrl or ⌘ + click selects several measurements</small>")
        chosen = [self.condition, self.control, self.design, self.repeat_row, self.unit]
        return widgets.VBox([*chosen, self.features, hint, self.button, self.output])


class ResultPanel(Panel):
    """Run an analysis of the declared table and show its figures and tables."""

    LABEL, BUSY = "Run", "Working…"

    def __init__(self, declared: DeclarePanel) -> None:
        super().__init__()
        self.source = declared
        self.results: Results | None = None
        self.button = widgets.Button(description=self.LABEL, button_style="success")
        self.button.on_click(lambda _: self.analyse())
        declared.on_change(self.reset)

    def reset(self) -> None:
        """Forget results of an earlier table or choice, so they are never read as current."""
        self.results = None
        self.output.clear_output()
        self.changed()

    def options(self) -> list[widgets.Widget]:
        """The controls above the button."""
        return []

    def compute(self) -> Results:
        """The analysis of ``self.source.declared``."""
        raise NotImplementedError

    def present(self, results: Results) -> None:
        """Display the results."""
        raise NotImplementedError

    def analyse(self) -> None:
        """Run the analysis; the button is off meanwhile."""

        def work() -> Results:
            if self.source.declared is None:
                raise ValueError("Check the table first, in the step above")
            results = self.compute()
            self.output.clear_output(wait=True)
            for line in results.notes:
                note(line)
            self.present(results)
            return results

        self.button.disabled = True
        try:
            self.results = self.run(work, busy=self.BUSY)
        finally:
            self.button.disabled = False
        self.changed()

    def box(self) -> widgets.Widget:
        return widgets.VBox([*self.options(), self.button, self.output])


def heading(text: str) -> None:
    """A heading inside a panel's output."""
    display(HTML(f"<h4 style='margin:16px 0 4px'>{html.escape(text)}</h4>"))


class ComparePanel(ResultPanel):
    """Plot every measurement and test each condition against the control."""

    LABEL, BUSY = "Plot and compare", "Plotting and testing: a few seconds per measurement…"

    def __init__(self, declared: DeclarePanel) -> None:
        self.normalise = widgets.Checkbox(
            value=False, description="Divide by the control mean", indent=False
        )
        super().__init__(declared)

    def options(self) -> list[widgets.Widget]:
        return [self.normalise]

    def compute(self) -> Results:
        return compare(self.source.declared, normalise=self.normalise.value)

    def present(self, results: Results) -> None:
        for figure in results.figures.values():
            display(Image(figure_png(figure), width=760))
        heading("Each condition against the control")
        if results.text:
            show_text(results.text)
        show_table(results.tables["tests"])
        if self.source.declared.repeat is not None:
            heading("The exploratory test on the rows")
            show_table(results.tables["feature_discovery"][EXPLORATORY])
        heading("Summary of each group")
        show_table(results.tables["summary"], rows=30)


class ExplorePanel(ResultPanel):
    """Map the rows on all their measurements and look for groups."""

    LABEL, BUSY = "Explore", "Mapping and looking for groups: up to a minute or two…"

    def compute(self) -> Results:
        return explore(self.source.declared)

    def present(self, results: Results) -> None:
        for figure in results.figures.values():
            display(Image(figure_png(figure), width=700))
        if "groups" in results.tables:
            heading("The groups")
            show_table(results.tables["groups"])
        if len(results.tables.get("group_tests", ())):
            heading("The share of each group, against the control")
            show_table(results.tables["group_tests"][SHARES])


class SavePanel(Panel):
    """Save the figures and tables of a result panel."""

    def __init__(self, source: ResultPanel, *, folder: str, archive: str) -> None:
        super().__init__()
        self.source, self.archive = source, archive
        self.folder = widgets.Text(
            value=folder, description="Results folder", style=STYLE, layout=WIDE
        )
        self.button = widgets.Button(description="Save the results", button_style="primary")
        self.button.on_click(lambda _: self.save())
        self.saved: Path | None = None
        source.on_change(self.output.clear_output)

    def save(self) -> None:
        """Write the results to the folder, and download the zip in Colab."""

        def work() -> Path:
            results = self.source.results
            if results is None:
                raise ValueError("There are no results yet: run the step above first")
            if not self.folder.value.strip():
                raise ValueError("Give a folder for the results")
            path = save_results(
                self.folder.value.strip(), results.figures, results.tables, archive=self.archive
            )
            note(f"Saved in {path.parent.resolve()}, and together in {path.name}", "ok")
            _download(path)
            return path

        self.saved = self.run(work)

    def box(self) -> widgets.Widget:
        return widgets.VBox([self.folder, self.button, self.output])


class ReportPanel(Panel):
    """Write MorphoCoverage's HTML report of the declared table."""

    BUSY = "Writing the report: often a minute, longer for a large table…"

    def __init__(self, declared: DeclarePanel, *, folder: str) -> None:
        super().__init__()
        self.source = declared
        self.folder = widgets.Text(
            value=folder, description="Report folder", style=STYLE, layout=WIDE
        )
        self.button = widgets.Button(
            description="Make the HTML report",
            button_style="primary",
            layout=widgets.Layout(width="200px"),
        )
        self.button.on_click(lambda _: self.make())
        self.saved: Path | None = None
        declared.on_change(self.reset)

    def _refused(self) -> bool:
        """Whether the report does not know the design declared."""
        declared = self.source.declared
        return declared is not None and declared.measured.design == INDEPENDENT

    def reset(self) -> None:
        """Forget the report of an earlier table or choice, and say when there can be none."""
        self.saved = None
        self.output.clear_output()
        self.button.disabled = self._refused()
        if self._refused():
            with self.output:
                note(NO_REPORT)

    def make(self) -> None:
        """Write the report, and download the page in Colab; the button is off meanwhile."""

        def work() -> Path:
            if self.source.declared is None:
                raise ValueError("Check the table first, in step 2")
            if not self.folder.value.strip():
                raise ValueError("Give a folder for the report")
            path = make_report(self.source.declared, self.folder.value.strip())
            self.output.clear_output(wait=True)
            note(f"Saved: {path.resolve()}. Open it in your browser.", "ok")
            _download(path)
            return path

        self.button.disabled = True
        try:
            self.saved = self.run(work, busy=self.BUSY)
        finally:
            self.button.disabled = self._refused()

    def box(self) -> widgets.Widget:
        return widgets.VBox([self.folder, self.button, self.output])


def _download(path: Path) -> None:
    """In Colab, whose files are deleted with the session, download the file too."""
    if in_colab():
        from google.colab import files

        files.download(str(path))


class TidyPanel(Panel):
    """Turn the loaded wide table into a tidy one, to save or to paste into a spreadsheet."""

    def __init__(self, data: DataPanel) -> None:
        super().__init__()
        self.data = data
        self.tidy: pd.DataFrame | None = None
        self.columns = widgets.SelectMultiple(
            options=[], description="Columns of values", rows=8, style=STYLE, layout=WIDE
        )
        self.keep = widgets.SelectMultiple(
            options=[], description="Other columns to keep", rows=4, style=STYLE, layout=WIDE
        )
        self.separator = widgets.Text(
            value="_R",
            description="Text before the repeat",
            placeholder="empty: the names hold no repeat",
            style=STYLE,
            layout=WIDE,
        )
        self.value = widgets.Text(
            value="Value", description="Name of the measurement", style=STYLE, layout=WIDE
        )
        self.names = widgets.Output()
        self.button = widgets.Button(description="Make the tidy table", button_style="success")
        self.folder = widgets.Text(
            value="Results", description="Results folder", style=STYLE, layout=WIDE
        )
        self.save_button = widgets.Button(description="Save as CSV", button_style="primary")
        self.copy = widgets.Textarea(
            layout=widgets.Layout(width="620px", max_width="98%", height="160px")
        )
        self.copy_hint = widgets.HTML()
        self.saving = widgets.Output()
        for control in (self.columns, self.separator):
            control.observe(lambda _: self._name_table(), names="value")
        self.button.on_click(lambda _: self.convert())
        self.save_button.on_click(lambda _: self.save())
        data.on_change(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        """Offer the columns of the table loaded above."""
        table = self.data.table
        self.tidy, self.copy.value, self.copy_hint.value = None, "", ""
        self.output.clear_output()
        self.saving.clear_output()
        numbers = [] if table is None else numeric_columns(table)
        self.columns.value = self.keep.value = ()
        self.columns.options = numbers
        self.keep.options = [] if table is None else list(table)
        if self.data.example_name is not None:
            self.columns.value = tuple(numbers)
        self._name_table()

    def _name_table(self) -> None:
        """Show how each column name is read before converting."""
        self.names.clear_output(wait=True)
        with self.names:
            if self.columns.value:
                show_table(split_names(self.columns.value, self.separator.value or None), rows=30)

    def convert(self) -> None:
        """Make the tidy table and its text to copy."""

        def work() -> pd.DataFrame:
            if self.data.table is None:
                raise ValueError("Load a table first, in the step above")
            tidy = wide_to_tidy(
                self.data.table,
                self.columns.value,
                separator=self.separator.value or None,
                value=self.value.value.strip() or "Value",
                keep=self.keep.value,
            )
            groups = tidy[CONDITION].nunique()
            repeats = f", {tidy[REPEAT].nunique()} repeats" if REPEAT in tidy else ""
            note(f"{len(tidy)} values: {groups} conditions{repeats}", "ok")
            for condition, lacking in uneven_repeats(tidy).items():
                note(f"{condition} has no repeat {', '.join(lacking)}", "warning")
            show_table(tidy, rows=PREVIEW_ROWS)
            return tidy

        self.saving.clear_output()
        self.tidy = self.run(work)
        self.copy.value = "" if self.tidy is None else to_clipboard_text(self.tidy)
        self.copy_hint.value = (
            ""
            if self.tidy is None
            else "To copy it: click in the box, Ctrl/⌘ + A, Ctrl/⌘ + C, then paste in Excel."
        )

    def save(self) -> None:
        """Write the tidy table as ``tidy_dataset.csv``."""
        self.saving.clear_output()
        with self.saving:
            if self.tidy is None:
                note("Make the tidy table first", "error")
                return
            try:
                folder = Path(self.folder.value.strip() or "Results").expanduser()
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "tidy_dataset.csv"
                self.tidy.to_csv(path, index=False)
            except OSError as error:
                note(str(error), "error")
                return
            note(f"Saved: {path.resolve()}", "ok")
            _download(path)

    def box(self) -> widgets.Widget:
        return widgets.VBox(
            [
                self.columns,
                self.separator,
                self.names,
                self.value,
                self.keep,
                self.button,
                self.output,
                self.copy_hint,
                self.copy,
                self.folder,
                self.save_button,
                self.saving,
            ]
        )


__all__ = [
    "ComparePanel",
    "DataPanel",
    "DeclarePanel",
    "ExplorePanel",
    "ReportPanel",
    "SavePanel",
    "TidyPanel",
]
