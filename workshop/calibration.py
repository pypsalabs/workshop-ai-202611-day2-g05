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
# made by workshop/build_mustrun.py from Energy-Charts). Applied as a lower
# bound p >= p_min_pu(t) * p_nom, with p_min_pu(t) = must-run GW / German
# p_nom of the technology, the same share for every block, in both variants.
# Never above the block's p_max_pu (outages).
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

MUSTRUN = True
MUSTRUN_TABLE = "data/backcast/mustrun_2024.csv"
MUSTRUN_CARRIERS = {  # column of the table -> model carrier
    "lignite_gw": "lignite",
    "coal_gw": "coal",
    "gas_gw": "CCGT",
    "oil_gw": "oil",
    "biomass_gw": "biomass",
}


def apply_mustrun(n: pypsa.Network) -> None:
    """Lower bound on German thermal and biomass output from the monthly must-run of 2024."""
    table = pd.read_csv(Path(MUSTRUN_TABLE), index_col="month")
    local = n.snapshots.tz_localize("UTC").tz_convert("Europe/Berlin")
    de = n.generators.bus.map(n.buses.country) == "DE"
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")
    bounds = []
    for column, carrier in MUSTRUN_CARRIERS.items():
        gens = n.generators.index[de & (n.generators.carrier == carrier)]
        p_nom = n.generators.loc[gens, "p_nom"].sum()
        if p_nom <= 0:
            continue
        share = pd.Series(table.loc[local.month, column].to_numpy() * 1e3 / p_nom, index=n.snapshots)
        bounds.append(p_max_pu[gens].clip(upper=share, axis=0))
    if bounds:
        bounds = pd.concat(bounds, axis=1)
        old = n.generators_t.p_min_pu.drop(columns=bounds.columns, errors="ignore")
        n.generators_t.p_min_pu = pd.concat([old, bounds], axis=1)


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
#
# The values are known before the auction (D-1), so the rule uses no outcome
# and holds for any week of 2025, the test week included. Borders without
# data (the Swiss borders, sold in explicit auctions) keep their lines. Only
# the German net position is limited; the neighbours' are not.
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


def apply_trade_limits(n: pypsa.Network) -> None:
    """Replace branches between bidding zones by links with the published limits."""
    table = pd.read_csv(Path(NTC_TABLE), index_col=0, parse_dates=True)
    table = table.reindex(n.snapshots).ffill().bfill()
    netpos = pd.read_csv(Path(NETPOS_TABLE), index_col=0, parse_dates=True)
    netpos = netpos.reindex(n.snapshots).ffill().bfill()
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
        if ab not in table or ba not in table or table[[ab, ba]].isna().any().any():
            print(f"Trade limits: no data for {a}-{b}, its branches are kept.")
            continue
        alegro = (group.component == "Link") if (a, b) == ("BE", "DE") else pd.Series(False, group.index)
        ac = group[~alegro]
        for row in group.itertuples():
            static = n.static(row.component).loc[row.name]
            bus_a, bus_b = (static.bus0, static.bus1) if row.zone0 == a else (static.bus1, static.bus0)
            if alegro[row.Index]:  # BE -> DE up to maxALBE, DE -> BE up to maxALDE
                _trade_link(n, f"{row.name} NTC", bus_a, bus_b, netpos["maxALBE"], netpos["maxALDE"])
            else:
                share = row.rating / ac.rating.sum()
                _trade_link(n, f"{row.name} NTC", bus_a, bus_b, table[ab], table[ba], share)
                if {a, b} <= CORE_ZONES and "DE" in (a, b):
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
    if MUSTRUN:
        apply_mustrun(n)  # after the outages: never above p_max_pu
    add_nordic_boundary(n)
    apply_wind_correction(n, config)
    if variant == "market":
        apply_trade_limits(n)

    # Examples (remove the comment sign to try one):
    #
    # Gas price of 2025 instead of the model's default assumption:
    # gas = n.generators.carrier.isin(["CCGT", "OCGT"])
    # n.generators.loc[gas, "marginal_cost"] += (36.0 - 42.9) / n.generators.efficiency[gas]
    #
    # Let lines be loaded to 100 % instead of 70 %:
    # n.lines.s_max_pu = 1.0
