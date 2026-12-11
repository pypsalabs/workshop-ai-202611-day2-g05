# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the effective trade capacity of the German borders from the schedules of 2024.

For every neighbour of DE-LU and both directions: the 95th percentile of the
hourly commercial schedules of 2024 in a three-month window around each
calendar month (for September: August to October 2024; the window wraps
around the year end). What the market scheduled over a border in only 5 % of
the hours is taken as the most it can trade there. calibrate() uses it as an
upper limit on top of the published limits (maxBex / NTC / maxNetPos).

Only data of 2024 is used, so the same rule holds for any week of 2025 and no
observed outcome of 2025 (training or test week) enters the model.

Source: Energy-Charts API of Fraunhofer ISE (api.energy-charts.info),
``/cbet``: cross-border electricity trading (commercial schedules) of Germany
per neighbour, from ENTSO-E Transparency. Energy-Charts signs imports
positive; the output uses DE exports positive, as the model.

Output: one row per calendar month (1 to 12), columns ``DE_<nb>`` (export
limit) and ``<nb>_DE`` (import limit), MW, never below zero. Neighbours as
ISO codes; Luxembourg (inside the price zone) is left out, Denmark is one
column (DK1 and DK2 are not split).

Usage:
    pixi run python -I workshop/build_schedule_limits.py <download_dir> <output.csv>
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://api.energy-charts.info/cbet?country=de&start={start}&end={end}"
YEAR = 2024
QUANTILE = 0.95
WINDOW = 1  # months on either side
ISO = {
    "Austria": "AT", "Belgium": "BE", "Czech Republic": "CZ", "Denmark": "DK", "France": "FR",
    "Netherlands": "NL", "Norway": "NO", "Poland": "PL", "Sweden": "SE", "Switzerland": "CH",
}


def fetch(month: pd.Timestamp, download_dir: Path) -> pd.DataFrame:
    path = download_dir / f"cbet_{month:%Y-%m}.json"
    if not path.exists():
        end = month + pd.offsets.MonthBegin(1)
        url = URL.format(start=f"{month:%Y-%m-%dT%H:%MZ}", end=f"{end:%Y-%m-%dT%H:%MZ}")
        req = urllib.request.Request(url, headers={"User-Agent": "pypsa-eur-backcast"})
        for attempt in range(6):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    path.write_bytes(r.read())
                break
            except urllib.error.URLError:
                if attempt == 5:
                    raise
                time.sleep(15 * (attempt + 1))
        time.sleep(1.0)
    d = json.loads(path.read_text())
    idx = pd.to_datetime(d["unix_seconds"], unit="s")
    df = pd.DataFrame({x["name"]: x["data"] for x in d["countries"]}, index=idx).astype(float)
    return df


if __name__ == "__main__":
    download_dir, output = Path(sys.argv[1]), Path(sys.argv[2])
    download_dir.mkdir(parents=True, exist_ok=True)
    months = pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-01", freq="MS")
    raw = pd.concat([fetch(m, download_dir) for m in months])
    raw = raw[~raw.index.duplicated()].sort_index()
    raw = raw[(raw.index >= f"{YEAR}-01-01") & (raw.index < f"{YEAR + 1}-01-01")]
    # GW, imports positive -> MW, exports positive; hourly means
    export = (-raw[list(ISO)] * 1e3).rename(columns=ISO).resample("h").mean()

    rows = {}
    for m in range(1, 13):
        window = [(m - 1 + k) % 12 + 1 for k in range(-WINDOW, WINDOW + 1)]
        e = export[export.index.month.isin(window)]
        row = {}
        for nb in e.columns:
            row[f"DE_{nb}"] = max(e[nb].quantile(QUANTILE), 0.0)
            row[f"{nb}_DE"] = max((-e[nb]).quantile(QUANTILE), 0.0)
        rows[m] = row
    out = pd.DataFrame.from_dict(rows, orient="index").round(0)
    out.index.name = "month"
    out.to_csv(output)
    print(f"Wrote {output} from {len(export)} hours of {YEAR}.")
    print(out.to_string())
