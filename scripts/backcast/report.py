# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Evaluation report of one model run: every figure shows all weeks one below the other (scored days
only, local time) and, where observed data exists, model, observed and the difference model minus
observed.

Market run (Germany and Luxembourg one price zone):
    market_price.png        day-ahead price DE-LU                         vs. Energy-Charts / SMARD
    market_exchange.png     net exports of DE-LU per neighbour            vs. Energy-Charts cbet
    market_generation.png   generation in Germany by technology, load     vs. Energy-Charts public_power
    market_res_map.png      wind and solar energy per node (DE totals vs. Energy-Charts public_power)
    market_merit_order.png  German supply curve, average availability of the week; hourly price over
                            residual load (empirical merit order)            vs. Energy-Charts / SMARD
Grid run (all line limits):
    grid_curtailment.png    grid-caused curtailment by technology, daily, per node  vs. netztransparenz.de
    grid_line_loading.png   loading of lines and DC links in and around Germany

The numbers behind every figure are written as CSV files next to it (one ``week`` column).
Observed series: ``data/backcast/observed/`` (price, curtailment) and
``data/backcast/observed_extra/`` (generation, exchange; scripts/backcast/fetch_observed_extra.py).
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
SHED = "#D55E00"
RES_CARRIERS = ["onwind", "offwind-ac", "offwind-dc", "offwind-float", "solar", "solar-hsat"]
NEIGHBOUR_COLOR = {
    "AT": st.ORANGE, "BE": st.SKY, "CH": st.GREEN, "CZ": st.YELLOW, "DK": st.BLUE, "FR": st.VERMILLION,
    "NL": st.PINK, "PL": st.STORAGE, "NO, SE": "#9e9e9e",
}
OBS_GROUP = {  # Energy-Charts production type -> technology group of the plot style
    "Nuclear": "Nuclear", "Fossil brown coal / lignite": "Lignite", "Fossil hard coal": "Coal",
    "Fossil gas": "Gas", "Fossil oil": "Oil", "Fossil coal-derived gas": "Other",
    "Biomass": "Biomass", "Waste": "Biomass", "Geothermal": "Other", "Others": "Other",
    "Hydro Run-of-River": "Hydro", "Hydro water reservoir": "Hydro",
    "Hydro pumped storage": "Storage", "Hydro pumped storage consumption": "Storage",
    "Wind offshore": "Offshore wind", "Wind onshore": "Onshore wind", "Solar": "Solar",
}

SRC_PRICE = "Day-ahead price DE-LU: Bundesnetzagentur | SMARD.de via Energy-Charts (CC BY 4.0)"
SRC_CURT = ("Curtailment: redispatch measures of the four TSOs, netztransparenz.de (renewables, "
            "'reduce feed-in'; ordered by distribution grid operators not included)")
SRC_GEN = ("Generation and load: Energy-Charts (Fraunhofer ISE), api.energy-charts.info /public_power, public net "
           "generation (without industrial own generation)")
SRC_EX = ("Exchange: Energy-Charts (Fraunhofer ISE), api.energy-charts.info /cbet, commercial cross-border "
          "trading of DE (data ENTSO-E)")


# --------------------------------------------------------------------------- helpers


def local(index):
    return pd.DatetimeIndex(index).tz_localize("UTC").tz_convert(TZ).tz_localize(None)


def day_axis(ax, t, labels=True, fmt="%a %d %b"):
    days = pd.date_range(t[0].normalize(), periods=7, freq="D")
    ax.set_xticks(days + pd.Timedelta(hours=12), [d.strftime(fmt) for d in days] if labels else [])
    ax.set_xlim(t[0], t[-1] + pd.Timedelta(hours=1))


def week_name(week):
    start = pd.Timestamp(week)
    return f"{start:%d %b}–{start + pd.Timedelta(days=6):%d %b %Y}"


def label_bars(ax, x, v, fmt="{:,.0f}", fontsize=7):
    for xi, vi in zip(x, v):
        if np.isfinite(vi):
            ax.annotate(fmt.format(vi), (xi, vi), xytext=(0, 2 if vi >= 0 else -2), textcoords="offset points",
                        ha="center", va="bottom" if vi >= 0 else "top", fontsize=fontsize, color=st.TEXT)


def hbar_compare(ax, model, observed, title):
    """Horizontal bars per category: model and observed side by side."""
    y = np.arange(len(model))
    ax.barh(y + 0.2, model.values, height=0.38, color=MODEL, linewidth=0, zorder=2, label="Model")
    if observed is not None:
        ax.barh(y - 0.2, observed.reindex(model.index).values, height=0.38, color=OBSERVED, linewidth=0,
                zorder=2, label="Observed")
        ax.legend(loc="lower right", frameon=False, fontsize=7, handlelength=0.9, handleheight=0.9)
    ax.set_yticks(y, model.index)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.axvline(0, color=st.TEXT, lw=0.5)
    ax.set_title(title, loc="left", fontsize=8.5)


