"""Read a table: CSV, TSV, Excel, text pasted from a spreadsheet, or a GraphPad Prism file."""

from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from itertools import count, cycle
from pathlib import Path

import numpy as np
import pandas as pd

EXCEL = (".xlsx", ".xlsm")
TEXT = (".csv", ".tsv", ".txt", ".csv.gz", ".tsv.gz", ".txt.gz")
PRISM = (".pzfx",)
SUFFIXES = (*TEXT, *EXCEL, *PRISM)
_PRISM_SPACE = "http://graphpad.com/prism/Prism.htm"


class TableError(ValueError):
    """A file or a pasted text that cannot be read as a table, with what to do about it."""


def _named(source: str | Path, name: str | None) -> str:
    return (name or str(source)).lower()


def read_table(
    source: str | Path | bytes, *, name: str | None = None, sheet: str | None = None
) -> pd.DataFrame:
    """The table in ``source``: a path, or a file's bytes with its ``name``. ``sheet`` names
    an Excel sheet, or a table of a Prism file (default: the first)."""
    kind = _named("" if isinstance(source, bytes) else source, name)
    if not isinstance(source, bytes):
        path = Path(source).expanduser()
        if not path.is_file():
            raise TableError(f"There is no file at {path}")
        source = path.read_bytes()
    if kind.endswith(EXCEL):
        table = pd.read_excel(io.BytesIO(source), sheet_name=sheet or 0)
    elif kind.endswith(PRISM):
        tables = read_pzfx(source)
        if sheet is not None and sheet not in tables:
            raise TableError(f"The Prism file has no table named {sheet!r}")
        table = tables[sheet if sheet is not None else next(iter(tables))]
    elif kind.endswith(TEXT):
        if kind.endswith(".gz"):
            import gzip

            source = gzip.decompress(source)
        table = read_text(_decoded(source))
    else:
        raise TableError(f"Plot&Stats reads {', '.join(SUFFIXES)} files, not {kind or 'this one'}")
    return cleaned(table)


def _decoded(data: bytes) -> str:
    """The text of a CSV file: UTF-8, UTF-16 as Excel's "Unicode text", or Windows-1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _delimiter(header: str) -> str:
    """The separator of the header line: the one of tab, semicolon and comma that splits it
    into the most columns, quoted names respected. A comma beside semicolons is a decimal."""
    widths = {d: len(next(csv.reader([header], delimiter=d), [])) for d in ("\t", ";", ",")}
    return max(widths, key=lambda d: widths[d])


def read_text(text: str) -> pd.DataFrame:
    """A table from text: a CSV or TSV file, or cells pasted from a spreadsheet. Decimal
    commas are read as numbers unless the comma separates the columns."""
    text = text.strip("\r\n")
    if not text.strip():
        raise TableError("There is no text to read: paste the cells, with their header row")
    delimiter = _delimiter(text.splitlines()[0])
    try:
        table = pd.read_csv(io.StringIO(text), sep=delimiter)
    except pd.errors.ParserError as error:
        raise TableError(f"The text is not a regular table: {error}") from error
    return table if delimiter == "," else _decimal_commas(table)


def _decimal_commas(table: pd.DataFrame) -> pd.DataFrame:
    """Columns written entirely as ``12,5`` turned into numbers; other text is kept."""
    table = table.copy()
    for column in table.columns[~table.dtypes.map(pd.api.types.is_numeric_dtype)]:
        written = table[column].dropna().astype(str).str.strip()
        if len(written) and written.str.fullmatch(r"[+-]?\d+(,\d+)?([eE][+-]?\d+)?").all():
            values = table[column].astype("string").str.strip().str.replace(",", ".")
            table[column] = pd.to_numeric(values).astype(float)
    return table


def cleaned(table: pd.DataFrame) -> pd.DataFrame:
    """The table without its entirely empty rows and unnamed empty columns, its column names
    as text without surrounding spaces."""
    table = table.dropna(how="all")
    table = table.set_axis([str(c).strip() for c in table.columns], axis=1)
    unnamed = [c.startswith("Unnamed:") for c in table.columns]
    empty = table.isna().all().to_numpy()
    return table.loc[:, ~(np.array(unnamed, dtype=bool) & empty)].reset_index(drop=True)


def sheet_names(source: str | Path | bytes, *, name: str | None = None) -> list[str]:
    """The sheets of an Excel file or the tables of a Prism file; none for other files."""
    kind = _named("" if isinstance(source, bytes) else source, name)
    if not kind.endswith((*EXCEL, *PRISM)):
        return []
    data = source if isinstance(source, bytes) else Path(source).expanduser().read_bytes()
    if kind.endswith(PRISM):
        return list(read_pzfx(data))
    with pd.ExcelFile(io.BytesIO(data)) as book:
        return [str(sheet) for sheet in book.sheet_names]


# --- GraphPad Prism -----------------------------------------------------------


def _text(element: ET.Element | None) -> str:
    return "" if element is None else "".join(element.itertext())


def _cells(subcolumn: ET.Element, space: str) -> list[float | str | None]:
    """A subcolumn's cells; an excluded or empty one is missing."""
    values: list[float | str | None] = []
    for cell in subcolumn.findall(f"{space}d"):
        written = _text(cell).strip()
        if cell.get("Excluded") == "1" or not written:
            values.append(None)
            continue
        try:
            values.append(float(written.replace(",", ".")))
        except ValueError:
            values.append(written)
    return values


