# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Interactive comparison of all archived runs: workshop/reports/index.html.

Reads the CSV files that scripts/backcast/report.py writes into every run folder
(workshop/reports/<date>_<HHMM>_<name>/) and draws them with plotly in one page. At the top of the
page every run (and the observed data) can be switched on and off, and the week chosen; all charts
follow that selection.

    pixi run python workshop/report_html.py            # writes workshop/reports/index.html

run_backcast.sh calls it after every run. Plotly.js and the font come from a CDN, so the page needs
an internet connection in the browser.
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "workshop/reports"
TZ = "Europe/Berlin"

OBSERVED = "#222222"
# Baseline in neutral grey (plot style rule 4), the other runs in Okabe-Ito order.
RUN_COLORS = ["#0072B2", "#D55E00", "#009E73", "#E69F00", "#CC79A7", "#56B4E9", "#7E6BB0", "#8c564b",
              "#1B3F73", "#b8a200"]
BASELINE = "#a8a8a8"
NEIGHBOURS = ["AT", "BE", "CH", "CZ", "DK", "FR", "NL", "PL", "NO, SE"]


def local(s):
    return pd.to_datetime(s).dt.tz_localize("UTC").dt.tz_convert(TZ).dt.strftime("%Y-%m-%d %H:%M")


def rnd(a, n=2):
    a = np.asarray(a, dtype=float)
    return [None if not np.isfinite(v) else round(float(v), n) for v in a]


def by_week(df):
    return {w: g.drop(columns="week").reset_index(drop=True) for w, g in df.groupby("week")}


def read(run, name):
    fn = run / name
    return pd.read_csv(fn, dtype={"week": str}) if fn.exists() else None


def exchange_columns(df, prefix):
    cols = {c[len(prefix):]: df[c] for c in df.columns if c.startswith(prefix)}
    out = {c: cols[c] for c in NEIGHBOURS[:-1] if c in cols}
    if prefix == "observed_" and "NO, SE" in cols:
        out["NO, SE"] = cols["NO, SE"]
    else:
        out["NO, SE"] = sum((cols[c] for c in ["NO", "SE"] if c in cols), pd.Series(0.0, index=df.index))
    for c in NEIGHBOURS:
        out.setdefault(c, pd.Series(0.0, index=df.index))
    return pd.DataFrame(out)[NEIGHBOURS]


def change_text(run):
    """First paragraph of the summary in CHANGES.md: what changed in the model in this run."""
    fn = run / "CHANGES.md"
    if not fn.exists():
        return "Ausgangsmodell (keine Änderung)" if run.name.endswith("_original") else ""
    m = re.search(r"^## Summary\s*\n+(.+?)(?:\n\s*\n|\Z)", fn.read_text(), re.S | re.M)
    return " ".join(m[1].split()) if m else ""


def run_data(run):
    """Model series of one run per week, and the observed series it was drawn against."""
    metrics = read(run, "metrics_summary.csv")
    head = (run / "RUN.md").read_text() if (run / "RUN.md").exists() else ""
    commit = re.search(r"- Commit: (.*)", head)
    who = re.search(r"- Von: (.*)", head)
    out = {"id": run.name, "label": metrics["run"].iloc[0], "commit": commit[1] if commit else "",
           "who": who[1] if who else "", "change": change_text(run), "weeks": {}}
    obs = {}
    tabs = {k: read(run, f"{k}.csv") for k in
            ["market_price", "grid_curtailment_hourly", "market_generation", "market_exchange",
             "market_merit_order", "grid_line_loading"]}
    if tabs["market_price"] is None:
        return None, None
    tabs = {k: by_week(v) if v is not None else {} for k, v in tabs.items()}
    for _, m in metrics.iterrows():
        w = m["week"]
        d, o = {"metrics": {k: (None if pd.isna(v) else v) for k, v in m.drop(["run", "week"]).items()}}, {}

        p = tabs["market_price"][w]
        o["time"] = local(p.time_utc).tolist()
        d["price"] = rnd(p.price_model)
        if "price_observed" in p:
            o["price"] = rnd(p.price_observed)
            diff = p.price_model - p.price_observed
            n = int(diff.notna().sum())
            d["price_stats"] = {"mean": p.price_model.mean(), "bias": diff.mean(), "std": diff.std(),
                                "mae": diff.abs().sum() / n, "hours": n}
            o["price_mean"] = p.price_observed.mean()
        else:
            d["price_stats"] = {"mean": p.price_model.mean()}

        c = tabs["grid_curtailment_hourly"].get(w)
        if c is not None:
            techs = [k for k in c.columns if k.startswith("model_") and k != "model_total"]
            d["curt"] = rnd(c.model_total)
            d["curt_tech"] = {k[6:]: rnd(c[k]) for k in techs}
            if "observed_total" in c:
                o["curt"] = rnd(c.observed_total)

        g = tabs["market_generation"].get(w)
        if g is not None:
            d["gen"] = {k[6:]: rnd(g[k], 1) for k in g.columns if k.startswith("model_")}
            o["gen"] = {k[9:]: rnd(g[k], 1) for k in g.columns if k.startswith("observed_")}

        e = tabs["market_exchange"].get(w)
        if e is not None:
            d["exch"] = {k: rnd(v, 1) for k, v in exchange_columns(e, "model_").items()}
            if any(k.startswith("observed_") for k in e.columns):
                o["exch"] = {k: rnd(v, 1) for k, v in exchange_columns(e, "observed_").items()}

        mo = tabs["market_merit_order"].get(w)
        if mo is not None:
            mo = mo.sort_values("cum_gw_end")
            start = np.r_[0.0, mo.cum_gw_end.values[:-1]]
            d["merit"] = {"x": rnd(np.r_[start, mo.cum_gw_end.values[-1]], 3),
                          "y": rnd(np.r_[mo.marginal_cost.values, mo.marginal_cost.values[-1]], 2),
                          "group": mo.group.tolist() + [mo.group.iloc[-1]]}
            grp = mo.assign(w=mo.marginal_cost * mo.available_mw).groupby("group")[["available_mw", "p_nom_mw", "w"]].sum()
            grp = grp[grp.available_mw > 1]
            d["merit_groups"] = {g: {"mc": r.w / r.available_mw, "avail": r.available_mw / 1e3,
                                     "pnom": r.p_nom_mw / 1e3} for g, r in grp.iterrows()}

        ll = tabs["grid_line_loading"].get(w)
        if ll is not None:
            d["lines"] = {f"{r['name']} ({r.bus0} – {r.bus1})": [round(r.share_hours_at_limit, 3),
                                                                   round(r.mean_loading, 3)]
                          for _, r in ll.iterrows()}
        out["weeks"][w] = d
        obs[w] = o
    return out, obs


