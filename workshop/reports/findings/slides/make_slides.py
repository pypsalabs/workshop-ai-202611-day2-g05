# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Slides on what we found out about the baseline model: inputs, the two
variants, the weeks, generator constraints, the thermal fleet, its merit
order and how plants are aggregated.

    pixi run python workshop/reports/findings/slides/make_slides.py

Writes workshop/reports/findings/slides/NN_*.png (300 dpi) and workshop/reports/findings/slides/findings.pdf.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pypsa
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "workshop/plotstyle").is_dir())
sys.path.insert(0, str(ROOT / "workshop/plotstyle"))
import studystyle as st  # noqa: E402

OUT = ROOT / "workshop/reports/findings/slides"
NETWORK = ROOT / "resources/de-backcast-2025/networks/backcast_2025.nc"
PLANTS = ROOT / "resources/de-backcast-2025/powerplants.csv"
COSTS = ROOT / "resources/de-backcast-2025/costs_2025_processed.csv"
CO2_PRICE = 74.0  # EUR/t, config.backcast.yaml

W, H = 13.333, 7.5  # 16:9 slide, inches
THERMAL = ["nuclear", "lignite", "coal", "CCGT", "OCGT", "oil", "biomass", "waste", "geothermal"]
NICE = {"nuclear": "Nuclear", "lignite": "Lignite", "coal": "Hard coal", "CCGT": "Gas CCGT",
        "OCGT": "Gas OCGT", "oil": "Oil", "biomass": "Biomass", "waste": "Waste", "geothermal": "Geothermal"}


# ---------------------------------------------------------------- slide frame

def slide(title, subtitle=None):
    fig = plt.figure(figsize=(W, H), layout="none")
    fig.text(0.05, 0.92, title, fontsize=22, fontweight="bold", color=st.TEXT, va="top")
    if subtitle:
        fig.text(0.05, 0.855, subtitle, fontsize=12.5, color=st.LABEL, va="top")
    fig.text(0.05, 0.035, "PyPSA-Eur backcast of Germany 2025 · baseline model", fontsize=8.5, color=st.FAINT)
    return fig


def bullets(fig, x, y, items, size=12.5, gap=0.025, width=None, head=None):
    """Bullet list in figure coordinates; items may be (text, level). `gap` is the space between items."""
    line = size * 1.35 / (H * 72)  # height of one text line in figure coordinates
    if head:
        fig.text(x, y, head, fontsize=size + 1, fontweight="bold", color=st.TEXT, va="top")
        y -= line + gap
    for it in items:
        text, level = (it, 0) if isinstance(it, str) else it
        indent = 0.022 * level
        fig.text(x + indent, y, "–" if level else "•", fontsize=size, color=st.TEXT, va="top")
        fig.text(x + indent + 0.016, y, text, fontsize=size - level, color=st.TEXT, va="top",
                 linespacing=1.35, wrap=False)
        y -= line * (1 + text.count("\n")) + gap
    return y


def box(fig, x, y, w, h, text, fc="#f2f2f2", ec="none", size=11.5, bold_first=True, color=st.TEXT):
    fig.patches.append(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012",
                                      transform=fig.transFigure, fc=fc, ec=ec, lw=1.0))
    lines = text.split("\n")
    fig.text(x + 0.014, y + h - 0.02, lines[0], fontsize=size + 0.5,
             fontweight="bold" if bold_first else "normal", color=color, va="top")
    if len(lines) > 1:
        fig.text(x + 0.014, y + h - 0.07, "\n".join(lines[1:]), fontsize=size - 1, color=color,
                 va="top", linespacing=1.45)


def arrow(fig, x0, y0, x1, y1):
    fig.add_artist(plt.matplotlib.patches.FancyArrowPatch(
        (x0, y0), (x1, y1), transform=fig.transFigure, arrowstyle="-|>", mutation_scale=14,
        color=st.TEXT, lw=1.0))


# ---------------------------------------------------------------- data

