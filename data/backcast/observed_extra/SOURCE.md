# Observed series for the evaluation report

Fetched 2026-12-11 with `scripts/backcast/fetch_observed_extra.py` from the Energy-Charts API of Fraunhofer ISE (https://api.energy-charts.info, country `de`), training weeks only.

- `*_generation.csv`: `/public_power`, public net generation per production type and load, MW.
- `*_exchange_commercial.csv`: `/cbet`, cross-border trading (commercial schedules), MW, export positive.
- `*_exchange_physical.csv`: `/cbpf`, cross-border physical flows, MW, export positive.

Hourly means of quarter-hourly values, UTC. Underlying data: ENTSO-E Transparency Platform, EEX, Fraunhofer ISE; see https://www.energy-charts.info for terms of use.
