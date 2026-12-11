# Changes in run: Nordic boundary nodes

Compared with the previous run **Thermal non-availability** (`2026-12-11_0942_thermal-non-availability`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `7e3ada8` Add observed generation and cross-border exchange of the training weeks
- `aa09f12` One evaluation report over all weeks, with observed generation and exchange
- `8d8f8b9` Add Norway and Sweden (NO2, SE3, SE4) as price-elastic boundary nodes

```
rules/backcast.smk                       |  44 ++-
 scripts/backcast/fetch_observed_extra.py |  98 +++++
 scripts/backcast/report.py               | 658 +++++++++++++++++++++++++++++++
 scripts/backcast/report_week.py          | 469 ----------------------
 workshop/calibration.py                  | 112 ++++++
 5 files changed, 895 insertions(+), 486 deletions(-)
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

_To be written after looking at the figures._