def thermal_generators(n):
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
    eff = p.Efficiency.fillna(p.carrier.map(c.efficiency))
    fuel = p.carrier.map(lambda k: c.at["gas" if k in ("CCGT", "OCGT") else k, "fuel"])
    co2 = p.carrier.map(lambda k: c.at["gas" if k in ("CCGT", "OCGT") else k, "CO2 intensity"])
    p["efficiency"] = eff
    p["default_eff"] = p.Efficiency.isna()
    p["mc"] = p.carrier.map(c.VOM) + (fuel + CO2_PRICE * co2) / eff
    return p


def aggregate(p):
    """Same grouping as add_electricity.load_and_aggregate_powerplants: per node and carrier, capacity-weighted."""
    def agg(df):
        w = df.Capacity / df.Capacity.sum()
        return pd.Series({"Capacity": df.Capacity.sum(), "mc": (df.mc * w).sum(), "n": len(df)})
    return p.groupby(["bus", "carrier"]).apply(agg, include_groups=False).reset_index()


def supply_curve(ax, df, cap="p_nom", scale=1e3, label_steps=False):
    df = df.sort_values("mc")
    x0 = 0.0
    for _, r in df.iterrows():
        w = r[cap] / scale
        ax.bar(x0, r.mc, width=w, align="edge", color=st.color(r.carrier), linewidth=0, zorder=2)
        x0 += w
    return x0


# ---------------------------------------------------------------- slides

def s01_overview():
    fig = slide("What goes into the model",
                "One 2025 network, built once by the PyPSA-Eur workflow; every week is cut out of it and solved twice")
    y, h, w = 0.47, 0.30, 0.205
    items = [
        ("Grid and nodes\n125 nodes: about 100 in Germany,\n1 to 4 per neighbour (DK NL BE LU\nFR CH AT CZ PL), no other countries.\nExisting lines, used to 70 % of rating;\nno planned projects"),
        ("Weather and demand\nERA5 + SARAH-3 cutout of 2025\n→ hourly profiles for wind, solar,\nrun-of-river, hydro inflow.\nENTSO-E demand of 2025"),
        ("Fleet\nPlant database (powerplantmatching),\naggregated per node and technology.\nScaled to 2025 totals (Energy-Charts).\nNuclear availability copied from 2024.\nNo batteries"),
        ("Costs\nCost data for 2025: gas 42.9, coal 7.8,\nlignite 7.9 EUR/MWh thermal.\nCO2 74 EUR/t on marginal cost.\nWind and solar ≈ 0 EUR/MWh.\nLoad shedding 4000 EUR/MWh"),
    ]
    for i, t in enumerate(items):
        box(fig, 0.05 + i * (w + 0.022), y, w, h, t, size=11)
    # flow below
    box(fig, 0.05, 0.12, 0.25, 0.25,
        "One week, 9 days, hourly\n7 days scored + 2 lead-in days.\nNo investment, no annual limits,\nstorage cyclic over the window.\nThen calibrate(n, variant, config)", fc="#e6eef6", size=11)
    arrow(fig, 0.305, 0.27, 0.36, 0.30)
    arrow(fig, 0.305, 0.22, 0.36, 0.19)
    box(fig, 0.365, 0.245, 0.29, 0.125,
        "market  →  price\nDE + LU one zone: lines inside become unlimited\nlinks; neighbour lines keep their limits", fc="#ffffff", ec="#0072B2", size=11)
    box(fig, 0.365, 0.12, 0.29, 0.105,
        "grid  →  curtailment\nSame network, every line limit kept", fc="#ffffff", ec="#0072B2", size=11)
    bullets(fig, 0.69, 0.36, [
        "Price = marginal price of the\nDE zone in market",
        "Curtailment = wind + solar curtailed\nin grid minus in market, per hour,\nnot below zero",
        "Observed series are only for scoring",
    ], size=11.5, gap=0.03)
    return fig


