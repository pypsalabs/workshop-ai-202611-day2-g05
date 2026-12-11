# Changes in run: Brennstoffpreise 2025

Compared with the previous run **Core-Netzposition (maxNetPos)** (`2026-12-11_1301_core-netzposition-maxnetpos`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `daee8a9` backcast.smk: move maxnetpos into the inputs of solve_week (was in benchmark, SyntaxError)
- `a71c802` Must-run of German thermal and biomass plants from 2024 data
- `19cac89` Fuel and CO2 prices of the day; switches for must-run and unit commitment

```
config/backcast_fuel_prices_on_maxnetpos.yaml |  10 +
 config/config.backcast.yaml                   |   5 +
 rules/backcast.smk                            |   8 +-
 scripts/backcast/solve_week.py                |   2 +
 workshop/calibration.py                       | 283 +++++++++++++++++++++++++-
 5 files changed, 302 insertions(+), 6 deletions(-)
```
- Note: the compared run had uncommitted changes itself (its `model.diff`).

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 24.3 | **24.1** | -0.2 ✓ | +1.9 ✗ |
| Price MAE (EUR/MWh) | June | 18.7 | 21.7 | **20.7** | -1.0 ✓ | +1.9 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 6.0 | **10.8** | +4.8 ✗ | +7.7 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -7.9 | **-6.2** | +1.7 ✓ | -1.9 ✗ |
| Price correlation | January | 0.83 | 0.86 | **0.84** | -0.02 ✗ | +0.01 ✓ |
| Price correlation | June | 0.90 | 0.90 | **0.89** | -0.00 | -0.01 ✗ |
| Curtailment MAE (GWh/day) | January | 20.4 | 37.6 | **36.0** | -1.6 ✓ | +15.5 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 35.8 | **36.1** | +0.4 ✗ | -36.3 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 58.7 | **70.1** | +11.4 | -167.1 |
| Curtailment, model (GWh) | June | 735.9 | 480.2 | **482.9** | +2.7 | -253.0 |
| Curtailment correlation | January | 0.81 | 0.87 | **0.88** | +0.01 ✓ | +0.07 ✓ |
| Curtailment correlation | June | 0.71 | 0.55 | **0.55** | +0.00 | -0.15 ✗ |

## Summary

Run built on **Core-Netzposition (maxNetPos)** with config
`config/backcast_fuel_prices_on_maxnetpos.yaml`: the must-run of `a71c802` and the
unit commitment are **switched off** in this run (calibration_options), so only the
fuel and CO2 prices changed.

- Gas, hard coal and CO2 at the price of the day (TTF, API2, EEX EUA; known on D-2),
  lignite at 3 EUR/MWh_th. Mean German marginal cost, January: CCGT 117 -> 131,
  hard coal 89 -> 110, lignite 107 -> 92; June: CCGT 117 -> 112 (102 to 118 within
  the week), hard coal 89 -> 104, lignite 107 -> 91. Lignite is now below hard coal.
- Price MAE slightly better in both weeks (January -0.2, June -1.0 EUR/MWh).
- January: model price rises by about 5 EUR/MWh with the dearer gas, bias +6 -> +11.
  The fuel prices are market data; the overshoot points to something else being too
  tight in January (e.g. wind, imports), not to the gas price.
- June: gas fell during the week (front-month 40.5 -> 33), bias -7.9 -> -6.2.
- Curtailment almost unchanged (it depends on the grid, not on the fuel order).
- Still no negative-price hours (observed 32 in June).
