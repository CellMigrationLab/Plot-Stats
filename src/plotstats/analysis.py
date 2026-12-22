"""What the notebooks ask of MorphoCoverage: the declared table, its figures and its tests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from morphocoverage.sampling_unit.discovery import feature_discovery
from morphocoverage.statistics import describe as descriptors
from morphocoverage.workflows.measurements import (
    Measurements,
    compare_measurements,
    measurement_figures,
    measurement_tables,
    normalize_measurements,
)

PAIRED, UNPAIRED, INDEPENDENT = "paired", "unpaired", "independent"
NONE = "none"  # no biological repeat declared: MorphoCoverage is given no design
# The designs as the notebooks offer them, in words.
DESIGNS = {
    "Each repeat contains several conditions (paired)": PAIRED,
    "Each repeat contains one condition (unpaired)": UNPAIRED,
    "No repeats, such as the cells of one day": NONE,
    "Each row is an independent sample, such as one mouse": INDEPENDENT,
}
CONDITION, REPEAT = "condition", "biological_repeat"


@dataclass(frozen=True)
class Declaration:
    """The table as the user declared it: ``measured`` (MorphoCoverage's tables), the
    ``control``, the user's names of the ``condition`` and ``repeat`` columns, and ``notes``
    on what was left out or renamed."""

    measured: Measurements
    control: Any
    condition: str
    repeat: str | None
    notes: list[str] = field(default_factory=list)


def _label(value: Any) -> Any:
    """A whole number read as ``1.0`` written ``1`` (a repeat column with empty cells)."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def declare(
    table: pd.DataFrame,
    *,
    features: Sequence[str],
    condition: str,
    control: Any,
    design: str,
    repeat: str | None = None,
    unit: str = "row",
) -> Declaration:
    """The ``table`` with what the user says about it. Rows without a condition or a repeat
    are left out, and counted in the notes."""
    repeat = repeat if design in (PAIRED, UNPAIRED) else None
    if repeat == condition:
        raise ValueError("The condition and the repeat are two different columns")
    named = [c for c in (condition, repeat) if c is not None]
    if absent := [c for c in named if c not in table]:
        raise ValueError(f"The table has no column {absent[0]!r}")
    kept = table.copy()
    for column in named:
        if not pd.api.types.is_numeric_dtype(kept[column]):
            text = kept[column].astype("string").str.strip()
            kept[column] = text.where(text != "").astype(object)
    whole = kept[named].notna().all(axis=1)
    kept = kept[whole]
    if kept.empty:
        raise ValueError(f"No row holds a value in {' and '.join(named)}")
    for column in named:
        kept[column] = pd.Series([_label(v) for v in kept[column]], kept.index, dtype=object)
    notes = []
    if left := int((~whole).sum()):
        notes.append(f"{left} of {len(table)} rows have no {' or '.join(named)}: left out.")
    numbers = [f for f in features if not pd.api.types.is_numeric_dtype(kept[f])]
    if numbers:
        raise ValueError(f"These measurements are not numbers: {', '.join(numbers)}")
    endless = np.isinf(kept[list(features)].to_numpy(dtype=float))
    if endless.any():
        kept[list(features)] = kept[list(features)].astype(float).mask(endless)
        notes.append(f"{int(endless.sum())} infinite values: read as missing.")
    if empty := [f for f in features if kept[f].isna().all()]:
        raise ValueError(f"These measurements hold no value: {', '.join(empty)}")
    measured = measurement_tables(
        kept,
        features=features,
        condition=condition,
        design=None if design == NONE else design,
        repeat=repeat,
        unit=unit,
    )
    if len(measured.conditions) < 2:
        raise ValueError(f"The column {condition!r} holds one condition; two or more are needed")
    if control not in measured.conditions:
        raise ValueError(f"The control {control!r} is not in the column {condition!r}")
    for old, new in measured.renamed.items():
        notes.append(f"The measurement {old!r} is shown as {new!r}.")
    return Declaration(measured, control, condition, repeat, notes)


def counts(declared: Declaration) -> pd.DataFrame:
    """The number of rows per condition (rows) and repeat (columns)."""
    fovs = declared.measured.fovs
    order = [declared.control, *(c for c in declared.measured.conditions if c != declared.control)]
    if declared.repeat is None:
        table = fovs[CONDITION].value_counts().reindex(order).rename("rows").to_frame()
    else:
        table = pd.crosstab(fovs[CONDITION], fovs[REPEAT]).reindex(order)
        table["total"] = table.sum(axis=1)
    return table.rename_axis(index=declared.condition, columns=declared.repeat).astype(int)


def describe(declared: Declaration) -> pd.DataFrame:
    """Each measurement per condition and repeat: the rows, and MorphoCoverage's descriptors
    (mean, SD, median, interquartile range)."""
    measured = declared.measured
    groups = {CONDITION: declared.condition}
    if declared.repeat is not None:
        groups[REPEAT] = declared.repeat
    rows = []
    for feature in measured.features:
        for key, values in measured.objects.groupby(list(groups), sort=True)[feature]:
            known = values.dropna().to_numpy(dtype=float)
            named = dict(zip(groups.values(), key, strict=True))
            rows.append({"measurement": feature, **named, "n": len(known), **descriptors(known)})
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class Results:
    """What one run gives: ``figures`` and ``tables`` by the name they are saved under, and
    ``text``, MorphoCoverage's own reading of them."""

    figures: dict[str, Figure]
    tables: dict[str, pd.DataFrame]
    notes: list[str] = field(default_factory=list)
    text: str = ""


def compare(
    declared: Declaration,
    *,
    normalise: bool = False,
    summary: str = "median",
    random_state: int = 0,
) -> Results:
    """The figures of every measurement and each condition tested against the control.

    ``normalise`` draws and tests the values divided by the control mean, per repeat when
    the repeats are paired. The tables: ``tests`` (``compare_measurements``),
    ``feature_discovery`` (the exploratory and the reproducibility test of each measurement
    with their evidence level, for paired repeats and for no repeat), ``summary`` and
    ``pairs`` (every pair of conditions, as in the matrices under the figures)."""
    measured = declared.measured
    if normalise:
        measured = normalize_measurements(measured, declared.control)
    drawn = measurement_figures(
        measured, control=declared.control, summary=summary, random_state=random_state
    )
    figures = {
        feature if len(parts) == 1 else f"{feature} part {i}": figure
        for feature, parts in drawn.items()
        for i, figure in enumerate(parts, start=1)
    }
    found = compare_measurements(measured, declared.control, random_state=random_state)
    shown = Declaration(measured, declared.control, declared.condition, declared.repeat)
    tables = {"tests": found.tests, "summary": describe(shown)}
    screen = found.discovery
    if measured.design == PAIRED:
        screen = feature_discovery(
            measured.objects,
            measured.fovs,
            features=measured.features,
            control={CONDITION: declared.control},
            random_state=random_state,
            **measured.common,
        )
    if screen is not None:
        tables["feature_discovery"] = screen.tests
    pairs = [f.pairwise for f in figures.values() if hasattr(f, "pairwise")]
    if pairs:
        tables["pairs"] = pd.concat(pairs, ignore_index=True)
    notes = list(declared.notes)
    if normalise:
        whose = "of its repeat" if measured.design == PAIRED else "of all its rows"
        notes.append(f"Each value is divided by the mean of {declared.control} {whose}.")
    return Results(figures, tables, notes, "" if screen is None else screen.summary())
