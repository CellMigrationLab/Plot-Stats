"""The declared table, its comparison and its exploration."""

import zipfile

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from plotstats import compare, counts, declare, describe, explore, save_results
from plotstats.analysis import INDEPENDENT, NONE, UNPAIRED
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


def test_independent_samples_get_welch_s_test():
    table = mouse_weights()
    found = compare(declare(table, **DECLARED[MICE])).tables["tests"]
    row = found.iloc[0]
    sides = [np.log(table.loc[table["Diet"] == d, "weight_g"]) for d in (row.condition, "Chow")]
    assert row.p == pytest.approx(stats.ttest_ind(*sides, equal_var=False).pvalue)
    assert (row.n, row.control_n, row.replicate) == (12, 12, "mouse")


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


def test_the_figure_shows_the_p_of_the_table():
    found = compare(_migration(features=["speed", "area"]))
    pairs = found.tables["pairs"]
    pairs = pairs[pairs["first"] == "Control"].set_index("feature")["p_paired"]
    for feature, rows in found.tables["tests"].groupby("feature"):
        np.testing.assert_allclose(sorted(pairs[feature]), sorted(rows["p"]))


def test_the_example_s_fast_group_is_found_and_shared_out():
    declared = declare(cell_migration(), **DECLARED[MIGRATION])
    found = explore(declared)
    assert set(found.figures) == {"pca", "umap", "pca_groups", "umap_groups", "group_shares"}
    rows = found.tables["rows_with_groups"]
    by = rows["group"].eq("G1").groupby(rows["Condition"]).mean()
    assert by["Drug A"] > 3 * by["Control"]
    assert len(found.tables["rows_with_groups"]) == len(cell_migration())
    # The shares MorphoCoverage counts are those of the rows saved.
    shares = found.tables["group_shares"].groupby("condition")[["in_group", "observations"]].sum()
    np.testing.assert_allclose((shares["in_group"] / shares["observations"])[by.index], by)
    tests = found.tables["group_tests"].set_index("condition")
    assert tests.loc["Drug A", "p_paired"] <= 0.05 < tests.loc["Drug B", "p_paired"]


@pytest.mark.parametrize("design", [UNPAIRED, NONE, INDEPENDENT])
def test_without_paired_repeats_the_shares_are_shown_and_not_tested(design):
    table = cell_migration()
    table["Repeat"] = table["Condition"] + table["Repeat"].astype(str)
    found = explore(declare(table, **{**DECLARED[MIGRATION], "design": design}))
    assert "Not tested" in found.figures["group_shares"].legend_artist.get_text()
    tests = found.tables["group_tests"]
    assert tests.empty or tests["p_paired"].isna().all()


def test_a_table_without_groups_says_so():
    found = explore(declare(mouse_weights(), **DECLARED[MICE]))
    assert "group_shares" not in found.figures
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


def test_the_cells_of_one_day_get_morphocoverage_s_comparison():
    table = cell_migration()
    one = table[table["Repeat"] == 1]
    named = {**DECLARED[MIGRATION], "features": ["speed"]}
    found = compare(declare(one, **{**named, "design": NONE, "repeat": None}))
    row = found.tables["tests"].iloc[0]
    assert (row["evidence_level"], row["status"]) == ("exploratory", "ok") and row["p"] <= 0.05
    assert "it does not show that the difference is reproducible" in " ".join(found.text.split())
    # Declared as one paired repeat, the same comparison with the same shuffles.
    paired = compare(declare(one, **named)).tables["feature_discovery"]
    assert paired["p_cells"].tolist() == found.tables["tests"]["p"].tolist()


def test_paired_repeats_get_both_tests_and_the_evidence_level():
    found = compare(declare(cell_migration(), **{**DECLARED[MIGRATION], "features": ["speed"]}))
    screen = found.tables["feature_discovery"]
    np.testing.assert_allclose(screen["p_paired"], found.tables["tests"]["p"])
    assert screen["evidence_level"].tolist() == ["reproducible", "not a candidate"]
    assert "Reproducible across repeats" in found.text


def test_unpaired_repeats_get_the_exploratory_test_too():
    table = cell_migration()
    table["Repeat"] = table["Condition"] + table["Repeat"].astype(str)
    named = {**DECLARED[MIGRATION], "features": ["speed"], "design": "unpaired"}
    found = compare(declare(table, **named))
    assert found.tables["tests"]["evidence_level"].tolist() == ["reproducible", "not a candidate"]
    assert found.tables["feature_discovery"]["p_cells"].notna().all() and found.text


def test_a_blot_is_judged_on_its_repeats_alone():
    lanes = cell_migration().groupby(["Condition", "Repeat"], as_index=False)["speed"].mean()
    named = {**DECLARED[MIGRATION], "features": ["speed"], "unit": "lane"}
    row = compare(declare(lanes, **named)).tables["tests"].iloc[0]
    assert (row["test"], row["evidence_level"]) == ("paired t-test", "reproducible")
    assert "exploratory test not run" in row["evidence_note"]