def s02_weeks():
    fig = slide("Which weeks are solved",
                "The network covers all of 2025, hourly; each week is cut out by its Monday (local time, Europe/Berlin)")
    ax = fig.add_axes([0.05, 0.47, 0.9, 0.26])
    weeks = [("2025-01-06", "Training\n6–12 Jan", "#0072B2"),
             ("2025-06-23", "Training\n23–29 Jun", "#0072B2"),
             ("2025-09-15", "Test\n15–21 Sep", "#D55E00")]
    start = pd.Timestamp("2025-01-01")
    ax.barh(0, 365, left=0, height=0.35, color="#eeeeee", linewidth=0, zorder=1)
    for mon, label, c in weeks:
        d = (pd.Timestamp(mon) - start).days
        ax.barh(0, 2, left=d - 2, height=0.35, color=c, alpha=st.TINT, linewidth=0, zorder=2)
        ax.barh(0, 7, left=d, height=0.35, color=c, linewidth=0, zorder=2)
        ax.annotate(label, (d + 3.5, 0.2), xytext=(0, 8), textcoords="offset points", ha="center",
                    va="bottom", fontsize=12, color=st.TEXT, fontweight="bold", linespacing=1.3)
    months = pd.date_range("2025-01-01", "2025-12-01", freq="MS")
    ax.set_xticks([(m - start).days + 15 for m in months], [m.strftime("%b") for m in months])
    ax.set_xlim(0, 365)
    ax.set_ylim(-0.4, 1.0)
    ax.set_yticks([])
    ax.grid(False)
    st.legend_squares(ax, [("#0072B2", "scored week"), ("#0072B2", "lead-in, 2 days, not scored", st.TINT),
                           ("#D55E00", "test week")], loc="lower left", bbox_to_anchor=(0, -0.42), ncol=3,
                      fontsize=10.5)
    bullets(fig, 0.05, 0.28, [
        "Each solve: 9 days = 216 hours; the 2 lead-in days set realistic storage levels",
        "Training weeks: observed price and curtailment in data/backcast/observed/ for scoring",
        "Test week: only the organisers have the observed data; outcomes of 15–21 Sep are off limits",
        "Any other week of 2025 can be solved to check that a change generalises",
    ], size=12, gap=0.018)
    return fig


def s03_constraints():
    fig = slide("Constraints on generators: a pure linear dispatch",
                "Each generator has an hourly upper bound and a constant cost, nothing that links hours")
    rows = [
        ("", "Renewables (wind, solar, run-of-river)", "Thermal (lignite, coal, gas, oil, nuclear, biomass, waste)"),
        ("Upper bound", "p ≤ p_max_pu(t) · p_nom, hourly from 2025 weather", "p ≤ p_nom (p_max_pu = 1); nuclear 0.72–0.88, fixed"),
        ("Lower bound", "0: curtailment is free", "0: no must-run, no minimum load"),
        ("Marginal cost", "0.01–0.015 EUR/MWh", "fuel / efficiency + CO2, constant all year"),
        ("Availability", "weather only", "always available: no outages or revisions"),
        ("Unit commitment", "–", "none: no start-up cost, min up/down time"),
        ("Ramp limits", "–", "none"),
    ]
    x = [0.05, 0.22, 0.56]
    y0, dy = 0.76, 0.066
    for i, r in enumerate(rows):
        y = y0 - i * dy
        if i == 0:
            for xi, t in zip(x, r):
                fig.text(xi, y, t, fontsize=12.5, fontweight="bold", color=st.TEXT, va="top")
            fig.add_artist(plt.Line2D([0.05, 0.95], [y - 0.045, y - 0.045], color=st.TEXT, lw=0.8,
                                      transform=fig.transFigure))
        else:
            fig.text(x[0], y, r[0], fontsize=12, fontweight="bold", color=st.LABEL, va="top")
            fig.text(x[1], y, r[1], fontsize=12, color=st.TEXT, va="top")
            fig.text(x[2], y, r[2], fontsize=12, color=st.TEXT, va="top")
            fig.add_artist(plt.Line2D([0.05, 0.95], [y - 0.045, y - 0.045], color=st.GRID, lw=0.6,
                                      transform=fig.transFigure))
    fig.text(0.05, 0.27, "What this does to the price", fontsize=14, fontweight="bold", color=st.TEXT, va="top")
    bullets(fig, 0.05, 0.215, [
        "No must-run and renewables at ≈ 0 EUR/MWh → the model cannot produce negative prices (June: 32 h observed)",
        "No start-up costs, minimum load or ramp limits, thermal always fully available → price too flat, evening peaks missed",
        "Storage: pumped hydro (round trip ≈ 0.75) and reservoirs, cyclic over the 9 days; no global constraints",
    ], size=11.5, gap=0.02)
    return fig


