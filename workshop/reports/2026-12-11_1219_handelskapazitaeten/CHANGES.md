# Changes in run: Handelskapazitäten

Compared with the previous run **Wind adjustment** (`2026-12-11_1024_wind-adjustment`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- `ea32098` Market run: cross-border trade limits published for the day-ahead auction

```
rules/backcast.smk      |  2 ++
 workshop/calibration.py | 84 +++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 86 insertions(+)
```

## Cross-border trade capacity of the market run, MW

Before: lines at s_nom x s_max_pu plus DC links. After: published trade limits (JAO maxBex / NTC), mean over the scored days of the week. Export = from the first zone to the second.

| Border | Export before | Export January | Export June | Import before | Import January | Import June | Source |
|:--|--:|--:|--:|--:|--:|--:|:--|
| DE-AT | 7,007 | 5,736 | 5,355 | 7,007 | 5,051 | 4,599 | published |
| DE-BE | 1,688 | 5,105 | 4,913 | 1,688 | 5,918 | 4,452 | published |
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

In the market run, every line and DC link between two bidding zones is replaced by a link limited to the trade capacity JAO published before the day-ahead auction (Core maxBex, Hansa/Nordic NTC), hourly and per direction. The data is known at D-1, so the rule holds for any week of 2025, the test week included; nothing is fitted to the training weeks. The exchange is redistributed rather than reduced: exports to NL drop from 2.7 to 0.8 GW (January) because DE→NL is now only about 2.7 GW, while BE takes more (1.1 → 2.8 GW), since the DE-BE border grows from ALEGrO plus BE-LU (1.7 GW) to a maxBex of about 5 GW. Net exports hardly change (January about 4.8 → 5.1 GW, June 2.6 → 2.6 GW against observed 0.9 and −0.1 GW), so the effect on the price is small: MAE −1.0 EUR/MWh in January, +0.7 in June; curtailment is unchanged in January and −5 GWh in June. The trade limits are not what keeps the model's German export too high: the sum of maxBex values (about 31 to 32 GW without CH) cannot all be used at once in the real flow-based domain, and DE-CH (14 GW of lines, no public data) is still open. Next candidates: a joint limit on Core exports (e.g. the flow-based domain, or the hourly sum of German net positions the domain allowed) and the Swiss borders.
