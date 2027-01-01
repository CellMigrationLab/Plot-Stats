"""Reading tables: CSV variants, pasted cells, Excel and Prism files."""

import io

import numpy as np
import pandas as pd
import pytest

from plotstats.loading import TableError, read_pzfx, read_table, read_text, sheet_names

PRISM = """<?xml version="1.0" encoding="UTF-8"?>
<GraphPadPrismFile {space}PrismXMLVersion="5.00">
<Table ID="T0" XFormat="none" YFormat="replicates" Replicates="2" TableType="TwoWay" EVFormat="A">
<Title>Growth</Title>
<RowTitlesColumn Width="1"><Subcolumn><d>day 1</d><d>day 2</d></Subcolumn></RowTitlesColumn>
<YColumn><Title>Control</Title>
<Subcolumn><d>1.5</d><d Excluded="1">9</d></Subcolumn><Subcolumn><d>2</d></Subcolumn></YColumn>
<YColumn><Title>Drug</Title>
<Subcolumn><d>3</d><d>4</d></Subcolumn><Subcolumn><d/><d>5</d></Subcolumn></YColumn>
</Table>
<Table ID="T1" XFormat="none" TableType="OneWay" EVFormat="A"><Title>Mass</Title>
<YColumn><Title>WT</Title><Subcolumn><d>10</d><d>11</d><d>12</d></Subcolumn></YColumn>
</Table>
<Table ID="T2" TableType="Survival"><Title>Alive</Title></Table>
</GraphPadPrismFile>"""


@pytest.mark.parametrize(
    "text",
    ["a,b\n1.5,x\n2,y", "a\tb\n1.5\tx\n2\ty", "a;b\n1,5;x\n2;y", "a\tb\n1,5\tx\n2\ty\n\n"],
)
def test_the_separator_and_decimal_commas_are_read(text):
    table = read_text(text)
    assert table["a"].tolist() == [1.5, 2.0] and table["b"].tolist() == ["x", "y"]


def test_text_with_commas_stays_text():
    table = read_text("name\tvalue\n1,2,3\t4\nb\t5")
    assert table["name"].tolist() == ["1,2,3", "b"]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_the_encodings_of_spreadsheets_are_read(encoding):
    table = read_table("Zelltyp,größe\nä,1\n".encode(encoding), name="t.csv")
    assert list(table.columns) == ["Zelltyp", "größe"] and table.iloc[0, 0] == "ä"


def test_empty_rows_and_unnamed_columns_are_left_out():
    table = read_table(b" a ,,b\n1,,2\n,,\n3,,4\n", name="t.csv")
    assert table.to_dict("list") == {"a": [1, 3], "b": [2, 4]}


def test_an_excel_sheet_is_read_by_name(tmp_path):
    path = tmp_path / "book.xlsx"
    with pd.ExcelWriter(path) as book:
        pd.DataFrame({"a": [1]}).to_excel(book, sheet_name="first", index=False)
        pd.DataFrame({"b": [2]}).to_excel(book, sheet_name="second", index=False)
    assert sheet_names(path) == ["first", "second"]
    assert list(read_table(path)) == ["a"] and list(read_table(path, sheet="second")) == ["b"]


@pytest.mark.parametrize("space", ["", 'xmlns="http://graphpad.com/prism/Prism.htm" '])
def test_a_prism_file_gives_its_tables(space):
    tables = read_pzfx(PRISM.format(space=space).encode())
    assert list(tables) == ["Growth", "Mass"]  # the survival table cannot be read
    growth = tables["Growth"]
    assert list(growth) == ["Row", "Control_1", "Control_2", "Drug_1", "Drug_2"]
    assert growth["Row"].tolist() == ["day 1", "day 2"]
    # An excluded value, a short column and an empty cell are missing.
    np.testing.assert_array_equal(growth["Control_1"], [1.5, np.nan])
    np.testing.assert_array_equal(growth["Control_2"], [2, np.nan])
    np.testing.assert_array_equal(growth["Drug_2"], [np.nan, 5])
    assert tables["Mass"]["WT"].tolist() == [10, 11, 12]


@pytest.mark.parametrize(
    ("data", "name", "words"),
    [
        (b"x", "t.docx", "reads"),
        (b"", "t.csv", "no text"),
        (b"not xml", "t.pzfx", "not a .pzfx"),
        (b"<other/>", "t.pzfx", "not a GraphPad"),
        (b'<GraphPadPrismFile PrismXMLVersion="4.00"/>', "t.pzfx", "5.00"),
    ],
)
def test_a_file_that_cannot_be_read_says_why(data, name, words):
    with pytest.raises(TableError, match=words):
        read_table(data, name=name)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(TableError, match="no file at"):
        read_table(tmp_path / "nothing.csv")


def test_a_table_survives_the_way_to_excel_and_back():
    from plotstats import to_clipboard_text

    table = pd.DataFrame({"Condition": ["a", "b"], "Value": [1.25, 3.0]})
    pd.testing.assert_frame_equal(read_text(to_clipboard_text(table)), table)
    assert io.StringIO(to_clipboard_text(table)).readline() == "Condition\tValue\n"