def s04_fleet(n):
    g = thermal_generators(n)
    g["where"] = np.where(g.country == "DE", "Germany", "Neighbours")
    tab = g.groupby(["carrier", "where"]).agg(n=("p_nom", "size"), GW=("p_nom", lambda s: s.sum() / 1e3)).unstack()
    tab = tab.reindex([c for c in THERMAL if c in tab.index]).fillna(0)
    fig = slide("Thermal fleet: one generator per node and technology",
                "Capacity after scaling to 2025, GW; the number above each bar is the count of model generators")
    for k, (where, pos) in enumerate([("Germany", [0.05, 0.14, 0.42, 0.62]), ("Neighbours", [0.53, 0.14, 0.42, 0.62])]):
        ax = fig.add_axes(pos)
        gw = tab[("GW", where)]
        cnt = tab[("n", where)].astype(int)
        keep = gw > 0.05
        xs = np.arange(keep.sum())
        bars = ax.bar(xs, gw[keep], width=0.62, color=[st.color(c) for c in gw.index[keep]], linewidth=0, zorder=2)
        for b, v, c in zip(bars, gw[keep], cnt[keep]):
            ax.annotate(f"{v:,.1f} GW\n{c} gen.", (b.get_x() + b.get_width() / 2, v), xytext=(0, 3),
                        textcoords="offset points", ha="center", va="bottom", fontsize=9, color=st.TEXT)
        ax.set_xticks(xs, [NICE[c] for c in gw.index[keep]], fontsize=10)
        ax.set_ylim(0, 85)
        ax.set_title(f"{where}: {cnt.sum()} generators, {gw.sum():,.1f} GW", loc="left", fontsize=13)
    fig.text(0.05, 0.075, "In Germany OCGT, oil and biomass sit at all 100 nodes: national totals spread over many small sites. "
             "Coal and lignite sit at a few nodes. Neighbours' gas is all CCGT.", fontsize=10.5, color=st.LABEL)
    return fig


def s05_merit(n):
    g = thermal_generators(n)
    d = g[g.country == "DE"].copy()
    d["mc"] = d.marginal_cost
    fig = slide("German merit order in the model: a few big steps",
                "Thermal generators in Germany sorted by marginal cost, after scaling to 2025; bar width = capacity")
    ax = fig.add_axes([0.06, 0.15, 0.6, 0.64])
    total = supply_curve(ax, d[d.carrier != "geothermal"])
    ax.set_xlim(0, total)
    ax.set_ylim(0, 200)
    ax.set_xlabel("Cumulative capacity, GW")
    ax.set_title("Marginal cost, EUR/MWh", loc="left", fontsize=11, fontweight="normal", color=st.LABEL)
    st.legend_squares(ax, [(st.color(c), NICE[c]) for c in ["biomass", "coal", "lignite", "waste", "CCGT", "OCGT", "oil"]],
                      fontsize=9.5, ncol=1)
    # lignite at node DE0 25
    big = d[d.carrier == "lignite"].sort_values("p_nom").iloc[-1]
    stats = d.groupby("carrier").agg(n=("mc", "size"), distinct=("mc", "nunique"), lo=("mc", "min"),
                                     hi=("mc", "max"), elo=("efficiency", "min"), ehi=("efficiency", "max"))
    fig.text(0.70, 0.79, "Cost range, EUR/MWh (efficiency)", fontsize=12.5, fontweight="bold", color=st.TEXT, va="top")
    y = 0.73
    for c in ["coal", "lignite", "CCGT", "OCGT", "oil", "waste", "biomass"]:
        r = stats.loc[c]
        fig.text(0.70, y, NICE[c], fontsize=11, color=st.TEXT, va="top")
        fig.text(0.80, y, f"{r.lo:.0f}–{r.hi:.0f}  ({r.elo:.2f}–{r.ehi:.2f})", fontsize=11, color=st.TEXT, va="top")
        y -= 0.045
    bullets(fig, 0.70, y - 0.02, [
        "Only efficiency differs within a\ntechnology; fuel and CO2 price are\nthe same everywhere",
        "Lignite ranks above hard coal: both\nfuels ≈ 7.9 EUR/MWh thermal, lignite\nemits more CO2. In 2025 lignite ran first",
        f"{big.p_nom / 1e3:.1f} GW of lignite at {big.bus} has\none cost: {big.mc:.0f} EUR/MWh",
        "Costs are constant all year",
    ], size=10.5, gap=0.018)
    return fig


