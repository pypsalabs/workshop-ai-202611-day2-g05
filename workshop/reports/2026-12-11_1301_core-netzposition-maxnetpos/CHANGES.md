# Changes in run: Core-Netzposition (maxNetPos)

Compared with the previous run **Handelskapazitäten** (`2026-12-11_1219_handelskapazitaeten`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `fc947af` Market run: limit the Core net position of DE-LU to maxNetPos

```
rules/backcast.smk      |  1 +
 workshop/calibration.py | 73 +++++++++++++++++++++++++++++++++++++------------
 2 files changed, 57 insertions(+), 17 deletions(-)
```
- Plus uncommitted changes, see `model.diff`.

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 24.3 | **24.3** | -0.0 | +2.1 ✗ |
| Price MAE (EUR/MWh) | June | 18.7 | 22.5 | **21.7** | -0.9 ✓ | +2.9 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 6.0 | **6.0** | +0.0 | +2.9 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -7.1 | **-7.9** | -0.9 ✗ | -3.6 ✗ |
| Price correlation | January | 0.83 | 0.86 | **0.86** | -0.00 | +0.03 ✓ |
| Price correlation | June | 0.90 | 0.89 | **0.90** | +0.00 | -0.01 ✗ |
| Curtailment MAE (GWh/day) | January | 20.4 | 37.6 | **37.6** | +0.0 | +17.2 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 37.2 | **35.8** | -1.4 ✓ | -36.7 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 58.7 | **58.7** | +0.0 | -178.6 |
| Curtailment, model (GWh) | June | 735.9 | 490.0 | **480.2** | -9.8 | -255.8 |
| Curtailment correlation | January | 0.81 | 0.87 | **0.87** | +0.00 | +0.06 ✓ |
| Curtailment correlation | June | 0.71 | 0.56 | **0.55** | -0.01 ✗ | -0.15 ✗ |

## Summary

_To be written after looking at the figures._
