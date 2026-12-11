# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Daily fuel and CO2 prices of 2025 for the backcast, as known before each day-ahead auction.

    pixi run python workshop/build_fuel_prices.py <download_dir> data/backcast/fuel_prices_2025.csv

Downloads into <download_dir> (an empty folder) and writes one row per delivery day:

- gas_eur_mwh: Dutch TTF natural gas, front-month future (ICE Endex), EUR/MWh (Yahoo Finance TTF=F)
- coal_usd_t: API2 CIF ARA coal, front-month future, USD/t (Yahoo Finance MTF=F)
- usd_per_eur: ECB reference rate (ECB Data Portal, EXR.D.USD.EUR.SP00.A)
- co2_eur_t: EUA primary auction clearing price on EEX, EUR/t
  (public.eex-group.com/eex/eua-auction-report, 2024 and 2025 files). On days without auction
  (e.g. the pause from mid-December to early January) the SparkChange Physical Carbon EUA ETC
  (Yahoo Finance CO2.L) times its median ratio to the auction price in 2024 (about 1.03; the ETC
  carries fees), so no stale price is carried over the pause.
- coal_eur_mwh: API2 / usd_per_eur / 6.978 MWh/t (6000 kcal/kg)

Ex ante: the day-ahead auction for delivery day D closes at 12:00 on D-1, before that day's futures
settle. Every value for D is therefore the last one published on D-2 or earlier (closes) - for the
EUA auction (11:00) one day later would be allowed too, but one rule for all keeps it simple.
Only fuel and CO2 prices, no power market outcome, so the rule holds for every week of 2025.
"""

import io
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

UA = "Mozilla/5.0"
START, END = "2024-11-01", "2025-12-31"
MWH_PER_T_COAL = 6.978  # 6000 kcal/kg NAR
LAG_DAYS = 2


def fetch(url: str, target: Path) -> Path:
    subprocess.run(["curl", "-sSfL", "-A", UA, "-o", str(target), url], check=True)
    return target


def yahoo(symbol: str, folder: Path) -> pd.Series:
    t0, t1 = (int(pd.Timestamp(d, tz="UTC").timestamp()) for d in (START, END))
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={t0}&period2={t1}&interval=1d"
    r = json.loads(fetch(url, folder / f"{symbol.replace('=', '_')}.json").read_text())["chart"]["result"][0]
    s = pd.Series(r["indicators"]["quote"][0]["close"],
                  index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float)
    return s.dropna().groupby(level=0).last()


def ecb_usd(folder: Path) -> pd.Series:
    url = ("https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
           f"?startPeriod={START}&endPeriod={END}&format=csvdata")
    df = pd.read_csv(fetch(url, folder / "ecb_usd_eur.csv"))
    return pd.Series(df.OBS_VALUE.to_numpy(float), index=pd.to_datetime(df.TIME_PERIOD))


def eex_eua(folder: Path) -> pd.Series:
    parts = []
    for year in (2024, 2025):
        url = ("https://public.eex-group.com/eex/eua-auction-report/"
               f"emission-spot-primary-market-auction-report-{year}-data.xlsx")
        x = pd.read_excel(fetch(url, folder / f"eua_auction_{year}.xlsx"), header=5)
        x = x[x["Status"].astype(str).str.lower().eq("successful")]
        parts.append(pd.Series(x["Auction Price €/tCO2"].to_numpy(float),
                               index=pd.to_datetime(x["Date"]).dt.normalize()))
    return pd.concat(parts).groupby(level=0).mean()  # days with two auctions: mean


def co2_price(folder: Path) -> pd.Series:
    """EUA auction price; days without auction from the EUA ETC, scaled with the ratio of 2024."""
    auction, etc = eex_eua(folder), yahoo("CO2.L", folder)
    ratio = (auction / etc).dropna().loc[:"2024-12-31"].median()
    print(f"EUA auction / ETC, median 2024: {ratio:.4f}")
    return auction.combine_first(etc * ratio)


def main(folder: Path, output: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    raw = pd.DataFrame({
        "gas_eur_mwh": yahoo("TTF=F", folder),
        "coal_usd_t": yahoo("MTF=F", folder),
        "usd_per_eur": ecb_usd(folder),
        "co2_eur_t": co2_price(folder),
    }).sort_index()
    days = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    # value for delivery day D: last observation dated D - LAG_DAYS or earlier
    known = raw.reindex(raw.index.union(days - pd.Timedelta(days=LAG_DAYS))).ffill()
    daily = known.loc[days - pd.Timedelta(days=LAG_DAYS)].set_axis(days)
    daily["coal_eur_mwh"] = daily.coal_usd_t / daily.usd_per_eur / MWH_PER_T_COAL
    daily = daily.dropna(how="all").round(3)
    daily.index.name = "date"
    output.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(output)
    print(daily.resample("MS").mean().round(1).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