def hbar_diff(ax, diff, title):
    y = np.arange(len(diff))
    ax.barh(y, diff.values, height=0.6, color=[MODEL if v >= 0 else st.VERMILLION for v in diff.values],
            linewidth=0, zorder=2)
    for yi, v in zip(y, diff.values):
        if np.isfinite(v):
            ax.annotate(f"{v:+,.0f}", (v, yi), xytext=(3 if v >= 0 else -3, 0), textcoords="offset points",
                        ha="left" if v >= 0 else "right", va="center", fontsize=7, color=st.TEXT)
    ax.set_yticks(y, [])
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.axvline(0, color=st.TEXT, lw=0.6)
    ax.margins(x=0.3)
    ax.set_title(title, loc="left", fontsize=8.5)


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


def observed_generation(df):
    gen = df[[c for c in df.columns if c in OBS_GROUP]]
    gen = gen.T.groupby(OBS_GROUP).sum().T
    return gen[[g for g in st.GROUPS if g in gen.columns]], df["Load"]


def res_curtailment(n, sns):
    """Available minus dispatched wind and solar per German generator, MW (as in compute_metrics)."""
    gens = n.generators.index[n.generators.carrier.isin(RES_CARRIERS) & (bus_country(n, "Generator") == "DE")]
    avail = n.get_switchable_as_dense("Generator", "p_max_pu")[gens] * n.generators.p_nom[gens]
    return (avail - n.generators_t.p[gens]).clip(lower=0).loc[sns]


def net_exports(n, zone, sns):
    """Hourly net export of the zone per neighbour, MW (positive = export)."""
    out = {}
    for c in ["Line", "Link"]:
        df = n.components[c].static
        if c == "Link":
            df = df[df.carrier == "DC"]
        c0, c1 = df.bus0.map(n.buses.country), df.bus1.map(n.buses.country)
        p0 = n.components[c].dynamic.p0
        for name in df.index:
            in0, in1 = c0[name] in zone, c1[name] in zone
            if in0 != in1:
                nb, sign = (c1[name], 1) if in0 else (c0[name], -1)
                out[nb] = out.get(nb, 0) + p0[name].loc[sns] * sign
    return pd.DataFrame(out).sort_index(axis=1)


def observed_exports(df, neighbours):
    """Observed net exports of DE per neighbour; LU dropped (inside the zone), NO and SE summed."""
    out = df.reindex(columns=neighbours)
    out["NO, SE"] = df.reindex(columns=["NO", "SE"]).sum(axis=1)
    return out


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


def save(fig, fn, title, sources=()):
    """Title with the run label, sources at the bottom."""
    fig.suptitle(f"{title}  |  Lauf: {LABEL}", x=0.01, ha="left", fontweight="bold")
    if sources:
        text = "Observed data: " + "; ".join(sources) + "."
        if fig.get_layout_engine() is None:
            fig.text(0.01, 0.005, text, fontsize=6.5, color=st.TICK, ha="left", va="bottom", wrap=True)
        else:
            fig.supxlabel(text, x=0.01, ha="left", fontsize=6.5, color=st.TICK, wrap=True)
    fig.savefig(fn, dpi=170)
    plt.close(fig)


def write_csv(frames, fn):
    pd.concat(frames, names=["week"]).round(3).to_csv(fn)


# --------------------------------------------------------------------------- market


