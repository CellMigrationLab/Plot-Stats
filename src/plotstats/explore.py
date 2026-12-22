"""Explore many measurements at once: maps, groups, and the groups in each condition."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from morphocoverage.embedding import MIN_FEATURES, embed
from morphocoverage.plots_embedding import embedding_figures
from morphocoverage.sampling_unit.populations import find_populations

from .analysis import CONDITION, REPEAT, Declaration, Results

# The main group in grey, so the groups set apart stand out. Their colours are in a fixed
# order, never cycled: a ninth group and later ones are drawn as the ungrouped rows.
GROUP_COLOURS = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
MAIN = "#8a8f98"
OTHER, INK, MUTED = "#d4d4d4", "#191919", "#666666"
NO_GROUP = "no group"


def _colours(names: Sequence[str]) -> dict[str, str]:
    apart = [name for name in names if not name.startswith("P")]
    shown = dict(zip(apart, GROUP_COLOURS, strict=False))
    return {
        name: MAIN if name.startswith("P") else shown.get(name, OTHER)
        for name in [*names, NO_GROUP]
    }


def _plain(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(OTHER)
    ax.tick_params(colors=MUTED, length=0)


def group_map(points: pd.DataFrame, groups: pd.Series, axes: tuple[str, str]) -> Figure:
    """The map with each point in its group's colour, the group's name at its centre."""
    names = sorted(set(groups) - {NO_GROUP}, key=lambda n: (n[0] != "P", int(n[1:])))
    figure = Figure(figsize=(7.5, 6.8), layout="constrained")
    ax = figure.add_subplot()
    for name, colour in reversed(_colours(names).items()):
        mine = (groups == name).to_numpy()
        if not mine.any():
            continue
        xy = points.loc[mine, list(axes)]
        ax.scatter(
            xy[axes[0]], xy[axes[1]], s=16, color=colour, alpha=0.8, linewidths=0, label=name
        )
    for name in names:
        centre = points.loc[(groups == name).to_numpy(), list(axes)].median()
        ax.annotate(
            name,
            tuple(centre),
            ha="center",
            va="center",
            weight="bold",
            color=INK,
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": OTHER},
        )
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], labels[::-1], frameon=False, loc="upper left", bbox_to_anchor=(1, 1))
    _plain(ax)
    ax.set_xlabel(axes[0].upper().replace("UMAP", "UMAP "))
    ax.set_ylabel(axes[1].upper().replace("UMAP", "UMAP "))
    if axes[0].startswith("umap"):
        ax.set(xticks=[], yticks=[])
    ax.set_title("Groups found on all the measurements", loc="left", fontsize=11, color=INK)
    return figure


def composition(declared: Declaration, groups: pd.Series, *, by_repeat: bool) -> pd.DataFrame:
    """The share of each condition's rows in every group (each repeat's, ``by_repeat``), the
    control first."""
    fovs = declared.measured.fovs
    by = [CONDITION, *([REPEAT] if by_repeat and REPEAT in fovs else [])]
    table = pd.crosstab([fovs[c] for c in by], groups.to_numpy(), normalize="index")
    table["rows"] = fovs.groupby(by).size()
    names = {CONDITION: declared.condition, REPEAT: declared.repeat}
    table = table.reset_index().rename_axis(columns=None)
    order = table[CONDITION] != declared.control
    table = table.iloc[np.argsort(order.to_numpy(), kind="stable")]
    return table.rename(columns=names).reset_index(drop=True)


def fingerprint(declared: Declaration, groups: pd.Series) -> Figure:
    """One bar per condition, split by the share of its rows in each group."""
    table = composition(declared, groups, by_repeat=False)
    held = [c for c in table.columns if c not in (declared.condition, "rows")]
    names = sorted(set(held) - {NO_GROUP}, key=lambda n: (n[0] != "P", int(n[1:])))
    figure = Figure(figsize=(8, 1.7 + 0.5 * len(table)), layout="constrained")
    ax = figure.add_subplot()
    start = np.zeros(len(table))
    for name, colour in _colours(names).items():
        if name not in table:
            continue
        share = table[name].to_numpy()
        ax.barh(
            range(len(table)),
            share,
            left=start,
            height=0.62,
            color=colour,
            edgecolor="white",
            linewidth=1.5,
            label=name,
        )
        for i, (width, left) in enumerate(zip(share, start, strict=True)):
            if width >= 0.08:
                ax.text(
                    left + width / 2,
                    i,
                    f"{name if name != NO_GROUP else 'none'} {width:.0%}",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color=INK,
                    bbox={"boxstyle": "round,pad=0.15", "facecolor": "white", "linewidth": 0},
                )
        start = start + share
    labels = [f"{c} (n={n})" for c, n in zip(table[declared.condition], table["rows"], strict=True)]
    ax.set_yticks(range(len(table)), labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.set_xlabel(f"share of the {declared.measured.units}", color=MUTED)
    ax.set_title("Groups in each condition", loc="left", fontsize=11, color=INK)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1, 1))
    _plain(ax)
    return figure


def explore(declared: Declaration, *, random_state: int = 0) -> Results:
    """The PCA and UMAP of the measurements, the groups found in them, and the share of each
    condition in every group. The groups are described, not tested."""
    measured = declared.measured
    varying = [f for f in measured.features if measured.objects[f].nunique() > 1]
    if len(varying) < MIN_FEATURES:
        raise ValueError(f"Choose at least {MIN_FEATURES} measurements that vary")
    given = {"features": measured.features, "random_state": random_state, **measured.common}
    complete = measured.objects[list(measured.features)].notna().all(axis=1)
    if complete.sum() < 10:
        raise ValueError("Fewer than 10 rows hold every measurement chosen: choose fewer")
    embedding = embed(measured.objects, measured.fovs, **given)
    found = find_populations(measured.objects, measured.fovs, **given)
    figures = embedding_figures(embedding, control={CONDITION: declared.control})
    notes = list(declared.notes)
    if left := int((~complete).sum()):
        notes.append(f"{left} rows lack a measurement: left out of the maps and the groups.")
    groups = found.labels.astype(object).where(found.labels.notna(), NO_GROUP)
    loadings = embedding.loadings.drop(columns="top")
    tables = {"pca_loadings": loadings}
    if len(found.table):
        points = embedding.points
        axes = ("umap1", "umap2") if points["umap1"].notna().all() else ("pc1", "pc2")
        figures["groups"] = group_map(points, groups[complete].reset_index(drop=True), axes)
        figures["groups_in_conditions"] = fingerprint(declared, groups)
        words = {"population": "group", "observations": "rows", "defined_by": "set apart by"}
        shown = ["population", "observations", "share", "repeats", "defined_by", "rule"]
        tables["groups"] = found.table[shown].rename(columns=words)
        tables["groups_in_conditions"] = composition(declared, groups, by_repeat=True)
        labelled = measured.objects.drop(
            columns=["measurement_id", "repeat_group"], errors="ignore"
        )
        names = {CONDITION: declared.condition, REPEAT: declared.repeat}
        tables["rows_with_groups"] = labelled.rename(columns=names).assign(group=groups)
        notes.append("P1 is the main group; the others are G1, G2, … from the largest.")
    elif found.settings["clustered"]:
        notes.append("No separate group found: the rows vary continuously on these measurements.")
    else:
        notes.append("Too few rows to look for groups.")
    return Results(figures, tables, notes)
