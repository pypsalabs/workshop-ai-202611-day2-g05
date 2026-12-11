# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Fetch further observed series of the training weeks for the evaluation report.

Not a workflow rule; run by hand (needs internet), result is committed:

    pixi run python scripts/backcast/fetch_observed_extra.py --weeks 2025-01-06 2025-06-23

Source: Energy-Charts API of Fraunhofer ISE (https://api.energy-charts.info), country ``de``:

- ``/public_power``: public net electricity generation per production type and load, MW
  (Energy-Charts from ENTSO-E Transparency, EEX and own data). Industrial own generation is not in it.
- ``/cbet``: cross-border electricity trading (commercial schedules) of Germany per neighbour, GW.
- ``/cbpf``: cross-border physical flows of Germany per neighbour, GW.

Energy-Charts signs imports positive; the files below use exports positive, as the model.

Output per week, hourly means, UTC, scored days only:

- ``<outdir>/<monday>_generation.csv``: MW per production type and ``Load``
- ``<outdir>/<monday>_exchange_commercial.csv``, ``<outdir>/<monday>_exchange_physical.csv``:
  MW net export per neighbour (columns are ISO codes)

The test week (15 to 21 September 2025) is refused: its observed outcomes must not be used.
"""

import argparse
import datetime as dt
import json
import urllib.request
from pathlib import Path

import pandas as pd

from scripts.backcast.common import week_window

API = "https://api.energy-charts.info"
FORBIDDEN = (pd.Timestamp("2025-09-13"), pd.Timestamp("2025-09-23"))  # test week incl. lead-in, UTC
ISO = {
    "Austria": "AT", "Belgium": "BE", "Czech Republic": "CZ", "Denmark": "DK", "France": "FR",
    "Luxembourg": "LU", "Netherlands": "NL", "Norway": "NO", "Poland": "PL", "Sweden": "SE",
    "Switzerland": "CH",
}


def get(endpoint: str, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    if start < FORBIDDEN[1] and end > FORBIDDEN[0]:
        raise ValueError("Refusing to fetch observed data of the test week.")
    fmt = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
    url = f"{API}/{endpoint}?country=de&start={fmt(start)}&end={fmt(end)}"
    req = urllib.request.Request(url, headers={"User-Agent": "pypsa-eur-backcast"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def frame(d: dict, key: str, scale: float) -> pd.DataFrame:
    idx = pd.to_datetime(d["unix_seconds"], unit="s")
    df = pd.DataFrame({x["name"]: x["data"] for x in d[key]}, index=idx).astype(float) * scale
    return df.groupby(df.index.floor("h")).mean()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--weeks", nargs="+", required=True)
    p.add_argument("--outdir", default="data/backcast/observed_extra")
    p.add_argument("--timezone", default="Europe/Berlin")
    args = p.parse_args()
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    for week in args.weeks:
        _, start, end = week_window(week, 0, args.timezone)
        last = end - pd.Timedelta("15min")
        sns = pd.date_range(start, end, freq="h", inclusive="left")

        gen = frame(get("public_power", start, last), "production_types", 1.0).reindex(sns)
        gen.index.name = "time_utc"
        gen.round(1).to_csv(out / f"{week}_generation.csv")

        for endpoint, kind in [("cbet", "commercial"), ("cbpf", "physical")]:
            ex = -frame(get(endpoint, start, last), "countries", 1e3)  # GW import+ -> MW export+
            ex = ex.drop(columns="sum", errors="ignore").rename(columns=ISO).reindex(sns)
            ex.index.name = "time_utc"
            ex.round(1).to_csv(out / f"{week}_exchange_{kind}.csv")
        print(f"{week}: {len(gen)} hours, {gen.isna().any(axis=1).sum()} with gaps")

    (out / "SOURCE.md").write_text(
        "# Observed series for the evaluation report\n\n"
        f"Fetched {dt.date.today()} with `scripts/backcast/fetch_observed_extra.py` from the Energy-Charts API "
        "of Fraunhofer ISE (https://api.energy-charts.info, country `de`), training weeks only.\n\n"
        "- `*_generation.csv`: `/public_power`, public net generation per production type and load, MW.\n"
        "- `*_exchange_commercial.csv`: `/cbet`, cross-border trading (commercial schedules), MW, export positive.\n"
        "- `*_exchange_physical.csv`: `/cbpf`, cross-border physical flows, MW, export positive.\n\n"
        "Hourly means of quarter-hourly values, UTC. Underlying data: ENTSO-E Transparency Platform, EEX, "
        "Fraunhofer ISE; see https://www.energy-charts.info for terms of use.\n"
    )
