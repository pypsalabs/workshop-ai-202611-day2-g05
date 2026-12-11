# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the reference prices of the Nordic boundary nodes used in calibrate().

For NO2, SE3 and SE4 the day-ahead prices of 2024 are averaged per calendar
month and local hour of day (Europe/Berlin, which is also Nordic local time).
The result is a "typical 2024 day" per month: 12 x 24 rows.

Only 2024 data is used, so the same rule holds for any week of 2025 and no
observed outcome of 2025 (training or test week) enters the model.

Source: Energy-Charts API (api.energy-charts.info). NO2 and SE4 are CC BY 4.0
(Bundesnetzagentur | SMARD.de). SE3 is published by Energy-Charts "for private
and internal use only": fine for the workshop, do not redistribute it.

Usage:
    pixi run python -I workshop/build_nordic_prices.py <download_dir> <output.csv>
"""

import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

ZONES = ["NO2", "SE3", "SE4"]
URL = "https://api.energy-charts.info/price?bzn={zone}&start=2024-01-01T00:00Z&end=2025-01-01T00:00Z"
TIMEZONE = "Europe/Berlin"


def fetch(zone: str, download_dir: Path) -> pd.Series:
    path = download_dir / f"{zone}_2024.json"
    if not path.exists():
        with urllib.request.urlopen(URL.format(zone=zone), timeout=120) as r:
            path.write_bytes(r.read())
    data = json.loads(path.read_text())
    s = pd.Series(
        data["price"],
        index=pd.to_datetime(data["unix_seconds"], unit="s", utc=True),
        dtype=float,
    )
    s = s[s.index.tz_convert(TIMEZONE).year == 2024]
    if s.isna().mean() > 0.01:
        raise ValueError(f"{zone}: {s.isna().mean():.1%} of the hours are missing.")
    return s


def main(download_dir: str, output: str) -> None:
    download_dir = Path(download_dir)
    download_dir.mkdir(parents=True, exist_ok=True)
    columns = {}
    for zone in ZONES:
        s = fetch(zone, download_dir)
        local = s.index.tz_convert(TIMEZONE)
        columns[zone] = s.groupby([local.month, local.hour]).mean()
    df = pd.DataFrame(columns).round(2)
    df.index.names = ["month", "hour"]
    if len(df) != 12 * 24:
        raise ValueError(f"Expected 288 month-hour rows, got {len(df)}.")
    df.to_csv(output)
    print(df.groupby(level="month").mean().round(1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
