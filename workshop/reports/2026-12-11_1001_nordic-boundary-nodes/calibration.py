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

from pathlib import Path

import numpy as np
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


# --- Nordic boundary nodes (Norway and Sweden) ------------------------------
#
# The model ends at the nine land neighbours. Norway and Sweden are added as
# one node per bidding zone (NO2, SE3, SE4), joined to the model by the
# interconnectors that land in it. Each Nordic node is a price-elastic market:
# it sells to the model when the model price is above its reference price and
# buys when it is below, in steps (NORDIC_STEPS). So the Nordic zones import
# in windy hours and export in tight hours, up to the cable capacities.
#
# Reference price: mean day-ahead price of 2024 per calendar month and local
# hour of day (data/backcast/nordic_prices_2024.csv, made by
# workshop/build_nordic_prices.py). Only 2024 data, so the rule holds for any
# week of 2025 and uses no observed outcome of 2025.
#
# Capacities: nominal ratings / usual NTCs of the cables. Published hourly
# NTCs (JAO, ENTSO-E) are lower at times, especially on the German side of
# NordLink and Baltic Cable. Lossless, like the other DC links of the model.
# GB, the Baltics and Finland are not modelled, so flows from NO2 to GB etc.
# are missing; the price curve stands for all of that.

NORDIC_PRICES = "data/backcast/nordic_prices_2024.csv"

NORDIC_NODES = {  # lon, lat: landing area of the cables
    "NO2": (7.3, 58.4),
    "SE3": (12.0, 57.7),
    "SE4": (13.3, 55.8),
}

# name, model country, landing point (lon, lat), Nordic zone,
# MW towards the Nordic zone, MW from the Nordic zone
NORDIC_LINKS = [
    ("NordLink", "DE", (9.37, 53.92), "NO2", 1400, 1400),  # Wilster - Tonstad
    ("Baltic Cable", "DE", (10.80, 53.90), "SE4", 600, 600),  # Luebeck-Herrenwyk - Kruseberg
    ("Skagerrak", "DK", (9.60, 56.48), "NO2", 1632, 1632),  # Tjele - Kristiansand, DK1
    ("Konti-Skan", "DK", (10.10, 57.07), "SE3", 740, 715),  # Vester Hassing - Lindome, DK1
    ("Oresund", "DK", (12.55, 55.70), "SE4", 1300, 1700),  # AC ties Zealand - Skane, DK2
    ("NorNed", "NL", (6.83, 53.44), "NO2", 700, 700),  # Eemshaven - Feda
    ("SwePol", "PL", (16.90, 54.50), "SE4", 600, 600),  # Slupsk - Starno
]

# Price-elastic steps of each Nordic node: (EUR/MWh away from the reference
# price, share of the node's total cable capacity). Sells at reference + offset,
# buys at reference - offset. An assumption, not fitted to observed data.
NORDIC_STEPS = [(2.0, 0.25), (10.0, 0.25), (25.0, 0.25), (50.0, 0.25)]


def _nearest_bus(n: pypsa.Network, country: str, lon: float, lat: float) -> str:
    buses = n.buses[(n.buses.country == country) & (n.buses.carrier == "AC")]
    dx = (buses.x - lon) * np.cos(np.radians(lat))
    dy = buses.y - lat
    return (dx**2 + dy**2).idxmin()


def _nordic_reference_prices(n: pypsa.Network) -> pd.DataFrame:
    """Reference price per snapshot and Nordic zone from the 2024 table."""
    table = pd.read_csv(Path(NORDIC_PRICES), index_col=["month", "hour"])
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    keys = pd.MultiIndex.from_arrays([local.month, local.hour], names=["month", "hour"])
    return pd.DataFrame(table.loc[keys].to_numpy(), index=n.snapshots, columns=table.columns)


def add_nordic_boundary(n: pypsa.Network) -> None:
    """Add NO2, SE3 and SE4 as price-elastic boundary nodes with their cables."""
    for carrier, color in (("Nordic supply", "#0072b2"), ("Nordic demand", "#56b4e9")):
        if carrier not in n.carriers.index:
            n.add("Carrier", carrier, color=color, nice_name=carrier)

    for zone, (lon, lat) in NORDIC_NODES.items():
        n.add("Bus", zone, x=lon, y=lat, country=zone[:2], carrier="AC", v_nom=400.0)

    capacity = dict.fromkeys(NORDIC_NODES, 0.0)
    for name, country, (lon, lat), zone, to_nordic, from_nordic in NORDIC_LINKS:
        n.add(
            "Link",
            name,
            bus0=_nearest_bus(n, country, lon, lat),
            bus1=zone,
            carrier="DC",
            p_nom=float(to_nordic),
            p_min_pu=-from_nordic / to_nordic,
            efficiency=1.0,
        )
        capacity[zone] += max(to_nordic, from_nordic)

    price = _nordic_reference_prices(n)
    for zone in NORDIC_NODES:
        for i, (offset, share) in enumerate(NORDIC_STEPS):
            p_nom = share * capacity[zone]
            n.add(
                "Generator",
                f"{zone} Nordic supply {i}",
                bus=zone,
                carrier="Nordic supply",
                p_nom=p_nom,
                marginal_cost=price[zone] + offset,
            )
            n.add(  # negative output = buying from the model
                "Generator",
                f"{zone} Nordic demand {i}",
                bus=zone,
                carrier="Nordic demand",
                p_nom=p_nom,
                p_min_pu=-1.0,
                p_max_pu=0.0,
                marginal_cost=price[zone] - offset,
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
    add_nordic_boundary(n)

    # Examples (remove the comment sign to try one):
    #
    # Gas price of 2025 instead of the model's default assumption:
    # gas = n.generators.carrier.isin(["CCGT", "OCGT"])
    # n.generators.loc[gas, "marginal_cost"] += (36.0 - 42.9) / n.generators.efficiency[gas]
    #
    # Let lines be loaded to 100 % instead of 70 %:
    # n.lines.s_max_pu = 1.0
