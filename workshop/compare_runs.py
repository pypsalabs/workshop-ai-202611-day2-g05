# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
What changed in a named run, and what it did to the results.

    pixi run python workshop/compare_runs.py workshop/reports/<run> [--against workshop/reports/<other run>]

Compares the run with the run before it (or the one given with --against) and with the
original baseline (`*_original`). Writes into the run folder:

- CHANGES.md: model commits since the compared run, open changes, score table with deltas,
- changes.png: one 16:9 slide with the changes, hourly price and daily curtailment of both
  weeks (observed, compared run, this run) and the score changes.

Called by workshop/run_backcast.sh after every run.
"""

import argparse
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "workshop/plotstyle").is_dir())
sys.path.insert(0, str(ROOT / "workshop/plotstyle"))
import studystyle as st  # noqa: E402

REPORTS = ROOT / "workshop/reports"
MODEL_PATHS = ["workshop/calibration.py", "config", "rules", "scripts", "data/custom_extra_functionality.py"]
# evaluation and data-fetch scripts: they change the report, not the model
NOT_MODEL = [":(exclude)scripts/backcast/report*.py", ":(exclude)scripts/backcast/fetch_*.py"]
WEEK_NAMES = {"2025-01-06": "January", "2025-06-23": "June"}
SCORES = [  # column, name, unit, lower is better
    ("price_mae", "Price MAE", "EUR/MWh", True),
    ("price_bias", "Price bias", "EUR/MWh", None),
    ("price_correlation", "Price correlation", "", False),
    ("curtailment_daily_mae_gwh", "Curtailment MAE", "GWh/day", True),
    ("curtailment_model_gwh", "Curtailment, model", "GWh", None),
    ("curtailment_daily_correlation", "Curtailment correlation", "", False),
]
W, H = 13.333, 7.5
# optional, in the run folder: trade capacity before/after (workshop/trade_capacity_table.py)
TRADE_TABLE = "trade_capacity.csv"
# optional, in the run folder: unit commitment parameters (workshop/unit_commitment_table.py)
UC_TABLE = "unit_commitment.csv"
# optional, in the run folder: what changed, one item per line, written by hand. Replaces the
# list of commits, e.g. when a run switches changes off and the commits would mislead.
CHANGE_TEXT = "change.txt"
UC_NAMES = {"nuclear": "Nuclear", "lignite": "Lignite", "coal": "Hard coal", "CCGT": "CCGT", "OCGT": "OCGT",
            "oil": "Oil"}


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


class Run:
    def __init__(self, path):
        self.path = Path(path)
        self.metrics = pd.read_csv(self.path / "metrics_summary.csv", dtype={"week": str}).set_index("week")
        self.label = str(self.metrics["run"].iloc[0])
        self.weeks = list(self.metrics.index)
        info = (self.path / "RUN.md").read_text() if (self.path / "RUN.md").exists() else ""
        m = re.search(r"^- Commit: (\w+)", info, re.M)
        self.commit = m.group(1) if m else None
        self.dirty = (self.path / "model.diff").exists()

    def trade_capacity(self):
        path = self.path / TRADE_TABLE
        return pd.read_csv(path, dtype={"week": str}) if path.exists() else None

    def unit_commitment(self):
        path = self.path / UC_TABLE
        return pd.read_csv(path, dtype={"week": str}) if path.exists() else None

    def change_text(self):
        path = self.path / CHANGE_TEXT
        if not path.exists():
            return None
        return [line.strip().lstrip("-• ").strip() for line in path.read_text().splitlines() if line.strip()]

    def predictions(self, week):
        p = pd.read_csv(self.path / week / "predictions.csv", parse_dates=["time_local"])
        return p.set_index("time_local")


def find_runs(run_dir, against):
    runs = sorted(p for p in REPORTS.iterdir() if (p / "metrics_summary.csv").exists())
    run_dir = Path(run_dir).resolve()
    earlier = [p for p in runs if p.name < run_dir.name]
    original = next((p for p in runs if p.name.endswith("_original")), None)
    prev = Path(against).resolve() if against else (earlier[-1] if earlier else None)
    return Run(run_dir), Run(prev) if prev else None, Run(original) if original and original != run_dir else None


def changes(cur, prev):
    """Model commits between the compared run and this run, oldest first."""
    if not (cur.commit and prev and prev.commit):
        return []
    log = git("log", "--reverse", "--format=%h %s", f"{prev.commit}..{cur.commit}", "--", *MODEL_PATHS, *NOT_MODEL)
    return [line.split(" ", 1) for line in log.splitlines() if line]


def fmt(v, col):
    return f"{v:.2f}" if "correlation" in col else f"{v:.1f}"


def delta(new, old, col, better_low):
    d = new - old
    s = f"{d:+.2f}" if "correlation" in col else f"{d:+.1f}"
    if better_low is None or float(s) == 0:  # no mark for changes that vanish in rounding
        return s
    return s + (" ✓" if (d < 0) == better_low else " ✗")


def write_markdown(cur, prev, orig, commits):
    out = [f"# Changes in run: {cur.label}", ""]
    if prev:
        out += [f"Compared with the previous run **{prev.label}** (`{prev.path.name}`)"
                + (f" and the original baseline (`{orig.path.name}`)." if orig else ".")]
    out += ["", "## What changed in the model", ""]
    text = cur.change_text()
    if text:
        out += [f"- {t}" for t in text] + ["", "Model commits since the compared run:"]
    if commits:
        out += [f"- `{h}` {s}" for h, s in commits]
        if prev and prev.commit and cur.commit:
            stat = git("diff", "--stat", f"{prev.commit}..{cur.commit}", "--", *MODEL_PATHS, *NOT_MODEL)
            out += ["", "```", stat, "```"]
    else:
        out += ["- No committed model change since the compared run."]
    if cur.dirty:
        out += ["- Plus uncommitted changes, see `model.diff`."]
    if prev and prev.dirty:
        out += ["- Note: the compared run had uncommitted changes itself (its `model.diff`)."]

    trade = cur.trade_capacity()
    if trade is not None:
        weeks = list(dict.fromkeys(trade.week))
        out += ["", "## Cross-border trade capacity of the market run, MW", "",
                "Before: lines at s_nom x s_max_pu plus DC links. After: published trade limits "
                "(JAO maxBex / NTC), mean over the scored days of the week. "
                "Export = from the first zone to the second.", ""]
        cols = ["Border", "Export before"] + [f"Export {WEEK_NAMES.get(w, w)}" for w in weeks] \
            + ["Import before"] + [f"Import {WEEK_NAMES.get(w, w)}" for w in weeks] + ["Source"]
        out += ["| " + " | ".join(cols) + " |", "|:--|" + "--:|" * (len(cols) - 2) + ":--|"]
        first = trade[trade.week == weeks[0]].set_index("border")
        for border, r in first.iterrows():
            per = {w: trade[(trade.week == w) & (trade.border == border)].iloc[0] for w in weeks}
            row = [border, f"{r.before_export:,.0f}"] + [f"{per[w].after_export:,.0f}" for w in weeks] \
                + [f"{r.before_import:,.0f}"] + [f"{per[w].after_import:,.0f}" for w in weeks] + [r.source]
            out.append("| " + " | ".join(row) + " |")

    out += ["", "## Change in results", "", "✓ better, ✗ worse. Bias closer to zero is better.", ""]
    cols = ["Score", "Week"]
    if orig:
        cols.append("Original")
    if prev:
        cols.append("Previous")
    cols += ["This run"] + (["Δ previous"] if prev else []) + (["Δ original"] if orig else [])
    out += ["| " + " | ".join(cols) + " |", "|" + "|".join([":--", ":--"] + ["--:"] * (len(cols) - 2)) + "|"]
    for col, name, unit, low in SCORES:
        for w in cur.weeks:
            v = cur.metrics.at[w, col]
            row = [f"{name}" + (f" ({unit})" if unit else ""), WEEK_NAMES.get(w, w)]
            if orig:
                row.append(fmt(orig.metrics.at[w, col], col))
            if prev:
                row.append(fmt(prev.metrics.at[w, col], col))
            row.append(f"**{fmt(v, col)}**")
            if col == "price_bias":  # better = closer to zero
                for r in [x for x in (prev, orig) if x]:
                    o = r.metrics.at[w, col]
                    d = f"{v - o:+.1f}"
                    row.append(d + ("" if round(abs(v), 1) == round(abs(o), 1) else (" ✓" if abs(v) < abs(o) else " ✗")))
            else:
                row += [delta(v, r.metrics.at[w, col], col, low) for r in (prev, orig) if r]
            out.append("| " + " | ".join(row) + " |")
    out += ["", "## Summary", "", "_To be written after looking at the figures._", ""]
    (cur.path / "CHANGES.md").write_text("\n".join(out))


def draw_trade_table(fig, trade, y):
    """German borders, GW: before and after per week, export and import. Returns the y below it."""
    weeks = list(dict.fromkeys(trade.week))
    de = trade[(trade["from"] == "DE") & (trade.source != "maxNetPos")]
    np_limit = trade[(trade["from"] == "DE") & (trade.source == "maxNetPos")].set_index("week")
    fig.text(0.05, y, "Trade capacity of DE-LU, GW (market run)", fontsize=13.5, fontweight="bold",
             color=st.TEXT, va="top")
    y -= 0.04
    # columns: border | export before, after per week | import before, after per week
    step = 0.036
    x_exp = [0.135 + k * step for k in range(1 + len(weeks))]
    x_imp = [x_exp[-1] + 0.06 + k * step for k in range(1 + len(weeks))]
    heads = ["before"] + [WEEK_NAMES.get(w, w)[:3] for w in weeks]
    for xs, title in ((x_exp, "Export"), (x_imp, "Import")):
        fig.text(xs[-1], y, title, fontsize=9.5, fontweight="bold", color=st.TEXT, va="top", ha="right")
        for x, h in zip(xs, heads):
            fig.text(x, y - 0.024, h, fontsize=8.5, color=st.LABEL, va="top", ha="right")
    y -= 0.05
    fig.add_artist(plt.Line2D([0.05, x_imp[-1]], [y + 0.004, y + 0.004], color=st.TEXT, lw=0.6))
    nodata = False
    for border in dict.fromkeys(de.border):
        rows = {w: de[(de.week == w) & (de.border == border)].iloc[0] for w in weeks}
        r0 = rows[weeks[0]]
        mark = "*" if r0.source.startswith("no data") else ""
        nodata |= bool(mark)
        fig.text(0.05, y, f"{r0.to}{mark}", fontsize=9.5, color=st.TEXT, va="top")
        for xs, col in ((x_exp, "export"), (x_imp, "import")):
            vals = [r0[f"before_{col}"]] + [rows[w][f"after_{col}"] for w in weeks]
            for k, (x, v) in enumerate(zip(xs, vals)):
                fig.text(x, y, f"{v / 1e3:.1f}", fontsize=9.5, va="top", ha="right",
                         color=st.TICK if k == 0 else st.TEXT, fontweight="normal" if k == 0 else "bold")
        y -= 0.021
    sums = de[~de.source.str.startswith("no data")].groupby("week")[["before_export", "after_export",
                                                         "before_import", "after_import"]].sum()
    fig.add_artist(plt.Line2D([0.05, x_imp[-1]], [y + 0.002, y + 0.002], color=st.GRID, lw=0.6))
    y -= 0.004
    fig.text(0.05, y, "sum*" if nodata else "sum", fontsize=9.5, color=st.TEXT, va="top")
    for xs, col in ((x_exp, "export"), (x_imp, "import")):
        vals = [sums[f"before_{col}"].iloc[0]] + [sums.at[w, f"after_{col}"] for w in weeks]
        for k, (x, v) in enumerate(zip(xs, vals)):
            fig.text(x, y, f"{v / 1e3:.1f}", fontsize=9.5, va="top", ha="right",
                     color=st.TICK if k == 0 else st.TEXT, fontweight="normal" if k == 0 else "bold")
    if not np_limit.empty:  # limit on the sum of the Core borders
        y -= 0.021
        fig.text(0.05, y, "Core NP", fontsize=9.5, color=st.TEXT, va="top")
        for xs, col in ((x_exp, "export"), (x_imp, "import")):
            vals = [np_limit[f"before_{col}"].iloc[0]] + [np_limit.at[w, f"after_{col}"] for w in weeks]
            for k, (x, v) in enumerate(zip(xs, vals)):
                fig.text(x, y, f"{v / 1e3:.1f}", fontsize=9.5, va="top", ha="right",
                         color=st.TICK if k == 0 else st.TEXT, fontweight="normal" if k == 0 else "bold")
    y -= 0.027
    note = "before: lines × s_max_pu + DC links; after: published limits, weekly mean"
    if not np_limit.empty:
        note = ("before: lines × s_max_pu + DC links; after: model limits, weekly mean\n"
                "Core NP: limit on the German Core net position (maxNetPos)")
    if nodata and not np_limit.empty:
        note += "; * no data, lines kept"
    elif nodata:
        note += "\n* no published data, lines kept; sum without these borders"
    fig.text(0.05, y, note, fontsize=8, color=st.FAINT, va="top", linespacing=1.3)
    return y - 0.022 * (note.count("\n") + 1)


def draw_uc_table(fig, uc, y):
    """Unit commitment parameters per technology (German blocks), cycle cost per week. Returns the y below it."""
    weeks = list(dict.fromkeys(uc.week))
    fig.text(0.05, y, "Unit commitment of thermal blocks (both runs)", fontsize=13.5, fontweight="bold",
             color=st.TEXT, va="top")
    y -= 0.04
    cols = [(0.05, "left", ""), (0.175, "right", "min load"), (0.225, "right", "up/down"), (0.27, "right", "ramp")]
    cols += [(0.30 + 0.045 * (k + 1), "right", WEEK_NAMES.get(w, w)[:3]) for k, w in enumerate(weeks)]
    fig.text(0.30 + 0.045 * len(weeks), y, "EUR/MW per cycle", fontsize=8.5, color=st.LABEL, va="top",
             ha="right")
    y -= 0.022
    for x, ha, head in cols:
        fig.text(x, y, head, fontsize=8.5, color=st.LABEL, va="top", ha=ha)
    y -= 0.025
    fig.add_artist(plt.Line2D([0.05, cols[-1][0]], [y + 0.004, y + 0.004], color=st.TEXT, lw=0.6))
    for carrier in dict.fromkeys(uc.carrier):
        rows = uc[uc.carrier == carrier].set_index("week")
        r = rows.iloc[0]
        name = UC_NAMES.get(carrier, carrier) + ("*" if r.scope != "DE" else "")
        updown = f"{r.min_up_h:.0f}/{r.min_down_h:.0f} h" if r.min_up_h or r.min_down_h else "–"
        ramp = f"{r.ramp_pu_per_h:.0%}/h" if pd.notna(r.ramp_pu_per_h) else "–"
        vals = [name, f"{r.min_load_pu:.0%}", updown, ramp] + [f"{rows.at[w, 'cycle_cost_eur_per_mw']:.0f}" for w in weeks]
        for (x, ha, _), v in zip(cols, vals):
            fig.text(x, y, v, fontsize=9.5, color=st.TEXT, va="top", ha=ha,
                     fontweight="bold" if x > 0.3 else "normal")
        y -= 0.0215
    y -= 0.008
    note = ("min load, start-up fuel and wear: Schill, Pahle, Gambardella 2016, DIW Discussion\n"
            "Paper 1540, Tab. 2; cycle = wear + fuel x (fuel + CO2 price of the model),\n"
            "half at start-up, half at shut-down. Linearised UC (Hua et al. 2017), LP.")
    if (uc.min_up_h == 0).all() and uc.ramp_pu_per_h.isna().all():
        note += "\nShort form: no min up/down times, no ramps, blocks >= 100 MW only (solve time)."
    else:
        note += "\nMin up time, ramps: PyPSA-Eur unit_commitment.csv (IRENA 2019, Agora 2017)."
    if (uc.scope != "DE").any():
        note += "\n* no German blocks; mean over the neighbours"
    fig.text(0.05, y, note, fontsize=7.5, color=st.FAINT, va="top", linespacing=1.3)
    return y - 0.0195 * (note.count("\n") + 1)


def draw_slide(cur, prev, orig, commits):
    st.use()
    fig = plt.figure(figsize=(W, H), layout="none")
    fig.text(0.05, 0.93, f"Run: {cur.label}", fontsize=22, fontweight="bold", color=st.TEXT, va="top")
    sub = f"compared with the previous run “{prev.label}”" if prev else "no earlier run to compare with"
    fig.text(0.05, 0.865, sub, fontsize=12.5, color=st.LABEL, va="top")
    fig.text(0.05, 0.02, f"PyPSA-Eur backcast of Germany 2025 · {cur.path.name}", fontsize=8.5, color=st.FAINT)

    # left column: what changed, score deltas
    y = 0.79
    fig.text(0.05, y, "What changed", fontsize=13.5, fontweight="bold", color=st.TEXT, va="top")
    y -= 0.045
    items = cur.change_text() or [s for _, s in commits] or ["No committed model change"]
    if cur.dirty:
        items.append("plus uncommitted changes (model.diff)")
    trade = cur.trade_capacity()
    uc = cur.unit_commitment()
    if trade is None and uc is not None:
        trade, draw_table = uc, draw_uc_table
    else:
        draw_table = draw_trade_table
    max_items = (3 if draw_table is draw_uc_table else 1) if trade is not None else 6
    size, width, step = (10, 56, 0.026) if trade is not None else (11, 44, 0.034)
    for text in items[:max_items]:
        lines = textwrap.wrap(text, width)[:3]
        fig.text(0.05, y, "•", fontsize=size, color=st.TEXT, va="top")
        fig.text(0.064, y, "\n".join(lines), fontsize=size, color=st.TEXT, va="top", linespacing=1.3)
        y -= step * len(lines) + 0.012
    if len(items) > max_items:
        fig.text(0.064, y, f"… and {len(items) - max_items} more (CHANGES.md)", fontsize=10, color=st.LABEL,
                 va="top")
        y -= 0.03

    if trade is not None:
        y = draw_table(fig, trade, y - 0.01)
        y -= 0.015
        fig.text(0.05, y, "Scores, previous → this run", fontsize=13.5, fontweight="bold", color=st.TEXT,
                 va="top")
        y -= 0.045
        for col, name, unit, low in [SCORES[0], SCORES[3]]:
            parts = []
            for w in cur.weeks:
                v = cur.metrics.at[w, col]
                o = prev.metrics.at[w, col] if prev else None
                parts.append(f"{WEEK_NAMES.get(w, w)[:3]} " + (f"{o:.1f} → {v:.1f} ({v - o:+.1f})" if prev else f"{v:.1f}"))
            fig.text(0.05, y, f"{name}, {unit}", fontsize=9.5, color=st.LABEL, va="top")
            fig.text(0.064, y - 0.024, "   ·   ".join(parts), fontsize=10, color=st.TEXT, va="top")
            y -= 0.053
    else:
        y = min(y - 0.03, 0.40)
        fig.text(0.05, y, "Scores, previous → this run", fontsize=13.5, fontweight="bold", color=st.TEXT,
                 va="top")
        y -= 0.05
    for col, name, unit, low in [] if trade is not None else [SCORES[0], SCORES[3]]:
        fig.text(0.05, y, f"{name}, {unit}", fontsize=11, color=st.LABEL, va="top")
        y -= 0.035
        for w in cur.weeks:
            v = cur.metrics.at[w, col]
            s = f"{WEEK_NAMES.get(w, w)}:  "
            if prev:
                o = prev.metrics.at[w, col]
                s += f"{o:.1f} → {v:.1f}  ({v - o:+.1f})"
            else:
                s += f"{v:.1f}"
            if orig:
                s += f"   original {orig.metrics.at[w, col]:.1f}"
            fig.text(0.064, y, s, fontsize=11, color=st.TEXT, va="top")
            y -= 0.033
        y -= 0.015

    # right: price and curtailment per week
    left, right, top, bottom = 0.42, 0.97, 0.80, 0.09
    n = len(cur.weeks)
    gap_x, gap_y = 0.07, 0.11
    pw = (right - left - gap_x) * 0.55
    cw = (right - left - gap_x) - pw
    ph = (top - bottom - gap_y * (n - 1)) / n
    for i, w in enumerate(cur.weeks):
        yb = top - (i + 1) * ph - i * gap_y
        c = cur.predictions(w)
        p = prev.predictions(w) if prev else None
        name = WEEK_NAMES.get(w, w)

        ax = fig.add_axes([left, yb, pw, ph])
        ax.plot(c.index, c["price_observed"], color=st.TEXT, lw=1.0, label="observed")
        if p is not None:
            ax.plot(p.index, p["price_model"], color=st.NEUTRAL, lw=1.2, label="previous run")
        ax.plot(c.index, c["price_model"], color="#0072B2", lw=1.2, label="this run")
        ax.set_title(f"Price DE-LU, {name} 2025, EUR/MWh", loc="left", fontsize=11)
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%a %d"))
        ax.tick_params(labelsize=8)
        if i == 0:
            st.legend_squares(ax, [(st.TEXT, "observed"), (st.NEUTRAL, prev.label if prev else "previous"),
                                   ("#0072B2", "this run")], loc="lower left", bbox_to_anchor=(0, 1.13),
                              ncol=3, fontsize=8.5)

        ax = fig.add_axes([left + pw + gap_x, yb, cw, ph])
        day = lambda df, col: df[col].groupby(df.index.date).sum() / 1e3  # noqa: E731  MWh -> GWh
        obs = day(c, "curtailment_observed")
        x = range(len(obs))
        series = [(obs, st.TEXT)]
        if p is not None:
            series.append((day(p, "curtailment_model"), st.NEUTRAL))
        series.append((day(c, "curtailment_model"), "#0072B2"))
        bw = 0.8 / len(series)
        for k, (s, colr) in enumerate(series):
            ax.bar([xi + (k - (len(series) - 1) / 2) * bw for xi in x], s.values, width=bw, color=colr,
                   linewidth=0, zorder=2)
        ax.set_xticks(list(x), [pd.Timestamp(d).strftime("%a") for d in obs.index])
        ax.set_title(f"Curtailment, {name}, GWh/day", loc="left", fontsize=11)
        ax.tick_params(labelsize=8)

    fig.savefig(cur.path / "changes.png", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder, workshop/reports/<run>")
    ap.add_argument("--against", help="run folder to compare with (default: the run before)")
    a = ap.parse_args()
    cur, prev, orig = find_runs(a.run, a.against)
    if orig and prev and orig.path == prev.path:
        orig = None  # the previous run is the original: one column is enough
    commits = changes(cur, prev)
    write_markdown(cur, prev, orig, commits)
    draw_slide(cur, prev, orig, commits)
    print(f"Wrote {cur.path / 'CHANGES.md'} and {cur.path / 'changes.png'}")


if __name__ == "__main__":
    main()
