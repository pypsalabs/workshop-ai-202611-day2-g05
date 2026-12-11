# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Cross-border trade capacity of the market run, before and after the published trade limits.

    pixi run python workshop/trade_capacity_table.py <output.csv> [week ...]

"before": what the market run could trade until apply_trade_limits() came in:
lines at s_nom x s_max_pu, DC links at their rating (incl. the Nordic cables
of calibration.py). "after": the trade limits of data/backcast/ntc_2025.csv,
mean over the scored days of each week (Monday to Sunday, local time); DE-BE
adds ALEGrO's range from data/backcast/maxnetpos_2025.csv. One extra row,
source "maxNetPos": the limit on the Core net position of DE-LU against the
sum of the German Core borders.
Borders without published data keep their lines (before = after).

Directions: from A to B, with A = DE where Germany is involved. MW.
Only data known before the auction is read; no model is solved.
"""

import sys
from pathlib import Path

import pandas as pd
import pypsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.backcast.common import week_window  # noqa: E402
from workshop import calibration as cal  # noqa: E402

NETWORK = "resources/de-backcast-2025/networks/backcast_2025.nc"
WEEKS = ["2025-01-06", "2025-06-23"]
TIMEZONE = "Europe/Berlin"


def before(n: pypsa.Network) -> pd.DataFrame:
    """Trade capacity per border and direction from the network's lines and DC links."""
    zone = cal.bidding_zone(n)
    rows = []
    for c in ("Line", "Link"):
        df = n.static(c)
        df = df[df.bus0.isin(zone.index) & df.bus1.isin(zone.index)]
        if c == "Link":
            df = df[df.carrier == "DC"]
            fwd, back = df.p_nom * df.p_max_pu, -df.p_nom * df.p_min_pu
        else:
            fwd = back = df.s_nom * df.s_max_pu
        for name in df.index:
            z0, z1 = zone[df.at[name, "bus0"]], zone[df.at[name, "bus1"]]
            if z0 != z1:
                rows += [(z0, z1, fwd[name]), (z1, z0, back[name])]
    return pd.DataFrame(rows, columns=["from", "to", "mw"]).groupby(["from", "to"]).mw.sum()


def main(output: str, weeks: list[str]) -> None:
    n = pypsa.Network(NETWORK)
    n.set_snapshots(n.snapshots[:1])
    cal.add_nordic_boundary(n)
    old = before(n)
    table = pd.read_csv(cal.NTC_TABLE, index_col=0, parse_dates=True)
    netpos = pd.read_csv(cal.NETPOS_TABLE, index_col=0, parse_dates=True)

    borders = sorted({tuple(sorted(k)) for k in old.index})
    # Germany first, then alphabetical
    borders = [(a, b) if a == "DE" or b != "DE" else (b, a) for a, b in borders]
    borders.sort(key=lambda ab: (ab[0] != "DE", ab))
    rows = []
    for week in weeks:
        _, start, end = week_window(week, 0, TIMEZONE)
        t = table.loc[(table.index >= start) & (table.index < end)].copy()
        npw = netpos.loc[(netpos.index >= start) & (netpos.index < end)]
        t["DE_BE"] += npw["maxALDE"]  # ALEGrO, a Core zone of its own
        t["BE_DE"] += npw["maxALBE"]
        for a, b in borders:
            ab, ba = f"{a}_{b}", f"{b}_{a}"
            published = ab in t and ba in t
            new_ab = t[ab].mean() if published else old[(a, b)]
            new_ba = t[ba].mean() if published else old[(b, a)]
            rows.append({
                "week": week, "border": f"{a}-{b}", "from": a, "to": b,
                "before_export": old[(a, b)], "before_import": old[(b, a)],
                "after_export": new_ab, "after_import": new_ba,
                "after_export_min": t[ab].min() if published else new_ab,
                "after_export_max": t[ab].max() if published else new_ab,
                "after_import_min": t[ba].min() if published else new_ba,
                "after_import_max": t[ba].max() if published else new_ba,
                "source": "published" if published else "no data, lines kept",
            })
        core = [r for r in rows if r["week"] == week and r["from"] == "DE" and r["to"] in cal.CORE_ZONES]
        before_sum = sum(r["before_export"] for r in core), sum(r["before_import"] for r in core)
        rows.append({
            "week": week, "border": "DE net position in Core", "from": "DE", "to": "Core",
            "before_export": before_sum[0], "before_import": before_sum[1],
            "after_export": npw["maxDE"].mean(), "after_import": -npw["minDE"].mean(),
            "after_export_min": npw["maxDE"].min(), "after_export_max": npw["maxDE"].max(),
            "after_import_min": -npw["minDE"].max(), "after_import_max": -npw["minDE"].min(),
            "source": "maxNetPos",
        })
    df = pd.DataFrame(rows)
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(0)
    df.to_csv(output, index=False)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or WEEKS)
