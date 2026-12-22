"""What the notebooks ask of MorphoCoverage: the declared table, its figures and its tests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from morphocoverage.workflows.measurements import (
    Measurements,
    compare_measurements,
    measurement_figures,
    measurement_tables,
    normalize_measurements,
)

PAIRED, UNPAIRED, REPLICATES = "paired", "unpaired", "replicates"
# The designs as the notebooks offer them, in words.
DESIGNS = {
    "Each repeat contains several conditions (paired)": PAIRED,
    "Each repeat contains one condition (unpaired)": UNPAIRED,
    "No repeats: each row is an independent replicate": REPLICATES,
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
    repeat = None if design == REPLICATES else repeat
    if design == REPLICATES and unit == "row":
        raise ValueError(
            "Say what one row is (mouse, well, cell…): it decides whether rows can be replicates"
        )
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
        kept, features=features, condition=condition, design=design, repeat=repeat, unit=unit
    )
    if len(measured.conditions) < 2:
        raise ValueError(f"The column {condition!r} holds one condition; two or more are needed")
    if control not in measured.conditions:
        raise ValueError(f"The control {control!r} is not in the column {condition!r}")
    for old, new in measured.renamed.items():
        notes.append(f"The measurement {old!r} is shown as {new!r}.")
    return Declaration(measured, control, condition, repeat, notes)


def replicate_note(measured: Measurements) -> str:
    """What counting each row as a replicate means for these rows, in words."""
    if measured.objects_without_repeats:
        return (
            f"The {measured.units} are not replicates of the experiment. Without a repeat column "
            "they are plotted and described, and no p-value is reported: only biological repeats "
            "can show that a difference is reproducible."
        )
    return (
        f"Each of the {measured.units} counts as an independent replicate. Rows sharing an "
        "animal, a dish or a day are not independent: choose a repeat column instead."
    )


def counts(declared: Declaration) -> pd.DataFrame:
    """The number of rows per condition (rows) and repeat (columns)."""
    fovs = declared.measured.fovs
    order = [declared.control, *(c for c in declared.measured.conditions if c != declared.control)]
    if REPEAT not in fovs:
        table = fovs[CONDITION].value_counts().reindex(order).rename("rows").to_frame()
    else:
        table = pd.crosstab(fovs[CONDITION], fovs[REPEAT]).reindex(order)
        table["total"] = table.sum(axis=1)
    return table.rename_axis(index=declared.condition, columns=declared.repeat).astype(int)


def balance(declared: Declaration) -> list[str]:
    """What the counts say about the design, in sentences; empty when nothing is uneven."""
    measured = declared.measured
    if measured.design == REPLICATES:
        few = [c for c, n in measured.fovs[CONDITION].value_counts().items() if n < 3]
        return [f"Fewer than 3 rows, so no test: {', '.join(map(str, few))}."] if few else []
    table = counts(declared).drop(columns="total")
    said = []
    if few := [str(c) for c, row in table.iterrows() if (row > 0).sum() < 3]:
        said.append(f"Fewer than 3 repeats, so no test across repeats: {', '.join(few)}.")
    if measured.design == PAIRED:
        lacking = [str(c) for c, row in table.iterrows() if (row == 0).any()]
        if lacking:
            said.append(f"Some repeats are missing for: {', '.join(lacking)}.")
    held = table.where(table > 0)
    uneven = [str(c) for c, row in held.iterrows() if row.max() > 1.25 * row.min()]
    if uneven:
        note = "Repeats hold different numbers of rows (more than 25% apart) for"
        said.append(f"{note}: {', '.join(uneven)}.")
    return said


def describe(declared: Declaration) -> pd.DataFrame:
    """Each measurement summarised per condition and repeat: n, mean, SD, quartiles and the
    shape of its distribution."""
    measured = declared.measured
    groups = [c for c in (CONDITION, REPEAT) if c in measured.fovs]
    rows = []
    for feature in measured.features:
        for key, values in measured.objects.groupby(groups, sort=True)[feature]:
            values = values.dropna()
            rows.append(
                {
                    "measurement": feature,
                    **dict(zip([declared.condition, declared.repeat], key, strict=False)),
                    "n": len(values),
                    "mean": values.mean(),
                    "sd": values.std(),
                    "sem": values.sem(),
                    "min": values.min(),
                    "q1": values.quantile(0.25),
                    "median": values.median(),
                    "q3": values.quantile(0.75),
                    "max": values.max(),
                    "variance": values.var(),
                    "skewness": values.skew(),
                    "kurtosis": values.kurt(),
                }
            )
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class Results:
    """What one run gives: ``figures`` and ``tables`` by the name they are saved under."""

    figures: dict[str, Figure]
    tables: dict[str, pd.DataFrame]
    notes: list[str] = field(default_factory=list)


def compare(
    declared: Declaration,
    *,
    normalise: bool = False,
    summary: str = "median",
    random_state: int = 0,
) -> Results:
    """The figures of every measurement and each condition tested against the control.

    ``normalise`` draws and tests the values divided by the control mean, per repeat when
    the repeats are paired. The tables: ``tests`` (the result to report), ``row_tests``
    (exploratory: paired designs, and cells without repeats), ``summary`` and ``pairs`` (every
    pair of conditions, as in the matrices under the figures)."""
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
    if len(found.row_tests):
        tables["row_tests"] = found.row_tests
    pairs = [f.pairwise for f in figures.values() if hasattr(f, "pairwise")]
    if pairs:
        tables["pairs"] = pd.concat(pairs, ignore_index=True)
    notes = list(declared.notes)
    if normalise:
        whose = "of its repeat" if measured.design == PAIRED else "of all its rows"
        notes.append(f"Each value is divided by the mean of {declared.control} {whose}.")
    return Results(figures, tables, notes)


def in_words(row: Any, units: str = "rows") -> str:
    """One comparison of the ``tests`` table as a sentence; ``units``: the rows in words."""
    pair = f"{row.feature}: {row.condition} vs {row.control}"
    if not np.isfinite(row.effect):
        return f"{pair}: {row.status}."
    if row.values == "fold change":
        change = f"× {row.effect:.3g}"
    else:
        change = f"{row.effect:+.3g}"
    if not np.isfinite(row.p):
        return f"{pair}: {change}; {row.status}."
    if row.q <= 0.05:
        says = "different"
    elif row.p <= 0.05:
        says = "not significant once adjusted for the number of tests"
    else:
        says = "no difference shown (which does not prove there is none)"
    many = "repeats" if row.replicate == "repeat" else units
    n = f"{row.n}" if row.test.startswith("paired") else f"{row.n} and {row.control_n}"
    return (
        f"{pair}: {change} (95% interval {row.ci_low:.3g} to {row.ci_high:.3g}), "
        f"{row.test} on {n} {many}, p {_p(row.p)}, adjusted p {_p(row.q)}: {says}."
    )


def _p(p: float) -> str:
    return "< 0.001" if p < 0.001 else f"{p:.2g}"
