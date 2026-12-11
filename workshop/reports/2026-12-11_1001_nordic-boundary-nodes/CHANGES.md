# Changes in run: Nordic boundary nodes

Compared with the previous run **Thermal non-availability** (`2026-12-11_0942_thermal-non-availability`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `aa09f12` One evaluation report over all weeks, with observed generation and exchange
- `8d8f8b9` Add Norway and Sweden (NO2, SE3, SE4) as price-elastic boundary nodes

```
rules/backcast.smk      |  44 +++++++++++--------
 workshop/calibration.py | 112 ++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 139 insertions(+), 17 deletions(-)
```

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 22.1 | **22.8** | +0.7 ✗ | +0.6 ✗ |
| Price MAE (EUR/MWh) | June | 18.7 | 18.4 | **20.9** | +2.5 ✗ | +2.2 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 3.7 | **3.2** | -0.5 ✓ | +0.1 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -3.5 | **-7.0** | -3.4 ✗ | -2.7 ✗ |
| Price correlation | January | 0.83 | 0.83 | **0.89** | +0.06 ✓ | +0.06 ✓ |
| Price correlation | June | 0.90 | 0.90 | **0.92** | +0.01 ✓ | +0.01 ✓ |
| Curtailment MAE (GWh/day) | January | 20.4 | 20.6 | **30.4** | +9.8 ✗ | +10.0 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 72.8 | **51.5** | -21.3 ✓ | -21.0 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 235.8 | **109.1** | -126.6 | -128.1 |
| Curtailment, model (GWh) | June | 735.9 | 738.3 | **586.3** | -152.0 | -149.7 |
| Curtailment correlation | January | 0.81 | 0.81 | **0.71** | -0.09 ✗ | -0.10 ✗ |
| Curtailment correlation | June | 0.71 | 0.70 | **0.67** | -0.03 ✗ | -0.03 ✗ |

## Summary

The model change is `8d8f8b9`: Norway and Sweden (NO2, SE3, SE4) were added as price-elastic boundary nodes, joined by the real interconnectors. `aa09f12` only changes the report. The Nordic cables are a structural part of the system, and the reference prices are from 2024 only, so the change itself does not fit the training weeks.

Curtailment falls sharply in both weeks: from 236 to 109 GWh in January and from 738 to 586 GWh in June. NordLink and Baltic Cable land in northern Germany, where the curtailment occurs. In the grid run, wind there can now flow north instead of through the congested north-south lines. This helps June, where the model curtailed far too much (MAE 72.8 to 51.5 GWh/day), and hurts January, where it already curtailed too little (322 GWh observed; MAE 20.6 to 30.4).

Prices follow the hourly pattern better (correlation 0.83 to 0.89 in January, 0.90 to 0.92 in June), but the MAE gets worse. In June the price plateau of about 80 to 85 EUR/MWh drops by roughly 5, which makes the bias worse (-3.5 to -7.0). In January the low prices on 6 and 7 January rise further, because the Nordics now buy German wind at their 2024 reference price minus a few EUR. Germany's net exports were already too high in January (model 1,215 GWh, observed 152), and the Nordic links add to that.

So the Nordic links are realistic, but they amplify the model's existing export bias. The more likely causes are the wind profile (BACKCAST.md: offshore too high, onshore too peaky) and the other neighbours (NL, CZ, PL), not the Nordic step sizes. Tuning the steps to win back the January score would be fitting to the training weeks.
