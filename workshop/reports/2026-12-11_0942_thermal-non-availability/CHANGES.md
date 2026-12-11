# Changes in run: Thermal non-availability

Compared with the previous run **original** (`2026-12-11_0936_original`).

## What changed in the model

- `2c87ace` Derate thermal plants for forced and planned outages in all countries

```
workshop/calibration.py | 60 +++++++++++++++++++++++++++++++++++++++++++++++++
 1 file changed, 60 insertions(+)
```

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Previous | This run | Δ previous |
|:--|:--|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | **22.1** | -0.1 ✓ |
| Price MAE (EUR/MWh) | June | 18.7 | **18.4** | -0.3 ✓ |
| Price bias (EUR/MWh) | January | 3.0 | **3.7** | +0.6 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | **-3.5** | +0.8 ✓ |
| Price correlation | January | 0.83 | **0.83** | +0.00 |
| Price correlation | June | 0.90 | **0.90** | +0.00 |
| Curtailment MAE (GWh/day) | January | 20.4 | **20.6** | +0.2 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | **72.8** | +0.4 ✗ |
| Curtailment, model (GWh) | January | 237.3 | **235.8** | -1.5 |
| Curtailment, model (GWh) | June | 735.9 | **738.3** | +2.3 |
| Curtailment correlation | January | 0.81 | **0.81** | -0.00 |
| Curtailment correlation | June | 0.71 | **0.70** | -0.00 |

## Summary

Thermal plants in all countries were derated for forced and planned outages. This reflects how plants are actually available, not the training weeks, so it should hold for any week of 2025. With less thermal capacity, the mean price rises a little (+0.6 EUR/MWh in January, +0.8 in June). As a result, price MAE improves slightly in both weeks, but the January price bias gets worse (3.0 to 3.7). Load shedding in January rises from 605 to 664 MWh, so the system is tighter in winter. Curtailment barely moves, because it is caused by the grid and not by the thermal fleet. The big errors are unchanged: the model misses the low prices on 6 and 7 January and the negative prices in June (the model's price stops at 0), and it curtails about three times too much in June.
