# Plot&Stats

Notebooks to plot a table of measurements, compare conditions and find groups. They work with any data: cells, mice, wells, samples. Run them in Google Colab, in JupyterLab, or as a desktop app.

## Quick start

| Notebook | What it does | |
|---|---|---|
| **Prepare data** | Turns a wide spreadsheet or a GraphPad Prism `.pzfx` file into a tidy table, to save or copy back into Excel | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CellMigrationLab/Plot-Stats/blob/main/notebooks/Prepare_data/Prepare_data.ipynb) |
| **Compare conditions** | Plots each measurement and tests every condition against the control | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CellMigrationLab/Plot-Stats/blob/main/notebooks/Compare_conditions/Compare_conditions.ipynb) |
| **Explore features** | Maps rows on many measurements (PCA, UMAP), finds groups, and compares their share between conditions | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CellMigrationLab/Plot-Stats/blob/main/notebooks/Explore_features/Explore_features.ipynb) |

1. Open a notebook and run every cell (**Runtime > Run all** in Colab, **Run > Run All Cells** in JupyterLab).
2. Copy your table from Excel, header row included, paste it in the first panel and load it. A file works too, and there is example data to try.
3. Choose its columns and work down the panels.

The figures, tests and tables appear in the notebook, and you can save them. *Compare conditions* can also write an HTML report: one page to open in a browser or email.

**On your computer:** once a version is released, download the installer for your system from the [releases page](https://github.com/CellMigrationLab/Plot-Stats/releases). To use your own Python 3.12 instead:

```bash
git clone https://github.com/CellMigrationLab/Plot-Stats.git
cd Plot-Stats
pip install -r requirements.txt jupyterlab
pip install --no-deps -e .
jupyter lab notebooks
```

## Your table

*Compare conditions* and *Explore features* need a **tidy** table: one row per measured thing, one column per measurement, and a column that names the condition.

| Condition | Repeat | speed | area |
|---|---|---|---|
| Control | 1 | 10.9 | 594 |
| Drug | 1 | 26.9 | 375 |

If yours has one column per condition (`Control_R1`, `Drug_R1`…), start with *Prepare data*.

## Say how you repeated the experiment

This choice decides the test, so the notebook asks for it.

| Your experiment | Choose | Tests |
|---|---|---|
| Every repeat holds several conditions, such as control and drug on each day | Paired | Exploratory test, and a paired t-test on the repeat means |
| Every repeat holds one condition, such as patients who are healthy or ill | Unpaired | Exploratory test, and Welch's t-test on the repeat means |
| One day of cells, or repeats you did not record | No repeats | Exploratory test |
| Each row is an independent sample, such as one row per mouse | Independent sample | Welch's t-test on the rows |

- **The exploratory test** (Cohen's d and a randomization test) compares the rows. It describes the cells or samples you measured, even with one repeat. It is skipped when there are too few values, as in a western blot with one band per repeat; the repeats then decide alone.
- **The t-tests** say whether a difference is reproducible. They need at least 3 repeats, or independent samples, per condition.
- The p-values are not corrected for the number of tests. Among many measurements, the exploratory test finds some differences by chance, more when the averages change between repeats. Reproducible is stricter: the difference must also hold across the repeats.

## What changed from the first version

The figures and statistics now come from [MorphoCoverage](https://github.com/CellMigrationLab/MorphoCoverage), so **results can differ from the old notebooks**:

- Paired repeats get a paired test. The old notebooks always used Welch's t-test.
- There is one p-value per test. The Bonferroni correction is gone.
- Cohen's d has a sign: positive when the condition is higher.
- When repeats hold different numbers of rows, the randomization test is balanced over many draws instead of one random downsampling.
- Groups are found automatically, and there may be none. HDBSCAN has no settings to tune.
- The share of each group per condition is compared with the control across paired repeats (exploratory).
- t-SNE, pMoSS and the Kolmogorov-Smirnov heatmap are gone.

The original notebooks are kept under the [`v0-legacy`](https://github.com/CellMigrationLab/Plot-Stats/tree/v0-legacy/Notebooks) tag.

For microscopy questions, such as whether you imaged enough fields or repeats, use MorphoCoverage itself.

## Citation

If you use Plot&Stats, please cite the paper that describes it:

> Pylvänäinen JW, Grobe H, Jacquemet G. Practical considerations for data exploration in quantitative cell biology. *J Cell Sci* 2025;138(7):jcs263801. [doi:10.1242/jcs.263801](https://doi.org/10.1242/jcs.263801)

The paper used the first version, kept under the [`v0-legacy`](https://github.com/CellMigrationLab/Plot-Stats/tree/v0-legacy/Notebooks) tag.

## For developers

The app is packaged with [LabConstrictor](https://github.com/CellMigrationLab/LabConstrictor). The panels are in `src/plotstats`; each notebook lists its packages in its `requirements.yaml`.

```bash
pip install -e . pytest nbclient nbformat ipykernel ruff && pytest && ruff check .
```

## License

MIT
