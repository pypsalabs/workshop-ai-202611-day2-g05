# Changes in run: NTC new

Compared with the previous run **Brennstoffpreise 2025** (`2026-12-11_1316_brennstoffpreise-2025`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- Market run: German Core and Swiss borders capped at their 2024 schedule level (p95, 3-month window), on top of Brennstoffpreise 2025
- Unchanged: fuel prices of the day on; must-run and unit commitment off

Model commits since the compared run:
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

## Cross-border trade capacity of the market run, MW

Before: lines at s_nom x s_max_pu plus DC links. After: published trade limits (JAO maxBex / NTC), mean over the scored days of the week. Export = from the first zone to the second.

| Border | Export before | Export January | Export June | Import before | Import January | Import June | Source |
|:--|--:|--:|--:|--:|--:|--:|:--|
| DE-AT | 7,007 | 3,576 | 2,038 | 7,007 | 882 | 1,174 | published, capped by 2024 schedules |
| DE-BE | 1,688 | 1,000 | 836 | 1,688 | 999 | 1,000 | published, capped by 2024 schedules |
| DE-CH | 13,951 | 953 | 775 | 13,951 | 3,609 | 3,889 | 2024 schedules |
| DE-CZ | 4,755 | 1,715 | 1,718 | 4,755 | 1,125 | 928 | published, capped by 2024 schedules |
| DE-DK1 | 5,005 | 2,500 | 2,500 | 5,005 | 2,500 | 2,456 | published |
| DE-DK2 | 600 | 1,000 | 1,000 | 600 | 985 | 985 | published |
| DE-FR | 4,731 | 4,246 | 404 | 4,731 | 3,585 | 3,303 | published, capped by 2024 schedules |
| DE-NL | 9,509 | 1,721 | 1,822 | 9,509 | 3,141 | 2,737 | published, capped by 2024 schedules |
| DE-NO2 | 1,400 | 1,400 | 1,400 | 1,400 | 1,444 | 1,444 | published |
| DE-PL | 4,880 | 1,383 | 1,602 | 4,880 | 916 | 790 | published, capped by 2024 schedules |
| DE-SE4 | 600 | 600 | 600 | 600 | 615 | 615 | published |
| AT-CH | 3,066 | 3,066 | 3,066 | 3,066 | 3,066 | 3,066 | no data, lines kept |
| AT-CZ | 3,191 | 3,994 | 2,805 | 3,191 | 4,808 | 3,678 | published |
| BE-FR | 4,809 | 6,666 | 4,844 | 4,809 | 7,694 | 3,258 | published |
| BE-NL | 4,755 | 3,856 | 2,827 | 4,755 | 4,132 | 4,198 | published |
| CH-FR | 7,945 | 7,945 | 7,945 | 7,945 | 7,945 | 7,945 | no data, lines kept |
| CZ-PL | 3,191 | 4,442 | 3,767 | 3,191 | 2,518 | 2,745 | published |
| DK1-DK2 | 600 | 578 | 536 | 600 | 587 | 569 | published |
| DK1-NL | 700 | 700 | 658 | 700 | 700 | 658 | published |
| DK1-NO2 | 1,632 | 1,632 | 1,632 | 1,632 | 1,632 | 1,632 | published |
| DK1-SE3 | 740 | 693 | 653 | 715 | 707 | 699 | published |
| DK2-SE4 | 1,300 | 1,525 | 1,020 | 1,700 | 1,246 | 1,095 | published |
| NL-NO2 | 700 | 700 | 700 | 700 | 723 | 723 | published |
| PL-SE4 | 600 | 600 | 600 | 600 | 600 | 600 | published |
| DE net position in Core | 32,570 | 13,987 | 12,756 | 32,570 | 17,665 | 15,091 | maxNetPos |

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

On top of "Brennstoffpreise 2025" (fuel prices of the day; no must-run, no unit commitment), the German borders with AT, BE, CZ, FR, NL, PL and CH are capped per hour at the 95th percentile of their 2024 commercial schedules (three-month window), in addition to maxBex/NTC and maxNetPos. Only 2024 data, so the rule holds for every week of 2025 including the test week; it is not fitted to the training weeks, but it carries the market situation of 2024 (e.g. DE→FR only 0.4 GW in June, as France exported in summer 2024). The trade capacity of DE-LU falls from about 54 GW to 15–20 GW, and the exchange now follows the observed shape much better: January net exports 5.4 → 3.6 GW (observed 1.9), BE 2.7 → 0.6 GW (0.5), CH 1.9 → 0.5 GW (0.5), CZ and FR close to observed; June midday exports peak at about 11 GW instead of 29 GW (observed 12–15 GW, so now slightly too low). Price MAE improves in January (24.1 → 22.3 EUR/MWh) and worsens in June (20.7 → 22.3), with the June bias at −17 EUR/MWh: the surplus at midday can no longer leave and the market price drops to zero more often; at night, imports from CH (cap 3.9 GW) and FR (3.3 GW) are higher than observed. Curtailment MAE in June halves (36.1 → 18.0 GWh/day), but mostly mechanically: the grid run is unchanged, the market run now curtails more by itself, so grid minus market shrinks. Note: RUN.md and model.diff list uncommitted files of the paused flow-based session; flow_based is off and did not affect this run.