def plot_price(fn):
    fig = plt.figure(figsize=(11.0, 7.6))
    gs = fig.add_gridspec(2 * len(W), 2, height_ratios=[2.2, 1] * len(W), width_ratios=[3.2, 1])
    rows, stats = [], {}
    for i, (week, w) in enumerate(W.items()):
        df = w["pred"]
        t = local(df.index)
        has_obs = "price_observed" in df
        ax = fig.add_subplot(gs[2 * i, 0])
        if has_obs:
            ax.plot(t, df.price_observed, color=OBSERVED, lw=1.2, label="Observed")
        ax.plot(t, df.price_model, color=MODEL, lw=1.4, label="Model")
        ax.axhline(0, color=st.TEXT, lw=0.5)
        title = f"{week_name(week)}: price, EUR/MWh — model mean {df.price_model.mean():.0f}"
        if has_obs:
            title += f", observed {df.price_observed.mean():.0f}"
        ax.set_title(title, loc="left")
        ax.legend(loc="upper right", ncols=2, frameon=False)
        day_axis(ax, t, labels=False)

        # right, top: weekly mean price, model and observed
        ax = fig.add_subplot(gs[2 * i, 1])
        means = {"Model": df.price_model.mean()}
        if has_obs:
            means = {"Observed": df.price_observed.mean(), **means}
        x = np.arange(len(means))
        ax.bar(x, list(means.values()), width=0.6, linewidth=0, zorder=2,
               color=[MODEL if k == "Model" else OBSERVED for k in means])
        label_bars(ax, x, np.array(list(means.values())), fmt="{:.1f}")
        ax.set_xticks(x, list(means))
        ax.margins(y=0.15)
        ax.axhline(0, color=st.TEXT, lw=0.5)
        ax.set_title("Weekly mean, EUR/MWh", loc="left", fontsize=8.5)

        ax = fig.add_subplot(gs[2 * i + 1, 0])
        if has_obs:
            d = df.price_model - df.price_observed
            n = int(d.notna().sum())
            mae, sd = d.abs().sum() / n, d.std()
            ax.bar(t, d, width=1 / 24, align="edge", color=np.where(d >= 0, MODEL, st.VERMILLION), linewidth=0)
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.set_title(f"Model minus observed, EUR/MWh — mean {d.mean():+.1f}, std. dev. {sd:.1f}, "
                         f"mean absolute {mae:.1f}", loc="left", fontsize=8.5)
            # right, bottom: error statistics of the hourly difference
            ax2 = fig.add_subplot(gs[2 * i + 1, 1])
            vals = {"Bias": d.mean(), "Std. dev.": sd, "MAE": mae}
            x = np.arange(len(vals))
            v = np.array(list(vals.values()))
            ax2.bar(x, v, width=0.6, linewidth=0, zorder=2,
                    color=[MODEL if v[0] >= 0 else st.VERMILLION, st.TICK, st.TICK])
            label_bars(ax2, x, v, fmt="{:.1f}")
            ax2.set_xticks(x, list(vals))
            ax2.tick_params(axis="x", length=0, pad=6)
            ax2.set_ylim(min(0, v.min()) * 2.6 - 0.05 * v.max(), v.max() * 1.25)
            ax2.axhline(0, color=st.TEXT, lw=0.5)
            ax2.set_title(f"Model − obs., EUR/MWh ({n} h)", loc="left", fontsize=8.5)
            stats[week] = {"price_model_mean": df.price_model.mean(),
                           "price_observed_mean": df.price_observed.mean(), "bias": d.mean(),
                           "std_dev": sd, "mae": mae, "hours": n}
        rows.append(df.filter(like="price"))
        day_axis(ax, t)
    write_csv(dict(zip(W, rows)), fn.with_suffix(".csv"))
    if stats:
        pd.DataFrame(stats).T.rename_axis("week").round(3).to_csv(fn.with_name("market_price_stats.csv"))
    save(fig, fn, "Day-ahead price DE-LU (market run)",
         [SRC_PRICE + ". Std. dev.: standard deviation of the hourly difference model − observed. "
          "MAE: sum of the absolute hourly differences divided by the number of hours"])


def plot_exchange(fn):
    fig = plt.figure(figsize=(10.5, 8.6))
    gs = fig.add_gridspec(2 * len(W), 2, height_ratios=[2.2, 1] * len(W), width_ratios=[2.6, 1])
    csv = {}
    for i, (week, w) in enumerate(W.items()):
        exp = w["exp"]
        obs = w["obs_exp"]
        t = local(exp.index)
        ax = fig.add_subplot(gs[2 * i, 0])
        cols = list(exp.columns)
        colors = [NEIGHBOUR_COLOR.get(c, st.NEUTRAL) for c in cols]
        ax.stackplot(t, (exp.clip(lower=0) / 1e3).T.values, colors=colors, linewidth=0, step="post")
        ax.stackplot(t, (exp.clip(upper=0) / 1e3).T.values, colors=colors, linewidth=0, step="post")
        ax.step(t, exp.sum(axis=1) / 1e3, where="post", color=MODEL, lw=1.4, label="Model net")
        if obs is not None:
            ax.step(t, obs.sum(axis=1) / 1e3, where="post", color=OBSERVED, lw=1.2, label="Observed net")
        ax.axhline(0, color=st.TEXT, lw=0.5)
        ax.set_title(f"{week_name(week)}: net exports of DE-LU, GW (model by neighbour, imports negative)",
                     loc="left")
        ax.add_artist(ax.legend(loc="upper right", ncols=2, frameon=False, fontsize=7.5))
        if i == 0:
            st.legend_squares(ax, [(NEIGHBOUR_COLOR[c], c) for c in NEIGHBOUR_COLOR], loc="upper left",
                              ncols=len(NEIGHBOUR_COLOR), fontsize=7, bbox_to_anchor=(0, 1.0))
        day_axis(ax, t, labels=False)

        weekly_m = exp.sum() / 1e3
        weekly_m["NO, SE"] = 0.0
        weekly_o = obs.sum() / 1e3 if obs is not None else None
        ax = fig.add_subplot(gs[2 * i, 1])
        x = np.arange(len(weekly_m))
        ax.bar(x + 0.2, weekly_m.values, width=0.38, color=MODEL, linewidth=0, zorder=2)
        if weekly_o is not None:
            ax.bar(x - 0.2, weekly_o.reindex(weekly_m.index).values, width=0.38, color=OBSERVED, linewidth=0,
                   zorder=2)
        ax.set_xticks(x, weekly_m.index, fontsize=7)
        ax.axhline(0, color=st.TEXT, lw=0.5)
        net_o = f", observed {weekly_o.sum():,.0f}" if weekly_o is not None else ""
        ax.set_title(f"Week, GWh — net model {weekly_m.sum():,.0f}{net_o}", loc="left", fontsize=8.5)
        st.legend_squares(ax, [(OBSERVED, "Observed"), (MODEL, "Model")], ncols=2, fontsize=7)
        ax.margins(y=0.15)

        ax = fig.add_subplot(gs[2 * i + 1, 0])
        if obs is not None:
            d = (exp.sum(axis=1) - obs.sum(axis=1)) / 1e3
            ax.bar(t, d, width=1 / 24, align="edge", color=np.where(d >= 0, MODEL, st.VERMILLION), linewidth=0)
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.set_title(f"Net exports, model minus observed, GW — mean {d.mean():+.1f}", loc="left", fontsize=8.5)
        day_axis(ax, t)
        ax = fig.add_subplot(gs[2 * i + 1, 1])
        if weekly_o is not None:
            d = weekly_m - weekly_o.reindex(weekly_m.index)
            ax.bar(x, d.values, width=0.6, color=np.where(d >= 0, MODEL, st.VERMILLION), linewidth=0, zorder=2)
            label_bars(ax, x, d.values, "{:+,.0f}")
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.margins(y=0.3)
            ax.set_title("Model minus observed, GWh", loc="left", fontsize=8.5)
        ax.set_xticks(x, weekly_m.index, fontsize=7)
        csv[week] = exp.add_prefix("model_").join(obs.add_prefix("observed_") if obs is not None else None)
    write_csv(csv, fn.with_suffix(".csv"))
    save(fig, fn, "Cross-border exchange of DE-LU (market run)",
         [SRC_EX + "; LU is inside the model's price zone and left out, NO and SE are not in the model"])