def s06_aggregation(p):
    a = aggregate(p)
    fig = slide("How plants become one generator per node",
                "Marginal cost in EUR/MWh of the German plant list (lignite, coal, gas) before scaling: each plant vs. aggregated as in the model")
    ax1 = fig.add_axes([0.06, 0.22, 0.42, 0.54])
    ax2 = fig.add_axes([0.53, 0.22, 0.42, 0.54], sharey=ax1)
    pp = p.rename(columns={"Capacity": "cap"})
    aa = a.rename(columns={"Capacity": "cap"})
    t1 = supply_curve(ax1, pp, cap="cap")
    t2 = supply_curve(ax2, aa, cap="cap")
    for ax, t, title in [(ax1, t1, f"Each plant: {len(p):,} plants"),
                         (ax2, t2, f"Aggregated per node: {len(a)} generators")]:
        ax.set_xlim(0, t)
        ax.set_ylim(0, 200)
        ax.set_xlabel("Cumulative capacity, GW")
        ax.set_title(title, loc="left", fontsize=13)
    st.legend_squares(ax1, [(st.color(c), NICE[c]) for c in ["coal", "lignite", "CCGT", "OCGT"]], fontsize=9.5,
                      loc="upper left", bbox_to_anchor=(0.02, 0.95))
    fig.text(0.05, 0.085,
             "add_electricity.load_and_aggregate_powerplants(): group by (node, technology); p_nom summed, efficiency and marginal cost "
             "capacity-weighted averages.\nPlants without an efficiency in the database get the default (lignite 0.33, coal 0.356, CCGT 0.57, OCGT 0.405), "
             "so several blocks share exactly one cost.", fontsize=10, color=st.LABEL, linespacing=1.4)
    return fig


