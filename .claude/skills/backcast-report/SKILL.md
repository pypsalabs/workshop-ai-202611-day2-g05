---
name: backcast-report
description: Evaluation figures of the solved backcast weeks (market and grid run) - price, cross-border exchange, generation mix, wind/solar map, merit order, grid-caused curtailment, line loading. Use when the group asks to run the model, evaluate or compare a run, or asks where the evaluation is and which parts can be compared with observed data.
---

<!--
SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>

SPDX-License-Identifier: CC-BY-4.0
-->

# Backcast evaluation report

The rule `backcast_report` (in `rules/backcast.smk`, script `scripts/backcast/report_week.py`) runs
automatically with every

```bash
pixi run snakemake backcast_all -c4 --configfile config/config.backcast.yaml
```

and rebuilds whenever a solve of the week changes. It takes about 10 seconds per week. A single week:

```bash
pixi run snakemake results/de-backcast-2025/backcast/weeks/2025-06-23/report -c4 \
  --configfile config/config.backcast.yaml
```

After every model run, show the group the figures (read the PNGs) and point out what changed against the
previous run and against the baseline in `workshop/backcast-baseline/`.

## Output

`results/de-backcast-2025/backcast/weeks/<monday>/report/`, scored days only, local time. `results/` is
not in git: every group member builds the report in their own workspace.

| Figure | Run | Content | CSV |
|---|---|---|---|
| `market_price.png` | market | price DE-LU, model vs observed | (in `../predictions.csv`) |
| `market_exchange.png` | market | net exports of DE-LU per neighbour, hourly and weekly | `market_exchange_mw.csv` |
| `market_generation.png` | market | generation in Germany by technology group, with load | `market_generation_mw.csv` |
| `market_res_map.png` | market | wind (on- and offshore) and solar energy per node | `market_res_per_node_gwh.csv` |
| `market_merit_order.png` | market | German supply curve at the week's mean availability, load min/mean/max | `market_merit_order.csv` |
| `grid_curtailment.png` | grid minus market | grid-caused curtailment by technology, daily vs observed, per node | `grid_curtailment_by_technology_mw.csv`, `grid_curtailment_per_node_gwh.csv` |
| `grid_line_loading.png` | grid | mean loading and share of hours at the usable limit (s_nom x s_max_pu) | `grid_line_loading.csv` |

Curtailment is defined as in `scripts/backcast/compute_metrics.py` (grid run minus market run, clipped at
zero); per technology and per node the difference is taken before clipping.

## Comparison with observed data

- In the repository (`data/backcast/observed/`) and drawn in the figures: price and total curtailment.
- Allowed to fetch for the training weeks, not yet in the repository: generation per technology
  (Energy-Charts / SMARD), cross-border flows or schedules (Energy-Charts / ENTSO-E), curtailment by
  technology and TSO area (netztransparenz.de). Never for the test week 15 to 21 September 2025
  (see AGENTS.md).
- No public counterpart: generation per model node, line loading.