def plot_generation(fn):
    fig = plt.figure(figsize=(12.0, 8.0))
    gs = fig.add_gridspec(len(W) + 1, 4, width_ratios=[2.4, 2.4, 1.2, 0.9], height_ratios=[1] * len(W) + [0.04])
    csv = {}
    ymax = max(w["gen"].clip(lower=0).sum(axis=1).max() for w in W.values()) / 1e3 * 1.05
    for i, (week, w) in enumerate(W.items()):
        gen, load = w["gen"], w["load"]
        gen = gen.loc[:, gen.abs().sum() > 1]
        obs, obs_load = w["obs_gen"] if w["obs_gen"] is not None else (None, None)
        if obs is not None:
            ymax = max(ymax, obs.clip(lower=0).sum(axis=1).max() / 1e3 * 1.05)
        t = local(gen.index)
        col = lambda c: SHED if c == "Load shedding" else st.GROUPS[c]
        axes = []
        for j, (data, ld, name) in enumerate([(gen, load, "Model"), (obs, obs_load, "Observed")]):
            ax = fig.add_subplot(gs[i, j], sharey=axes[0] if axes else None)
            axes.append(ax)
            if data is None:
                ax.set_title(f"{name}: no data", loc="left")
                continue
            ax.stackplot(t, (data.clip(lower=0) / 1e3).T.values, colors=[col(c) for c in data.columns],
                         linewidth=0, step="post")
            ax.stackplot(t, (data.clip(upper=0) / 1e3).T.values, colors=[col(c) for c in data.columns],
                         linewidth=0, step="post")
            ax.step(t, ld / 1e3, where="post", color=st.TEXT, lw=1.0)
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.set_title(f"{week_name(week) if j == 0 else ''}{': ' if j == 0 else ''}{name}, GW "
                         f"(line: load {ld.sum() / 1e3:,.0f} GWh)", loc="left", fontsize=8.5)
            day_axis(ax, t, fmt="%a")
            ax.tick_params(axis="x", labelsize=7)
        axes[0].set_ylim(top=ymax)

        groups = [g for g in list(st.GROUPS) + ["Load shedding"]
                  if g in gen.columns or (obs is not None and g in obs.columns)]
        m = gen.reindex(columns=groups).fillna(0).sum() / 1e3
        o = obs.reindex(columns=groups).fillna(0).sum() / 1e3 if obs is not None else None
        hbar_compare(fig.add_subplot(gs[i, 2]), m, o, "Week, GWh")
        if o is not None:
            hbar_diff(fig.add_subplot(gs[i, 3]), m - o, "Model − obs., GWh")
        csv[week] = gen.add_prefix("model_").join(load.rename("model_load")).join(
            obs.add_prefix("observed_").join(obs_load.rename("observed_load")) if obs is not None else None)
    from matplotlib.patches import Patch
    leg_ax = fig.add_subplot(gs[len(W), :])
    leg_ax.axis("off")
    leg_ax.legend(handles=[Patch(facecolor=c, label=g) for g, c in
                           [(g, st.GROUPS[g]) for g in st.GROUPS if g != "Nuclear"] + [("Load shedding", SHED)]],
               loc="center left", ncols=12, frameon=False, fontsize=7, handlelength=0.9, handleheight=0.9)
    write_csv(csv, fn.with_suffix(".csv"))
    save(fig, fn, "Generation in Germany by technology (market run)",
         [SRC_GEN + "; model load is total load (ENTSO-E)"])


