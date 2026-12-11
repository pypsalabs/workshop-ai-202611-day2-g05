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


# --- Must-run of German thermal and biomass plants -------------------------
#
# Some plants keep running when the price says switch off: CHP plants that
# supply heat (hence the winter peak of hard coal and gas), inflexible lignite
# units, system services, refineries' own supply, biomass with
# price-independent support. Without a lower bound the model switches them
# all off in every cheap hour.
#
# Per calendar month: the mean German output of each technology in the
# cheapest 5 % of hours of that month in 2024 (data/backcast/mustrun_2024.csv,
# made by workshop/build_mustrun.py from Energy-Charts). Shared over the German
# blocks of the technology in proportion to p_nom, in both variants, never
# above a block's available capacity (outages).
#
# Each block is split in two generators at the same bus, with the same carrier
# and costs: "<block> must-run", which produces exactly its share of the
# must-run in every hour (p_min_pu = p_max_pu), and the block itself with the
# remaining available capacity, free between zero and that. Without unit
# commitment this is the same as a lower bound on the whole block. With unit
# commitment (switched on below) only the flexible rest is committable, so
# its minimum load, start-up costs and shut-downs apply to that part and the
# must-run cannot be switched off. Reports group by carrier, so the two parts
# count as one technology.
#
# Only 2024 data, so the rule holds for any week of 2025 and uses no observed
# outcome of 2025. Fixed GW, not shares of the 2024 fleet: what stays online
# is set by heat demand and specific plants rather than by installed capacity.
# Germany only: the data is German. Gas goes to CCGT only; OCGT are peakers,
# and gas CHP is in the CCGT blocks of the model.
#
# In reality the must-run sits in specific plants (CHP mostly in cities); here
# it is spread over all blocks in proportion to p_nom. That matters for where
# the grid run curtails, not for the market run.
#
# Biomass also gets an upper bound (BIOMASS_CAP): the 95th percentile of its
# hourly output in the month of 2024. Real German biomass runs in a narrow band
# at about half its installed capacity (January 2024: 4.1 to 4.8 GW of 9 GW):
# biogas plants are often oversized for flexible operation, and their energy is
# limited by the gas they produce. Without the cap the model runs all 9 GW at
# its low marginal cost. With floor and cap, biomass moves only within the band.

MUSTRUN = True  # default of the switch backcast: calibration_options: mustrun
BIOMASS_CAP = True  # only applied together with the must-run
MUSTRUN_TABLE = "data/backcast/mustrun_2024.csv"
MUSTRUN_CARRIERS = {  # column of the table -> model carrier
    "lignite_gw": "lignite",
    "coal_gw": "coal",
    "gas_gw": "CCGT",
    "oil_gw": "oil",
    "biomass_gw": "biomass",
}


def cap_biomass(n: pypsa.Network) -> None:
    """Upper bound on German biomass output: 95th percentile of its 2024 output in the month."""
    table = pd.read_csv(Path(MUSTRUN_TABLE), index_col="month")
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    de = n.generators.bus.map(n.buses.country) == "DE"
    gens = n.generators.index[de & (n.generators.carrier == "biomass")]
    p_nom = n.generators.loc[gens, "p_nom"].sum()
    if p_nom <= 0:
        return
    cap = pd.Series(table.loc[local.month, "biomass_max_gw"].to_numpy() * 1e3 / p_nom, index=n.snapshots)
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")[gens].clip(upper=cap, axis=0)
    old = n.generators_t.p_max_pu.drop(columns=gens, errors="ignore")
    n.generators_t.p_max_pu = pd.concat([old, p_max_pu], axis=1)


MUSTRUN_SUFFIX = " must-run"


def mustrun_parts(n: pypsa.Network) -> pd.Index:
    """Generators that are the fixed must-run part of a block (see apply_mustrun)."""
    return n.generators.index[n.generators.index.str.endswith(MUSTRUN_SUFFIX)]


def _set_varying(n: pypsa.Network, attr: str, df: pd.DataFrame) -> None:
    """Write time series of an attribute for some generators in one go."""
    old = n.generators_t[attr].drop(columns=df.columns, errors="ignore")
    n.generators_t[attr] = pd.concat([old, df], axis=1)


