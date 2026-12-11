---
name: backcast-report
description: Evaluation figures of the solved backcast weeks (market and grid run) - price, cross-border exchange, generation mix, wind/solar map, merit order, grid-caused curtailment, line loading. Use when the group asks to run the model, evaluate or compare a run, or asks where the evaluation is and which parts can be compared with observed data.
---

<!--
SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>

SPDX-License-Identifier: CC-BY-4.0
-->

# Backcast evaluation report

## Every model run is a named run

Run the model **only** through

```bash
workshop/run_backcast.sh "<short name of the change>" [extra config files ...]
```

e.g. `workshop/run_backcast.sh "Gaspreis 36 EUR/MWh"`. Ask the person for the name if it is not obvious
from the change; it should say what changed, not how good it is. Commit the model change first (AGENTS.md:
small commits), so the report points to it. The script

1. runs `backcast_all` (both weeks, market and grid, scoring) with `--config backcast_label=... backcast_run_id=...`,
2. writes the report with "Lauf: <name>" in the title of every figure,
3. archives it to `workshop/reports/<date>_<HHMM>_<slug>/` (figures of all weeks) with `<monday>/metrics.csv`,
   `<monday>/predictions.csv`, `metrics_summary.csv`, plus
   `RUN.md` (who, when, commit, open changes, scores), `calibration.py` and `model.diff` if the model had
   uncommitted changes,
4. commits only that folder, runs `git pull --rebase --autostash` and pushes.

Every run gets its own folder (date, start time, name), so no report is overwritten; the same name can be
used again later. Both group members use the same script, so all
runs of the group end up in `workshop/reports/`; `workshop/reports/*/metrics_summary.csv` compares them.
The first run, `..._original`, is the unchanged baseline.

The script also runs `workshop/compare_runs.py`, which writes into the run folder

- `CHANGES.md`: the model commits since the previous run (and `model.diff` if uncommitted), a score table
  previous / original / this run with deltas (✓ better, ✗ worse), and an empty "Summary" section,
- `changes.png`: one 16:9 slide in the workshop style with what changed, hourly price and daily curtailment
  of both weeks (observed, previous run, this run) and the MAE changes.

Compare with another run than the one before: `pixi run python workshop/compare_runs.py workshop/reports/<run>
--against workshop/reports/<other run>` (then commit the two files).

After every run, always:

1. Read `changes.png` and the other PNGs in the new folder and tell the person what changed against the
   previous run and against `..._original`.
2. Replace the placeholder under "Summary" in `CHANGES.md` with 3 to 6 sentences: what the change was and
   why it should hold for any week of 2025, what it did to price and curtailment and through which mechanism
   (generation mix, exchange, merit order, curtailment per technology), and whether the gain could be
   overfitting to the training weeks.
3. Commit `CHANGES.md` ("Summary of run: <name>"), `git pull --rebase`, push.

A plain `snakemake backcast_all` still writes the report to `results/` (label "ohne Namen") but does not
archive or share it.

## Interactive comparison of all runs

`workshop/reports/index.html` shows every archived run in one page (plotly): scores table, price, curtailment,
generation, exchange, merit order and line loading. Runs and the observed data can be switched on and off, the
week chosen; all charts follow. It is generated from the CSV files in the run folders and committed: `run_backcast.sh`
redraws it after every run (after the pull, so it has all runs) and pushes it as a separate commit. On a
merge conflict in it, do not merge by hand: `pixi run python workshop/report_html.py`, add, continue. Needs internet in the browser (plotly.js and font from a CDN).

## Output

`results/de-backcast-2025/backcast/report/` (latest run, local only) and
`workshop/reports/<date>_<HHMM>_<slug>/` (every named run, in git). One figure per topic with all weeks one
below the other; where observed data exists, model, observed and the difference model minus observed.
Scored days only, local time. The numbers behind each figure are in a CSV of the same name (`week` column).
Code: `scripts/backcast/report.py`.

| Figure | Run | Content | Observed |
|---|---|---|---|
| `market_price.png` | market | price DE-LU hourly, weekly mean, model − observed with bias, standard deviation and MAE (sum of absolute hourly differences / hours; `market_price_stats.csv`) | `data/backcast/observed/` |
| `market_exchange.png` | market | net exports of DE-LU per neighbour, hourly and weekly | Energy-Charts cbet |
| `market_generation.png` | market | generation in Germany by technology group, with load | Energy-Charts public_power |
| `market_res_map.png` | market | wind (on- and offshore) and solar energy per node, DE totals | Energy-Charts public_power (totals) |
| `market_merit_order.png` | market | German supply curve at the week's mean availability, load min/mean/max | - |
| `grid_curtailment.png` | grid minus market | grid-caused curtailment by technology, daily, per node (`grid_curtailment_hourly.csv`, `grid_curtailment_per_node.csv`) | `data/backcast/observed/` (total) |
| `grid_line_loading.png` | grid | mean loading and share of hours at the usable limit (s_nom x s_max_pu) | - |

Curtailment is defined as in `scripts/backcast/compute_metrics.py` (grid run minus market run, clipped at
zero); per technology and per node the difference is taken before clipping.

## Comparison with observed data

- In the repository and drawn in the figures: price and total curtailment (`data/backcast/observed/`);
  generation per technology, load and cross-border schedules and physical flows of the training weeks
  (`data/backcast/observed_extra/`, Energy-Charts, fetched with `scripts/backcast/fetch_observed_extra.py`,
  which refuses the test week).
- Allowed to fetch for the training weeks, not yet in the repository: curtailment by technology and TSO
  area (netztransparenz.de). Never for the test week 15 to 21 September 2025
  (see AGENTS.md).
- No public counterpart: generation per model node, line loading.
