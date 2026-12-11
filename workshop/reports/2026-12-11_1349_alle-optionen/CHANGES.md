# Changes in run: Alle Optionen

Compared with the previous run **must-run** (`2026-12-11_1345_must-run`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `7ced8fc` Unit commitment short form: start-up/shut-down costs and minimum load, blocks >= 100 MW

```
config/backcast_all_options.yaml | 12 ++++++++++++
 config/config.backcast.yaml      |  2 +-
 workshop/calibration.py          | 34 ++++++++++++++++++++++++----------
 3 files changed, 37 insertions(+), 11 deletions(-)
```
- Note: the compared run had uncommitted changes itself (its `model.diff`).

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 20.6 | **19.3** | -1.2 ✓ | -2.9 ✓ |
| Price MAE (EUR/MWh) | June | 18.7 | 24.1 | **21.8** | -2.3 ✓ | +3.1 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 4.5 | **5.3** | +0.8 ✗ | +2.3 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -21.4 | **-18.8** | +2.6 ✓ | -14.5 ✗ |
| Price correlation | January | 0.83 | 0.85 | **0.85** | +0.00 | +0.02 ✓ |
| Price correlation | June | 0.90 | 0.90 | **0.91** | +0.00 | +0.00 |
| Curtailment MAE (GWh/day) | January | 20.4 | 34.6 | **32.8** | -1.8 ✓ | +12.4 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 20.6 | **20.0** | -0.6 ✓ | -52.5 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 80.0 | **92.3** | +12.3 | -145.0 |
| Curtailment, model (GWh) | June | 735.9 | 120.1 | **133.8** | +13.6 | -602.2 |
| Curtailment correlation | January | 0.81 | 0.91 | **0.92** | +0.01 ✓ | +0.11 ✓ |
| Curtailment correlation | June | 0.71 | 0.53 | **0.57** | +0.04 ✓ | -0.14 ✗ |

## Summary

_To be written after looking at the figures._