def apply_mustrun(n: pypsa.Network) -> None:
    """Split German thermal and biomass blocks into a fixed must-run part and a flexible rest."""
    table = pd.read_csv(Path(MUSTRUN_TABLE), index_col="month")
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    de = n.generators.bus.map(n.buses.country) == "DE"
    if BIOMASS_CAP:
        cap_biomass(n)  # first, so the must-run below stays under the cap

    available = n.get_switchable_as_dense("Generator", "p_max_pu") * n.generators.p_nom  # MW
    mustrun = []  # MW per block and hour
    for column, carrier in MUSTRUN_CARRIERS.items():
        gens = n.generators.index[de & (n.generators.carrier == carrier) & (n.generators.p_nom > 0)]
        gens = gens.difference(mustrun_parts(n))
        if gens.empty:
            continue
        p_nom = n.generators.loc[gens, "p_nom"]
        total = pd.Series(table.loc[local.month, column].to_numpy() * 1e3, index=n.snapshots)
        share = pd.DataFrame(np.outer(total, p_nom / p_nom.sum()), index=n.snapshots, columns=gens)
        mustrun.append(share.clip(upper=available[gens]))
    if not mustrun:
        return
    mustrun = pd.concat(mustrun, axis=1)
    peak = mustrun.max()
    mustrun, peak = mustrun.loc[:, peak > 0], peak[peak > 0]
    gens = mustrun.columns
    parts = gens + MUSTRUN_SUFFIX

    # fixed part: copy of the block with p_nom = its peak must-run in the window
    defaults = n.components["Generator"].defaults
    inputs = [a for a in defaults.index[defaults.status.str.startswith("Input")] if a in n.generators]
    static = n.generators.loc[gens, inputs].drop(columns=["name"], errors="ignore")
    static["p_nom"] = peak.to_numpy()
    static["p_min_pu"] = 0.0
    static["p_max_pu"] = 1.0
    n.add("Generator", parts, **{a: static[a].to_numpy() for a in static.columns})
    for attr in ("marginal_cost", "efficiency", "marginal_cost_quadratic"):  # same costs over time
        cols = gens.intersection(n.generators_t[attr].columns)
        if len(cols):
            _set_varying(n, attr, n.generators_t[attr][cols].rename(columns=lambda g: g + MUSTRUN_SUFFIX))
    fixed = (mustrun / peak).rename(columns=lambda g: g + MUSTRUN_SUFFIX)
    _set_varying(n, "p_min_pu", fixed)
    _set_varying(n, "p_max_pu", fixed)

    # flexible rest: what is left of the available capacity, free down to zero
    rest_nom = n.generators.loc[gens, "p_nom"] - peak
    rest = (available[gens] - mustrun).div(rest_nom.where(rest_nom > 0), axis=1).fillna(0.0)
    n.generators.loc[gens, "p_nom"] = rest_nom.clip(lower=0.0)
    n.generators.loc[gens, "p_min_pu"] = 0.0
    _set_varying(n, "p_max_pu", rest.clip(lower=0.0, upper=1.0))
    _set_varying(n, "p_min_pu", pd.DataFrame(0.0, index=n.snapshots, columns=gens))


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


# --- Cross-border trade limits of the day-ahead market ---------------------
#
# In the market run, every line and DC link between two bidding zones is
# replaced by a link limited to the trade capacity published for the
# day-ahead auction, per hour and direction (data/backcast/ntc_2025.csv, made
# by workshop/build_ntc.py from the JAO Publication Tool):
#
# - Core borders (flow-based, e.g. DE-NL, DE-FR, DE-AT, DE-PL, DE-CZ, BE-NL):
#   maxBex, the largest exchange the flow-based domain allows on this border
#   when all other exchanges are zero. On its own an upper bound: several
#   borders at their maxBex at once exceed the real domain. Hence:
# - Net position of DE-LU in Core: limited to the range the flow-based domain
#   allows (maxNetPos, data/backcast/maxnetpos_2025.csv). All Core links of
#   DE-LU end at one hub bus, joined to the zone by a single link with this
#   range. So the sum of German Core exchanges is limited, each border by its
#   maxBex. maxNetPos too is the outer edge of the domain (other zones adjust
#   in its favour), but far tighter on the sum than the maxBex values.
# - ALEGrO (BE-DE, DC) is a zone of its own in Core (ALBE, ALDE); its link
#   gets their net position range and stays outside the hub, as the DE net
#   position in maxNetPos excludes it.
# - Hansa and Nordic borders (DE-DK1, DE-DK2, DE-NO2, DE-SE4, NL-DK1, NL-NO2,
#   PL-SE4, DK1-NO2, DK1-SE3, DK1-DK2, DK2-SE4): NTC or maxBex as published.
#   Not part of the Core net position, so not at the hub.
# - Effective capacity of the German borders with AT, BE, CZ, FR, NL, PL and
#   CH: no more than the market scheduled there in 2024, the 95th percentile
#   of the hourly commercial schedules in a three-month window around the
#   calendar month (data/backcast/schedule_p95_2024.csv, made by
#   workshop/build_schedule_limits.py from Energy-Charts /cbet). Applied on
#   top: per hour the smaller of the published limit and this one; several
#   branches of a border are scaled down together. maxBex and maxNetPos are
#   outer edges of the flow-based domain; real exchanges stay far below them
#   on these borders (e.g. DE-BE: about 1 GW, the rating of ALEGrO). DE-CH has
#   no published day-ahead limits; this is its only limit.
#   Not applied to DK, NO and SE: their NTCs of 2025 are the real capacities,
#   and the 2024 schedules there carry cable outages of 2024 (Baltic Cable,
#   NordLink in autumn) that 2025 did not have.
#
# The published values are known before the auction (D-1), the schedules are
# of 2024, so the rule uses no outcome of 2025 and holds for any week of 2025,
# the test week included. Borders without any data (AT-CH, CH-FR, sold in
# explicit auctions) keep their lines. Only the German net position is
# limited; the neighbours' are not.
#
# Several branches on one border share its capacity in proportion to their
# rating, so the flow enters the neighbour where it did before. The links are
# lossless and without Kirchhoff's law, as trade between zones. The grid run
# is left alone: physical lines with their thermal limits.
#
# Carrier "DC", because the report counts DC links as cross-border exchange.
# The hub bus has country DE, so its link to the zone is no exchange there.

NTC_TABLE = "data/backcast/ntc_2025.csv"
NETPOS_TABLE = "data/backcast/maxnetpos_2025.csv"
DK2_MIN_LON = 11.0  # buses east of the Great Belt are in DK2
CORE_ZONES = {"DE", "NL", "BE", "FR", "AT", "CZ", "PL"}  # Core zones in the model
CORE_HUB = "DE Core hub"
SCHEDULE_TABLE = "data/backcast/schedule_p95_2024.csv"
SCHEDULE_NEIGHBOURS = {"AT", "BE", "CZ", "FR", "NL", "PL", "CH"}  # German borders capped by 2024 schedules


def bidding_zone(n: pypsa.Network) -> pd.Series:
    """Bidding zone of every AC bus, named as in the JAO tables."""
    buses = n.buses[n.buses.carrier == "AC"]
    zone = buses.country.replace({"LU": "DE"})  # DE-LU is one zone
    dk = buses.country == "DK"
    zone[dk] = np.where(buses.x[dk] >= DK2_MIN_LON, "DK2", "DK1")
    nordic = buses.index.intersection(list(NORDIC_NODES))
    zone[nordic] = nordic
    return zone