def s07_example(p):
    fig = slide("The cost of a block is the capacity-weighted mean",
                "Every plant inside the block is dispatched at that one cost")
    # toy example
    ax = fig.add_axes([0.06, 0.25, 0.38, 0.5])
    xs = [0, 1, 2.6]
    ax.bar(0, 80, width=0.7, color=st.GROUPS["Coal"], linewidth=0, zorder=2)
    ax.bar(1, 120, width=0.7, color=st.GROUPS["Coal"], alpha=st.TINT, linewidth=0, zorder=2)
    ax.bar(2.6, 86.7, width=0.9, color="#0072B2", linewidth=0, zorder=2)
    for x, v, lab in [(0, 80, "80"), (1, 120, "120"), (2.6, 86.7, "86.7")]:
        ax.annotate(lab, (x, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=10, color=st.TEXT)
    ax.set_xticks(xs, ["Plant A\n1000 MW", "Plant B\n200 MW", "Model block\n1200 MW"], fontsize=10.5)
    ax.set_ylim(0, 140)
    ax.set_title("Marginal cost, EUR/MWh", loc="left", fontsize=11, fontweight="normal", color=st.LABEL)
    fig.text(0.06, 0.1, "(1000 · 80 + 200 · 120) / 1200 = 86.7 EUR/MWh", fontsize=11, color=st.TEXT)
    y = bullets(fig, 0.52, 0.76, [
        "Plant B runs as cheaply as the block;\nplant A is priced a bit too high",
        "The spread inside a node is lost:\nflatter supply curve, fewer steps",
        "CO2 is added with the averaged efficiency",
        "Identical costs only where every plant in a block\nlacked an efficiency (e.g. lignite 119.41 EUR/MWh)",
    ], size=12, gap=0.022, head="Consequences")
    bullets(fig, 0.52, y - 0.04, [
        "clustering: exclude_carriers: [lignite, coal, CCGT]\n→ one generator per plant, own cost",
        "clustering: consider_efficiency_classes: true\n→ up to 3 efficiency classes per node and technology",
        "Workflow change, a few minutes to rebuild;\ncheck with snakemake -n first",
    ], size=11.5, gap=0.022, head="Settings to keep the spread")
    return fig


def s08_summary():
    fig = slide("What we found and where to act",
                "Reasons that hold for any week of 2025, not tuned to the training series")
    rows = [
        ("Price too flat, no negative prices", "No must-run, no start-up costs, renewables at ≈ 0 cost, thermal always available",
         "calibrate(): p_min_pu for must-run, negative bids for subsidised RES, outages via p_max_pu"),
        ("Merit order in few big steps", "Plants aggregated per node and technology at a mean cost",
         "config: clustering: exclude_carriers or consider_efficiency_classes"),
        ("Lignite more expensive than coal", "Default lignite fuel price ≈ coal price, higher CO2",
         "costs: lignite fuel price; or marginal_cost in calibrate()"),
        ("Fuel costs constant all year", "Cost data for one year, gas 42.9 EUR/MWh thermal",
         "conventional: dynamic_fuel_price: true, or prices known before the auction"),
        ("Wind too high (offshore ×1.5, onshore peaky)", "Offshore placement, low-wind turbine, flat wake factor",
         "calibrate(): p_max_pu and p_nom (fast); renewable: settings (≈15 min)"),
    ]
    x = [0.05, 0.31, 0.62]
    y = 0.78
    for xi, t in zip(x, ["Finding", "Cause in the model", "Where to change it"]):
        fig.text(xi, y, t, fontsize=12.5, fontweight="bold", color=st.TEXT, va="top")
    fig.add_artist(plt.Line2D([0.05, 0.95], [y - 0.045, y - 0.045], color=st.TEXT, lw=0.8, transform=fig.transFigure))
    y -= 0.07
    import textwrap
    for r in rows:
        wrapped = [textwrap.fill(t, w) for t, w in zip(r, [30, 38, 44])]
        nl = max(t.count("\n") for t in wrapped) + 1
        for xi, t in zip(x, wrapped):
            fig.text(xi, y, t, fontsize=11, color=st.TEXT, va="top", linespacing=1.35)
        y -= 0.035 * nl + 0.04
        fig.add_artist(plt.Line2D([0.05, 0.95], [y + 0.02, y + 0.02], color=st.GRID, lw=0.6, transform=fig.transFigure))
    return fig


if __name__ == "__main__":
    st.use()
    plt.rcParams["figure.constrained_layout.use"] = False
    n = pypsa.Network(NETWORK)
    p = plant_costs()
    figs = {
        "01_inputs": s01_overview(),
        "02_weeks": s02_weeks(),
        "03_constraints": s03_constraints(),
        "04_thermal_fleet": s04_fleet(n),
        "05_merit_order": s05_merit(n),
        "06_aggregation": s06_aggregation(p),
        "07_weighted_mean": s07_example(p),
        "08_summary": s08_summary(),
    }
    with PdfPages(OUT / "findings.pdf") as pdf:
        for name, fig in figs.items():
            fig.savefig(OUT / f"{name}.png", dpi=300)
            pdf.savefig(fig)
            plt.close(fig)
    print("written:", ", ".join(figs))
