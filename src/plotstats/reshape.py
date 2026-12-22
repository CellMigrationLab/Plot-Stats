"""Wide to tidy: one column per condition and repeat becomes one row per value."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

CONDITION, REPEAT, VALUE = "Condition", "Repeat", "Value"


def split_names(columns: Sequence[str], separator: str | None) -> pd.DataFrame:
    """What each column name says: its condition and its repeat, split at the last
    ``separator`` (``Control_R1`` at ``_R``). Without a separator in the name, the whole name
    is the condition and the repeat is missing."""
    rows = []
    for column in columns:
        condition, found, repeat = str(column).rpartition(separator) if separator else ("", "", "")
        whole = not (found and condition and repeat.strip())
        rows.append((column, str(column) if whole else condition, None if whole else repeat))
    return pd.DataFrame(rows, columns=["Column", CONDITION, REPEAT], dtype=object)


def wide_to_tidy(
    table: pd.DataFrame,
    columns: Sequence[str],
    *,
    separator: str | None = "_R",
    value: str = VALUE,
    keep: Sequence[str] = (),
) -> pd.DataFrame:
    """One row per value of ``columns``, with its condition and its repeat
    (``split_names``), empty cells left out. ``keep`` names columns copied beside each value.
    The names must all hold a repeat, or none of them: a mix is refused."""
    columns, keep = list(columns), list(keep)
    if not columns:
        raise ValueError("Choose the columns that hold the values")
    if clash := sorted({CONDITION, REPEAT, value} & set(keep)):
        raise ValueError(f"The kept column {clash[0]!r} has the name of a new column")
    names = split_names(columns, separator)
    without = names.loc[names[REPEAT].isna(), "Column"].tolist()
    if without and len(without) < len(columns):
        raise ValueError(
            f"These column names hold no repeat after {separator!r}: {', '.join(without)}. "
            "Rename them, or leave them out"
        )
    text = [c for c in columns if not pd.api.types.is_numeric_dtype(table[c])]
    if text := [c for c in text if table[c].notna().any()]:
        raise ValueError(f"These columns do not hold numbers only: {', '.join(text)}")
    parts = []
    for row in names.itertuples(index=False):
        part = table[keep].copy()
        part[CONDITION] = row.Condition
        if not without:
            part[REPEAT] = row.Repeat
        part[value] = table[row.Column].astype(float)
        parts.append(part[part[value].notna()])
    tidy = pd.concat(parts, ignore_index=True)
    order = [CONDITION, *([] if without else [REPEAT]), *keep, value]
    return tidy[order]


def uneven_repeats(tidy: pd.DataFrame) -> dict[str, list[str]]:
    """The repeats each condition lacks and another one holds; empty when they all match."""
    if REPEAT not in tidy:
        return {}
    held = tidy.groupby(CONDITION, sort=False)[REPEAT].agg(set)
    every = set().union(*held)
    return {c: sorted(every - repeats) for c, repeats in held.items() if every - repeats}
