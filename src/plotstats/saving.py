"""Save results: figures as PDF and PNG, tables as CSV, and one zip of them all."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure


def file_name(name: str) -> str:
    """``name`` as a file name every system accepts."""
    return re.sub(r"[^\w.()+-]+", "_", name).strip("._") or "result"


def save_results(
    folder: str | Path,
    figures: Mapping[str, Figure],
    tables: Mapping[str, pd.DataFrame],
    *,
    archive: str = "results",
) -> Path:
    """Write every figure (PDF and PNG) and table (CSV) to ``folder``, then a zip of the files
    just written; returns the zip's path. Files of an earlier run with the same names are
    replaced, and no other file is touched."""
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def place(name: str, suffix: str) -> Path:
        stem, number = file_name(name), 1
        path = folder / f"{stem}{suffix}"
        # Case ignored, as on Windows and macOS.
        while str(path).lower() in {str(p).lower() for p in written}:
            number += 1
            path = folder / f"{stem}_{number}{suffix}"
        written.append(path)
        return path

    for name, figure in figures.items():
        figure.savefig(place(name, ".pdf"))
        figure.savefig(place(name, ".png"), dpi=200)
    for name, table in tables.items():
        table.to_csv(place(name, ".csv"), index=False)
    path = folder / f"{file_name(archive)}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
        for file in written:
            bundle.write(file, arcname=file.name)
    return path


def to_clipboard_text(table: pd.DataFrame) -> str:
    """The table as tab-separated text, which Excel and Prism paste into cells."""
    return table.to_csv(sep="\t", index=False, lineterminator="\n")