def plot_res_map(fn):
    countries, onshore, offshore = shapes()
    fig, axes = plt.subplots(len(W), 2, figsize=(8.0, 4.9 * len(W)), layout="none")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.08, wspace=0.03, hspace=0.25)
    csv = {}
    for i, (week, w) in enumerate(W.items()):
        n, sns = w["market"], w["sns"]
        g = n.generators[bus_country(n, "Generator") == "DE"]
        e = n.generators_t.p[g.index].loc[sns].sum() / 1e3  # GWh
        grp = g.carrier.map(st.group)
        wind_on = e[grp == "Onshore wind"].groupby(g.bus).sum()
        wind_off = e[grp == "Offshore wind"].groupby(g.bus).sum()
        solar = e[grp == "Solar"].groupby(g.bus).sum()
        obs = w["obs_gen"][0].sum() / 1e3 if w["obs_gen"] is not None else None

        def vs(model, groups):
            if obs is None:
                return f"model {model:,.0f}"
            o = obs.reindex(groups).sum()
            return f"model {model:,.0f}, observed {o:,.0f}, diff {model - o:+,.0f}"

        panels = [
            (f"{week_name(week)}: wind, GWh per node\nDE {vs(wind_on.sum() + wind_off.sum(), ['Onshore wind', 'Offshore wind'])}",
             (wind_on, wind_off), "Blues"),
            (f"Solar, GWh per node\nDE {vs(solar.sum(), ['Solar'])}", (solar, None), "YlOrBr"),
        ]
        for ax, (title, (on, off), cmap) in zip(axes[i], panels):
            base_map(ax, countries)
            vmax = max(on.max(), off.max() if off is not None and len(off) else 0)
            norm = Normalize(0, vmax)
            if off is not None and len(off):
                offshore.loc[offshore.index.intersection(off.index)].assign(v=off).plot(
                    ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.2)
            onshore.loc[onshore.index.intersection(on.index)].assign(v=on).plot(
                ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.2)
            ax.set_title(title, loc="left", fontsize=8)
            cax = ax.inset_axes([0.1, -0.05, 0.8, 0.02])
            st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax, "GWh in week")
        csv[week] = pd.DataFrame({"wind_onshore_gwh": wind_on, "wind_offshore_gwh": wind_off,
                                  "solar_gwh": solar}).fillna(0)
    write_csv(csv, fn.with_suffix(".csv"))
    save(fig, fn, "Wind and solar generation in Germany (market run)",
         [SRC_GEN + " (national totals only; no observed data per node)"])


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


VRE_GROUPS = ["Offshore wind", "Onshore wind", "Solar"]


def residual_load(gen, load):
    """Load minus wind and solar generation, MW (same definition for model and Energy-Charts data)."""
    return load - gen.reindex(columns=VRE_GROUPS).fillna(0).sum(axis=1)


def empirical_merit_order(w):
    """Hourly price over residual load in Germany: model and, where available, observed."""
    df = pd.DataFrame({"residual_load_model_mw": residual_load(w["gen"], w["load"]),
                       "price_model": w["pred"].price_model.reindex(w["sns"])})
    if w["obs_gen"] is not None and "price_observed" in w["pred"]:
        df["residual_load_observed_mw"] = residual_load(*w["obs_gen"])
        df["price_observed"] = w["pred"].price_observed.reindex(w["sns"])
    df.index.name = "snapshot"
    return df


