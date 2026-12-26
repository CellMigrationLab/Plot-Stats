"""Wide to tidy, as the old notebook did it."""

import pandas as pd
import pytest

from plotstats.examples import wide
from plotstats.reshape import split_names, uneven_repeats, wide_to_tidy


def test_the_example_matches_the_old_notebook():
    table = wide()
    tidy = wide_to_tidy(table, list(table))
    # The old notebook: melt, then rsplit("_R", n=1) and dropna.
    old = table.melt(var_name="name", value_name="Value").dropna()
    old[["Condition", "Repeat"]] = old["name"].str.rsplit("_R", n=1, expand=True)
    expected = old[["Condition", "Repeat", "Value"]].reset_index(drop=True)
    pd.testing.assert_frame_equal(tidy, expected, check_dtype=False)


def test_the_last_separator_splits_the_name():
    names = split_names(["RNA_R1_R2", "plain", "x_R"], "_R")
    assert names["Condition"].tolist() == ["RNA_R1", "plain", "x_R"]
    assert names["Repeat"].tolist() == ["2", None, None]


def test_names_without_repeats_give_no_repeat_column():
    tidy = wide_to_tidy(pd.DataFrame({"WT": [1.0, 2], "KO": [3.0, None]}), ["WT", "KO"])
    assert list(tidy) == ["Condition", "Value"] and len(tidy) == 3


def test_a_mix_of_names_is_refused():
    with pytest.raises(ValueError, match="KO"):
        wide_to_tidy(pd.DataFrame({"WT_R1": [1.0], "KO": [3.0]}), ["WT_R1", "KO"])


def test_other_columns_are_kept_beside_each_value():
    table = pd.DataFrame({"day": ["d1", "d2"], "A_R1": [1, 2], "A_R2": [3, 4]})
    tidy = wide_to_tidy(table, ["A_R1", "A_R2"], keep=["day"], value="speed")
    assert tidy["day"].tolist() == ["d1", "d2", "d1", "d2"] and "speed" in tidy


def test_the_repeats_a_condition_lacks_are_named():
    table = pd.DataFrame({"A_R1": [1], "A_R2": [1], "B_R1": [1]})
    assert uneven_repeats(wide_to_tidy(table, list(table))) == {"B": ["2"]}
