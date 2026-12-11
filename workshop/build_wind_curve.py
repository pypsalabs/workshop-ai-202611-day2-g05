# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the wind correction used in calibrate(): installed capacity per month
and a capacity-factor curve (model -> measured) for German onshore and
offshore wind.

Curve: quantile mapping of the model's hourly fleet capacity factor (2025
weather, offshore after relocate_offshore() in workshop/calibration.py) onto
the measured fleet capacity factor of 2025. Left out of the fit: all of
September (test week 15 to 21 September and around it) and both training weeks
with their lead-in days, so the training scores stay an honest check.

Measured output is after curtailment by the grid operators. So that the
profile keeps the curtailment the grid run is supposed to produce, the 2024
curtailed energy (Bundesnetzagentur, via SMARD) is added back first, as a
share of 2024 output, spread over the hours in proportion to the square of the
capacity factor (curtailment happens in windy hours; the square is an
assumption), and capped at the highest measured hour. 2025 curtailment totals are not used: they include the test week.

Sources: Energy-Charts API of Fraunhofer ISE (/public_power, /installed_power,
country de; data from ENTSO-E, EEX, Fraunhofer ISE).

Usage:
    pixi run python -I workshop/build_wind_curve.py <download_dir> <output_dir>

Writes <output_dir>/wind_cf_curve.csv and <output_dir>/wind_capacity_2025.csv.
"""

import importlib.util
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pypsa

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.energy-charts.info"
FORBIDDEN = (pd.Timestamp("2025-09-01"), pd.Timestamp("2025-10-01"))  # all of September, UTC
LEFT_OUT = [  # training weeks with lead-in and a day of margin, UTC
    (pd.Timestamp("2025-01-02"), pd.Timestamp("2025-01-14")),
    (pd.Timestamp("2025-06-19"), pd.Timestamp("2025-07-01")),
    FORBIDDEN,
]
# Curtailed by grid operators in 2024, GWh (Bundesnetzagentur, Netzengpassmanagement 2024, via SMARD)
CURTAILED_2024_GWH = {"onwind": 3394.0, "offwind": 4565.0}
COLUMNS = {"onwind": "Wind onshore", "offwind": "Wind offshore"}
QUANTILES = np.linspace(0, 1, 201)


def load_calibration():
    spec = importlib.util.spec_from_file_location("calibration", ROOT / "workshop/calibration.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fetch(url: str, path: Path) -> dict:
    if not path.exists():  # downloads are cached in the download directory
        req = urllib.request.Request(url, headers={"User-Agent": "pypsa-eur-backcast"})
        for attempt in range(6):
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    path.write_bytes(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 5:
                    raise
                time.sleep(30 * (attempt + 1))  # rate limit of the API
        time.sleep(5)
    return json.loads(path.read_text())


def public_power(start: pd.Timestamp, end: pd.Timestamp, dl: Path) -> pd.DataFrame:
    """Hourly wind output in MW, UTC, from start to end (exclusive)."""
    if start < FORBIDDEN[1] and end > FORBIDDEN[0]:
        raise ValueError("Refusing to fetch observed data of September 2025 (test week).")
    last = end - pd.Timedelta("15min")
    fmt = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")  # noqa: E731
    d = fetch(f"{API}/public_power?country=de&start={fmt(start)}&end={fmt(last)}",
              dl / f"public_power_{start:%Y%m%d}.json")
    idx = pd.to_datetime(d["unix_seconds"], unit="s")
    df = pd.DataFrame({x["name"]: x["data"] for x in d["production_types"] if x["name"] in COLUMNS.values()},
                      index=idx).astype(float)
    return df.groupby(df.index.floor("h")).mean()


def months(year, skip=()):
    for m in range(1, 13):
        if m in skip:
            continue
        yield pd.Timestamp(year, m, 1), pd.Timestamp(year, m, 1) + pd.offsets.MonthBegin(1)


def main(dl: Path, out: Path):
    dl.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    # installed capacity per month, GW -> MW
    d = fetch(f"{API}/installed_power?country=de&time_step=monthly&installation_decommission=false",
              dl / "installed_power.json")
    cap = pd.DataFrame({x["name"]: x["data"] for x in d["production_types"] if x["name"] in COLUMNS.values()},
                       index=pd.to_datetime(d["time"], format="%m.%Y")).astype(float) * 1e3
    cap2025 = cap.loc["2025"].rename(columns={v: k for k, v in COLUMNS.items()})
    cap2025.index = cap2025.index.month
    cap2025.index.name = "month"
    cap2025.round(0).to_csv(out / "wind_capacity_2025.csv")

    # curtailment share of 2024 (curtailed / (output + curtailed))
    out2024 = pd.concat([public_power(s, e, dl) for s, e in months(2024)])
    share = {k: CURTAILED_2024_GWH[k] / (out2024[v].sum() / 1e3 + CURTAILED_2024_GWH[k]) for k, v in COLUMNS.items()}

    # measured 2025, without September
    meas = pd.concat([public_power(s, e, dl) for s, e in months(2025, skip=(9,))])
    monthly_cap = cap.loc["2025"].copy()
    monthly_cap.index = monthly_cap.index.month
    cf_meas = meas / monthly_cap.loc[meas.index.month].set_axis(meas.index)

    # model 2025, offshore relocated as in calibrate()
    cal = load_calibration()
    n = pypsa.Network(ROOT / "resources/de-backcast-2025/networks/backcast_2025.nc")
    cal.relocate_offshore(n)
    cf_model = pd.DataFrame({k: cal.fleet_cf(n, cal.wind_generators(n, k)) for k in COLUMNS})

    keep = cf_model.index.intersection(cf_meas.dropna().index)
    for a, b in LEFT_OUT:
        keep = keep[(keep < a) | (keep >= b)]

    curve, summary = {"quantile": QUANTILES}, []
    for k, col in COLUMNS.items():
        m = cf_meas.loc[keep, col].clip(0, 1)
        w = m**2
        added = share[k] / (1 - share[k]) * m.sum()  # curtailed energy in capacity-factor hours
        m_adj = (m + added * w / w.sum()).clip(upper=m.max())  # never above the highest measured hour
        x = cf_model.loc[keep, k]
        curve[f"{k}_model"] = np.quantile(x, QUANTILES)
        curve[f"{k}_measured"] = np.quantile(m_adj, QUANTILES)
        summary.append(f"{k}: {len(keep)} h, model CF {x.mean():.3f}, measured {m.mean():.3f}, "
                       f"measured + curtailment {m_adj.mean():.3f} (2024 share {share[k]:.1%}), "
                       f"q99 model {x.quantile(.99):.2f} measured {m_adj.quantile(.99):.2f}")
    pd.DataFrame(curve).round(4).to_csv(out / "wind_cf_curve.csv", index=False)
    print("\n".join(summary))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