def plot_merit_order(fn):
    fig = plt.figure(figsize=(13.0, 4.1 * len(W)))
    gs = fig.add_gridspec(len(W), 2, width_ratios=[1.7, 1])
    csv, csv_emp = {}, {}
    for i, (week, w) in enumerate(W.items()):
        ax = fig.add_subplot(gs[i, 0])
        mo, load, pred, n = merit_order(w["market"], w["sns"]), w["load"], w["pred"], w["market"]
        x0 = (mo.cum_gw_end - mo.available_mw / 1e3).values
        ax.bar(x0, mo.marginal_cost.clip(lower=2.5), width=mo.available_mw.values / 1e3, align="edge",
               color=[st.GROUPS[g] for g in mo.group], linewidth=0, zorder=2)
        for v, lab in [(load.min(), "min"), (load.mean(), "mean"), (load.max(), "max")]:
            ax.axvline(v / 1e3, color=st.TEXT, lw=0.8, ls=(0, (3, 2)))
            ax.annotate(f"load {lab}\n{v / 1e3:.0f} GW", (v / 1e3, 195), xytext=(3, 0), textcoords="offset points",
                        fontsize=7, va="top", color=st.TEXT)
        xr = mo.cum_gw_end.iloc[-1]
        ax.axhline(pred.price_model.mean(), color=MODEL, lw=1.0)
        ax.annotate(f"mean price model {pred.price_model.mean():.0f}", (xr * 0.78, pred.price_model.mean()),
                    xytext=(0, 3), textcoords="offset points", fontsize=7.5, color=st.TEXT)
        if "price_observed" in pred:
            ax.axhline(pred.price_observed.mean(), color=OBSERVED, lw=1.0, ls=(0, (1, 1)))
            ax.annotate(f"mean price observed {pred.price_observed.mean():.0f}", (xr * 0.56, pred.price_observed.mean()),
                        xytext=(0, 3), textcoords="offset points", fontsize=7.5, color=st.TEXT)
        ax.set_ylim(0, 200)
        ax.set_xlim(0, xr * 1.02)
        ax.set_xlabel("Cumulative available capacity in Germany, GW", fontsize=8)
        ax.set_title(f"{week_name(week)}: marginal cost, EUR/MWh, at the week's mean availability", loc="left")
        groups = [g for g in st.GROUPS if g in set(mo.group)]
        st.legend_squares(ax, [(st.GROUPS[g], g) for g in groups], loc="upper left", fontsize=7)
        csv[week] = mo

        # empirical merit order: hourly price over residual load, model and observed
        emp = empirical_merit_order(w)
        ax2 = fig.add_subplot(gs[i, 1])
        disp = mo[~mo.group.isin(VRE_GROUPS)]
        ax2.step(np.r_[0, disp.available_mw.cumsum().values / 1e3], np.r_[disp.marginal_cost.values[:1],
                 disp.marginal_cost.values], where="pre", color=st.NEUTRAL, lw=1.2, zorder=1)
        ax2.annotate("model supply curve\nwithout wind and solar", (disp.available_mw.sum() / 1e3, disp.marginal_cost.iloc[-1]),
                     xytext=(-4, -2), textcoords="offset points", ha="right", va="top", fontsize=7, color=st.TEXT)
        series = [("model", MODEL, "residual_load_model_mw", "price_model")]
        if "price_observed" in emp:
            series.insert(0, ("observed", OBSERVED, "residual_load_observed_mw", "price_observed"))
        for name, c, xcol, ycol in series:
            ax2.scatter(emp[xcol] / 1e3, emp[ycol], s=7, color=c, alpha=0.55, linewidths=0, zorder=3)
        st.legend_squares(ax2, [(c, name) for name, c, _, _ in series], loc="upper left", fontsize=7)
        lo = min(emp[c].min() for c in emp if c.startswith("residual")) / 1e3
        ax2.set_xlim(min(0, lo * 1.05), max(emp[c].max() for c in emp if c.startswith("residual")) / 1e3 * 1.1)
        ax2.set_ylim(min(-10, min(emp[c].min() for c in emp if c.startswith("price")) - 5),
                     max(200, max(emp[c].max() for c in emp if c.startswith("price")) + 10))
        ax2.set_xlabel("Residual load in Germany (load − wind − solar), GW", fontsize=8)
        ax2.set_title("Price over residual load, hourly, EUR/MWh", loc="left")
        csv_emp[week] = emp
    su = n.storage_units[bus_country(n, "StorageUnit") == "DE"].groupby("carrier").p_nom.sum() / 1e3
    fig.supxlabel("Left: not in the curve: storage and reservoirs (" + ", ".join(f"{k} {v:.1f} GW" for k, v in su.items())
                  + "), imports; wind and solar at weekly mean availability. No observed supply curve is published "
                  "free of charge (EPEX aggregated bid curves are paid). Right: empirical merit order; imports, "
                  "exports and storage shift the points away from the curve.\nObserved data: " + SRC_PRICE + "; "
                  + SRC_GEN + ".", x=0.01, ha="left", fontsize=6.5, color=st.TICK, wrap=True)
    write_csv(csv, fn.with_suffix(".csv"))
    write_csv(csv_emp, fn.with_name("market_merit_order_hourly.csv"))
    save(fig, fn, "Merit order in Germany: model supply curve and observed price over residual load (market run)")


# --------------------------------------------------------------------------- grid


