"""Explore many measurements at once: MorphoCoverage's maps and populations."""

from __future__ import annotations

from dataclasses import replace

from morphocoverage.embedding import MIN_FEATURES, embed
from morphocoverage.plots_embedding import embedding_figures
from morphocoverage.sampling_unit.populations import find_populations
from morphocoverage.workflows import population_shares
from morphocoverage.workflows.setup import Setup

from .analysis import CONDITION, PAIRED, REPEAT, UNPAIRED, Declaration, Results

NO_GROUP = "no group"


def explore(declared: Declaration, *, random_state: int = 0) -> Results:
    """The PCA and UMAP of the measurements, the groups found in them, and each group's share per
    condition with MorphoCoverage's exploratory test (``population_shares``)."""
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
        # The same maps, each row coloured by its group in place of its condition.
        named = embedding.points.assign(**{CONDITION: groups[complete].to_numpy()})
        coloured = embedding_figures(replace(embedding, points=named), control={CONDITION: "P1"})
        figures |= {f"{name}_groups": figure for name, figure in coloured.items()}
        words = {"population": "group", "observations": "rows", "defined_by": "set apart by"}
        shown = ["population", "observations", "share", "repeats", "defined_by", "rule"]
        tables["groups"] = found.table[shown].rename(columns=words)
        labelled = measured.objects.drop(
            columns=["measurement_id", "repeat_group"], errors="ignore"
        )
        names = {CONDITION: declared.condition, REPEAT: declared.repeat or REPEAT}
        tables["rows_with_groups"] = labelled.rename(columns=names).assign(group=groups)
        notes.append("P1 is the main group; the others are G1, G2, … from the largest.")
        shares = population_shares(
            measured.objects,
            measured.fovs,
            Setup(
                readout=measured.features[0],
                features=measured.features,
                control={CONDITION: declared.control},
                design=UNPAIRED if measured.design == UNPAIRED else PAIRED,
                fov_col=measured.common["fov_col"],
                observation_unit=measured.unit,
                random_state=random_state,
            ),
        )
        if shares.groups:
            figures["group_shares"] = shares.figure()
            tables |= {"group_shares": shares.table, "group_tests": shares.tests}
    elif found.settings["clustered"]:
        notes.append("No separate group found: the rows vary continuously on these measurements.")
    else:
        notes.append("Too few rows to look for groups.")
    return Results(figures, tables, notes)