def _trade_link(n, name, bus0, bus1, fwd, back, share=1.0):
    """Lossless link, bus0 -> bus1 up to share * fwd(t), back up to share * back(t)."""
    peak = max(fwd.abs().max(), back.abs().max(), 1.0)
    n.add(
        "Link",
        name,
        bus0=bus0,
        bus1=bus1,
        carrier="DC",
        p_nom=share * peak,
        p_max_pu=fwd / peak,
        p_min_pu=-back / peak,
        efficiency=1.0,
    )


def _schedule_limits(n: pypsa.Network) -> pd.DataFrame:
    """Effective capacity per snapshot from the monthly table of 2024 schedules (columns DE_AT, AT_DE, ...)."""
    t = pd.read_csv(Path(SCHEDULE_TABLE), index_col="month")
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    return pd.DataFrame(t.loc[local.month].to_numpy(), index=n.snapshots, columns=t.columns)


def apply_trade_limits(n: pypsa.Network, schedule_limits: bool = True) -> None:
    """Replace branches between bidding zones by links with the published limits.

    schedule_limits: also cap the German Core and Swiss borders at their 2024 schedule level
    (calibration_options: schedule_limits).
    """
    table = pd.read_csv(Path(NTC_TABLE), index_col=0, parse_dates=True)
    table = table.reindex(n.snapshots).ffill().bfill()
    netpos = pd.read_csv(Path(NETPOS_TABLE), index_col=0, parse_dates=True)
    netpos = netpos.reindex(n.snapshots).ffill().bfill()
    schedule = _schedule_limits(n)
    zone = bidding_zone(n)

    branches = []
    for c, attr in (("Line", "s_nom"), ("Link", "p_nom")):
        df = n.static(c)
        df = df[df.bus0.isin(zone.index) & df.bus1.isin(zone.index)]
        if c == "Link":
            df = df[df.carrier == "DC"]
        z0, z1 = df.bus0.map(zone), df.bus1.map(zone)
        for name in df.index[z0 != z1]:
            branches.append((c, name, z0[name], z1[name], df.at[name, attr]))
    branches = pd.DataFrame(branches, columns=["component", "name", "zone0", "zone1", "rating"])
    branches["border"] = [tuple(sorted(z)) for z in zip(branches.zone0, branches.zone1)]

    at_hub = []  # (link, end of DE-LU: "bus0" or "bus1")
    for (a, b), group in branches.groupby("border"):
        ab, ba = f"{a}_{b}", f"{b}_{a}"
        published = ab in table and ba in table and not table[[ab, ba]].isna().any().any()
        capped = schedule_limits and "DE" in (a, b) and ({a, b} - {"DE"}) <= SCHEDULE_NEIGHBOURS
        if not (published or capped):
            print(f"Trade limits: no data for {a}-{b}, its branches are kept.")
            continue
        alegro = (group.component == "Link") if (a, b) == ("BE", "DE") else pd.Series(False, group.index)
        ac = group[~alegro]

        # limits per branch: a -> b (fwd) and b -> a (back), MW
        limits = {}
        for row in group.itertuples():
            if alegro[row.Index]:  # BE -> DE up to maxALBE, DE -> BE up to maxALDE
                limits[row.Index] = (netpos["maxALBE"], netpos["maxALDE"])
            else:
                share = row.rating / ac.rating.sum()
                source = table if published else schedule
                limits[row.Index] = (share * source[ab], share * source[ba])
        if capped and published:  # the border as a whole at most its 2024 schedule level
            for k, col in ((0, ab), (1, ba)):
                total = sum(lim[k] for lim in limits.values())
                factor = (schedule[col] / total).where(total > 0, 1.0).clip(upper=1.0)
                limits = {i: tuple(lim[j] * factor if j == k else lim[j] for j in (0, 1)) for i, lim in limits.items()}

        for row in group.itertuples():
            static = n.static(row.component).loc[row.name]
            bus_a, bus_b = (static.bus0, static.bus1) if row.zone0 == a else (static.bus1, static.bus0)
            fwd, back = limits[row.Index]
            _trade_link(n, f"{row.name} NTC", bus_a, bus_b, fwd, back)
            if not alegro[row.Index] and {a, b} <= CORE_ZONES and "DE" in (a, b):
                at_hub.append((f"{row.name} NTC", "bus0" if a == "DE" else "bus1"))
            n.remove(row.component, row.name)

    if at_hub:
        de = zone.index[zone == "DE"][0]
        n.add("Carrier", "trade hub", nice_name="Trade hub")
        n.add("Bus", CORE_HUB, x=n.buses.at[de, "x"], y=n.buses.at[de, "y"], country="DE", carrier="trade hub")
        for link, end in at_hub:
            n.links.at[link, end] = CORE_HUB
        # export positive: maxDE >= net position of DE-LU in Core >= minDE
        _trade_link(n, "DE Core net position", de, CORE_HUB, netpos["maxDE"], -netpos["minDE"])


