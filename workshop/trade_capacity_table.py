"""
Cross-border trade capacity of the market run, before and after apply_trade_limits().

    pixi run python workshop/trade_capacity_table.py <output.csv> [week ...]

"before": what the market run could trade without apply_trade_limits():
lines at s_nom x s_max_pu, DC links at their rating (incl. the Nordic cables
of calibration.py). "after": apply_trade_limits() of workshop/calibration.py
is applied to the network of the week and the limits are read off its links,
mean (and min, max) over the scored days of each week (Monday to Sunday,
local time). So the table always shows what the model uses: published
limits, capped by the 2024 schedules where calibrate() does so. One extra
row, source "maxNetPos": the limit on the Core net position of DE-LU, against
the sum of the German Core borders before.

Directions: from A to B, with A = DE where Germany is involved. MW.
No model is solved.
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


def limits(n: pypsa.Network, zone: pd.Series, sns) -> pd.DataFrame:
    """Hourly trade limit per direction "A_B" from the links and lines between zones."""
    out = {}
    pmax = n.get_switchable_as_dense("Link", "p_max_pu").loc[sns]
    pmin = n.get_switchable_as_dense("Link", "p_min_pu").loc[sns]
    links = n.links[n.links.carrier == "DC"]
    for name, l in links.iterrows():
        z0, z1 = zone.get(l.bus0), zone.get(l.bus1)
        if z0 is None or z1 is None or z0 == z1:
            continue
        for key, v in ((f"{z0}_{z1}", pmax[name] * l.p_nom), (f"{z1}_{z0}", -pmin[name] * l.p_nom)):
            out[key] = out.get(key, 0) + v
    for name, l in n.lines.iterrows():
        z0, z1 = zone.get(l.bus0), zone.get(l.bus1)
        if z0 is None or z1 is None or z0 == z1:
            continue
        for key in (f"{z0}_{z1}", f"{z1}_{z0}"):
            out[key] = out.get(key, 0) + pd.Series(l.s_nom * l.s_max_pu, index=sns)
    return pd.DataFrame(out)


def source(a: str, b: str, ntc: pd.DataFrame) -> str:
    published = f"{a}_{b}" in ntc and f"{b}_{a}" in ntc
    capped = "DE" in (a, b) and ({a, b} - {"DE"}) <= cal.SCHEDULE_NEIGHBOURS
    if published and capped:
        return "published, capped by 2024 schedules"
    if capped:
        return "2024 schedules"
    return "published" if published else "no data, lines kept"


def main(output: str, weeks: list[str]) -> None:
    base = pypsa.Network(NETWORK)
    ntc = pd.read_csv(cal.NTC_TABLE, index_col=0, nrows=1)
    rows = []
    for week in weeks:
        first, start, end = week_window(week, 0, TIMEZONE)
        n = base.copy()
        n.set_snapshots(n.snapshots[(n.snapshots >= start) & (n.snapshots < end)])
        cal.add_nordic_boundary(n)
        old = before(n)
        zone = cal.bidding_zone(n)
        cal.apply_trade_limits(n)
        zone[cal.CORE_HUB] = "DE"
        new = limits(n, zone, n.snapshots)

        borders = sorted({tuple(sorted(k)) for k in old.index})
        # Germany first, then alphabetical
        borders = [(a, b) if a == "DE" or b != "DE" else (b, a) for a, b in borders]
        borders.sort(key=lambda ab: (ab[0] != "DE", ab))
        for a, b in borders:
            ab, ba = new[f"{a}_{b}"], new[f"{b}_{a}"]
            rows.append({
                "week": week, "border": f"{a}-{b}", "from": a, "to": b,
                "before_export": old[(a, b)], "before_import": old[(b, a)],
                "after_export": ab.mean(), "after_import": ba.mean(),
                "after_export_min": ab.min(), "after_export_max": ab.max(),
                "after_import_min": ba.min(), "after_import_max": ba.max(),
                "source": source(a, b, ntc),
            })
        hub = n.links.loc["DE Core net position"]
        exp = n.links_t.p_max_pu["DE Core net position"] * hub.p_nom
        imp = -n.links_t.p_min_pu["DE Core net position"] * hub.p_nom
        core = [r for r in rows if r["week"] == week and r["from"] == "DE" and r["to"] in cal.CORE_ZONES]
        rows.append({
            "week": week, "border": "DE net position in Core", "from": "DE", "to": "Core",
            "before_export": sum(r["before_export"] for r in core),
            "before_import": sum(r["before_import"] for r in core),
            "after_export": exp.mean(), "after_import": imp.mean(),
            "after_export_min": exp.min(), "after_export_max": exp.max(),
            "after_import_min": imp.min(), "after_import_max": imp.max(),
            "source": "maxNetPos",
        })
    df = pd.DataFrame(rows)
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(0)
    df.to_csv(output, index=False)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or WEEKS)