def plot_curtailment(fn):
    countries, onshore, offshore = shapes()
    fig = plt.figure(figsize=(13.5, 4.6 * len(W)))
    gs = fig.add_gridspec(2 * len(W), 3, width_ratios=[2.3, 1.3, 1.1])
    csv_t, csv_n = {}, {}
    for i, (week, w) in enumerate(W.items()):
        cg, cm, grid = w["curt_grid"], w["curt_market"], w["grid"]
        obs = w["pred"].get("curtailment_observed")
        gens = cg.columns
        grp = grid.generators.carrier[gens].map(st.group)
        by_g = (cg.T.groupby(grp).sum().T - cm.reindex(columns=gens).fillna(0).T.groupby(grp).sum().T).clip(lower=0)
        total = w["pred"].curtailment_model
        t = local(cg.index)

        ax = fig.add_subplot(gs[2 * i, 0])
        order = [g for g in st.GROUPS if g in by_g.columns]
        ax.stackplot(t, (by_g[order] / 1e3).T.values, colors=[st.GROUPS[g] for g in order], linewidth=0,
                     step="post")
        if obs is not None:
            ax.step(t, obs / 1e3, where="post", color=OBSERVED, lw=1.2, label="Observed (all technologies)")
            ax.legend(loc="upper right", frameon=False, fontsize=7.5)
        ax.set_title(f"{week_name(week)}: grid-caused curtailment, model by technology, GW", loc="left")
        st.legend_squares(ax, [(st.GROUPS[g], g) for g in order], loc="upper left", ncols=len(order), fontsize=7)
        ax.set_ylim(0, max(by_g.sum(axis=1).max(), obs.max() if obs is not None else 0) / 1e3 * 1.25)
        day_axis(ax, t, labels=False)

        day = t.normalize()
        daily = pd.DataFrame({"model": total.values / 1e3}, index=day).groupby(level=0).sum()
        if obs is not None:
            daily["observed"] = pd.Series(obs.values / 1e3, index=day).groupby(level=0).sum()
        x = np.arange(len(daily))
        ax = fig.add_subplot(gs[2 * i + 1, 0])
        if obs is not None:
            d = (total - obs) / 1e3
            ax.bar(t, d, width=1 / 24, align="edge", color=np.where(d >= 0, MODEL, st.VERMILLION), linewidth=0)
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.set_title("Model minus observed, GW (hourly; observed measures spread over their duration)",
                         loc="left", fontsize=8.5)
        day_axis(ax, t)

        ax = fig.add_subplot(gs[2 * i, 1])
        ax.bar(x + 0.2, daily.model.values, width=0.38, color=MODEL, linewidth=0, zorder=2)
        label_bars(ax, x + 0.2, daily.model.values)
        if obs is not None:
            ax.bar(x - 0.2, daily.observed.values, width=0.38, color=OBSERVED, linewidth=0, zorder=2)
            label_bars(ax, x - 0.2, daily.observed.values)
            st.legend_squares(ax, [(OBSERVED, "Observed"), (MODEL, "Model")], ncols=2, fontsize=7)
            ax.set_title(f"Daily, GWh — week model {daily.model.sum():,.0f}, observed {daily.observed.sum():,.0f}",
                         loc="left", fontsize=8.5)
        else:
            ax.set_title(f"Daily, GWh — week model {daily.model.sum():,.0f}", loc="left", fontsize=8.5)
        ax.set_ylim(0, daily.max().max() * 1.3)
        ax.set_xticks(x, [])
        ax = fig.add_subplot(gs[2 * i + 1, 1])
        if obs is not None:
            d = daily.model - daily.observed
            ax.bar(x, d.values, width=0.6, color=np.where(d >= 0, MODEL, st.VERMILLION), linewidth=0, zorder=2)
            label_bars(ax, x, d.values, "{:+,.0f}")
            ax.axhline(0, color=st.TEXT, lw=0.5)
            ax.margins(y=0.3)
            ax.set_title(f"Daily model minus observed, GWh — mean absolute {d.abs().mean():.1f}", loc="left",
                         fontsize=8.5)
        ax.set_xticks(x, [d.strftime("%a %d") for d in daily.index], fontsize=7)

        ax = fig.add_subplot(gs[2 * i:2 * i + 2, 2])
        base_map(ax, countries)
        bus = grid.generators.bus[gens]
        diff = (cg.sum() - cm.reindex(columns=gens).fillna(0).sum()) / 1e3
        is_off = grp == "Offshore wind"
        on_e = diff[~is_off].groupby(bus[~is_off]).sum().clip(lower=0)
        off_e = diff[is_off].groupby(bus[is_off]).sum().clip(lower=0)
        norm = Normalize(0, max(on_e.max(), off_e.max() if len(off_e) else 0, 1e-3))
        onshore.loc[onshore.index.intersection(on_e.index)].assign(v=on_e).plot(
            ax=ax, column="v", cmap="Reds", norm=norm, edgecolor="white", linewidth=0.2)
        if len(off_e):
            offshore.loc[offshore.index.intersection(off_e.index)].assign(v=off_e).plot(
                ax=ax, column="v", cmap="Reds", norm=norm, edgecolor="white", linewidth=0.2)
        ax.set_title("Model per node, GWh in week", loc="left", fontsize=8.5)
        cax = ax.inset_axes([0.1, -0.05, 0.8, 0.025])
        st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap="Reds"), cax, "GWh")

        csv_t[week] = by_g.add_prefix("model_").assign(model_total=total, observed_total=obs)
        csv_n[week] = pd.DataFrame({"onshore_and_solar_gwh": on_e, "offshore_gwh": off_e}).fillna(0)
    write_csv(csv_t, fn.with_name("grid_curtailment_hourly.csv"))
    write_csv(csv_n, fn.with_name("grid_curtailment_per_node.csv"))
    save(fig, fn, "Curtailment of wind and solar caused by the grid (grid minus market run)",
         [SRC_CURT + "; no observed split by technology or node"])


def line_loading(n, sns):
    """Loading relative to the usable limit (s_nom * s_max_pu; p_nom * p_max_pu for DC)."""
    de = n.buses.country == "DE"
    lines = n.lines[n.lines.bus0.map(de) | n.lines.bus1.map(de)]
    smax = n.get_switchable_as_dense("Line", "s_max_pu")[lines.index].loc[sns] * lines.s_nom
    ts_l = n.lines_t.p0[lines.index].loc[sns].abs() / smax
    links = n.links[(n.links.carrier == "DC") & (n.links.bus0.map(de) | n.links.bus1.map(de))]
    pmax = n.get_switchable_as_dense("Link", "p_max_pu")[links.index].loc[sns] * links.p_nom
    ts_k = n.links_t.p0[links.index].loc[sns].abs() / pmax
    rows = []
    for c, df, tsx in [("Line", lines, ts_l), ("Link", links, ts_k)]:
        for name in df.index:
            rows.append({"component": c, "name": name, "bus0": df.bus0[name], "bus1": df.bus1[name],
                         "rating_mw": df.s_nom[name] if c == "Line" else df.p_nom[name],
                         "mean_loading": tsx[name].mean(), "share_hours_at_limit": (tsx[name] >= 0.99).mean()})
    return pd.DataFrame(rows).set_index(["component", "name"])


