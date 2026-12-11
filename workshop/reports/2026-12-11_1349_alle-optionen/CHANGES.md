# Changes in run: Alle Optionen

Compared with the previous run **must-run** (`2026-12-11_1345_must-run`) and the original baseline (`2026-12-11_0936_original`).

## What changed in the model

- Unit commitment (linearised, still an LP) on top of the run "must-run", all other options as there
- Start-up + shut-down cost per MW: wear + start-up fuel x (fuel + CO2 price of the day); DIW DP 1540, Tab. 2
- Minimum load from the same table; blocks >= 100 MW; no min up/down times, no ramps

Model commits since the compared run:
- `7ced8fc` Unit commitment short form: start-up/shut-down costs and minimum load, blocks >= 100 MW

```
config/backcast_all_options.yaml | 12 ++++++++++++
 config/config.backcast.yaml      |  2 +-
 workshop/calibration.py          | 34 ++++++++++++++++++++++++----------
 3 files changed, 37 insertions(+), 11 deletions(-)
```
- Note: the compared run had uncommitted changes itself (its `model.diff`).

## Change in results

✓ better, ✗ worse. Bias closer to zero is better.

| Score | Week | Original | Previous | This run | Δ previous | Δ original |
|:--|:--|--:|--:|--:|--:|--:|
| Price MAE (EUR/MWh) | January | 22.2 | 20.6 | **19.3** | -1.2 ✓ | -2.9 ✓ |
| Price MAE (EUR/MWh) | June | 18.7 | 24.1 | **21.8** | -2.3 ✓ | +3.1 ✗ |
| Price bias (EUR/MWh) | January | 3.0 | 4.5 | **5.3** | +0.8 ✗ | +2.3 ✗ |
| Price bias (EUR/MWh) | June | -4.3 | -21.4 | **-18.8** | +2.6 ✓ | -14.5 ✗ |
| Price correlation | January | 0.83 | 0.85 | **0.85** | +0.00 | +0.02 ✓ |
| Price correlation | June | 0.90 | 0.90 | **0.91** | +0.00 | +0.00 |
| Curtailment MAE (GWh/day) | January | 20.4 | 34.6 | **32.8** | -1.8 ✓ | +12.4 ✗ |
| Curtailment MAE (GWh/day) | June | 72.5 | 20.6 | **20.0** | -0.6 ✓ | -52.5 ✓ |
| Curtailment, model (GWh) | January | 237.3 | 80.0 | **92.3** | +12.3 | -145.0 |
| Curtailment, model (GWh) | June | 735.9 | 120.1 | **133.8** | +13.6 | -602.2 |
| Curtailment correlation | January | 0.81 | 0.91 | **0.92** | +0.01 ✓ | +0.11 ✓ |
| Curtailment correlation | June | 0.71 | 0.53 | **0.57** | +0.04 ✓ | -0.14 ✗ |

## Summary

Unit commitment with start-up and shut-down costs (linearised, so still an LP; Hua et al. 2017) on top of "must-run". Everything else is unchanged, so this run shows the effect of unit commitment alone. Sources: start-up fuel per MW (cold start), wear per MW and minimum load are from Schill, Pahle and Gambardella (2016), "On Start-up Costs of Thermal Power Plants in Markets with Increasing Shares of Fluctuating Renewables", DIW Discussion Paper 1540, Table 2 (DIW plant database; Schröder et al. 2013, DIW Data Documentation 68). As in the paper, coal and lignite make warm starts (50 % of the cold-start fuel), nuclear hot starts (30 %) and gas and oil cold starts. Cost of one cycle = wear + start-up fuel × (fuel price + CO2 price × emission factor), at the model's fuel and CO2 prices of the day: lignite about 144, hard coal 162–170, CCGT 216–244, OCGT 30, oil 229, nuclear 87 EUR/MW. Half of it is charged at start-up and half at shut-down, which keeps the cost per cycle and allows the tighter constraints of Hua et al. The PyPSA-Eur file data/unit_commitment.csv has only the wear part (24–60 EUR/MW) and so is far too low. Short form, for solve time (about 6 minutes per round instead of 25 or more): only blocks of at least 100 MW (147 of 398 thermal blocks, 97 % of the capacity), no minimum up and down times, no ramp limits (UC_FULL = True restores them). The must-run part of each German block stays fixed; only the rest is committable.

All parameters come from the literature and the model's own fuel prices, not from the training weeks, so they hold for any week of 2025.

**Effect:** small, but better in both weeks: price MAE 20.6 → 19.3 (January) and 24.1 → 21.8 EUR/MWh (June), curtailment MAE −1.8 and −0.6 GWh/day. Thermal blocks now avoid short cycles. In June, lignite runs only at its must-run of 3 GW at midday in both runs, and in the evening the flexible blocks start less often, because a start for a few hours no longer pays (lignite 19–22 h: 4.8 instead of 5.8 GW). Evening prices rise to cover the start-up costs (Thursday peak 155 instead of 125 EUR/MWh; observed 250). In January, the evening peaks on Thursday and Sunday rise by 5 to 10 EUR/MWh. Modelled curtailment rises by about 13 GWh per week, because blocks at minimum load keep running in windy or sunny hours.

**Limits:** the flexible part of German CCGT does not run in either week, with or without unit commitment (gas output comes from the must-run part), so its start-up costs have no effect here. The June bias (−19 EUR/MWh) is still caused by too much solar and offshore wind (see "must-run"), not by the thermal plants.
