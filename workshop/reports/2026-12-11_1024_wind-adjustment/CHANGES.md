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

German wind now uses the installed capacity of each month and the real offshore location: the Baltic gets 1.83 GW instead of about 4.9 GW, and most of the North Sea capacity is connected in Lower Saxony. Offshore uses wake losses that depend on wind speed. Onshore follows a curve fitted to measured 2025 output, without September or the training weeks, and with 2024 curtailment added back. All of these are based on capacities, physics and annual data, not on the training weeks.

Wind energy moves towards measured output. Onshore falls from 4,962 to 4,325 GWh in January (measured 3,934). Offshore falls from 1,077 to 988 GWh (measured 518), so it is still almost twice too high: the wake model takes only about 8 % off over the year. Germany's January net exports fall from 1,215 to 807 GWh (observed 318).

The scores get worse anyway. Price MAE rises to 25.3 in January and 21.8 in June, and the January bias to +6.4. With less wind, coal sets the price more often, so prices rise. The model was already too high on 6 and 7 January, when observed prices were 5 to 40 EUR/MWh. The surplus wind was partly hiding other errors in the thermal fleet: the model runs too much hard coal and too little lignite and gas.

Curtailment moves to the North Sea nodes in the north-west. January falls to 59 GWh (observed 322), because the flattened onshore peaks no longer overload the grid. June improves to 495 GWh (observed 230; MAE 51.5 to 37.9).

The wind change has a physical reason and holds for any week, so it should not be undone just to win back the scores. The next leads are the thermal merit order (lignite cheaper than hard coal), the offshore capacity factor that is still too high, and whether 2024 curtailment added back as an annual share is too small for windy weeks.
