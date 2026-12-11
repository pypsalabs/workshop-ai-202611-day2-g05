#!/usr/bin/env bash
# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
#
# One named model run of both training weeks, with evaluation report, shared with the group.
#
#   workshop/run_backcast.sh "Gaspreis 2025" [extra config files ...]
#
# 1. solves both weeks (market and grid) and scores them (backcast_all),
# 2. writes the report with the run name in every figure,
# 3. archives it to its own folder workshop/reports/<date>_<time>_<name>/ together with what the model looked like
#    (commit, changed files, diff of the model code), with CHANGES.md and changes.png comparing it
#    to the previous run and the original (workshop/compare_runs.py),
# 4. commits only that folder and pushes it (git pull --rebase first),
# 5. redraws workshop/reports/index.html, the interactive comparison of all runs (workshop/report_html.py;
#    committed and pushed separately, redrawn after the pull so it always has all runs).
#
# Commit your model change before the run, so the report points to it.

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

if [ $# -lt 1 ] || [ -z "$1" ]; then
    echo "Usage: $0 \"<name of the change>\" [extra config files ...]" >&2
    exit 1
fi
label="$1"
shift
slug=$(printf '%s' "$label" | sed 's/ä/ae/g; s/ö/oe/g; s/ü/ue/g; s/Ä/Ae/g; s/Ö/Oe/g; s/Ü/Ue/g; s/ß/ss/g' | iconv -f utf-8 -t ascii//TRANSLIT 2>/dev/null | tr '[:upper:]' '[:lower:]' \
    | sed -E 's/[^a-z0-9]+/-/g; s/^-+|-+$//g' | cut -c1-60)
started=$(date '+%Y-%m-%d %H:%M')
run_id="$(date -d "$started" +%Y-%m-%d_%H%M)_${slug}"  # one folder per run: date, time, name
out="workshop/reports/${run_id}"
if [ -e "$out" ]; then
    echo "$out exists already (same name in the same minute). Wait a minute or choose another name." >&2
    exit 1
fi

configs=(config/config.backcast.yaml "$@")
# Name the archive as a target too (Snakemake does not always schedule it through backcast_all alone)
# and always redraw the report, so the figures carry this run's name.
pixi run snakemake backcast_all "$out" -c4 --forcerun backcast_report backcast_archive \
    --config "backcast_label=${label}" "backcast_run_id=${run_id}" \
    --configfile "${configs[@]}"

# What the model looked like for this run
model_paths=(workshop/calibration.py config rules scripts data/custom_extra_functionality.py)
{
    echo "# Lauf: ${label}"
    echo
    echo "- Gestartet: ${started}"
    echo "- Von: $(git config user.name || echo unbekannt)"
    echo "- Commit: $(git rev-parse --short HEAD) $(git log -1 --format=%s)"
    echo "- Config-Dateien: ${configs[*]}"
    dirty=$(git status --porcelain -- "${model_paths[@]}")
    if [ -n "$dirty" ]; then
        echo "- Nicht committete Änderungen am Modell (Diff in model.diff):"
        echo '```'
        echo "$dirty"
        echo '```'
    else
        echo "- Modell entspricht dem Commit (keine offenen Änderungen)."
    fi
    echo
    echo "## Scores"
    echo
    pixi run -q python -c "
import pandas as pd
m = pd.read_csv('${out}/metrics_summary.csv').set_index('week')
cols = {'price_mae': 'Preis MAE EUR/MWh', 'price_bias': 'Preis Bias', 'price_model_mean': 'Preis Modell',
        'price_observed_mean': 'Preis real', 'curtailment_daily_mae_gwh': 'Abregelung MAE GWh/Tag',
        'curtailment_model_gwh': 'Abregelung Modell GWh', 'curtailment_observed_gwh': 'Abregelung real GWh'}
print(m[[c for c in cols if c in m]].rename(columns=cols).round(1).T.to_markdown())
"
} > "${out}/RUN.md"
git diff HEAD -- "${model_paths[@]}" > "${out}/model.diff"
[ -s "${out}/model.diff" ] || rm "${out}/model.diff"
cp workshop/calibration.py "${out}/calibration.py"
# What changed against the previous run and the original, and what it did to the scores
pixi run -q python workshop/compare_runs.py "$out" || echo "compare_runs.py failed, report is archived without CHANGES.md" >&2

git add "$out"
git commit -q -m "Report of run: ${label}" -- "$out"
git pull --rebase --autostash -q
git push -q
# Interactive comparison of all runs, incl. those just pulled, shared in git as its own commit.
# index.html is generated: on a conflict keep ours (-X theirs while rebasing), then redraw from all runs.
page=workshop/reports/index.html
if pixi run -q python workshop/report_html.py; then
    git add "$page"
    if ! git diff --cached --quiet -- "$page"; then
        git commit -q -m "Comparison page with run: ${label}" -- "$page"
        git pull --rebase --autostash -q -X theirs
        pixi run -q python workshop/report_html.py
        git commit -q --amend --no-edit -- "$page"
        git push -q || echo "Push of ${page} failed; run: git pull --rebase && git push" >&2
    fi
else
    echo "report_html.py failed, ${page} not updated" >&2
fi
echo
echo "Report of run '${label}' in ${out}/ (committed and pushed)."
echo "All runs to compare: workshop/reports/index.html"
