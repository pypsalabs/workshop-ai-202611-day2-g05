# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the hourly cross-border trade limits of 2025 used in calibrate().

The limits are those published for the day-ahead auction, before it closes
(D-1, 12:00 CET), so they are allowed for any week of 2025, the test week
included. No outcome of the auction (prices, flows, net positions) is read.

Source: JAO Publication Tool, ``maxExchanges`` of two capacity calculation
regions:

- Core (flow-based): ``maxBex``, the largest exchange between two bidding
  zones the final flow-based domain allows when all other exchanges are zero.
  Core has no NTCs; maxBex is the closest per-border figure.
- Nordic: the NTCs of the Hansa borders (DE-DK1, DE-DK2, DE-NO2, DE-SE4,
  NL-DK1, NL-NO2, PL-SE4) and the maxBex of the Nordic flow-based region
  (DK1-NO2, DK1-SE3, DK1-DK2, DK2-SE4, ...).

The Swiss borders (CH-DE, CH-FR, CH-AT) are in neither; their day-ahead
capacity is sold in explicit auctions and needs an API key (JAO or ENTSO-E).

Output: one row per UTC hour of 2025, one column per direction ``A_B`` (MW
that zone A can export to zone B). Bidding zones as JAO names them; ``DE`` is
the DE-LU zone. Quarter-hour values (if any) are averaged to hours.

Usage:
    pixi run python -I workshop/build_ntc.py <download_dir> <output.csv>
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://publicationtool.jao.eu/{region}/api/data/maxExchanges?FromUtc={start}&ToUtc={end}"
REGIONS = ["core", "nordic"]
START, END = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01")
CHUNK = pd.Timedelta(days=2)  # the API refuses longer ranges
FMT = "%Y-%m-%dT%H:%M:%S.000Z"
ZONES = {"DE", "NL", "BE", "FR", "CH", "AT", "CZ", "PL", "DK1", "DK2", "NO2", "SE3", "SE4"}


def fetch(region: str, start: pd.Timestamp, download_dir: Path) -> list[dict]:
    path = download_dir / f"{region}_{start:%Y-%m-%d}.json"
    if not path.exists():
        end = min(start + CHUNK, END)
        url = URL.format(region=region, start=start.strftime(FMT), end=end.strftime(FMT))
        req = urllib.request.Request(url, headers={"User-Agent": "pypsa-eur-backcast"})
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    path.write_bytes(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 7:
                    raise
                time.sleep(15 * (attempt + 1))  # rate limit of the API
        time.sleep(1.0)
    return json.loads(path.read_text())["data"]


def build(region: str, download_dir: Path) -> pd.DataFrame:
    rows = []
    for start in pd.date_range(START, END, freq=CHUNK, inclusive="left"):
        rows += fetch(region, start, download_dir)
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df.pop("dateTimeUtc")).dt.tz_localize(None)
    df = df.filter(like="border_").rename(columns=lambda c: c.removeprefix("border_"))
    df = df[~df.index.duplicated()].sort_index()
    return df.astype(float).resample("h").mean()


if __name__ == "__main__":
    download_dir, output = Path(sys.argv[1]), Path(sys.argv[2])
    download_dir.mkdir(parents=True, exist_ok=True)
    frames = [build(region, download_dir) for region in REGIONS]
    # a border published by both regions keeps the Core value
    ntc = pd.concat(frames, axis=1)
    ntc = ntc.loc[:, ~ntc.columns.duplicated()]
    # keep directions between bidding zones of the model
    pairs = ntc.columns.str.split("_")
    keep = [len(p) == 2 and set(p) <= ZONES for p in pairs]
    ntc = ntc.loc[:, keep]
    ntc = ntc.reindex(pd.date_range(START, END, freq="h", inclusive="left"))
    ntc.index.name = "snapshot"
    ntc.round(0).to_csv(output)
    missing = ntc.isna().sum()
    print(f"Wrote {output}: {len(ntc)} hours, {ntc.shape[1]} directions.")
    print("Hours missing per direction (largest):")
    print(missing.sort_values(ascending=False).head(10).to_string())
