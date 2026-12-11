# Changes in run: must-run

Compared with the previous run **NTC new** (`2026-12-11_1335_ntc-new`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `5f26e22` Config of run must-run: must-run and biomass cap on top of NTC new (no unit commitment)
- `30b4917` Run must-run: also German wind and solar bids below zero (res_bids on)

```
config/backcast_mustrun.yaml | 20 ++++++++++++++++++++
 1 file changed, 20 insertions(+)
```
- Plus uncommitted changes, see `model.diff`.
- Note: the compared run had uncommitted changes itself (its `model.diff`).

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 22.3 | **20.6** | -1.7 ✓ | -1.7 ✓ |
| Price MAE (EUR/MWh) | June | 18.7 | 22.3 | **24.1** | +1.8 ✗ | +5.4 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 7.4 | **4.5** | -2.9 ✓ | +1.5 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -17.0 | **-21.4** | -4.5 ✗ | -17.1 ✗ |
| Price correlation | January | 0.83 | 0.82 | **0.85** | +0.03 ✓ | +0.02 ✓ |
| Price correlation | June | 0.90 | 0.90 | **0.90** | +0.01 ✓ | -0.00 |
| Curtailment MAE (GWh/day) | January | 20.4 | 36.0 | **34.6** | -1.4 ✓ | +14.1 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 18.0 | **20.6** | +2.7 ✗ | -51.8 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 70.1 | **80.0** | +9.9 | -157.3 |
| Curtailment, model (GWh) | June | 735.9 | 170.4 | **120.1** | -50.3 | -615.8 |
| Curtailment correlation | January | 0.81 | 0.88 | **0.91** | +0.03 ✓ | +0.10 ✓ |
| Curtailment correlation | June | 0.71 | 0.56 | **0.53** | -0.03 ✗ | -0.17 ✗ |

## Summary

Two changes on top of "NTC new":
- **Must-run:** a monthly must-run for German lignite, coal, CCGT, oil and biomass, with biomass capped at its 2024 output band.
- **Wind and solar bids below zero,** in tranches by support scheme.

Both rest on 2024 data or on the rules of the support schemes, not on the training weeks, so they should hold for any week of 2025.

**January:** the price MAE improves from 22.3 to 20.6 EUR/MWh. Biomass now matches observed output (+64 GWh instead of about double). Monday and Tuesday are still about 50 EUR/MWh too expensive: observed prices fell to 10–40 EUR/MWh. The model's gas output is 755 GWh too low and its wind 860 GWh (on- and offshore) too high, so this gap is not a must-run problem.

**June:** the bias worsens from -17 to -21 EUR/MWh (MAE 22.3 to 24.1). The must-run adds about 9 GW of fixed supply in every hour, and the bids let midday prices fall below zero (about -10 EUR/MWh, close to observed on Mon, Tue and Sun). But evening and night prices are 20–50 EUR/MWh too low, because the model has too much solar (+894 GWh) and offshore wind (+360 GWh). Lignite runs almost only at its must-run of 3 GW, against about 7 GW observed. Modelled curtailment falls from 170 to 120 GWh (observed about 230), and its correlation drops a little.

Both changes look physically right. The poorer June scores come mainly from the oversupply of solar and offshore wind, which they make more visible. The two effects can't be separated in this run: a run with must-run only would show what each one does.
