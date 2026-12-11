# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Unit commitment parameters per technology, as the solved market run of each week used them.

    pixi run python workshop/unit_commitment_table.py <output.csv> [week ...]

Reads results/de-backcast-2025/backcast/weeks/<week>/solved_market.nc (run it right after
workshop/run_backcast.sh, before the next run overwrites them). One row per week and carrier,
German blocks only (other countries where Germany has none, e.g. nuclear): minimum load,
minimum up and down time, ramp limit, and the cost of one start-up + shut-down cycle per MW
(capacity-weighted mean; depends on the fuel and CO2 price of the week). Also the energy
started up in the scored days, in multiples of the online capacity. compare_runs.py draws the
table into changes.png when the file is in the run folder.
"""

import sys
from pathlib import Path

import pandas as pd
import pypsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.backcast.common import week_window  # noqa: E402
from workshop import calibration as cal  # noqa: E402

SOLVED = "results/de-backcast-2025/backcast/weeks/{week}/solved_market.nc"
WEEKS = ["2025-01-06", "2025-06-23"]
TIMEZONE = "Europe/Berlin"


def main(output: str, weeks: list[str]) -> None:
    rows = []
    for week in weeks:
        n = pypsa.Network(SOLVED.format(week=week))
        g = n.generators[n.generators.committable]
        if g.empty:
            raise ValueError(f"{week}: no committable generators; was the run made with unit_commitment: true?")
        _, start, end = week_window(week, 0, TIMEZONE)
        scored = n.snapshots[(n.snapshots >= start) & (n.snapshots < end)]
        country = g.bus.map(n.buses.country)
        p_min = n.get_switchable_as_dense("Generator", "p_min_pu")
        p_max = n.get_switchable_as_dense("Generator", "p_max_pu")
        start_up = n.generators_t.start_up if "start_up" in n.generators_t else pd.DataFrame()
        for carrier in cal.UC_DIW:
            sel = g.index[(g.carrier == carrier) & (country == "DE")]
            scope = "DE"
            if sel.empty:
                sel, scope = g.index[g.carrier == carrier], "all"
            if sel.empty:
                continue
            p_nom = g.p_nom[sel]
            cycle = (g.start_up_cost[sel] + g.shut_down_cost[sel]).sum() / p_nom.sum()
            min_load = (p_min.loc[scored, sel] / p_max.loc[scored, sel].where(lambda x: x > 0)).mean().mean()
            starts = (start_up.reindex(columns=sel).loc[scored].mul(p_nom).sum().sum() / p_nom.sum()
                      if not start_up.empty else float("nan"))
            rows.append({
                "week": week,
                "carrier": carrier,
                "scope": scope,
                "p_nom_gw": p_nom.sum() / 1e3,
                "min_load_pu": min_load,
                "min_up_h": int(g.min_up_time[sel].max()),
                "min_down_h": int(g.min_down_time[sel].max()),
                "ramp_pu_per_h": g.ramp_limit_up[sel].max(),
                "cycle_cost_eur_per_mw": cycle,
                "starts_per_mw": starts,
            })
    pd.DataFrame(rows).round(2).to_csv(output, index=False)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or WEEKS)