# --- German wind: capacity, location and availability ----------------------
#
# 1. Capacity: German onshore and offshore p_nom set to the installed capacity
#    of the week's month (Energy-Charts /installed_power, 2025).
# 2. Offshore location: PyPSA-Eur spreads the national total by near-shore
#    potential, which put about half of it at Baltic nodes. Real split at the
#    end of 2024 (Deutsche WindGuard, Status des Offshore-Windenergieausbaus
#    2024): Baltic 1,831 MW, all connected in Mecklenburg-Vorpommern; North Sea
#    7,391 MW, of it about 5.3 GW connected in Lower Saxony and 2.1 GW in
#    Schleswig-Holstein. No Baltic farm came online in 2025 before September,
#    so the Baltic stays at 1,831 MW and the rest is North Sea. Within a region
#    the capacity keeps the model's distribution over nodes. Regions by the
#    longitude of the node: < 9 Lower Saxony, 9 to 11 Schleswig-Holstein,
#    >= 11 Mecklenburg-Vorpommern.
# 3. Offshore wakes (apply_offshore_wakes): PyPSA-Eur cuts offshore output by
#    a flat correction factor (0.8855) in every hour. Real wake losses depend
#    on wind speed: large at moderate wind, where the turbines extract most of
#    the momentum (thrust coefficient ~0.8) and power rises with the cube of
#    the speed, and gone once the turbines in the wake are still above rated
#    speed. Per generator and hour: undo the flat factor, read the free-stream
#    wind speed off the turbine's power curve, reduce it by a cluster-mean
#    velocity deficit (WAKE_SPEED_DEFICIT), read the power curve again, then
#    apply technical availability and electrical losses. Hours at full output
#    keep full output (wind speed above rated is not known from the profile).
#    WAKE_SPEED_DEFICIT = 0.06 gives an energy-weighted wake loss of 12.6 % over
#    the model's 2025 weather, in the range of the about 10 to 15 % reported
#    for large existing offshore farms. Not fitted to measured output.
# 4. Availability curve (optional, WIND_CURVE_TECHS): the hourly fleet capacity
#    factor is mapped onto a curve fitted to measured 2025 output (quantile
#    mapping, workshop/build_wind_curve.py): September and both training weeks
#    are left out of the fit, and the curtailment of 2024 is added back to the
#    measured output, so that the grid run can still curtail. Each generator's
#    p_max_pu is scaled by the same hourly factor, so the spatial pattern stays.
#    Measured output already contains wakes, so offshore takes either the wake
#    model or the curve, never both.
# Germany only: the measured series is German.

WIND_CURVE = "data/backcast/wind_cf_curve.csv"
WIND_CAPACITY = "data/backcast/wind_capacity_2025.csv"

WIND_CURVE_TECHS = ("onwind",)  # onshore: measured curve; offshore: wake model (OFFSHORE_WAKES)
OFFSHORE_WAKES = True

WAKE_SPEED_DEFICIT = 0.06  # cluster-mean reduction of the wind speed below rated
OFFSHORE_TECHNICAL_AVAILABILITY = 0.95  # typical offshore turbine availability (assumption)
OFFSHORE_ELECTRICAL_EFFICIENCY = 0.98  # array and export cable losses (assumption)

OFFSHORE_BALTIC_MW = 1831.0
OFFSHORE_NORTH_SEA_SPLIT = {"Lower Saxony": 5.3, "Schleswig-Holstein": 2.1}


def wind_generators(n: pypsa.Network, tech: str) -> pd.Index:
    """German onshore ("onwind") or offshore ("offwind") wind generators."""
    g = n.generators
    de = g.bus.map(n.buses.country) == "DE"
    carrier = g.carrier == "onwind" if tech == "onwind" else g.carrier.str.startswith("offwind")
    return g.index[de & carrier]


def fleet_cf(n: pypsa.Network, gens: pd.Index) -> pd.Series:
    """Hourly capacity factor of a group of generators, weighted by p_nom."""
    p_nom = n.generators.loc[gens, "p_nom"]
    return n.get_switchable_as_dense("Generator", "p_max_pu")[gens].mul(p_nom).sum(axis=1) / p_nom.sum()


def _offshore_region(lon: float) -> str:
    if lon >= 11.0:
        return "Baltic"
    return "Lower Saxony" if lon < 9.0 else "Schleswig-Holstein"


def relocate_offshore(n: pypsa.Network, total_mw: float | None = None) -> None:
    """Distribute German offshore capacity over the coasts as in reality."""
    gens = wind_generators(n, "offwind")
    p_nom = n.generators.loc[gens, "p_nom"]
    total = p_nom.sum() if total_mw is None else total_mw
    north_sea = total - OFFSHORE_BALTIC_MW
    split = sum(OFFSHORE_NORTH_SEA_SPLIT.values())
    target = {"Baltic": OFFSHORE_BALTIC_MW,
              **{r: north_sea * s / split for r, s in OFFSHORE_NORTH_SEA_SPLIT.items()}}
    region = n.generators.loc[gens, "bus"].map(n.buses.x).map(_offshore_region)
    for r, mw in target.items():
        in_r = region.index[region == r]
        if p_nom[in_r].sum() > 0:
            n.generators.loc[in_r, "p_nom"] = p_nom[in_r] * mw / p_nom[in_r].sum()


def waked_capacity_factor(cf_free: np.ndarray, speed: np.ndarray, power: np.ndarray,
                          deficit: float) -> np.ndarray:
    """Capacity factor behind the wake, from the free-stream capacity factor (power curve in p.u.)."""
    rising = (speed >= speed[power > 0].min() - 1e-9) & (speed <= speed[power >= 1].min())
    v, p = speed[rising], power[rising]
    v, keep = np.unique(v, return_index=True)  # np.interp needs increasing x
    p = np.maximum.accumulate(p[keep])
    u_free = np.interp(cf_free, p, v)
    waked = np.interp(u_free * (1 - deficit), v, p, left=0.0)
    return np.where(cf_free >= 0.999, cf_free, waked)


