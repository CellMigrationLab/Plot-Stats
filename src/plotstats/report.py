"""MorphoCoverage's report of the declared table, as one HTML page."""

from __future__ import annotations

from pathlib import Path

from morphocoverage.workflows import html_report, report
from morphocoverage.workflows.setup import Setup

from .analysis import CONDITION, INDEPENDENT, PAIRED, UNPAIRED, Declaration

NO_REPORT = (
    "The HTML report is not available for independent samples: it would count every sample as one "
    "repeat. Use the results above."
)


def make_report(declared: Declaration, folder: str | Path, *, random_state: int = 0) -> Path:
    """Write ``report.html`` and its figures to ``folder``; returns the page's path.

    The page is one file that opens in any browser. It reads the values as loaded, and runs the
    tests of ``compare``."""
    measured = declared.measured
    if measured.design == INDEPENDENT:
        raise ValueError(NO_REPORT)
    rows = measured.objects.drop(columns="measurement_id", errors="ignore")
    setup = Setup(
        readout=measured.features[0],
        features=measured.features,
        control={CONDITION: declared.control},
        design=UNPAIRED if measured.design == UNPAIRED else PAIRED,
        observation_unit=measured.unit,
        random_state=random_state,
    )
    return html_report(
        report(rows, None, setup),
        rows,
        None,
        Path(folder).expanduser(),
        title="Plot&Stats report",
        notes=declared.notes,
    )
