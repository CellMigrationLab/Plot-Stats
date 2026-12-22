"""The declared table, its comparison and its exploration."""

import zipfile

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from plotstats import compare, counts, declare, describe, explore, save_results
from plotstats.analysis import balance, in_words, replicate_note
from plotstats.examples import DECLARED, MICE, MIGRATION, cell_migration, mouse_weights


def _migration(**changes):
    table = cell_migration().rename(columns={"Condition": "Group", "Repeat": "Day"})
    given = {"condition": "Group", "repeat": "Day", "features": ["speed"], **changes}
    return declare(table, control="Control", design=given.pop("design", "paired"), **given)


def test_the_tests_are_those_of_scipy():
    table = cell_migration()
    found = compare(declare(table, **{**DECLARED[MIGRATION], "features": ["speed"]}))
    means = np.log(table.groupby(["Condition", "Repeat"])["speed"].mean()).unstack("Condition")
    for row in found.tables["tests"].itertuples():
        expected = stats.ttest_rel(means[row.condition], means["Control"]).pvalue
        assert row.p == pytest.approx(expected)


def test_rows_that_are_replicates_get_welch_s_test():
    table = mouse_weights()
    found = compare(declare(table, **DECLARED[MICE])).tables["tests"]
    row = found.iloc[0]
    sides = [np.log(table.loc[table["Diet"] == d, "weight_g"]) for d in (row.condition, "Chow")]
    assert row.p == pytest.approx(stats.ttest_ind(*sides, equal_var=False).pvalue)
    assert "12 and 12 mice" in in_words(next(found.itertuples()), "mice")


def test_rows_without_a_condition_or_repeat_are_counted_and_left_out():
    table = cell_migration()
    table["Repeat"] = table["Repeat"].astype(float)
    table.loc[0, "Condition"], table.loc[1, "Condition"], table.loc[2, "Repeat"] = None, "  ", None
    declared = declare(table, **DECLARED[MIGRATION])
    assert "3 of" in declared.notes[0]
    assert list(counts(declared).columns) == [1, 2, 3, 4, 5, "total"]


def test_spaces_around_a_condition_do_not_make_another_one():
    table = cell_migration()
    table.loc[0, "Condition"] = "Control "
    assert len(counts(declare(table, **DECLARED[MIGRATION]))) == 3


def test_infinite_values_are_missing():
    table = cell_migration()
    table.loc[0, "speed"] = np.inf
    declared = declare(table, **DECLARED[MIGRATION])
    assert "1 infinite" in declared.notes[0]
    assert describe(declared)["n"].max() < len(table)


def test_uneven_repeats_are_said():
    assert any("different numbers" in line for line in balance(_migration()))
    table = cell_migration().query("Repeat < 3")
    said = balance(declare(table, **DECLARED[MIGRATION]))
    assert any("Fewer than 3 repeats" in line for line in said)


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"repeat": "Group"}, "two different columns"),
        ({"repeat": "Week"}, "no column 'Week'"),
        ({"features": ["Group"]}, "not numbers|cannot be both"),
    ],
)
def test_a_wrong_choice_is_explained(changes, words):
    with pytest.raises(ValueError, match=words):
        _migration(**changes)


def test_normalised_values_give_the_same_fold_change():
    raw, relative = (compare(_migration(), normalise=n).tables["tests"] for n in (False, True))
    np.testing.assert_allclose(raw["effect"], relative["effect"])
    np.testing.assert_allclose(raw["p"], relative["p"])


def test_the_example_s_fast_group_is_found_and_shared_out():
    declared = declare(cell_migration(), **DECLARED[MIGRATION])
    found = explore(declared)
    assert {"pca", "umap", "groups", "groups_in_conditions"} <= set(found.figures)
    shares = found.tables["groups_in_conditions"]
    np.testing.assert_allclose(shares[["P1", "G1"]].sum(axis=1), 1, atol=0.05)
    by = shares.groupby("Condition")["G1"].mean()
    assert by["Drug A"] > 3 * by["Control"]
    assert len(found.tables["rows_with_groups"]) == len(cell_migration())


def test_a_table_without_groups_says_so():
    found = explore(declare(mouse_weights(), **DECLARED[MICE]))
    assert "groups" not in found.figures
    assert any("group" in line for line in found.notes)


def test_saved_results_hold_every_figure_and_table(tmp_path):
    other = tmp_path / "mine.csv"
    other.write_text("kept")
    found = compare(_migration(features=["speed", "area"]))
    tables = {**found.tables, "Tests": pd.DataFrame({"a": [1]})}
    path = save_results(tmp_path, found.figures, tables)
    names = zipfile.ZipFile(path).namelist()
    assert {"speed.pdf", "speed.png", "area.pdf", "tests.csv", "Tests_2.csv"} <= set(names)
    assert "mine.csv" not in names and other.read_text() == "kept"


def test_cells_without_repeats_get_no_p():
    named = {**DECLARED[MIGRATION], "repeat": None, "design": "replicates", "features": ["speed"]}
    declared = declare(cell_migration(), **named)
    found = compare(declared)
    assert found.tables["tests"]["p"].isna().all() and len(found.tables["row_tests"])
    said = in_words(next(found.tables["tests"].itertuples()), "cells")
    assert said.endswith("not tested: no biological repeats declared.")
    assert "no p-value is reported" in replicate_note(declared.measured)
    mice = declare(mouse_weights(), **DECLARED[MICE]).measured
    assert "independent replicate" in replicate_note(mice)


def test_rows_counted_as_replicates_must_be_named():
    with pytest.raises(ValueError, match="Say what one row is"):
        declare(mouse_weights(), **{**DECLARED[MICE], "unit": "row"})