def apply_offshore_wakes(n: pypsa.Network, config: dict) -> None:
    """Replace the flat offshore correction factor by wind-speed-dependent wakes and explicit losses."""
    import atlite

    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")
    for carrier in ("offwind-ac", "offwind-dc", "offwind-float"):
        gens = wind_generators(n, "offwind")
        gens = gens[n.generators.loc[gens, "carrier"] == carrier]
        if gens.empty:
            continue
        settings = config["renewable"][carrier]
        turbine = atlite.resource.get_windturbineconfig(settings["resource"]["turbine"])
        speed, power = np.asarray(turbine["V"], float), np.asarray(turbine["POW"], float) / turbine["P"]
        cf_free = (p_max_pu[gens] / settings.get("correction_factor", 1.0)).clip(upper=1.0)
        waked = waked_capacity_factor(cf_free.to_numpy(), speed, power, WAKE_SPEED_DEFICIT)
        losses = OFFSHORE_TECHNICAL_AVAILABILITY * OFFSHORE_ELECTRICAL_EFFICIENCY
        n.generators_t.p_max_pu[gens] = pd.DataFrame(waked * losses, index=n.snapshots, columns=gens)


def apply_wind_correction(n: pypsa.Network, config: dict) -> None:
    """Installed capacity of the month, real offshore location, offshore wakes, measured availability curve."""
    capacity = pd.read_csv(Path(WIND_CAPACITY), index_col="month")
    month = pd.Series(n.snapshots.month).mode()[0]  # the week's month (lead-in days may reach back)

    on = wind_generators(n, "onwind")
    n.generators.loc[on, "p_nom"] *= capacity.at[month, "onwind"] / n.generators.loc[on, "p_nom"].sum()
    relocate_offshore(n, total_mw=capacity.at[month, "offwind"])

    if OFFSHORE_WAKES:
        if "offwind" in WIND_CURVE_TECHS:
            raise ValueError("Offshore wakes and the measured curve both contain wakes; use one.")
        apply_offshore_wakes(n, config)

    if not WIND_CURVE_TECHS:
        return
    curve = pd.read_csv(Path(WIND_CURVE))
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")
    for tech in WIND_CURVE_TECHS:
        gens = wind_generators(n, tech)
        cf = fleet_cf(n, gens)
        target = np.interp(cf, curve[f"{tech}_model"], curve[f"{tech}_measured"])
        factor = pd.Series(np.where(cf > 1e-3, target / cf.clip(lower=1e-3), 1.0), index=n.snapshots)
        n.generators_t.p_max_pu[gens] = p_max_pu[gens].mul(factor, axis=0).clip(upper=1.0)


# --- Fuel and CO2 prices of the day ------------------------------------------
#
# The model's cost data gives one price per fuel for all of 2025 (gas 42.9,
# hard coal 7.8, lignite 7.9 EUR/MWh_th, CO2 74 EUR/t). Real prices moved a lot
# (gas from about 48 in January to 32 in September), and hard coal came out
# cheaper than lignite, the wrong way round. Here every fossil generator gets
# the price of its delivery day (local time) from data/backcast/fuel_prices_2025.csv
# (made by workshop/build_fuel_prices.py; for day D the last value published on
# D-2 or earlier, so known before the day-ahead auction on D-1):
#
# - Gas (CCGT, OCGT): TTF front-month future. In Germany plus the gas storage
#   levy (Gasspeicherumlage, Trading Hub Europe: 2.99 EUR/MWh from 1 January,
#   2.89 from 1 July 2025), which every German gas consumer pays.
# - Hard coal: API2 CIF ARA front-month in EUR (ECB rate, 6.978 MWh/t) plus
#   COAL_TRANSPORT for barge or rail from Rotterdam to the plant (assumption,
#   about 10 EUR/t).
# - Lignite: has no market price; the plants sit next to their mines. Short-run
#   cost of mining LIGNITE_FUEL (assumption, literature range about 1.5 to
#   4.5 EUR/MWh_th), constant. None leaves the model value.
# - CO2 (all fossil carriers, waste excluded: municipal waste incineration is
#   not in the EU ETS in 2025): EUA primary auction price on EEX.
#
# Only the difference to the model's prices is added, so efficiency, VOM and
# the emission factor of every block stay as they are:
#   marginal_cost(t) += (fuel(t) - fuel_model) / efficiency
#                       + (co2(t) - CO2_MODEL) * emission factor / efficiency
# Static marginal_cost is set to the window mean, so the start-up costs of the
# unit commitment (computed from it) follow the new prices. All modelled
# countries, both variants (fuel and CO2 are traded across Europe; the levy
# only in Germany). Market data only, nothing fitted to the training weeks.

FUEL_PRICES = "data/backcast/fuel_prices_2025.csv"
FUEL_MODEL = {"gas": 42.9003, "coal": 7.8202, "lignite": 7.9423}  # costs_2025_processed.csv, EUR/MWh_th
CO2_MODEL = 74.0  # EUR/t, costs: emission_prices in config.backcast.yaml
FUEL_OF = {"CCGT": "gas", "OCGT": "gas", "coal": "coal", "lignite": "lignite"}
CO2_CARRIERS = ["CCGT", "OCGT", "coal", "lignite", "oil"]
GAS_LEVY_DE = [("2025-01-01", 2.99), ("2025-07-01", 2.89)]  # EUR/MWh, valid from
COAL_TRANSPORT = 1.5  # EUR/MWh_th, Rotterdam to German plants (assumption)
LIGNITE_FUEL = 3.0  # EUR/MWh_th, short-run cost of mining (assumption); None: keep the model value


def daily_fuel_prices(n: pypsa.Network) -> pd.DataFrame:
    """Gas, coal and CO2 price per snapshot, by the local delivery day."""
    table = pd.read_csv(Path(FUEL_PRICES), index_col="date", parse_dates=True)
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    day = pd.DatetimeIndex(local.date)
    return table.reindex(day).set_axis(n.snapshots)


