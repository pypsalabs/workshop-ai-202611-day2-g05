# Changes in run: Handelskapazitäten

Compared with the previous run **Wind adjustment** (`2026-12-11_1024_wind-adjustment`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `ea32098` Market run: cross-border trade limits published for the day-ahead auction

```
rules/backcast.smk      |  2 ++
 workshop/calibration.py | 84 +++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 86 insertions(+)
```

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 25.3 | **24.3** | -1.0 ✓ | +2.1 ✗ |
| Price MAE (EUR/MWh) | June | 18.7 | 21.8 | **22.5** | +0.7 ✗ | +3.8 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 6.4 | **6.0** | -0.4 ✓ | +2.9 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -6.6 | **-7.1** | -0.5 ✗ | -2.7 ✗ |
| Price correlation | January | 0.83 | 0.91 | **0.86** | -0.04 ✗ | +0.03 ✓ |
| Price correlation | June | 0.90 | 0.91 | **0.89** | -0.02 ✗ | -0.01 ✗ |
| Curtailment MAE (GWh/day) | January | 20.4 | 37.6 | **37.6** | +0.0 | +17.2 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 37.9 | **37.2** | -0.8 ✓ | -35.3 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 58.7 | **58.7** | +0.0 | -178.6 |
| Curtailment, model (GWh) | June | 735.9 | 495.3 | **490.0** | -5.3 | -245.9 |
| Curtailment correlation | January | 0.81 | 0.87 | **0.87** | +0.00 | +0.06 ✓ |
| Curtailment correlation | June | 0.71 | 0.53 | **0.56** | +0.03 ✓ | -0.15 ✗ |

## Summary

_To be written after looking at the figures._
