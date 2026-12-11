# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Single figures of what we found out about the model, in the format of the run
reports (one chart per PNG, 200 dpi, data as CSV next to it).

    pixi run python workshop/reports/findings/charts/make_figures.py

Writes workshop/reports/findings/charts/<name>.png and <name>.csv.
"""

import importlib.util
import sys
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pypsa

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "workshop/plotstyle").is_dir())
sys.path.insert(0, str(ROOT / "workshop/plotstyle"))
import studystyle as st  # noqa: E402

OUT = ROOT / "workshop/reports/findings/charts"
NETWORK = ROOT / "resources/de-backcast-2025/networks/backcast_2025.nc"
PLANTS = ROOT / "resources/de-backcast-2025/powerplants.csv"
COSTS = ROOT / "resources/de-backcast-2025/costs_2025_processed.csv"
CO2_PRICE = 74.0  # EUR/t, config.backcast.yaml
DPI = 200

THERMAL = ["nuclear", "lignite", "coal", "CCGT", "OCGT", "oil", "biomass", "waste"]
NICE = {"nuclear": "Nuclear", "lignite": "Lignite", "coal": "Hard coal", "CCGT": "Gas CCGT",
        "OCGT": "Gas OCGT", "oil": "Oil", "biomass": "Biomass", "waste": "Waste"}


def load_calibration():
    spec = importlib.util.spec_from_file_location("calibration", ROOT / "workshop/calibration.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def note(fig, text):
    """Faint source/explanation line at the bottom, wrapped to the figure width."""
    width = int(fig.get_figwidth() * 17)
    # supxlabel, not fig.text: constrained layout reserves space for it
    fig.supxlabel(textwrap.fill(text, width), x=0.01, ha="left", fontsize=7, color=st.FAINT, linespacing=1.3)


def save(fig, name, data):
    fig.savefig(OUT / f"{name}.png", dpi=DPI)
    data.to_csv(OUT / f"{name}.csv")
    plt.close(fig)


def thermal(n):
    g = n.generators.copy()
    g["country"] = g.bus.map(n.buses.country)
    return g[g.carrier.isin(THERMAL) & (g.p_nom > 0)]


def plant_costs():
    """Per-plant marginal cost in Germany from the plant list, as PyPSA-Eur computes it."""
    c = pd.read_csv(COSTS, index_col=0)
    p = pd.read_csv(PLANTS, index_col=0)
    p = p[p.Country == "DE"]
    carrier = pd.Series(np.nan, index=p.index, dtype=object)
    carrier[p.Fueltype == "Lignite"] = "lignite"
    carrier[p.Fueltype == "Hard Coal"] = "coal"
    carrier[(p.Fueltype == "Natural Gas") & (p.Technology == "CCGT")] = "CCGT"
    carrier[(p.Fueltype == "Natural Gas") & (p.Technology == "OCGT")] = "OCGT"
    p = p.assign(carrier=carrier).dropna(subset=["carrier"])
    fuel_key = p.carrier.replace({"CCGT": "gas", "OCGT": "gas"})
    p["efficiency"] = p.Efficiency.fillna(p.carrier.map(c.efficiency))
    p["default_efficiency"] = p.Efficiency.isna()
    p["marginal_cost"] = p.carrier.map(c.VOM) + (
        fuel_key.map(c.fuel) + CO2_PRICE * fuel_key.map(c["CO2 intensity"])) / p.efficiency
    return p.rename(columns={"Capacity": "p_nom"})


def aggregate(p):
    """As add_electricity.load_and_aggregate_powerplants: per node and carrier, capacity-weighted."""
    w = p.p_nom / p.groupby(["bus", "carrier"]).p_nom.transform("sum")
    out = (p.assign(mc_w=p.marginal_cost * w)
           .groupby(["bus", "carrier"]).agg(p_nom=("p_nom", "sum"), marginal_cost=("mc_w", "sum"),
                                            plants=("p_nom", "size")))
    return out.reset_index()


def step_curve(ax, df):
    df = df.sort_values("marginal_cost")
    x = 0.0
    for _, r in df.iterrows():
        w = r.p_nom / 1e3
        ax.bar(x, r.marginal_cost, width=w, align="edge", color=st.color(r.carrier), linewidth=0, zorder=2)
        x += w
    ax.set_xlim(0, x)
    return x


# ---------------------------------------------------------------- figures

def fig_weeks(cfg):
    weeks = pd.DataFrame([
        ("2025-01-06", "Training", "6–12 Jan"),
        ("2025-06-23", "Training", "23–29 Jun"),
        (cfg["test_week"], "Test", "15–21 Sep"),
    ], columns=["monday", "role", "label"])
    weeks["lead_in_from"] = (pd.to_datetime(weeks.monday) - pd.Timedelta(days=cfg["lead_in_days"])).dt.date
    weeks["sunday"] = (pd.to_datetime(weeks.monday) + pd.Timedelta(days=6)).dt.date
    fig, ax = plt.subplots(figsize=(7.2, 2.2))
    start = pd.Timestamp("2025-01-01")
    ax.barh(0, 365, height=0.5, color=st.LAND, linewidth=0, zorder=1)
    for _, w in weeks.iterrows():
        d = (pd.Timestamp(w.monday) - start).days
        c = st.BLUE if w.role == "Training" else st.VERMILLION
        ax.barh(0, cfg["lead_in_days"], left=d - cfg["lead_in_days"], height=0.5, color=c, alpha=st.TINT,
                linewidth=0, zorder=2)
        ax.barh(0, 7, left=d, height=0.5, color=c, linewidth=0, zorder=2)
        ax.annotate(f"{w.role}\n{w.label}", (d + 3.5, 0.25), xytext=(0, 4), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8, color=st.TEXT, fontweight="bold")
    months = pd.date_range("2025-01-01", "2025-12-01", freq="MS")
    ax.set_xticks([(m - start).days for m in months], [m.strftime("%b") for m in months], ha="left")
    ax.set_xlim(0, 365)
    ax.set_ylim(-0.4, 1.3)
    ax.set_yticks([])
    ax.grid(False)
    ax.set_title("Solved weeks of 2025: two for training, one for the test", loc="left")
    st.legend_squares(ax, [(st.BLUE, "scored"), (st.BLUE, "lead-in, not scored", st.TINT),
                           (st.VERMILLION, "test week")], loc="upper right", ncol=3, fontsize=7.5)
    note(fig, "Each solve: 2 lead-in days + 7 scored days = 216 hours. Weeks run Monday to Sunday, Europe/Berlin.")
    save(fig, "01_weeks", weeks.set_index("monday"))


def fig_fleet(n):
    g = thermal(n)
    g["area"] = np.where(g.country == "DE", "Germany", "Neighbours")
    tab = (g.groupby(["carrier", "area"]).agg(generators=("p_nom", "size"), gw=("p_nom", lambda s: s.sum() / 1e3))
           .unstack().reindex([c for c in THERMAL if c in g.carrier.unique()]).fillna(0))
    fig, axes = plt.subplots(1, 2, figsize=(9.0, 3.4), sharey=True)
    for ax, area in zip(axes, ["Germany", "Neighbours"]):
        gw, cnt = tab[("gw", area)], tab[("generators", area)].astype(int)
        keep = gw > 0.05
        xs = np.arange(keep.sum())
        bars = ax.bar(xs, gw[keep], width=0.62, color=[st.color(c) for c in gw.index[keep]], linewidth=0, zorder=2)
        for b, v, c in zip(bars, gw[keep], cnt[keep]):
            ax.annotate(f"{v:.1f}\n{c} gen.", (b.get_x() + b.get_width() / 2, v), xytext=(0, 2),
                        textcoords="offset points", ha="center", va="bottom", fontsize=7, color=st.TEXT)
        ax.set_xticks(xs, [NICE[c] for c in gw.index[keep]], rotation=0, fontsize=7.5)
        ax.set_ylim(0, 90)
        ax.set_title(f"{area}: {cnt.sum()} generators, {gw.sum():.0f} GW", loc="left", fontsize=9)
    fig.suptitle("Thermal capacity in the model after scaling to 2025, GW, and number of generators",
                 x=0.01, ha="left", fontweight="bold", fontsize=10)
    note(fig, "One generator per node and technology. Geothermal (<0.1 GW) left out.")
    tab.columns = [f"{a}_{b}" for a, b in tab.columns]
    save(fig, "02_thermal_fleet", tab)


def fig_cost_spread(n):
    g = thermal(n)
    d = g[(g.country == "DE") & g.carrier.isin(["coal", "lignite", "CCGT", "OCGT", "oil", "waste", "biomass"])]
    order = ["biomass", "coal", "lignite", "waste", "CCGT", "OCGT", "oil"]
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    rng = np.random.default_rng(0)
    for i, c in enumerate(order):
        s = d[d.carrier == c]
        y = i + rng.uniform(-0.18, 0.18, len(s))
        ax.scatter(s.marginal_cost, y, s=np.clip(s.p_nom / 25, 4, 220), color=st.color(c), alpha=0.75,
                   linewidth=0, zorder=3)
        ax.annotate(f"{len(s)} gen., {s.marginal_cost.nunique()} costs", (s.marginal_cost.max(), i),
                    xytext=(10, 0), textcoords="offset points", va="center", fontsize=7, color=st.TEXT)
    ax.set_yticks(range(len(order)), [NICE[c] for c in order])
    ax.set_xlim(0, 230)
    ax.grid(axis="x", color=st.GRID, lw=0.5)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Marginal cost, EUR/MWh")
    ax.set_title("Marginal cost of each German thermal generator (node block), EUR/MWh", loc="left")
    note(fig, "Dot area = capacity. Only the efficiency differs within a technology; fuel and CO2 (74 EUR/t) "
              "prices are the same everywhere. Constant all year.")
    save(fig, "03_marginal_cost_per_block",
         d[["bus", "carrier", "p_nom", "efficiency", "marginal_cost"]].sort_values(["carrier", "marginal_cost"]))


def fig_merit_order(n):
    g = thermal(n)
    d = g[(g.country == "DE")].copy()
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    step_curve(ax, d)
    ax.set_ylim(0, 200)
    ax.set_xlabel("Cumulative capacity, GW")
    ax.set_title("Merit order of German thermal generators in the model, EUR/MWh", loc="left")
    st.legend_squares(ax, [(st.color(c), NICE[c]) for c in ["biomass", "coal", "lignite", "waste", "CCGT", "OCGT", "oil"]],
                      fontsize=7.5)
    big = d[d.carrier == "lignite"].sort_values("p_nom").iloc[-1]
    note(fig, f"Bar width = capacity of one node block. Lignite ranks above hard coal (both fuels about 7.9 EUR/MWh "
              f"thermal, lignite emits more CO2). Largest block: {big.p_nom / 1e3:.1f} GW lignite at {big.bus}, "
              f"{big.marginal_cost:.0f} EUR/MWh.")
    save(fig, "04_merit_order_thermal_DE",
         d.sort_values("marginal_cost")[["bus", "carrier", "p_nom", "efficiency", "marginal_cost"]])


def fig_aggregation(p):
    a = aggregate(p)
    fig, axes = plt.subplots(1, 2, figsize=(9.0, 3.6), sharey=True)
    for ax, df, title in [(axes[0], p, f"Each plant ({len(p):,})"),
                          (axes[1], a, f"Aggregated per node ({len(a)})")]:
        step_curve(ax, df)
        ax.set_ylim(0, 200)
        ax.set_xlabel("Cumulative capacity, GW")
        ax.set_title(title, loc="left", fontsize=9)
    st.legend_squares(axes[0], [(st.color(c), NICE[c]) for c in ["coal", "lignite", "CCGT", "OCGT"]], fontsize=7.5)
    fig.suptitle("Merit order of German coal, lignite and gas plants: each plant vs. one block per node, EUR/MWh",
                 x=0.01, ha="left", fontweight="bold", fontsize=10)
    share = p.loc[p.default_efficiency, "p_nom"].sum() / p.p_nom.sum()
    note(fig, f"Plant list before scaling to 2025. Block cost = capacity-weighted mean of its plants. "
              f"{share:.0%} of the capacity has no efficiency in the database and gets the default "
              f"(flat stretches in both curves).")
    save(fig, "05_aggregation_plants_vs_blocks",
         pd.concat([p.assign(level="plant")[["bus", "carrier", "p_nom", "efficiency", "marginal_cost", "level"]],
                    a.assign(level="block")[["bus", "carrier", "p_nom", "marginal_cost", "plants", "level"]]]))


def fig_weighted_mean():
    data = pd.DataFrame({"p_nom_mw": [1000, 200, 1200], "marginal_cost": [80, 120, (1000 * 80 + 200 * 120) / 1200]},
                        index=["Plant A", "Plant B", "Model block"])
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    st.bars(ax, [0, 1, 2.4], data.marginal_cost, color=[st.GROUPS["Coal"], st.NEUTRAL, st.BLUE], fmt="{:.1f}")
    ax.set_xticks([0, 1, 2.4], [f"{i}\n{r.p_nom_mw:,.0f} MW" for i, r in data.iterrows()])
    ax.set_ylim(0, 140)
    ax.set_title("A block costs the capacity-weighted mean of its plants, EUR/MWh", loc="left")
    note(fig, "(1000 · 80 + 200 · 120) / 1200 = 86.7. The whole block is dispatched at this one cost.")
    save(fig, "06_weighted_mean_example", data)


def fig_availability(cal):
    months = range(1, 13)
    av = pd.DataFrame({c: [1 - cal.FORCED_OUTAGE[c] - cal.REVISION_SEASON[m] * cal.PLANNED_OUTAGE_PEAK[c]
                           for m in months] for c in cal.FORCED_OUTAGE}, index=list(months))
    av.index.name = "month"
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    for m, c in [(1, st.BLUE), (6, st.BLUE), (9, st.VERMILLION)]:
        ax.axvspan(m - 0.45, m + 0.45, color=c, alpha=0.12, linewidth=0, zorder=0)
    for c in ["lignite", "CCGT", "OCGT"]:
        st.line(ax, av.index, av[c], color=st.color(c))
    # end labels: in winter all gas and oil sit at the same value, so label them together;
    # the summer values are labelled where the lines separate
    ax.annotate("Lignite, hard coal", (12, av.at[12, "lignite"]), xytext=(7, 0), textcoords="offset points",
                va="center", fontsize=7.5, color=st.TEXT)
    ax.annotate("Gas CCGT, OCGT, oil", (12, av.at[12, "CCGT"]), xytext=(7, 0), textcoords="offset points",
                va="center", fontsize=7.5, color=st.TEXT)
    for c, lab in [("OCGT", "OCGT, oil"), ("CCGT", "CCGT"), ("lignite", "lignite, coal")]:
        ax.annotate(f"{lab} {av.at[7, c]:.2f}", (7, av.at[7, c]), xytext=(0, 5), textcoords="offset points",
                    ha="center", fontsize=7, color=st.TEXT)
    ax.set_xticks(list(months), [pd.Timestamp(2025, m, 1).strftime("%b") for m in months])
    ax.set_xlim(0.5, 13.8)
    ax.set_ylim(0.75, 1.0)
    ax.set_title("Available share of thermal capacity in the model (p_max_pu), by month", loc="left")
    note(fig, "Forced outages all year (ERAA 2024: coal/lignite 8 %, gas/oil 6 %) + planned revisions up to 6–10 % "
              "in summer (VGB); monthly shape assumed. All countries, not nuclear. Shaded: training (blue), test (red).")
    save(fig, "07_thermal_availability_by_month", av)


def fig_unavailability_sources(cal):
    techs = list(cal.FORCED_OUTAGE)
    df = pd.DataFrame({"forced": [cal.FORCED_OUTAGE[c] * 100 for c in techs],
                       "planned_summer": [cal.PLANNED_OUTAGE_PEAK[c] * 100 for c in techs]},
                      index=[NICE[c] for c in techs])
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    x = np.arange(len(df))
    ax.bar(x, df.forced, width=0.62, color=[st.color(c) for c in techs], linewidth=0, zorder=2)
    ax.bar(x, df.planned_summer, bottom=df.forced, width=0.62, color=[st.color(c) for c in techs],
           alpha=st.TINT, linewidth=0, zorder=2, edgecolor="white")
    for xi, f, p in zip(x, df.forced, df.planned_summer):
        ax.annotate(f"{f + p:.0f}", (xi, f + p), xytext=(0, 3), textcoords="offset points", ha="center",
                    fontsize=7.5, color=st.TEXT)
    ax.set_xticks(x, df.index)
    ax.set_ylim(0, 22)
    ax.set_title("Unavailable share of thermal capacity in summer, %", loc="left")
    st.legend_squares(ax, [(st.GROUPS["Gas"], "forced, all year"), (st.GROUPS["Gas"], "planned, summer peak", st.TINT)],
                      fontsize=7.5)
    note(fig, "Sources: ENTSO-E ERAA 2024 Annex 1 (forced), VGB availability statistics (planned). "
              "In winter only the forced part applies.")
    save(fig, "08_unavailability_by_technology", df)


if __name__ == "__main__":
    st.use()
    import yaml

    cfg = yaml.safe_load((ROOT / "config/config.backcast.yaml").read_text())["backcast"]
    n = pypsa.Network(NETWORK)
    cal = load_calibration()
    p = plant_costs()
    fig_weeks(cfg)
    fig_fleet(n)
    fig_cost_spread(n)
    fig_merit_order(n)
    fig_aggregation(p)
    fig_weighted_mean()
    fig_availability(cal)
    fig_unavailability_sources(cal)
    print("written to", OUT)
