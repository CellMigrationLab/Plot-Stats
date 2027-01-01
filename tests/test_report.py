"""The HTML report: MorphoCoverage's page, with the results of the notebook."""

import numpy as np
import pandas as pd
import pytest

from plotstats import compare, declare, make_report
from plotstats.analysis import NONE, PAIRED, UNPAIRED
from plotstats.examples import DECLARED, MICE, MIGRATION, cell_migration, mouse_weights


@pytest.mark.parametrize("design", [PAIRED, UNPAIRED, NONE])
def test_the_report_gives_the_results_of_the_notebook(design, tmp_path):
    table = cell_migration()
    if design == UNPAIRED:
        table["Repeat"] = table["Condition"] + table["Repeat"].astype(str)
    if design == NONE:
        table = table[table["Repeat"] == 1]
    named = {**DECLARED[MIGRATION], "features": ["speed", "area"], "design": design}
    declared = declare(table, **named)
    page = make_report(declared, tmp_path / "report")
    text = page.read_text(encoding="utf-8")
    assert "Plot&amp;Stats report" in text and "Drug A" in text
    reported = pd.read_csv(page.parent / "figures" / "feature_discovery.csv")
    shown = compare(declared).tables["feature_discovery"]
    assert reported["evidence_level"].tolist() == shown["evidence_level"].tolist()
    for column in ("d", "p_cells", "p_paired"):
        np.testing.assert_allclose(reported[column], shown[column], rtol=1e-6)


def test_independent_samples_are_refused(tmp_path):
    with pytest.raises(ValueError, match="not available for independent samples"):
        make_report(declare(mouse_weights(), **DECLARED[MICE]), tmp_path)
    assert not list(tmp_path.iterdir())
