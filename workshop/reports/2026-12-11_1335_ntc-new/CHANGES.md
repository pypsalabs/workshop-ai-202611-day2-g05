# Changes in run: NTC new

Compared with the previous run **Brennstoffpreise 2025** (`2026-12-11_1316_brennstoffpreise-2025`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `bfaa6fc` Cap German biomass at its 2024 output band
- `96b548c` Unit commitment runs: configs on top of Wind adjustment and Brennstoffpreise, UC table in changes.png
- `1116b1c` Market run: cap German Core and Swiss borders at their 2024 schedule level
- `5f3d380` German wind and solar offer below zero, in tranches by support scheme
- `560635f` Must-run as a fixed part of each block, so it survives unit commitment
- `06185fb` Switch for the 2024 schedule caps on German borders (on by default)
- `f10003f` Allow unit commitment and must-run together
- `a14df49` Config of run NTC new: schedule caps on top of Brennstoffpreise 2025 (no must-run, no unit commitment)

```
config/backcast_ntc_new.yaml                 |  17 ++
 config/backcast_res_bids_on_fuel_prices.yaml |  14 ++
 config/backcast_uc_on_fuel_prices.yaml       |  10 +
 config/backcast_uc_on_wind.yaml              |  10 +
 config/config.backcast.yaml                  |   2 +
 rules/backcast.smk                           |   1 +
 workshop/calibration.py                      | 291 +++++++++++++++++++++++----
 7 files changed, 310 insertions(+), 35 deletions(-)
```
- Plus uncommitted changes, see `model.diff`.

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 24.1 | **22.3** | -1.8 ✓ | +0.0 |
| Price MAE (EUR/MWh) | June | 18.7 | 20.7 | **22.3** | +1.6 ✗ | +3.6 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 10.8 | **7.4** | -3.4 ✓ | +4.4 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -6.2 | **-17.0** | -10.8 ✗ | -12.7 ✗ |
| Price correlation | January | 0.83 | 0.84 | **0.82** | -0.03 ✗ | -0.01 ✗ |
| Price correlation | June | 0.90 | 0.89 | **0.90** | +0.00 | -0.01 ✗ |
| Curtailment MAE (GWh/day) | January | 20.4 | 36.0 | **36.0** | +0.0 | +15.5 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 36.1 | **18.0** | -18.2 ✓ | -54.5 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 70.1 | **70.1** | +0.0 | -167.1 |
| Curtailment, model (GWh) | June | 735.9 | 482.9 | **170.4** | -312.5 | -565.5 |
| Curtailment correlation | January | 0.81 | 0.88 | **0.88** | +0.00 | +0.07 ✓ |
| Curtailment correlation | June | 0.71 | 0.55 | **0.56** | +0.01 ✓ | -0.14 ✗ |

## Summary

_To be written after looking at the figures._
