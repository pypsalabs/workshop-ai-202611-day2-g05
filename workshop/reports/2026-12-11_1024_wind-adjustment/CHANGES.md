# Changes in run: Wind adjustment

Compared with the previous run **Nordic boundary nodes** (`2026-12-11_1001_nordic-boundary-nodes`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `3cf38d9` German wind: installed capacity per month, real offshore location, offshore wakes, measured onshore curve
- `41c9475` Switch the offshore wake model on (OFFSHORE_WAKES = True)

```
rules/backcast.smk      |   3 +
 workshop/calibration.py | 145 ++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 148 insertions(+)
```

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 22.8 | **25.3** | +2.5 ✗ | +3.1 ✗ |
| Price MAE (EUR/MWh) | June | 18.7 | 20.9 | **21.8** | +0.9 ✗ | +3.0 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 3.2 | **6.4** | +3.2 ✗ | +3.3 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -7.0 | **-6.6** | +0.4 ✓ | -2.3 ✗ |
| Price correlation | January | 0.83 | 0.89 | **0.91** | +0.02 ✓ | +0.08 ✓ |
| Price correlation | June | 0.90 | 0.92 | **0.91** | -0.00 | +0.01 ✓ |
| Curtailment MAE (GWh/day) | January | 20.4 | 30.4 | **37.6** | +7.2 ✗ | +17.2 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 51.5 | **37.9** | -13.6 ✓ | -34.5 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 109.1 | **58.7** | -50.4 | -178.6 |
| Curtailment, model (GWh) | June | 735.9 | 586.3 | **495.3** | -90.9 | -240.6 |
| Curtailment correlation | January | 0.81 | 0.71 | **0.87** | +0.16 ✓ | +0.06 ✓ |
| Curtailment correlation | June | 0.71 | 0.67 | **0.53** | -0.14 ✗ | -0.17 ✗ |

## Summary

_To be written after looking at the figures._