def plot_line_loading(fn):
    countries, _, _ = shapes()
    fig, axes = plt.subplots(len(W), 2, figsize=(8.0, 5.0 * len(W)), layout="none")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.07, wspace=0.03, hspace=0.25)
    csv = {}
    for i, (week, w) in enumerate(W.items()):
        n = w["grid"]
        ll = line_loading(n, w["sns"])
        seg = [[(n.buses.x[a], n.buses.y[a]), (n.buses.x[b], n.buses.y[b])] for a, b in zip(ll.bus0, ll.bus1)]
        widths = 0.4 + 2.6 * (ll.rating_mw / ll.rating_mw.max()).values
        at_limit = (ll.share_hours_at_limit > 0).sum()
        for j, (ax, (col, title, cmap)) in enumerate(zip(axes[i], [
            ("mean_loading", f"{week_name(week)}: mean loading, % of usable limit", "viridis_r"),
            ("share_hours_at_limit", f"Hours at the limit, % of week ({at_limit} of {len(ll)} branches reach it)",
             "magma_r"),
        ])):
            base_map(ax, countries)
            norm = Normalize(0, 100)
            order = np.argsort(ll[col].values)
            ax.add_collection(LineCollection(
                [seg[k] for k in order], linewidths=widths[order],
                colors=plt.get_cmap(cmap)(norm(100 * ll[col].values[order])),
                linestyles=["--" if ll.index[k][0] == "Link" else "-" for k in order], zorder=2))
            de = n.buses[(n.buses.country == "DE") & (n.buses.carrier == "AC")]
            ax.scatter(de.x, de.y, s=2, color=st.TEXT, zorder=3, linewidths=0)
            ax.set_title(title, loc="left", fontsize=8)
            cax = ax.inset_axes([0.1, -0.05, 0.8, 0.02])
            st.colorbar(fig, plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax, "%")
        csv[week] = ll.sort_values("share_hours_at_limit", ascending=False)
    fig.text(0.01, 0.955, "Usable limit = 70 % of thermal rating (s_max_pu); width = rating; dashed = DC. "
             "No observed line loading is published.", fontsize=7.5, color=st.TICK)
    write_csv(csv, fn.with_suffix(".csv"))
    save(fig, fn, "Loading of lines in and around Germany (grid run)")


# --------------------------------------------------------------------------- main

if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("backcast_report")
    configure_logging(snakemake)
    set_scenario_config(snakemake)
    st.use()

    params = snakemake.params
    LABEL, TZ = params.label, params.timezone
    zone = params.price_zone
    out = Path(snakemake.output.directory)
    out.mkdir(parents=True, exist_ok=True)
    obs_dir, extra_dir = Path(params.observed_dir), Path(params.observed_extra_dir)

    W = {}
    for week in params.weeks:
        _, start, end = week_window(week, params.lead_in_days, TZ)
        grid = pypsa.Network(snakemake.input.grid[params.weeks.index(week)])
        market = pypsa.Network(snakemake.input.market[params.weeks.index(week)])
        sns = market.snapshots[(market.snapshots >= start) & (market.snapshots < end)]
        pred = pd.read_csv(snakemake.input.predictions[params.weeks.index(week)], index_col="time_utc",
                           parse_dates=True)
        if (obs_dir / f"{week}.csv").exists():
            o = pd.read_csv(obs_dir / f"{week}.csv", index_col="time_utc", parse_dates=True).reindex(sns)
            pred["price_observed"], pred["curtailment_observed"] = o.price_eur_mwh, o.curtailment_mw
        exp = net_exports(market, zone, sns)
        gen_fn, ex_fn = extra_dir / f"{week}_generation.csv", extra_dir / f"{week}_exchange_commercial.csv"
        W[week] = dict(
            grid=grid, market=market, sns=sns, pred=pred, exp=exp,
            gen=generation_by_group(market, "DE", sns), load=country_load(market, "DE", sns),
            obs_gen=observed_generation(pd.read_csv(gen_fn, index_col=0, parse_dates=True).reindex(sns))
            if gen_fn.exists() else None,
            obs_exp=observed_exports(pd.read_csv(ex_fn, index_col=0, parse_dates=True).reindex(sns),
                                     list(exp.columns)) if ex_fn.exists() else None,
            curt_grid=res_curtailment(grid, sns), curt_market=res_curtailment(market, sns),
        )

    plot_price(out / "market_price.png")
    plot_exchange(out / "market_exchange.png")
    plot_generation(out / "market_generation.png")
    plot_res_map(out / "market_res_map.png")
    plot_merit_order(out / "market_merit_order.png")
    plot_curtailment(out / "grid_curtailment.png")
    plot_line_loading(out / "grid_line_loading.png")
    logger.info(f"Report of run '{LABEL}' written to {out}")