def apply_fuel_prices(n: pypsa.Network) -> None:
    """Fuel and CO2 prices of the day instead of one price for the year."""
    prices = daily_fuel_prices(n)
    if prices[["gas_eur_mwh", "coal_eur_mwh", "co2_eur_t"]].isna().any().any():
        raise ValueError(f"{FUEL_PRICES} does not cover all snapshots.")
    g = n.generators
    country = g.bus.map(n.buses.country)
    levy = pd.Series(np.nan, index=n.snapshots)
    for start, value in GAS_LEVY_DE:
        levy[prices.index >= start] = value  # snapshots are UTC; a few hours at the switch are within rounding
    levy = levy.fillna(GAS_LEVY_DE[0][1])

    fuel_now = {
        "gas": prices.gas_eur_mwh,
        "coal": prices.coal_eur_mwh + COAL_TRANSPORT,
        "lignite": pd.Series(FUEL_MODEL["lignite"] if LIGNITE_FUEL is None else LIGNITE_FUEL, index=n.snapshots),
    }
    gens = g.index[g.carrier.isin(CO2_CARRIERS) & (g.p_nom > 0)]
    mc = n.get_switchable_as_dense("Generator", "marginal_cost")[gens]
    ef = g.loc[gens, "carrier"].map(n.carriers.co2_emissions).fillna(0.0)
    eff = g.loc[gens, "efficiency"]
    delta = pd.DataFrame(np.outer(prices.co2_eur_t - CO2_MODEL, ef / eff), index=n.snapshots, columns=gens)
    for name in gens:
        fuel = FUEL_OF.get(g.at[name, "carrier"])
        if fuel is None:
            continue
        price = fuel_now[fuel] + (levy if fuel == "gas" and country[name] == "DE" else 0.0)
        delta[name] += (price - FUEL_MODEL[fuel]) / eff[name]
    new = mc + delta
    n.generators_t.marginal_cost = pd.concat(
        [n.generators_t.marginal_cost.drop(columns=gens, errors="ignore"), new], axis=1
    )
    n.generators.loc[gens, "marginal_cost"] = new.mean()


# --- Bids of German wind and solar below zero ---------------------------------
#
# In the model all wind and solar offers at about 0 EUR/MWh, so the price never
# goes below zero (observed: 457 negative hours in 2024 in DE-LU). In the real
# day-ahead market they offer by how they are paid:
#
# - Fixed feed-in tariff (small PV up to 100 kW, sold by the TSOs) and own
#   consumption: not controllable, produces whatever the price.
# - Market premium: the plant loses the premium once the price is below zero,
#   so it offers down to minus its premium. Plants since 2016 get no premium in
#   longer spells of negative prices (EEG section 51: 6 h, 4 h, 3 h, since
#   March 2025 every negative hour), so they offer near zero; older plants are
#   not covered and keep their premium.
# - Other direct marketing (post-EEG plants, PPAs): no premium, curtail at
#   negative prices by contract, offer at about 0.
#
# Each German wind and solar generator is split into tranches by these groups,
# with the share of capacity and an offer each (RES_TRANCHES). Shares from the
# marketed capacity at the end of 2024 / February 2025 (Oeko-Institut and
# Montel for BMWK, "Monitoring der Direktvermarktung: Jahresbericht 2024 &
# Ausblick 2025", Table 1 and Figures 1, 4 and 29; from netztransparenz.de):
# PV about 28 GW market premium and 8.5 GW other direct marketing of about
# 100 GW installed, the rest (about 63 %) fixed tariff or own consumption;
# onshore about 50 GW market premium and 12 GW other direct marketing of about
# 63 GW; offshore about 6.5 GW market premium and 2.5 GW other direct marketing.
# Offers: market premium = value of the plant's support minus the market value
# of 2024 of its technology, roughly: old onshore (2005 to 2016, about 8.5 to
# 9 ct/kWh, no section 51) about 25 EUR/MWh; old offshore (2010 to 2016,
# 15 to 19 ct/kWh) about 90; PV and plants since 2016 small or zero, and
# section 51 pushes them to zero, so 10 to 15. The fixed-tariff PV is not
# controllable; it is given -100 EUR/MWh, the depth below which hardly any
# hour of 2024 cleared (same report, Figure 23: average negative price 2024
# about -11 EUR/MWh, hours below -100 very rare), so the model can still clear
# when it has less flexible demand than reality. Assumptions from 2024
# information, nothing fitted to the 2025 training weeks.
#
# Effect on the grid run: the TSO curtails the cheapest tranche first, i.e.
# plants in other direct marketing and with section 51 before old plants and
# small PV, which matches Redispatch 2.0 (small PV below 100 kW is not
# controllable). Neighbouring countries keep their offers near zero.
# Germany only, both variants. Capacity, availability and carrier stay as they
# are, so reports and the curtailment score see the same totals.

RES_TRANCHES = {  # carrier prefix: [(name, share of capacity, offer EUR/MWh)]
    "solar": [
        ("fixed tariff", 0.63, -100.0),
        ("market premium", 0.28, -15.0),
        ("other DV", 0.09, 0.0),
    ],
    "onwind": [
        ("market premium old", 0.55, -25.0),  # 2005 to 2016, no section 51 (incl. 2 % fixed tariff)
        ("market premium new", 0.26, -10.0),  # since 2017, section 51
        ("other DV", 0.19, 0.0),  # post-EEG and PPA
    ],
    "offwind": [
        ("market premium old", 0.36, -90.0),  # 2010 to 2016, about 3.3 GW
        ("market premium new", 0.37, -10.0),  # since 2017, section 51
        ("other DV", 0.27, 0.0),  # PPA, zero-subsidy farms
    ],
}
RES_BID_COUNTRIES = ["DE"]


