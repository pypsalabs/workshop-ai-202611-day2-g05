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

## Cross-border trade capacity of the market run, MW

Before: lines at s_nom x s_max_pu plus DC links. After: published trade limits (JAO maxBex / NTC), mean over the scored days of the week. Export = from the first zone to the second.

| Border | Export before | Export January | Export June | Import before | Import January | Import June | Source |
|:--|--:|--:|--:|--:|--:|--:|:--|
| DE-AT | 7,007 | 5,736 | 5,355 | 7,007 | 5,051 | 4,599 | published |
| DE-BE | 1,688 | 6,105 | 5,913 | 1,688 | 6,918 | 5,452 | published |
| DE-CH | 13,951 | 13,951 | 13,951 | 13,951 | 13,951 | 13,951 | no data, lines kept |
| DE-CZ | 4,755 | 3,400 | 2,556 | 4,755 | 5,793 | 4,974 | published |
| DE-DK1 | 5,005 | 2,500 | 2,500 | 5,005 | 2,500 | 2,456 | published |
| DE-DK2 | 600 | 1,000 | 1,000 | 600 | 985 | 985 | published |
| DE-FR | 4,731 | 7,065 | 7,525 | 4,731 | 5,508 | 3,368 | published |
| DE-NL | 9,509 | 2,674 | 2,788 | 9,509 | 6,019 | 4,661 | published |
| DE-NO2 | 1,400 | 1,400 | 1,400 | 1,400 | 1,444 | 1,444 | published |
| DE-PL | 4,880 | 2,912 | 2,680 | 4,880 | 4,057 | 4,117 | published |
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

The maxBex limits per border stay, and in addition the Core net position of DE-LU is limited to the range JAO publishes before the auction (maxNetPos: on average about 13 to 14 GW export and 15 to 18 GW import, against about 33 GW for the German Core borders summed); ALEGrO gets its own range of ±1 GW. Only pre-auction data is used, so the rule holds for every week of 2025, the test week included; nothing is fitted to the training weeks. The limit binds: at the June export peak (Sat 28 June, 09:00 UTC) the German Core exports stop at 14.3 GW. But the surplus now leaves through Switzerland, whose borders still have their physical lines (14 GW, no public trade capacities): 12.3 GW to CH in that hour, and 12.6 GW on average in the 30 hours with the highest exports. Total net exports therefore hardly drop (June peak 31.0 → 28.7 GW, January mean unchanged at 5.1 GW against 0.9 GW observed), and the scores barely move: price MAE unchanged in January and −0.9 EUR/MWh in June, curtailment MAE −1.4 GWh/day in June. Next step: trade limits for the Swiss borders (ENTSO-E or JAO with an API key). Note: RUN.md and model.diff list uncommitted files of a second session (flow-based constraints); they are switched off (backcast: flow_based: false) and did not affect this run.
