# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the monthly must-run of German thermal and biomass plants used in calibrate().

Must-run here means output that stays online although the price says switch
off: for each technology and calendar month of 2024, the mean output in the
cheapest 5 % of hours of that month (DE-LU day-ahead price). Reasons in
reality: heat supply of CHP plants (hence the winter peak of hard coal and
gas), inflexible lignite units, system services, own supply of industry and
refineries, price-independent support of biomass. Result: 12 rows, GW.

Biomass also gets an upper bound (biomass_max_gw): the 95th percentile of its
hourly output in the month. In 2024 German biomass ran in a narrow band (for
example January 4.1 to 4.8 GW, June 3.6 to 4.4 GW) of about half its installed
capacity: many biogas plants are oversized for flexible operation, and their
energy is limited by the gas they produce, not by the generator.

Only 2024 data is used, so the same rule holds for any week of 2025 and no
observed outcome of 2025 (training or test week) enters the model.

As a check against the literature: at Christmas 2023, 38 hours at prices of
zero or below, 3.4 GW lignite, 2.8 GW gas, 1.4 GW hard coal, 0.4 GW oil and
5 GW biomass stayed online (O. Ruhnau, 2024). The Bundesnetzagentur
(Bericht ueber die Mindesterzeugung 2021) found the conventional floor of the
plants that do not react to price at 11.8 to 16.6 GW in 2019/20, nuclear
included; CHP was the main reason operators gave for lignite, coal and gas.

Source: Energy-Charts API (api.energy-charts.info), /public_power (net public
generation, without industrial own supply) and /price (DE-LU day-ahead,
CC BY 4.0, Bundesnetzagentur | SMARD.de).

Usage:
    pixi run python -I workshop/build_mustrun.py <download_dir> <output.csv>
"""

import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

API = "https://api.energy-charts.info"
PERIOD = "start=2024-01-01T00:00Z&end=2025-01-01T00:00Z"
URLS = {
    "power": f"{API}/public_power?country=de&{PERIOD}",
    "price": f"{API}/price?bzn=DE-LU&{PERIOD}",
}
TIMEZONE = "Europe/Berlin"
CHEAPEST_SHARE = 0.05  # cheapest 5 % of the hours of each month
BIOMASS_MAX_QUANTILE = 0.95  # upper bound of biomass: 95th percentile of the month's output

TECHS = {  # Energy-Charts name -> column of the output
    "Fossil brown coal / lignite": "lignite",
    "Fossil hard coal": "coal",
    "Fossil gas": "gas",
    "Fossil oil": "oil",
    "Biomass": "biomass",
}


def fetch(kind: str, download_dir: Path) -> dict:
    path = download_dir / f"{kind}_2024.json"
    if not path.exists():
        with urllib.request.urlopen(URLS[kind], timeout=300) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text())


def hourly(index_seconds, values) -> pd.Series:
    s = pd.Series(values, index=pd.to_datetime(index_seconds, unit="s", utc=True), dtype=float)
    s = s.resample("h").mean()  # generation comes in quarter hours
    return s[s.index.tz_convert(TIMEZONE).year == 2024]


def main(download_dir: str, output: str) -> None:
    download_dir = Path(download_dir)
    download_dir.mkdir(parents=True, exist_ok=True)
    power, price = fetch("power", download_dir), fetch("price", download_dir)

    gen = pd.DataFrame(
        {
            TECHS[p["name"]]: hourly(power["unix_seconds"], p["data"]) / 1e3  # MW -> GW
            for p in power["production_types"]
            if p["name"] in TECHS
        }
    )
    if set(gen.columns) != set(TECHS.values()):
        raise ValueError(f"Missing technologies: {set(TECHS.values()) - set(gen.columns)}")
    price = hourly(price["unix_seconds"], price["price"]).reindex(gen.index)
    for name, s in [("price", price), *gen.items()]:
        if s.isna().mean() > 0.01:
            raise ValueError(f"{name}: {s.isna().mean():.1%} of the hours are missing.")

    month = gen.index.tz_convert(TIMEZONE).month
    rows = {}
    for m in range(1, 13):
        p, g = price[month == m], gen[month == m]
        rows[m] = g[p <= p.quantile(CHEAPEST_SHARE)].mean()
    df = pd.DataFrame(rows).T[list(TECHS.values())]
    df.columns = [f"{c}_gw" for c in df.columns]
    # Upper bound of biomass: output hardly moves with price, the energy is
    # limited by the gas and fuel production, not by the (often doubled)
    # generator capacity of flexible biogas plants.
    df["biomass_max_gw"] = gen["biomass"].groupby(month).quantile(BIOMASS_MAX_QUANTILE).to_numpy()
    df = df.round(3)
    df.index.name = "month"
    df.to_csv(output)
    print(df.round(2))


if __name__ == "__main__":
    main(*sys.argv[1:3])