def apply_res_bids(n: pypsa.Network) -> None:
    """Split German wind and solar generators into tranches that offer below zero."""
    g = n.generators
    country = g.bus.map(n.buses.country)
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")
    for prefix, tranches in RES_TRANCHES.items():
        shares = sum(s for _, s, _ in tranches)
        if abs(shares - 1.0) > 1e-6:
            raise ValueError(f"RES_TRANCHES[{prefix}]: shares add up to {shares}, not 1.")
        gens = g.index[g.carrier.str.startswith(prefix) & country.isin(RES_BID_COUNTRIES) & (g.p_nom > 0)]
        if gens.empty:
            continue
        p_nom = g.loc[gens, "p_nom"].copy()
        (first, share0, bid0), rest = tranches[0], tranches[1:]
        for label, share, bid in rest:
            names = pd.Index([f"{name} {label}" for name in gens])
            n.add(
                "Generator",
                names,
                bus=g.loc[gens, "bus"].to_numpy(),
                carrier=g.loc[gens, "carrier"].to_numpy(),
                p_nom=(p_nom * share).to_numpy(),
                p_max_pu=p_max_pu[gens].set_axis(names, axis=1),
                marginal_cost=bid,
                efficiency=1.0,
            )
        n.generators.loc[gens, "p_nom"] = p_nom * share0
        n.generators.loc[gens, "marginal_cost"] = bid0
        n.generators_t.marginal_cost = n.generators_t.marginal_cost.drop(columns=gens, errors="ignore")


# --- Unit commitment of thermal plants (linearised) --------------------------
#
# Without it, every thermal block can go from 0 to full output and back in any
# hour at its marginal cost, so evening peaks and negative prices cannot
# appear. With it, thermal blocks have a minimum load, minimum up and down
# times, ramp limits and costs for starting up and shutting down. The problem
# stays an LP: PyPSA's linearised unit commitment (Hua et al. 2017,
# doi:10.1109/TPWRS.2017.2735026; switched on by solving: options:
# linearized_unit_commitment, read in scripts/backcast/solve_week.py) lets a
# block start up a fraction of its capacity. That suits the model, where one
# generator stands for all plants of a technology at a node: the status is the
# share of the available capacity that is online. Prices stay the dual of the
# energy balance.
#
# Source of the parameters: Schill, Pahle, Gambardella (2016), "On Start-up
# Costs of Thermal Power Plants in Markets with Increasing Shares of
# Fluctuating Renewables", DIW Discussion Paper 1540, Table 2 (DIW Berlin's
# plant database and Schroeder et al. 2013, DIW Data Documentation 68):
# minimum load, minimum offtime, start-up fuel per MW for a cold start and
# start-up depreciation (wear) per MW. Following the paper (section 3.2),
# coal and lignite blocks make warm starts (50 % of the cold-start fuel),
# nuclear hot starts (30 %), gas and oil cold starts (100 %). Coal and lignite
# take the row of blocks above 500 MW (most of the German fleet); the row for
# smaller blocks gives nearly the same start-up cost (2.7 MWh/MW cold, 105
# EUR/MW wear, e.g. hard coal 149 instead of 145 EUR/MW). Oil takes the row
# "other steam turbines".
#
# Start-up cost per MW = wear + fuel per start x (fuel price + CO2 price x
# emission factor), with the fuel and CO2 price the model uses (read back from
# each generator's marginal cost, so a change of fuel prices above carries
# over). At the model's 2025 prices (gas 42.9, hard coal 7.8, lignite 7.9,
# oil 43.0, uranium 7.5 EUR/MWh_th, CO2 74 EUR/t) this gives about CCGT 221,
# OCGT 30, hard coal 145, lignite 161, oil 231, nuclear 87 EUR/MW per start.
# The paper's own figures for 2010 prices (footnote 11: 60,000 EUR for a
# 500 MW CCGT, 50,000 to 70,000 EUR for 800 MW coal) follow the same formula.
#
# Shutting down: the paper charges the whole cycle at the start. Here half of
# it is charged at start-up and half at shut-down; over a week the number of
# starts and stops is the same, so the cost per cycle is unchanged, and with
# equal costs PyPSA can add the tighter constraints of Hua et al.
#
# Kept short for solve time (UC_FULL = False, the default): only start-up and
# shut-down costs and the minimum load, for blocks of at least UC_MIN_BLOCK_MW.
# - Minimum up and down times and ramp limits are left out. They added sums
#   over 8 to 10 hours per block and hour and made a week solve up to 15
#   minutes instead of seconds. The start-up costs still make cycling costly.
# - Blocks below 100 MW stay as before (no start-up costs, no minimum load):
#   in the model 251 of 398 thermal blocks, mostly German OCGT and oil at
#   single nodes, but only 2.6 % of the thermal capacity.
# With UC_FULL = True: minimum down time from the paper, minimum up time and
# hourly ramp limits from PyPSA-Eur's data/unit_commitment.csv (IRENA 2019,
# Flexibility in conventional power plants; Agora Energiewende 2017,
# Flexibility in thermal power plants), all block sizes. Oil, not in that
# file, gets no minimum up time and no ramp limit (a gap, not a source).
# Ramps at start-up and shut-down are left free in both cases.
#
# Minimum load applies to the available capacity: p_min_pu(t) = minimum load x
# p_max_pu(t), so outages (above) do not force the online plants below their
# minimum. Blocks start the window as if they had been up long enough, so no
# status is forced; the lead-in days absorb the start.
#
# All modelled countries, both variants. Biomass, waste and hydro are not
# covered. The fixed must-run parts of German blocks (apply_mustrun) are left
# out: they run in every hour; only the flexible rest of a block is
# committable. Nothing is fitted to the observed training weeks.

