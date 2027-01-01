"""Plot&Stats: plot, compare and explore any table of measurements.

The notebooks load a table, let you say what its columns are, and show the results. The
statistics and the scientific figures come from MorphoCoverage (``analysis``).
"""

from .analysis import Declaration, compare, counts, declare, describe
from .explore import explore
from .loading import read_pzfx, read_table, sheet_names
from .report import make_report
from .reshape import split_names, wide_to_tidy
from .saving import save_results, to_clipboard_text

__all__ = [
    "Declaration",
    "compare",
    "counts",
    "declare",
    "describe",
    "explore",
    "make_report",
    "read_pzfx",
    "read_table",
    "save_results",
    "sheet_names",
    "split_names",
    "to_clipboard_text",
    "wide_to_tidy",
]