def _parts(yformat: str | None) -> Iterator[str]:
    """The names of a column's subcolumns: replicates numbered from 1, or what Prism holds."""
    if yformat == "SEN":
        return cycle(["Mean", "SEM", "N"])
    if yformat == "upper-lower-limits":
        return cycle(["Mean", "Lower", "Upper"])
    return map(str, count(1))


def _prism_table(table: ET.Element, space: str) -> pd.DataFrame:
    if (kind := table.get("TableType")) not in ("XY", "TwoWay", "OneWay"):
        raise TableError(f"it is a {kind} table")
    columns: list[tuple[str, list]] = []
    titles = table.find(f"{space}RowTitlesColumn/{space}Subcolumn")
    if titles is not None and any(written := [_text(d) for d in titles.findall(f"{space}d")]):
        columns.append(("Row", written))
    for tag in ("XColumn", "XAdvancedColumn", "YColumn", "YAdvancedColumn"):
        for column in table.findall(f"{space}{tag}"):
            title = _text(column.find(f"{space}Title")).strip()
            held = column.findall(f"{space}Subcolumn")
            names = _parts(table.get("YFormat") if tag.startswith("Y") else None)
            for subcolumn, part in zip(held, names, strict=False):
                # One subcolumn is the column itself; several are its replicates.
                name = title if len(held) == 1 else f"{title}_{part}"
                columns.append((name, _cells(subcolumn, space)))
    taken: dict[str, int] = {}
    series = {}
    for name, values in columns:
        taken[name] = taken.get(name, 0) + 1
        unique = name if taken[name] == 1 else f"{name} ({taken[name]})"
        series[unique] = pd.Series(values, dtype=object).infer_objects()
    return pd.DataFrame(series)


def read_pzfx(source: str | Path | bytes) -> dict[str, pd.DataFrame]:
    """Every data table of a GraphPad Prism ``.pzfx`` file, by its title. Excluded values are
    missing; row titles are the column ``Row``. A kind of table Plot&Stats cannot read is
    left out, unless the file has no other."""
    data = source if isinstance(source, bytes) else Path(source).expanduser().read_bytes()
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise TableError("This is not a .pzfx file (Prism's .pzf and .prism differ)") from error
    space = f"{{{_PRISM_SPACE}}}" if root.tag.startswith("{") else ""
    if root.tag != f"{space}GraphPadPrismFile":
        raise TableError("This is not a GraphPad Prism file")
    if (version := root.get("PrismXMLVersion")) != "5.00":
        raise TableError(f"Plot&Stats reads Prism XML version 5.00, not {version}")
    tables: dict[str, pd.DataFrame] = {}
    refused = []
    for number, table in enumerate(root.findall(f"{space}Table"), start=1):
        title = _text(table.find(f"{space}Title")).strip() or f"Table {number}"
        name = title if title not in tables else f"{title} ({number})"
        try:
            tables[name] = _prism_table(table, space)
        except TableError as error:
            refused.append(f"{title}: {error}")
    if not tables:
        raise TableError("No table to read in this Prism file. " + "; ".join(refused))
    return tables
