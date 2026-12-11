# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Evaluation figures and tables of one solved week (scored days only, local time).

Market run (Germany and Luxembourg one price zone):
    market_price.png        day-ahead price of the zone, model and observed
    market_exchange.png     net exports of the zone per neighbour
    market_generation.png   generation in Germany by technology, with load
    market_res_map.png      wind and solar energy per node in Germany
    market_merit_order.png  German supply curve, average availability of the week
Grid run (all line limits):
    grid_curtailment.png    grid-caused curtailment by technology and per node
    grid_line_loading.png   loading of lines and DC links in and around Germany

The numbers behind every figure are written as CSV files next to it.
"""

import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pypsa
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize

from scripts._helpers import configure_logging, set_scenario_config
from scripts.backcast.common import week_window

logger = logging.getLogger(__name__)

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "workshop/plotstyle").is_dir())
sys.path.insert(0, str(ROOT / "workshop/plotstyle"))
import studystyle as st  # noqa: E402

MODEL, OBSERVED = "#0072B2", "#222222"
RES_CARRIERS = ["onwind", "offwind-ac", "offwind-dc", "offwind-float", "solar", "solar-hsat"]


# --------------------------------------------------------------------------- helpers


def local(index, tz):
    return pd.DatetimeIndex(index).tz_localize("UTC").tz_convert(tz).tz_localize(None)


def day_axis(ax, t):
    days = pd.date_range(t[0].normalize(), periods=7, freq="D")
    ax.set_xticks(days + pd.Timedelta(hours=12), [d.strftime("%a %d %b") for d in days])
    ax.set_xlim(t[0], t[-1] + pd.Timedelta(hours=1))


def bus_country(n, c):
    return n.components[c].static.bus.map(n.buses.country)


def country_load(n, country, sns):
    loads = n.loads.index[n.loads.bus.map(n.buses.country) == country]
    return n.loads_t.p_set.reindex(columns=loads).fillna(0).sum(axis=1).loc[sns]


def generation_by_group(n, country, sns):
    """Hourly generation in MW per technology group; storage as net output (pumping negative)."""
    gens = n.generators.index[bus_country(n, "Generator") == country]
    p = n.generators_t.p[gens].loc[sns]
    carriers = n.generators.carrier[gens].replace({"load shedding": "Load shedding"})
    parts = p.T.groupby(carriers).sum().T
    su = n.storage_units.index[bus_country(n, "StorageUnit") == country]
    if len(su):
        parts = parts.join(n.storage_units_t.p[su].loc[sns].T.groupby(n.storage_units.carrier[su]).sum().T)
    shed = parts.pop("Load shedding") if "Load shedding" in parts else None
    out = st.by_group(parts, axis=1)
    if shed is not None and shed.abs().sum() > 0:
        out["Load shedding"] = shed
    return out


def res_curtailment(n, country, sns):
    """Available minus dispatched wind and solar per generator, MW (as in compute_metrics)."""
    gens = n.generators.index[
        n.generators.carrier.isin(RES_CARRIERS) & (bus_country(n, "Generator") == country)
    ]
    avail = n.get_switchable_as_dense("Generator", "p_max_pu")[gens] * n.generators.p_nom[gens]
    return (avail - n.generators_t.p[gens]).clip(lower=0).loc[sns]


def cross_border(n, zone):
    """Branches (lines, DC links) with one end in the zone: (component, name, neighbour, sign)."""
    rows = []
    for c in ["Line", "Link"]:
        df = n.components[c].static
        if c == "Link":
            df = df[df.carrier == "DC"]
        c0, c1 = df.bus0.map(n.buses.country), df.bus1.map(n.buses.country)
        for name in df.index:
            in0, in1 = c0[name] in zone, c1[name] in zone
            if in0 and not in1:
                rows.append((c, name, c1[name], 1))   # p0 > 0: flow out of the zone
            elif in1 and not in0:
                rows.append((c, name, c0[name], -1))
    return rows


def net_exports(n, zone, sns):
    """Hourly net export of the zone per neighbour, MW (positive = export)."""
    out = {}
    for c, name, nb, sign in cross_border(n, zone):
        p0 = n.components[c].dynamic.p0[name].loc[sns] * sign
        out[nb] = out.get(nb, 0) + p0
    return pd.DataFrame(out).sort_index(axis=1)


def shapes():
    i = snakemake.input
    countries = gpd.read_file(i.country_shapes).set_index("name")
    onshore = gpd.read_file(i.onshore_regions).set_index("name")
    offshore = gpd.read_file(i.offshore_regions).set_index("name")
    return countries, onshore, offshore


def base_map(ax, countries):
    countries.plot(ax=ax, color=st.LAND, edgecolor=st.TEXT, linewidth=0.5, zorder=0)
    ax.set_xlim(5.5, 15.5)
    ax.set_ylim(47.1, 55.3)
    ax.set_aspect(1 / np.cos(np.deg2rad(51)))
    st.map_axes(ax)


def save(fig, fn):
    """Save with the run label in the figure title, so every figure says which model run it shows."""
    tag = f"Lauf: {LABEL}"
    if fig._suptitle is not None:
        fig._suptitle.set_text(f"{fig._suptitle.get_text()}  |  {tag}")
    else:
        fig.suptitle(f"{tag}  |  week of {WEEK}", x=0.01, ha="left", fontsize=8, fontweight="normal",
                     color=st.TICK)
    fig.savefig(fn, dpi=200)
    plt.close(fig)


# --------------------------------------------------------------------------- market


def plot_price(df, tz, fn):
    t = local(df.index, tz)
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    if "price_observed" in df:
        ax.plot(t, df.price_observed, color=OBSERVED, lw=1.2, label="Observed")
    ax.plot(t, df.price_model, color=MODEL, lw=1.4, label="Model")
    ax.axhline(0, color=st.TEXT, lw=0.5)
    title = f"Day-ahead price DE-LU, week of {WEEK}, EUR/MWh"
    if "price_observed" in df:
        mae = (df.price_model - df.price_observed).abs().mean()
        title += f"  (model mean {df.price_model.mean():.0f}, observed {df.price_observed.mean():.0f}, MAE {mae:.1f})"
    else:
        title += f"  (model mean {df.price_model.mean():.0f})"
    ax.set_title(title, loc="left")
    ax.legend(loc="upper right", ncols=2, frameon=False)
    day_axis(ax, t)
    save(fig, fn)


def plot_exchange(exp, tz, fn):
    t = local(exp.index, tz)
    colors = dict(zip(exp.columns, [c for c in st.OKABE_ITO[1:]] + ["#7E6BB0", "#1B3F73", "#9e9e9e"]))
    fig, axes = plt.subplots(1, 2, figsize=(9.0, 3.4), width_ratios=[3, 1])
    ax = axes[0]
    pos, neg = exp.clip(lower=0) / 1e3, exp.clip(upper=0) / 1e3
    ax.stackplot(t, pos.T.values, colors=[colors[c] for c in exp.columns], linewidth=0, step="post")
    ax.stackplot(t, neg.T.values, colors=[colors[c] for c in exp.columns], linewidth=0, step="post")
    ax.step(t, exp.sum(axis=1) / 1e3, where="post", color=st.TEXT, lw=1.2)
    ax.annotate("net", (t[-1], exp.sum(axis=1).iloc[-1] / 1e3), xytext=(4, 0),
                textcoords="offset points", va="center", fontsize=7.5, color=st.TEXT)
    ax.axhline(0, color=st.TEXT, lw=0.5)
    ax.set_title("Net exports of DE-LU by neighbour, GW (imports negative)", loc="left")
    day_axis(ax, t)
    st.legend_squares(ax, [(colors[c], c) for c in exp.columns], loc="lower left", ncols=len(exp.columns),
                      bbox_to_anchor=(0, -0.28))
    ax = axes[1]
    weekly = exp.sum() / 1e3  # GWh
    st.bars(ax, range(len(weekly)), weekly.values, color=[colors[c] for c in weekly.index], labels=False)
    for i, v in enumerate(weekly.values):
        ax.annotate(f"{v:,.0f}", (i, v), xytext=(0, 3 if v >= 0 else -3), textcoords="offset points",
                    ha="center", va="bottom" if v >= 0 else "top", fontsize=7.5, color=st.TEXT)
    ax.margins(y=0.12)
    ax.set_xticks(range(len(weekly)), weekly.index)
    ax.axhline(0, color=st.TEXT, lw=0.5)
    ax.set_title(f"Week, GWh (net {weekly.sum():,.0f})", loc="left")
    save(fig, fn)


def plot_generation(gen, load, tz, fn):
    gen = gen.loc[:, gen.abs().sum() > 1]
    t = local(gen.index, tz)
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    pos, neg = gen.clip(lower=0) / 1e3, gen.clip(upper=0) / 1e3
    cols = list(gen.columns)
    col = lambda c: "#D55E00" if c == "Load shedding" else st.GROUPS[c]
    ax.stackplot(t, pos.T.values, colors=[col(c) for c in cols], linewidth=0, step="post")
    ax.stackplot(t, neg.T.values, colors=[col(c) for c in cols], linewidth=0, step="post")
    ax.step(t, load / 1e3, where="post", color=st.TEXT, lw=1.2)
    ax.annotate("load", (t[-1], load.iloc[-1] / 1e3), xytext=(4, 0), textcoords="offset points",
                va="center", fontsize=7.5, color=st.TEXT)
    ax.axhline(0, color=st.TEXT, lw=0.5)
    twh = gen.sum() / 1e3
    ax.set_title("Generation in Germany by technology (market run), GW", loc="left")
    items = [(col(c), f"{c} {twh[c]:,.0f}") for c in cols[::-1]]
    st.legend_squares(ax, items, loc="upper left", bbox_to_anchor=(1.07, 1), title="GWh in week",
                      title_fontsize=7.5, fontsize=7.5)
    day_axis(ax, t)
    save(fig, fn)


def plot_res_map(n, sns, fn):
    countries, onshore, offshore = shapes()
    g = n.generators[bus_country(n, "Generator") == "DE"]
    e = n.generators_t.p[g.index].loc[sns].sum() / 1e3  # GWh
    grp = g.carrier.map(st.group)
    wind_on = e[grp == "Onshore wind"].groupby(g.bus).sum()
    wind_off = e[grp == "Offshore wind"].groupby(g.bus).sum()
    solar = e[grp == "Solar"].groupby(g.bus).sum()
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 5.0), layout="none")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.12, wspace=0.03)
    for ax, (title, data, cmap) in zip(
        axes,
        [
            (f"Wind energy per node, GWh (DE {wind_on.sum() + wind_off.sum():,.0f}: onshore "
             f"{wind_on.sum():,.0f}, offshore {wind_off.sum():,.0f})", None, "Blues"),
            (f"Solar energy per node, GWh (DE {solar.sum():,.0f})", solar, "YlOrBr"),
        ],
    ):
        base_map(ax, countries)
        if data is None:
            vmax = max(wind_on.max(), wind_off.max())
            norm = Normalize(0, vmax)
            on = onshore.loc[onshore.index.intersection(wind_on.index)].assign(v=wind_on)
            off = offshore.loc[offshore.index.intersection(wind_off.index)].assign(v=wind_off)
            off.plot(ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.2)
            on.plot(ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.2)
        else:
            norm = Normalize(0, data.max())
            on = onshore.loc[onshore.index.intersection(data.index)].assign(v=data)
            on.plot(ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.2)
        ax.set_title(title, loc="left", fontsize=8)
        pos = ax.get_position()
        cax = fig.add_axes([pos.x0 + 0.1 * pos.width, 0.07, 0.8 * pos.width, 0.018])
        st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax, "GWh in week")
    fig.suptitle(f"Wind and solar generation in Germany (market run), week of {WEEK}", x=0.01,
                 ha="left", fontweight="bold")
    save(fig, fn)
    return pd.DataFrame({"wind_onshore_gwh": wind_on, "wind_offshore_gwh": wind_off, "solar_gwh": solar}).fillna(0)


def merit_order(n, sns):
    """German supply curve: available capacity (week mean) sorted by marginal cost."""
    g = n.generators[(bus_country(n, "Generator") == "DE") & (n.generators.carrier != "load shedding")]
    pmax = n.get_switchable_as_dense("Generator", "p_max_pu")[g.index].loc[sns].mean()
    mc = n.get_switchable_as_dense("Generator", "marginal_cost")[g.index].loc[sns].mean()
    df = pd.DataFrame({"carrier": g.carrier, "group": g.carrier.map(st.group),
                       "available_mw": g.p_nom * pmax, "p_nom_mw": g.p_nom, "marginal_cost": mc})
    df = df[df.available_mw > 1].sort_values("marginal_cost")
    df["cum_gw_end"] = df.available_mw.cumsum() / 1e3
    return df


def plot_merit_order(mo, load, price, n, sns, fn):
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    x0 = (mo.cum_gw_end - mo.available_mw / 1e3).values
    ax.bar(x0, mo.marginal_cost.clip(lower=2.5), width=mo.available_mw.values / 1e3, align="edge",
           color=[st.GROUPS[g] for g in mo.group], linewidth=0, zorder=2)
    for v, lab in [(load.min(), "min"), (load.mean(), "mean"), (load.max(), "max")]:
        ax.axvline(v / 1e3, color=st.TEXT, lw=0.8, ls=(0, (3, 2)))
        ax.annotate(f"load {lab}\n{v / 1e3:.0f} GW", (v / 1e3, 195),
                    xytext=(3, 0), textcoords="offset points", fontsize=7, va="top", color=st.TEXT)
    ax.axhline(price.mean(), color=MODEL, lw=1.0)
    ax.annotate(f"mean model price {price.mean():.0f}", (mo.cum_gw_end.iloc[-1] * 0.75, price.mean()), xytext=(0, 3),
                textcoords="offset points", fontsize=7.5, color=st.TEXT)
    ax.set_ylim(0, 200)
    ax.set_xlim(0, mo.cum_gw_end.iloc[-1] * 1.02)
    ax.set_xlabel("Cumulative available capacity in Germany, GW")
    ax.set_title("Merit order of German plants, average availability of the week, EUR/MWh", loc="left")
    groups = [g for g in st.GROUPS if g in set(mo.group)]
    st.legend_squares(ax, [(st.GROUPS[g], g) for g in groups], loc="upper left", fontsize=7.5)
    su = n.storage_units[bus_country(n, "StorageUnit") == "DE"].groupby("carrier").p_nom.sum() / 1e3
    note = "Not in the curve: storage and reservoirs (" + ", ".join(f"{k} {v:.1f} GW" for k, v in su.items()) + \
        "), imports. Wind and solar at weekly mean availability."
    ax.annotate(note, (0, -0.2), xycoords="axes fraction", fontsize=7, color=st.FAINT)
    save(fig, fn)


# --------------------------------------------------------------------------- grid


def plot_curtailment(cg, cm, obs, n, tz, fn):
    gens = cg.columns
    grp = n.generators.carrier[gens].map(st.group)
    by_g = (cg.T.groupby(grp).sum().T - cm.reindex(columns=gens).fillna(0).T.groupby(grp).sum().T)
    by_g = by_g.clip(lower=0)
    total = (cg.sum(axis=1) - cm.sum(axis=1)).clip(lower=0)
    t = local(cg.index, tz)

    fig = plt.figure(figsize=(9.6, 6.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[2.2, 1], height_ratios=[1, 1])
    ax = fig.add_subplot(gs[0, 0])
    order = [g for g in st.GROUPS if g in by_g.columns]
    ax.stackplot(t, (by_g[order] / 1e3).T.values, colors=[st.GROUPS[g] for g in order], linewidth=0,
                 step="post")
    if obs is not None:
        ax.step(t, obs / 1e3, where="post", color=OBSERVED, lw=1.2)
        ax.annotate("observed", (t[-1], obs.iloc[-1] / 1e3), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=7.5, color=st.TEXT)
    ax.set_title("Grid-caused curtailment by technology, GW", loc="left")
    ax.set_ylim(0, max(by_g.sum(axis=1).max(), obs.max() if obs is not None else 0) / 1e3 * 1.2)
    st.legend_squares(ax, [(st.GROUPS[g], g) for g in order], loc="upper left", ncols=len(order))
    day_axis(ax, t)

    ax = fig.add_subplot(gs[1, 0])
    day = t.normalize()
    daily = pd.DataFrame({"Model": total.values / 1e3}, index=day).groupby(level=0).sum()
    x = np.arange(len(daily))
    if obs is not None:
        daily["Observed"] = pd.Series(obs.values / 1e3, index=day).groupby(level=0).sum()
        st.bars(ax, x - 0.2, daily.Observed.values, color=OBSERVED, width=0.38)
        st.bars(ax, x + 0.2, daily.Model.values, color=MODEL, width=0.38)
        st.legend_squares(ax, [(OBSERVED, "Observed"), (MODEL, "Model")], ncols=2)
        ax.set_ylim(0, daily.max().max() * 1.25)
        mae = (daily.Model - daily.Observed).abs().mean()
        ax.set_title(f"Daily curtailment, GWh  (week: model {daily.Model.sum():,.0f}, observed "
                     f"{daily.Observed.sum():,.0f}, daily MAE {mae:.1f})", loc="left")
    else:
        st.bars(ax, x, daily.Model.values, color=MODEL)
        ax.set_title(f"Daily curtailment, GWh  (week: model {daily.Model.sum():,.0f})", loc="left")
    ax.set_xticks(x, [d.strftime("%a %d %b") for d in daily.index])

    ax = fig.add_subplot(gs[:, 1])
    countries, onshore, offshore = shapes()
    base_map(ax, countries)
    bus = n.generators.bus[gens]
    diff = (cg.sum() - cm.reindex(columns=gens).fillna(0).sum()) / 1e3  # GWh per generator
    is_off = grp == "Offshore wind"
    on_e = diff[~is_off].groupby(bus[~is_off]).sum().clip(lower=0)
    off_e = diff[is_off].groupby(bus[is_off]).sum().clip(lower=0)
    per_bus = pd.DataFrame({"onshore_and_solar_gwh": on_e, "offshore_gwh": off_e}).fillna(0)
    norm = Normalize(0, max(on_e.max(), off_e.max() if len(off_e) else 0, 1e-3))
    onshore.loc[onshore.index.intersection(on_e.index)].assign(v=on_e).plot(
        ax=ax, column="v", cmap="Reds", norm=norm, edgecolor="white", linewidth=0.2)
    if len(off_e):
        offshore.loc[offshore.index.intersection(off_e.index)].assign(v=off_e).plot(
            ax=ax, column="v", cmap="Reds", norm=norm, edgecolor="white", linewidth=0.2)
    ax.set_title("Per node, GWh in week", loc="left")
    cax = ax.inset_axes([0.1, -0.06, 0.8, 0.025])
    st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap="Reds"), cax, "GWh in week")
    fig.suptitle(f"Curtailment of wind and solar in Germany caused by the grid (grid minus market run), "
                 f"week of {WEEK}", x=0.01, ha="left", fontweight="bold")
    save(fig, fn)
    return by_g, per_bus


def line_loading(n, sns):
    """Loading relative to the usable limit (s_nom * s_max_pu; p_nom * p_max_pu for DC)."""
    de = n.buses.country == "DE"
    rows, ts = [], {}
    lines = n.lines[n.lines.bus0.map(de) | n.lines.bus1.map(de)]
    smax = n.get_switchable_as_dense("Line", "s_max_pu")[lines.index].loc[sns] * lines.s_nom
    ts_l = n.lines_t.p0[lines.index].loc[sns].abs() / smax
    links = n.links[(n.links.carrier == "DC") & (n.links.bus0.map(de) | n.links.bus1.map(de))]
    pmax = n.get_switchable_as_dense("Link", "p_max_pu")[links.index].loc[sns] * links.p_nom
    ts_k = n.links_t.p0[links.index].loc[sns].abs() / pmax
    for c, df, tsx in [("Line", lines, ts_l), ("Link", links, ts_k)]:
        for name in df.index:
            rows.append({"component": c, "name": name, "bus0": df.bus0[name], "bus1": df.bus1[name],
                         "rating_mw": df.s_nom[name] if c == "Line" else df.p_nom[name],
                         "mean_loading": tsx[name].mean(),
                         "share_hours_at_limit": (tsx[name] >= 0.99).mean()})
    return pd.DataFrame(rows).set_index(["component", "name"])


def plot_line_loading(ll, n, fn):
    countries, _, _ = shapes()
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 5.2), layout="none")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.84, bottom=0.12, wspace=0.03)
    seg = [[(n.buses.x[b0], n.buses.y[b0]), (n.buses.x[b1], n.buses.y[b1])] for b0, b1 in zip(ll.bus0, ll.bus1)]
    widths = 0.4 + 2.6 * (ll.rating_mw / ll.rating_mw.max()).values
    for ax, (col, title, cmap) in zip(axes, [
        ("mean_loading", "Mean loading, % of usable limit", "viridis_r"),
        ("share_hours_at_limit", "Hours at the limit, % of week", "magma_r"),
    ]):
        base_map(ax, countries)
        norm = Normalize(0, 100)
        order = np.argsort(ll[col].values)
        lc = LineCollection([seg[i] for i in order], linewidths=widths[order],
                            colors=plt.get_cmap(cmap)(norm(100 * ll[col].values[order])),
                            linestyles=["--" if ll.index[i][0] == "Link" else "-" for i in order], zorder=2)
        ax.add_collection(lc)
        de = n.buses[(n.buses.country == "DE") & (n.buses.carrier == "AC")]
        ax.scatter(de.x, de.y, s=2, color=st.TEXT, zorder=3, linewidths=0)
        ax.set_title(title, loc="left", fontsize=8)
        pos = ax.get_position()
        cax = fig.add_axes([pos.x0 + 0.1 * pos.width, 0.07, 0.8 * pos.width, 0.018])
        st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax, "%")
    lim = ll[ll.share_hours_at_limit > 0]
    fig.suptitle(f"Loading of lines in and around Germany (grid run), week of {WEEK}", x=0.01, ha="left",
                 fontweight="bold")
    fig.text(0.01, 0.915, f"Usable limit = 70 % of thermal rating (s_max_pu). {len(lim)} of {len(ll)} branches reach it "
             f"at least once; width = rating; dashed = DC.", fontsize=7.5, color=st.TICK)
    save(fig, fn)


# --------------------------------------------------------------------------- main

if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("backcast_report", week="2025-06-23")
    configure_logging(snakemake)
    set_scenario_config(snakemake)
    st.use()

    params = snakemake.params
    WEEK = snakemake.wildcards.week
    LABEL = params.label
    tz = params.timezone
    _, score_start, end = week_window(WEEK, params.lead_in_days, tz)
    out = Path(snakemake.output.directory)
    out.mkdir(parents=True, exist_ok=True)

    grid = pypsa.Network(snakemake.input.grid)
    market = pypsa.Network(snakemake.input.market)
    sns = market.snapshots[(market.snapshots >= score_start) & (market.snapshots < end)]
    pred = pd.read_csv(snakemake.input.predictions, index_col="time_utc", parse_dates=True)
    obs = None
    if snakemake.input.observed:
        o = pd.read_csv(snakemake.input.observed, index_col="time_utc", parse_dates=True).reindex(sns)
        pred["price_observed"] = o.price_eur_mwh
        obs = o.curtailment_mw

    # market
    plot_price(pred, tz, out / "market_price.png")
    exp = net_exports(market, params.price_zone, sns)
    exp.to_csv(out / "market_exchange_mw.csv")
    plot_exchange(exp, tz, out / "market_exchange.png")
    gen = generation_by_group(market, "DE", sns)
    load = country_load(market, "DE", sns)
    gen.assign(load=load).to_csv(out / "market_generation_mw.csv")
    plot_generation(gen, load, tz, out / "market_generation.png")
    plot_res_map(market, sns, out / "market_res_map.png").to_csv(out / "market_res_per_node_gwh.csv")
    mo = merit_order(market, sns)
    mo.to_csv(out / "market_merit_order.csv")
    plot_merit_order(mo, load, pred.price_model, market, sns, out / "market_merit_order.png")

    # grid
    cg = res_curtailment(grid, "DE", sns)
    cm = res_curtailment(market, "DE", sns)
    by_g, per_bus = plot_curtailment(cg, cm, obs, grid, tz, out / "grid_curtailment.png")
    by_g.to_csv(out / "grid_curtailment_by_technology_mw.csv")
    per_bus.to_csv(out / "grid_curtailment_per_node_gwh.csv")
    ll = line_loading(grid, sns)
    ll.sort_values("share_hours_at_limit", ascending=False).to_csv(out / "grid_line_loading.csv")
    plot_line_loading(ll, grid, out / "grid_line_loading.png")
    logger.info(f"Report of week {WEEK} written to {out}")
