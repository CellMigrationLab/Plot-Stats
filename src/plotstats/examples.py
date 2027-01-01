"""Simulated example tables, so every notebook runs before you load your own data."""

from __future__ import annotations

import numpy as np
import pandas as pd

MIGRATION, MICE, WIDE = "Cell migration", "Mouse weights", "Wide table"


def cell_migration(seed: int = 0) -> pd.DataFrame:
    """Cells tracked under three conditions in five repeats; some switch to a fast state."""
    rng = np.random.default_rng(seed)
    parts = []
    for condition, shift, share in (
        ("Control", 0.0, 0.05),
        ("Drug A", 0.25, 0.3),
        ("Drug B", 0.0, 0.06),
    ):
        for repeat in (1, 2, 3, 4, 5):
            n = int(rng.integers(60, 100))
            fast = rng.random(n) < share
            speed = rng.normal(12 + 2 * shift + 0.4 * repeat, 2, n) + 14 * fast
            parts.append(
                pd.DataFrame(
                    {
                        "Condition": condition,
                        "Repeat": repeat,
                        "speed": speed.clip(0.5),
                        "directionality": np.clip(rng.normal(0.45, 0.1, n) + 0.35 * fast, 0.02, 1),
                        "area": rng.normal(620, 70, n) - 230 * fast,
                        "circularity": np.clip(rng.normal(0.62, 0.06, n) - 0.25 * fast, 0.05, 1),
                        "protrusions": rng.poisson(3 + 4 * fast),
                    }
                )
            )
    return pd.concat(parts, ignore_index=True).round(3)


def mouse_weights(seed: int = 1) -> pd.DataFrame:
    """One row per mouse, no imaging: each mouse is an independent sample."""
    rng = np.random.default_rng(seed)
    parts = []
    for diet, shift in (("Chow", 0.0), ("High fat", 5.5), ("High fat + drug", 2.5)):
        n = 12
        parts.append(
            pd.DataFrame(
                {
                    "Diet": diet,
                    "weight_g": rng.normal(26 + shift, 2.2, n),
                    "glucose_mM": rng.normal(7.5 + 0.5 * shift, 1.1, n),
                    "food_g_per_day": rng.normal(3.1, 0.35, n),
                }
            )
        )
    return pd.concat(parts, ignore_index=True).round(2)


def wide(seed: int = 2) -> pd.DataFrame:
    """One column per condition and repeat, as pasted from a spreadsheet."""
    rng = np.random.default_rng(seed)
    columns = {}
    for condition, mean in (("Control", 10), ("Treated", 13)):
        for repeat in (1, 2, 3):
            values = rng.normal(mean + 0.5 * repeat, 1.5, int(rng.integers(15, 25)))
            columns[f"{condition}_R{repeat}"] = pd.Series(values.round(2))
    return pd.DataFrame(columns)


EXAMPLES = {MIGRATION: cell_migration, MICE: mouse_weights, WIDE: wide}
# What each tidy example is, so a notebook opens with its columns chosen.
DECLARED = {
    MIGRATION: {
        "condition": "Condition",
        "repeat": "Repeat",
        "design": "paired",
        "control": "Control",
        "unit": "cell",
        "features": ["speed", "directionality", "area", "circularity", "protrusions"],
    },
    MICE: {
        "condition": "Diet",
        "repeat": None,
        "design": "independent",
        "control": "Chow",
        "unit": "mouse",
        "features": ["weight_g", "glucose_mM", "food_g_per_day"],
    },
}
