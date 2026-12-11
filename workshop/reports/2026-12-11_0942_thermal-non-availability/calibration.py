# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Your calibration of the 2025 backcast.

``calibrate`` is called by ``scripts/backcast/solve_week.py`` for every week
and for both variants, after the week has been cut out of the 2025 network and
before it is solved. Change the network ``n`` in place. The baseline does
nothing here.

Your predictions for the test week (15 to 21 September 2025) are made with
this function too, so write changes that hold for any week of 2025. Changes
tuned to the observed prices or curtailment of the two training weeks fit
those weeks and not the test week.

Changes that need the full workflow (for example another number of nodes) go
into a config file instead; see workshop/BACKCAST.md.
"""

import pandas as pd
import pypsa

# --- Non-availability of thermal plants ------------------------------------
#
# Every block (one generator per node and technology) is derated by the share
# of its capacity that is out on average: forced outages all year, planned
# revisions on top in spring and summer. Applied as a time-varying upper bound
# p <= p_max_pu(t) * p_nom, the same in both variants.
#
# Forced outage rates: ENTSO-E ERAA 2024, Annex 1, Table 4 (European averages:
# coal 8.4 %, lignite 7.5 %, gas 6.0 %). Planned revisions: VGB, energy
# unavailability of German fossil units about 7 to 10 % per year; total
# availability 80 to 85 % for coal, 80 to 90 % for gas (VGB 2018).
# The monthly shape of revisions is an assumption (ERAA only says "mainly in
# summer"). None of these numbers is fitted to the observed training weeks.

# All modelled countries: the ERAA rates are European averages, and derating
# only Germany would make imports too easy. Nuclear is left out; it already has
# its own availability (data/nuclear_p_max_pu.csv).
UNAVAILABILITY_COUNTRIES = ["DE", "LU", "DK", "NL", "BE", "FR", "CH", "AT", "CZ", "PL"]

FORCED_OUTAGE = {  # share of capacity out at any time, all year
    "lignite": 0.08,
    "coal": 0.08,
    "CCGT": 0.06,
    "OCGT": 0.06,
    "oil": 0.06,
}

PLANNED_OUTAGE_PEAK = {  # extra share in revision in the summer months
    "lignite": 0.10,
    "coal": 0.10,
    "CCGT": 0.09,
    "OCGT": 0.06,
    "oil": 0.06,
}

REVISION_SEASON = {  # share of the summer revision level per month (assumed)
    1: 0.0, 2: 0.0, 3: 0.33, 4: 0.67, 5: 1.0, 6: 1.0,
    7: 1.0, 8: 1.0, 9: 0.67, 10: 0.33, 11: 0.0, 12: 0.0,
}


def apply_thermal_unavailability(n: pypsa.Network) -> None:
    """Derate thermal blocks by forced and seasonal planned outages."""
    country = n.generators.bus.map(n.buses.country)
    season = pd.Series(n.snapshots.month, index=n.snapshots).map(REVISION_SEASON)
    for carrier, forced in FORCED_OUTAGE.items():
        gens = n.generators.index[
            (n.generators.carrier == carrier) & country.isin(UNAVAILABILITY_COUNTRIES)
        ]
        if gens.empty:
            continue
        available = (1.0 - forced - season * PLANNED_OUTAGE_PEAK[carrier]).clip(0.0, 1.0)
        static = n.generators.loc[gens, "p_max_pu"]
        n.generators_t.p_max_pu[gens] = pd.DataFrame(
            {g: available * static[g] for g in gens}, index=n.snapshots
        )


def calibrate(n: pypsa.Network, variant: str, config: dict) -> None:
    """
    Adjust the network before it is solved.

    Parameters
    ----------
    n : pypsa.Network
        One week of 2025 plus lead-in days, hourly, fleet and grid fixed.
    variant : str
        "grid" (all line limits) or "market" (Germany and Luxembourg will be
        merged into one price zone right after this function returns).
    config : dict
        The full workflow configuration.
    """
    apply_thermal_unavailability(n)

    # Examples (remove the comment sign to try one):
    #
    # Gas price of 2025 instead of the model's default assumption:
    # gas = n.generators.carrier.isin(["CCGT", "OCGT"])
    # n.generators.loc[gas, "marginal_cost"] += (36.0 - 42.9) / n.generators.efficiency[gas]
    #
    # Let lines be loaded to 100 % instead of 70 %:
    # n.lines.s_max_pu = 1.0