def build():
    runs, observed = [], {}
    folders = sorted(d for d in REPORTS.iterdir() if d.is_dir() and (d / "metrics_summary.csv").exists())
    for folder in folders:
        r, o = run_data(folder)
        if r is None:
            continue
        runs.append(r)
        for w, v in o.items():
            observed.setdefault(w, {})
            for k, s in v.items():
                observed[w].setdefault(k, s)  # identical in every run; keep the first
    i = 0
    for r in runs:
        if r["id"].endswith("_original"):
            r["color"] = BASELINE
        else:
            r["color"] = RUN_COLORS[i % len(RUN_COLORS)]
            i += 1
    weeks = sorted({w for r in runs for w in r["weeks"]})
    data = {"runs": runs, "observed": observed, "weeks": weeks, "observedColor": OBSERVED,
            "neighbours": NEIGHBOURS}
    html = TEMPLATE.replace("/*DATA*/", json.dumps(data, separators=(",", ":"), default=float)
                            .replace("NaN", "null"))
    (REPORTS / "index.html").write_text(html)
    print(f"Wrote {REPORTS / 'index.html'} with {len(runs)} runs.")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<title>Backcast 2025 – Vergleich der Modellläufe</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@400;600;700&display=swap" rel="stylesheet">
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  :root { --ink:#222222; --label:#444444; --tick:#666666; --grid:#dcdcdc; --faint:#aaaaaa; }
  body { font-family:"Libre Franklin","DejaVu Sans","Helvetica Neue",Arial,sans-serif; color:var(--ink);
         margin:0; background:#fff; }
  header { position:sticky; top:0; z-index:10; background:#fff; border-bottom:1px solid var(--grid);
           padding:10px 24px 8px; }
  h1 { font-size:18px; font-weight:700; margin:0 0 6px; }
  h2 { font-size:15px; font-weight:700; margin:28px 0 2px; }
  .note { font-size:12px; color:var(--tick); margin:0 0 6px; max-width:1100px; }
  main { padding:4px 24px 40px; }
  .ctl { display:flex; flex-wrap:wrap; gap:6px 18px; align-items:center; font-size:13px; }
  .ctl label { display:flex; align-items:center; gap:5px; cursor:pointer; white-space:nowrap; }
  .sw { width:11px; height:11px; display:inline-block; }
  .grp { font-weight:600; color:var(--label); margin-right:2px; }
  .row { display:flex; flex-wrap:wrap; gap:8px 28px; }
  .chart { min-width:420px; }
  .wide { flex:3 1 760px; } .narrow { flex:1 1 380px; }
  select, button { font-family:inherit; font-size:12px; }
  button { background:none; border:1px solid var(--grid); padding:1px 6px; cursor:pointer; color:var(--label); }
  table { border-collapse:collapse; font-size:12.5px; margin-top:6px; }
  th, td { padding:3px 10px; text-align:right; border-bottom:1px solid #eeeeee; white-space:nowrap; }
  th { color:var(--label); font-weight:600; border-bottom:1px solid var(--ink); }
  td:first-child, th:first-child { text-align:left; }
  td.best { font-weight:700; }
  .mgtab { flex:1 1 380px; align-self:center; }
  td.slack { color:#D55E00; font-weight:600; text-align:left; }
  .commit { color:var(--tick); font-size:11.5px; text-align:left; white-space:normal; max-width:420px; }
</style></head><body>
<header>
  <h1>Backcast Deutschland 2025 – Vergleich der Modellläufe</h1>
  <div class="ctl" id="weeks"><span class="grp">Woche</span></div>
  <div class="ctl" id="runs" style="margin-top:5px"><span class="grp">Läufe</span></div>
</header>
<main>
<h2>Kennzahlen</h2>
<p class="note">Wie in scripts/backcast/compute_metrics.py. Std.-Abw.: Standardabweichung der stündlichen Differenz
Modell − beobachtet. MAE: Summe der absoluten stündlichen Differenzen geteilt durch die Anzahl der Stunden. Mitteldiff.: Wochenmittel
Modell minus Wochenmittel beobachtet. Hilfsvariablen: ob der Lastabwurf (4000 EUR/MWh, die einzige Schlupfvariable
in solve_week.py) im Markt- oder Netzlauf gebraucht wurde; „nein“ heißt, die Woche ist ohne ihn lösbar.
Änderung im Modell: erster Satz der Zusammenfassung in CHANGES.md des Laufs, ganzer Absatz beim Überfahren.
Fett: bester der gewählten Läufe.</p>
<div id="scores"></div>

<h2>Day-ahead-Preis DE-LU (Marktlauf)</h2>
<div class="row"><div id="price" class="chart wide"></div><div id="price_mean" class="chart narrow"></div></div>
<div class="row"><div id="price_diff" class="chart wide"></div><div id="price_err" class="chart narrow"></div></div>

<h2>Abregelung von Wind und Solar durch das Netz (Netzlauf minus Marktlauf)</h2>
<p class="note">Beobachtet: Redispatch-Maßnahmen der vier ÜNB (netztransparenz.de), über ihre Dauer verteilt; ohne
Aufteilung nach Technologie.</p>
<div class="row"><div id="curt" class="chart wide"></div><div id="curt_tech" class="chart narrow"></div></div>
<div class="row"><div id="curt_daily" class="chart wide"></div></div>

<h2>Erzeugung in Deutschland nach Technologie (Marktlauf)</h2>
<p class="note">Beobachtet: Energy-Charts public_power, öffentliche Nettoerzeugung (ohne Industrie-Eigenerzeugung).
Last im Modell ist die Gesamtlast (ENTSO-E).</p>
<div class="row"><div id="gen_week" class="chart wide"></div></div>
<div class="ctl">Technologie: <select id="gen_sel"></select></div>
<div class="row"><div id="gen_hour" class="chart wide"></div></div>

<h2>Austausch DE-LU mit den Nachbarn (Marktlauf, Export positiv)</h2>
<p class="note">Beobachtet: Energy-Charts cbet, kommerzieller Handel (ENTSO-E). LU liegt in der Preiszone des Modells;
NO und SE zusammengefasst.</p>
<div class="row"><div id="exch_week" class="chart wide"></div></div>
<div class="ctl">Nachbar: <select id="exch_sel"></select></div>
<div class="row"><div id="exch_hour" class="chart wide"></div></div>

<h2>Merit Order Deutschland (Marktlauf, mittlere Verfügbarkeit der Woche)</h2>
<p class="note">Eine beobachtete Angebotskurve ist nicht frei verfügbar (die aggregierten Gebotskurven der EPEX Spot
sind kostenpflichtig). Gestrichelt: mittlere Last der Woche.</p>
<div class="row"><div id="merit" class="chart wide"></div></div>
<p class="note">Angebotskurve je gewähltem Lauf nach Technologie, wie im PNG des Laufs: verfügbare Leistung bei mittlerer
Verfügbarkeit der Woche, Grenzkosten. Gestrichelt: minimale, mittlere und maximale Last im Modell; Linie: mittlerer
Preis des Laufs, gepunktet: mittlerer beobachteter Preis. Tabelle rechts: je Kategorie mittlere Grenzkosten
(gewichtet mit der verfügbaren Leistung), verfügbare Leistung (installierte Leistung × mittleres p_max_pu der Woche),
installierte Leistung und deren Verhältnis. Speicher, Pumpspeicher und Importe sind nicht in der Kurve.</p>
<div id="merit_runs"></div>
<p class="note">Empirische Merit Order: stündlicher Day-Ahead-Preis über der Residuallast in Deutschland (Last − Wind −
Solar), beobachtet (Energy-Charts / SMARD) und je Lauf (Marktlauf, Erzeugung nach Abregelung). Importe, Exporte und
Speicher verschieben die Punkte gegenüber einer reinen Angebotskurve.</p>
<div class="row"><div id="merit_emp" class="chart wide"></div></div>

<h2>Leitungsauslastung (Netzlauf)</h2>
<p class="note">Anteil der Stunden an der nutzbaren Grenze (s_nom × s_max_pu), die 15 Leitungen mit dem höchsten Wert
unter den gewählten Läufen. Keine beobachtete Entsprechung.</p>
<div class="row"><div id="lines" class="chart wide"></div></div>
</main>
<script>
const D = /*DATA*/;
const FONT = '"Libre Franklin","DejaVu Sans","Helvetica Neue",Arial,sans-serif';
const GROUPS = {"Nuclear":"#CC79A7","Lignite":"#6e6e6e","Coal":"#222222","Gas":"#9e9e9e","Oil":"#E69F00",
  "Biomass":"#009E73","Hydro":"#0072B2","Offshore wind":"#1B3F73","Onshore wind":"#56B4E9","Solar":"#F0E442",
  "Storage":"#7E6BB0","Other":"#d4d4d4","Load shedding":"#D55E00","load":"#222222"};
const MONTHS = {"01":"Januar","06":"Juni","09":"September"};
let week = D.weeks[0];
const on = {obs:true}; D.runs.forEach(r => on[r.id] = true);

function weekName(w){ const [y,m,d] = w.split("-"); return `${+d}. ${MONTHS[m]||m} ${y}`; }
function layout(title, extra={}) {
  return Object.assign({
    template:"simple_white", font:{family:FONT, color:"#222222", size:12},
    title:{text:`<b>${title}</b>`, x:0, xanchor:"left", font:{size:13.5}},
    margin:{l:56, r:16, t:40, b:40}, height:340, showlegend:false, hovermode:"x unified",
    paper_bgcolor:"#fff", plot_bgcolor:"#fff",
    xaxis:{showline:true, linecolor:"#222222", linewidth:0.9, ticks:"", tickfont:{color:"#444444"}, showgrid:false},
    yaxis:{showgrid:true, gridcolor:"#dcdcdc", gridwidth:0.6, showline:false, ticks:"", zeroline:true,
           zerolinecolor:"#222222", zerolinewidth:0.6, tickfont:{color:"#666666"}},
    hoverlabel:{font:{family:FONT}}
  }, extra);
}
const CFG = {displaylogo:false, responsive:true, modeBarButtonsToRemove:["lasso2d","select2d"]};
const runs = () => D.runs.filter(r => on[r.id] && r.weeks[week]);
const O = () => D.observed[week] || {};
const fmt = (v, n=1) => v === null || v === undefined || Number.isNaN(v) ? "–" : (+v).toLocaleString("de-DE",{minimumFractionDigits:n, maximumFractionDigits:n});
function sum(a){ return a.reduce((s,v) => s + (v||0), 0); }
function line(x, y, name, color, width=1.5, dash="solid") {
  return {x, y, name, type:"scatter", mode:"lines", line:{color, width, dash, shape:"hv"},
          hovertemplate:`${name}: %{y:,.1f}<extra></extra>`};
}
function bar(x, y, name, color, extra={}) {
  return Object.assign({x, y, name, type:"bar", marker:{color, line:{width:0}},
    hovertemplate:`${name}: %{y:,.1f}<extra></extra>`}, extra);
}
function dailySums(t, v) {  // MWh per hour -> GWh per local day
  const d = {}; t.forEach((s,i) => { const k = s.slice(0,10); d[k] = (d[k]||0) + (v[i]||0)/1e3; });
  return [Object.keys(d), Object.values(d)];
}

// ---------------------------------------------------------------- controls
function controls() {
  const wk = document.getElementById("weeks");
  D.weeks.forEach(w => {
    const l = document.createElement("label");
    l.innerHTML = `<input type="radio" name="week" value="${w}" ${w===week?"checked":""}> ${weekName(w)}`;
    l.querySelector("input").onchange = e => { week = e.target.value; render(); };
    wk.appendChild(l);
  });
  const rs = document.getElementById("runs");
  const add = (id, label, color, title) => {
    const l = document.createElement("label"); l.title = title || "";
    l.innerHTML = `<input type="checkbox" ${on[id]?"checked":""}><span class="sw" style="background:${color}"></span>${label}`;
    l.querySelector("input").onchange = e => { on[id] = e.target.checked; render(); };
    rs.appendChild(l);
  };
  add("obs", "Beobachtet", D.observedColor, "Beobachtete Werte");
  D.runs.forEach(r => add(r.id, r.label, r.color, `${r.id}\n${r.commit}\n${r.who}`));
  const all = document.createElement("button"); all.textContent = "alle";
  all.onclick = () => { D.runs.forEach(r => on[r.id] = true); rs.querySelectorAll("input").forEach(i => i.checked = true); on.obs = true; render(); };
  const none = document.createElement("button"); none.textContent = "keine";
  none.onclick = () => { D.runs.forEach(r => on[r.id] = false); rs.querySelectorAll("input").forEach((i,k) => { if (k>0) i.checked = false; }); render(); };
  rs.appendChild(all); rs.appendChild(none);
  const techs = new Set(); D.runs.forEach(r => Object.values(r.weeks).forEach(w => Object.keys(w.gen||{}).forEach(k => techs.add(k))));
  const gs = document.getElementById("gen_sel");
  [...Object.keys(GROUPS).filter(g => techs.has(g)), ...[...techs].filter(g => !(g in GROUPS))].forEach(g =>
    gs.add(new Option(g === "load" ? "Last" : g, g)));
  gs.value = techs.has("Onshore wind") ? "Onshore wind" : gs.options[0].value;
  gs.onchange = render;
  const es = document.getElementById("exch_sel");
  es.add(new Option("Netto, alle Nachbarn", "net")); D.neighbours.forEach(n => es.add(new Option(n, n)));
  es.onchange = render;
}

// ---------------------------------------------------------------- charts
function scores() {
  const cols = [["price_mae","Preis MAE",1,"min"],["mean_diff","Preis Mitteldiff.",1,"abs"],["std","Preis Std.-Abw.",1,"min"],
    ["price_correlation","Preis Korr.",2,"max"],["price_model_mean","Preis Mittel",1,null],
    ["curtailment_model_gwh","Abregelung GWh",0,null],["curtailment_daily_mae_gwh","Abregelung MAE GWh/Tag",1,"min"],
    ["curtailment_daily_correlation","Abregelung Korr.",2,"max"],["load_shedding_market_mwh","Lastabwurf MWh",0,null]];
  const rs = runs();
  const val = (r,c) => { const m = r.weeks[week].metrics;
    if (c === "std") return r.weeks[week].price_stats.std;
    if (c === "mean_diff") return m.price_observed_mean == null ? null : m.price_model_mean - m.price_observed_mean;
    return m[c]; };
  const slack = r => { const m = r.weeks[week].metrics, g = m.load_shedding_grid_mwh || 0, k = m.load_shedding_market_mwh || 0;
    return g + k > 0.5 ? `<td class="slack">ja: Lastabwurf Markt ${fmt(k,0)} MWh, Netz ${fmt(g,0)} MWh</td>` : `<td>nein</td>`; };
  const first = t => { const i = t.search(/\.\s/); return i > 0 ? t.slice(0, i+1) : t; };
  const best = {};
  cols.forEach(([c,,,how]) => {
    if (!how || rs.length < 2) return;
    const vs = rs.map(r => val(r,c)).filter(v => v !== null && v !== undefined);
    best[c] = how === "min" ? Math.min(...vs) : how === "max" ? Math.max(...vs) : Math.min(...vs.map(Math.abs));
  });
  let h = `<table><tr><th>Lauf (EUR/MWh, GWh)</th>${cols.map(c => `<th>${c[1]}</th>`).join("")}<th>Hilfsvariablen</th><th class="commit">Änderung im Modell</th><th class="commit">Commit</th></tr>`;
  if (on.obs) {
    const m = (D.runs.find(r => r.weeks[week]) || {weeks:{}}).weeks[week].metrics;
    h += `<tr><td><span class="sw" style="background:${D.observedColor}"></span> Beobachtet</td>` +
      cols.map(([c]) => `<td>${c==="price_model_mean" ? fmt(m.price_observed_mean) : c==="curtailment_model_gwh" ? fmt(m.curtailment_observed_gwh,0) : ""}</td>`).join("") + "<td></td><td></td><td></td></tr>";
  }
  rs.forEach(r => {
    h += `<tr><td><span class="sw" style="background:${r.color}"></span> ${r.label}</td>` + cols.map(([c,,n,how]) => {
      const v = val(r,c); const b = c in best && v !== null && (how==="abs" ? Math.abs(v) : v) === best[c];
      return `<td class="${b?"best":""}">${fmt(v,n)}</td>`; }).join("") + slack(r) +
      `<td class="commit" title="${(r.change||"").replace(/"/g,"&quot;")}">${first(r.change||"")}</td><td class="commit">${r.commit}</td></tr>`;
  });
  document.getElementById("scores").innerHTML = h + "</table>";
}

function price() {
  const o = O(), rs = runs(), tr = [];
  if (on.obs && o.price) tr.push(line(o.time, o.price, "Beobachtet", D.observedColor, 1.6));
  rs.forEach(r => tr.push(line(o.time, r.weeks[week].price, r.label, r.color)));
  Plotly.react("price", tr, layout(`Day-ahead-Preis DE-LU, ${weekName(week)}, EUR/MWh`), CFG);

  const names = [], vals = [], cols = [];
  if (on.obs && o.price_mean !== undefined) { names.push("Beobachtet"); vals.push(o.price_mean); cols.push(D.observedColor); }
  rs.forEach(r => { names.push(r.label); vals.push(r.weeks[week].price_stats.mean); cols.push(r.color); });
  Plotly.react("price_mean", [bar(names, vals, "Mittel", cols, {text:vals.map(v => fmt(v)), textposition:"outside",
    cliponaxis:false, hovertemplate:"%{x}: %{y:.1f}<extra></extra>"})],
    layout("Wochenmittel, EUR/MWh", {hovermode:"closest", xaxis:{showline:true, linecolor:"#222222", ticks:"", tickangle:-30}}), CFG);

  const tr2 = []; rs.forEach(r => { if (o.price) tr2.push(line(o.time, r.weeks[week].price.map((v,i) => v - o.price[i]), r.label, r.color, 1.2)); });
  Plotly.react("price_diff", tr2, layout("Modell minus beobachtet, EUR/MWh"), CFG);

  const keys = [["bias","Bias"],["std","Std.-Abw."],["mae","MAE"]];
  const tr3 = rs.map(r => { const s = r.weeks[week].price_stats; const v = keys.map(k => s[k[0]]);
    return bar(keys.map(k => k[1]), v, r.label, r.color, {text:v.map(x => fmt(x)), textposition:"outside", cliponaxis:false}); });
  Plotly.react("price_err", tr3, layout(`Modell − beobachtet, EUR/MWh (${o.time ? o.time.length : ""} h)`,
    {barmode:"group", hovermode:"closest"}), CFG);
}

function curtailment() {
  const o = O(), rs = runs().filter(r => r.weeks[week].curt), tr = [];
  if (on.obs && o.curt) tr.push(line(o.time, o.curt, "Beobachtet", D.observedColor, 1.6));
  rs.forEach(r => tr.push(line(o.time, r.weeks[week].curt, r.label, r.color)));
  Plotly.react("curt", tr, layout(`Netzbedingte Abregelung, ${weekName(week)}, MW`), CFG);

  const tr2 = [];
  if (on.obs && o.curt) { const [d,v] = dailySums(o.time, o.curt); tr2.push(bar(d, v, "Beobachtet", D.observedColor)); }
  rs.forEach(r => { const [d,v] = dailySums(o.time, r.weeks[week].curt); tr2.push(bar(d, v, r.label, r.color)); });
  Plotly.react("curt_daily", tr2, layout("Abregelung pro Tag, GWh", {barmode:"group", xaxis:{type:"category", showline:true, linecolor:"#222222", ticks:""}}), CFG);

  const techs = ["Offshore wind","Onshore wind","Solar"];
  const tr3 = techs.map(t => bar(rs.map(r => r.label), rs.map(r => sum(r.weeks[week].curt_tech[t]||[])/1e3), t, GROUPS[t]));
  if (on.obs && o.curt) tr3.push(bar(["Beobachtet"], [sum(o.curt)/1e3], "Beobachtet (gesamt)", D.observedColor));
  Plotly.react("curt_tech", tr3, layout("Woche nach Technologie, GWh", {barmode:"stack", hovermode:"closest", showlegend:true,
    legend:{orientation:"h", y:-0.35, font:{size:11}}, margin:{l:56,r:16,t:40,b:90},
    xaxis:{showline:true, linecolor:"#222222", ticks:"", tickangle:-30}}), CFG);
}

function generation() {
  const o = O(), rs = runs().filter(r => r.weeks[week].gen);
  const groups = Object.keys(GROUPS).filter(g => g !== "load" && (rs.some(r => g in r.weeks[week].gen) || (o.gen && g in o.gen)));
  const tr = [];
  if (on.obs && o.gen) tr.push(bar(groups, groups.map(g => o.gen[g] ? sum(o.gen[g])/1e3 : 0), "Beobachtet", D.observedColor));
  rs.forEach(r => tr.push(bar(groups, groups.map(g => r.weeks[week].gen[g] ? sum(r.weeks[week].gen[g])/1e3 : 0), r.label, r.color)));
  Plotly.react("gen_week", tr, layout(`Erzeugung in Deutschland, ${weekName(week)}, GWh`, {barmode:"group"}), CFG);

  const g = document.getElementById("gen_sel").value, tr2 = [];
  if (on.obs && o.gen && o.gen[g]) tr2.push(line(o.time, o.gen[g].map(v => v/1e3), "Beobachtet", D.observedColor, 1.6));
  rs.forEach(r => { if (r.weeks[week].gen[g]) tr2.push(line(o.time, r.weeks[week].gen[g].map(v => v/1e3), r.label, r.color)); });
  Plotly.react("gen_hour", tr2, layout(`${g === "load" ? "Last" : g}, stündlich, GW`), CFG);
}

function exchange() {
  const o = O(), rs = runs().filter(r => r.weeks[week].exch), nb = D.neighbours, tr = [];
  if (on.obs && o.exch) tr.push(bar(nb, nb.map(n => sum(o.exch[n])/1e3), "Beobachtet", D.observedColor));
  rs.forEach(r => tr.push(bar(nb, nb.map(n => sum(r.weeks[week].exch[n])/1e3), r.label, r.color)));
  Plotly.react("exch_week", tr, layout(`Nettoexport DE-LU je Nachbar, ${weekName(week)}, GWh`, {barmode:"group"}), CFG);

  const sel = document.getElementById("exch_sel").value;
  const series = ex => sel === "net" ? ex[nb[0]].map((_,i) => nb.reduce((s,n) => s + (ex[n][i]||0), 0)) : ex[sel];
  const tr2 = [];
  if (on.obs && o.exch) tr2.push(line(o.time, series(o.exch).map(v => v/1e3), "Beobachtet", D.observedColor, 1.6));
  rs.forEach(r => tr2.push(line(o.time, series(r.weeks[week].exch).map(v => v/1e3), r.label, r.color)));
  Plotly.react("exch_hour", tr2, layout(`Nettoexport ${sel === "net" ? "gesamt" : "nach " + sel}, stündlich, GW`), CFG);
}

function merit() {
  const o = O(), rs = runs().filter(r => r.weeks[week].merit);
  const tr = rs.map(r => { const m = r.weeks[week].merit;
    return {x:m.x, y:m.y, customdata:m.group, name:r.label, type:"scatter", mode:"lines", line:{color:r.color, width:1.6, shape:"hv"},
      hovertemplate:`${r.label}: %{y:.1f} EUR/MWh bei %{x:.1f} GW (%{customdata})<extra></extra>`}; });
  const shapes = [];
  if (o.gen && o.gen.load) {
    const mean = sum(o.gen.load)/o.gen.load.length/1e3;
    shapes.push({type:"line", x0:mean, x1:mean, yref:"paper", y0:0, y1:1, line:{color:D.observedColor, width:1, dash:"dash"}});
  } else if (rs.length && rs[0].weeks[week].gen && rs[0].weeks[week].gen.load) {
    const l = rs[0].weeks[week].gen.load, mean = sum(l)/l.length/1e3;
    shapes.push({type:"line", x0:mean, x1:mean, yref:"paper", y0:0, y1:1, line:{color:D.observedColor, width:1, dash:"dash"}});
  }
  Plotly.react("merit", tr, layout(`Angebotskurve Deutschland, ${weekName(week)}, EUR/MWh über GW`,
    {hovermode:"closest", shapes, height:420, yaxis:{range:[-5, 250], showgrid:true, gridcolor:"#dcdcdc", ticks:"", tickfont:{color:"#666666"}}}), CFG);
}

function meritRuns() {
  const box = document.getElementById("merit_runs"), o = O();
  [...box.children].forEach(c => { Plotly.purge(c); c.remove(); });
  runs().filter(r => r.weeks[week].merit).forEach(r => {
    const w = r.weeks[week], m = w.merit, div = document.createElement("div");
    const row = document.createElement("div"); row.className = "row"; box.appendChild(row);
    div.className = "chart wide"; row.appendChild(div);
    if (w.merit_groups) {
      const tb = document.createElement("div"); tb.className = "mgtab"; row.appendChild(tb);
      const gs = Object.keys(GROUPS).filter(g => w.merit_groups[g]).concat(Object.keys(w.merit_groups).filter(g => !(g in GROUPS)));
      let h = `<table><tr><th>${r.label}</th><th>Ø Grenzkosten<br>EUR/MWh</th><th>verfügbar<br>GW</th><th>installiert<br>GW</th><th>Verfügbar-<br>keit</th></tr>`;
      gs.forEach(g => { const v = w.merit_groups[g];
        h += `<tr><td><span class="sw" style="background:${GROUPS[g]||"#aaaaaa"}"></span> ${g}</td><td>${fmt(v.mc,1)}</td>` +
             `<td>${fmt(v.avail,1)}</td><td>${fmt(v.pnom,1)}</td><td>${fmt(100*v.avail/v.pnom,0)} %</td></tr>`; });
      const ta = gs.reduce((a,g) => a + w.merit_groups[g].avail, 0), tp = gs.reduce((a,g) => a + w.merit_groups[g].pnom, 0);
      h += `<tr><td><b>Summe</b></td><td></td><td><b>${fmt(ta,1)}</b></td><td><b>${fmt(tp,1)}</b></td><td>${fmt(100*ta/tp,0)} %</td></tr></table>`;
      tb.innerHTML = h;
    }
    const seg = {};
    for (let i = 0; i < m.x.length - 1; i++) {
      const g = m.group[i], wd = m.x[i+1] - m.x[i];
      if (!(wd > 0)) continue;
      (seg[g] = seg[g] || {x:[], y:[], w:[], c:[]});
      seg[g].x.push(m.x[i] + wd/2); seg[g].w.push(wd); seg[g].y.push(Math.max(m.y[i], 2.5)); seg[g].c.push(m.y[i]);
    }
    const tr = Object.keys(GROUPS).filter(g => seg[g]).map(g => ({type:"bar", name:g, x:seg[g].x, y:seg[g].y,
      width:seg[g].w, customdata:seg[g].w.map((v,i) => [v*1e3, seg[g].c[i]]), marker:{color:GROUPS[g], line:{width:0}},
      hovertemplate:`${g}: %{customdata[0]:,.0f} MW, %{customdata[1]:.1f} EUR/MWh, kumuliert bis %{x:.1f} GW<extra></extra>`}));
    const shapes = [], ann = [];
    if (w.gen && w.gen.load) {
      const l = w.gen.load.filter(v => v !== null);
      [["min", Math.min(...l)], ["Mittel", sum(l)/l.length], ["max", Math.max(...l)]].forEach(([k, v]) => {
        shapes.push({type:"line", x0:v/1e3, x1:v/1e3, yref:"paper", y0:0, y1:1, line:{color:"#222222", width:1, dash:"dash"}});
        ann.push({x:v/1e3, y:1, yref:"paper", text:`Last ${k}<br>${fmt(v/1e3, 0)} GW`, showarrow:false, xanchor:"left",
                  yanchor:"top", align:"left", font:{size:10.5, color:"#222222"}});
      });
    }
    const hline = (y, color, dash, text, xa) => { if (y === undefined || y === null) return;
      shapes.push({type:"line", xref:"paper", x0:0, x1:1, y0:y, y1:y, line:{color, width:1.2, dash}});
      ann.push({xref:"paper", x:xa, y, text, showarrow:false, yanchor:"bottom", font:{size:10.5, color:"#222222"}}); };
    hline(w.price_stats.mean, r.color, "solid", `mittlerer Preis Modell ${fmt(w.price_stats.mean, 0)}`, 0.85);
    if (on.obs) hline(o.price_mean, D.observedColor, "dot", `mittlerer Preis beobachtet ${fmt(o.price_mean, 0)}`, 0.6);
    Plotly.newPlot(div, tr, layout(`${r.label}: Angebotskurve Deutschland, ${weekName(week)}, EUR/MWh über GW`,
      {barmode:"overlay", bargap:0, hovermode:"closest", showlegend:true, legend:{orientation:"h", y:-0.18},
       height:420, shapes, annotations:ann,
       yaxis:{range:[0, 200], showgrid:true, gridcolor:"#dcdcdc", ticks:"", tickfont:{color:"#666666"}},
       xaxis:{range:[0, m.x[m.x.length-1]*1.02], showline:true, linecolor:"#222222", linewidth:0.9, ticks:"",
              tickfont:{color:"#444444"}, title:{text:"Kumulierte verfügbare Leistung in Deutschland, GW",
              font:{size:11, color:"#333333"}}}}), CFG);
  });
}

function residual(g) {
  if (!g || !g.load) return null;
  return g.load.map((l,i) => l === null ? null : (l - ["Offshore wind","Onshore wind","Solar"]
    .reduce((s,k) => s + ((g[k]||[])[i]||0), 0)) / 1e3);
}
function meritEmp() {
  const o = O(), tr = [];
  const pts = (x, y, name, color, size) => ({x, y, name, type:"scatter", mode:"markers", text:o.time,
    marker:{color, size, opacity:0.6, line:{width:0}},
    hovertemplate:`${name}: %{y:.1f} EUR/MWh bei %{x:.1f} GW Residuallast<br>%{text}<extra></extra>`});
  if (on.obs && o.price && o.gen) tr.push(pts(residual(o.gen), o.price, "Beobachtet", D.observedColor, 6));
  runs().forEach(r => { const w = r.weeks[week];
    if (w.gen && w.price) tr.push(pts(residual(w.gen), w.price, r.label, r.color, 5)); });
  Plotly.react("merit_emp", tr, layout(`Preis über Residuallast, stündlich, ${weekName(week)}, EUR/MWh über GW`,
    {hovermode:"closest", height:420, showlegend:true, legend:{orientation:"h", y:-0.15},
     xaxis:{showline:true, linecolor:"#222222", linewidth:0.9, ticks:"", tickfont:{color:"#444444"}, showgrid:false,
            zeroline:true, zerolinecolor:"#dcdcdc", title:{text:"Residuallast (Last − Wind − Solar), GW", font:{size:11, color:"#333333"}}}}), CFG);
}

function lines() {
  const rs = runs().filter(r => r.weeks[week].lines);
  const names = new Set(); rs.forEach(r => Object.keys(r.weeks[week].lines).forEach(n => names.add(n)));
  const top = [...names].map(n => [n, Math.max(...rs.map(r => (r.weeks[week].lines[n]||[0])[0]))])
    .sort((a,b) => b[1]-a[1]).slice(0,15).map(a => a[0]).reverse();
  const tr = rs.map(r => ({y:top, x:top.map(n => ((r.weeks[week].lines[n]||[null])[0]) * 100), name:r.label, type:"bar",
    orientation:"h", marker:{color:r.color, line:{width:0}}, customdata:top.map(n => ((r.weeks[week].lines[n]||[0,null])[1]) * 100),
    hovertemplate:`${r.label}: %{x:.0f} % der Stunden an der Grenze, mittlere Auslastung %{customdata:.0f} %<extra></extra>`}));
  Plotly.react("lines", tr, layout(`Anteil der Stunden an der Grenze, ${weekName(week)}, %`, {barmode:"group", hovermode:"closest",
    height:Math.max(360, 26*top.length*Math.max(1, rs.length)/2 + 80), margin:{l:330, r:16, t:40, b:40},
    yaxis:{automargin:true, ticks:"", tickfont:{size:10.5, color:"#444444"}},
    xaxis:{showgrid:true, gridcolor:"#dcdcdc", ticks:"", showline:true, linecolor:"#222222"}}), CFG);
}

function render() { scores(); price(); curtailment(); generation(); exchange(); merit(); meritRuns(); meritEmp(); lines(); }
controls(); render();
</script></body></html>
"""

if __name__ == "__main__":
    build()