UC_COUNTRIES = UNAVAILABILITY_COUNTRIES
UC_FULL = False  # True: also minimum up/down times and ramp limits, all block sizes (slow)
UC_MIN_BLOCK_MW = 100.0  # smaller blocks get no unit commitment (only when UC_FULL is False)

# carrier: minimum load (p.u.), minimum offtime (h), start-up fuel cold start
# (MWh_th/MW), share of it per start (warm/hot/cold), wear (EUR/MW per start)
UC_DIW = {
    "nuclear": (0.50, 10, 16.7, 0.3, 50.0),
    "lignite": (0.40, 8, 5.9, 0.5, 49.0),
    "coal": (0.38, 8, 5.9, 0.5, 49.0),
    "CCGT": (0.45, 2, 2.8, 1.0, 60.0),
    "OCGT": (0.20, 0, 0.1, 1.0, 24.0),
    "oil": (0.38, 2, 2.8, 1.0, 57.0),
}

# carrier: minimum up time (h), ramp limit up and down (p.u. of p_nom per hour)
# from data/unit_commitment.csv
UC_PYPSA = {
    "nuclear": (10, 0.3),
    "lignite": (8, 0.6),
    "coal": (8, 0.9),
    "CCGT": (4, 1.0),
    "OCGT": (0, 1.0),
    "oil": (0, 1.0),
}

# variable O&M of the cost data (EUR/MWh_el), to read the fuel and CO2 price
# back from the marginal cost: fuel + CO2 per MWh_th = (marginal_cost - VOM) x efficiency
UC_VOM = {"nuclear": 4.459, "lignite": 4.1005, "coal": 4.1005, "CCGT": 5.744, "OCGT": 6.0111, "oil": 8.0148}


def start_up_cost_per_mw(n: pypsa.Network, gens: pd.Index) -> pd.Series:
    """Cost of one start per MW (EUR/MW): wear + start-up fuel at the model's fuel and CO2 price."""
    g = n.generators.loc[gens]
    fuel_th = ((g.marginal_cost - g.carrier.map(UC_VOM)) * g.efficiency).clip(lower=0.0)
    diw = pd.DataFrame(UC_DIW, index=["min_load", "min_down", "fuel", "share", "wear"]).T
    d = diw.loc[g.carrier].set_index(g.index)
    return d.wear + d.fuel * d.share * fuel_th


def apply_unit_commitment(n: pypsa.Network) -> None:
    """Minimum load, up and down times, ramps and start-up/shut-down costs for thermal blocks."""
    country = n.generators.bus.map(n.buses.country)
    gens = n.generators.index[
        n.generators.carrier.isin(list(UC_DIW)) & country.isin(UC_COUNTRIES) & (n.generators.p_nom > 0)
    ].difference(mustrun_parts(n))  # the must-run parts stay on
    if not UC_FULL:
        gens = gens[n.generators.loc[gens, "p_nom"] >= UC_MIN_BLOCK_MW]
    if gens.empty:
        return
    g = n.generators.loc[gens]
    carrier = g.carrier
    cycle = start_up_cost_per_mw(n, gens) * g.p_nom  # EUR per start of the whole block

    n.generators.loc[gens, "committable"] = True
    n.generators.loc[gens, "start_up_cost"] = 0.5 * cycle
    n.generators.loc[gens, "shut_down_cost"] = 0.5 * cycle
    if UC_FULL:
        n.generators.loc[gens, "min_down_time"] = carrier.map({c: v[1] for c, v in UC_DIW.items()}).astype(int)
        n.generators.loc[gens, "min_up_time"] = carrier.map({c: v[0] for c, v in UC_PYPSA.items()}).astype(int)
        ramp = carrier.map({c: v[1] for c, v in UC_PYPSA.items()})
        n.generators.loc[gens, "ramp_limit_up"] = ramp
        n.generators.loc[gens, "ramp_limit_down"] = ramp
    n.generators.loc[gens, "up_time_before"] = n.generators.loc[gens, "min_up_time"].clip(lower=1)
    n.generators.loc[gens, "down_time_before"] = 0

    min_load = carrier.map({c: v[0] for c, v in UC_DIW.items()})
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")[gens]
    n.generators.loc[gens, "p_min_pu"] = 0.0
    other = n.generators_t.p_min_pu.drop(columns=gens, errors="ignore")
    n.generators_t.p_min_pu = pd.concat([other, p_max_pu.mul(min_load, axis=1)], axis=1)


def calibration_options(config: dict) -> dict:
    """Switches in backcast: calibration_options of the config (default: as in config.backcast.yaml)."""
    defaults = {"trade_limits": True, "unit_commitment": False, "fuel_prices": True, "mustrun": MUSTRUN, "res_bids": False,
                "schedule_limits": True}
    return defaults | (config.get("backcast", {}).get("calibration_options") or {})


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
    options = calibration_options(config)
    # unit_commitment and mustrun can be on together: the must-run is a separate,
    # non-committable part of each German block (apply_mustrun)
    if options["fuel_prices"]:
        apply_fuel_prices(n)  # before the unit commitment: start-up costs use these prices
    apply_thermal_unavailability(n)
    if options["mustrun"]:
        apply_mustrun(n)  # after the outages: never above p_max_pu
    add_nordic_boundary(n)
    apply_wind_correction(n, config)
    if options["res_bids"]:
        apply_res_bids(n)  # after the wind correction: splits the final capacity and availability
    if variant == "market" and options["trade_limits"]:
        apply_trade_limits(n, schedule_limits=options["schedule_limits"])
    if options["unit_commitment"]:
        apply_unit_commitment(n)  # after the outages: minimum load follows availability

    # Examples (remove the comment sign to try one):
    #
    # Let lines be loaded to 100 % instead of 70 %:
    # n.lines.s_max_pu = 1.0
