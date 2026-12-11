# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT

# 2025 backcast for the calibration workshop. Included through the config key
# `custom_rules` (see config/config.backcast.yaml). Takes the composed 2025
# network, corrects the fleet, solves single weeks in two variants and scores
# them against observed day-ahead prices and TSO-ordered curtailment.
#
#   composed_2025.nc --adjust_fleet--> backcast_2025.nc
#     --solve_week--> weeks/{week}/solved_{grid,market}.nc
#     --backcast_metrics--> weeks/{week}/{predictions,metrics}.csv, comparison.png
#     --backcast_report--> report/ (evaluation figures of all weeks, vs. observed)
#   test week --backcast_test--> workshop/submission/{test_week}.csv (handed in)
#
# What it is for and how to use it: workshop/BACKCAST.md

BACKCAST = config["backcast"]
BACKCAST_HORIZON = str(BACKCAST["horizon"])
BACKCAST_DIR = RESULTS + "backcast/"

# Name of a model run, shown in every report figure. Set by workshop/run_backcast.sh
# (--config backcast_label=... backcast_run_id=...). With a run id, backcast_all
# also archives the report to workshop/reports/<run id>/ for the group's repository.
BACKCAST_LABEL = str(config.get("backcast_label") or "ohne Namen")
BACKCAST_RUN_ID = config.get("backcast_run_id")


wildcard_constraints:
    week=r"\d{4}-\d{2}-\d{2}",
    variant="grid|market",


def backcast_observed(w):
    """Observed series of a week, if there is one (the test week has none for participants)."""
    fn = f"{config_provider('backcast', 'observed_dir')(w)}/{w.week}.csv"
    return fn if os.path.exists(fn) else []


rule adjust_fleet:
    input:
        network=resources(f"networks/composed_{BACKCAST_HORIZON}.nc"),
        reference=config_provider("backcast", "fleet_reference"),
    output:
        network=resources(f"networks/backcast_{BACKCAST_HORIZON}.nc"),
        table=BACKCAST_DIR + "fleet_comparison.csv",
    log:
        RESULTS + "logs/backcast/adjust_fleet.log",
    benchmark:
        RESULTS + "benchmarks/backcast/adjust_fleet"
    threads: 1
    resources:
        mem_mb=4000,
    params:
        capacity_targets=config_provider("backcast", "capacity_targets"),
    message:
        "Scaling the fleet to the 2025 capacity targets"
    script:
        scripts("backcast/adjust_fleet.py")


rule solve_week:
    input:
        network=resources(f"networks/backcast_{BACKCAST_HORIZON}.nc"),
        calibration=config_provider("backcast", "calibration", default=[]),
        custom_extra_functionality=input_custom_extra_functionality,
        # read by workshop/calibration.py (Nordic boundary prices); listed so changes rerun the solves
        nordic_prices="data/backcast/nordic_prices_2024.csv",
        # read by workshop/calibration.py (wind capacity and onshore availability curve)
        wind_curve="data/backcast/wind_cf_curve.csv",
        wind_capacity="data/backcast/wind_capacity_2025.csv",
        # read by workshop/calibration.py (cross-border trade limits, market run)
        ntc="data/backcast/ntc_2025.csv",
        maxnetpos="data/backcast/maxnetpos_2025.csv",
        schedule_limits="data/backcast/schedule_p95_2024.csv",
        # read by workshop/calibration.py (must-run of German thermal and biomass plants)
        mustrun="data/backcast/mustrun_2024.csv",
        # read by workshop/calibration.py (fuel and CO2 prices of the day)
        fuel_prices="data/backcast/fuel_prices_2025.csv",
    output:
        network=BACKCAST_DIR + "weeks/{week}/solved_{variant}.nc",
    log:
        solver=normpath(BACKCAST_DIR + "weeks/{week}/logs/solver_{variant}.log"),
        python=BACKCAST_DIR + "weeks/{week}/logs/python_{variant}.log",
    benchmark:
        RESULTS + "benchmarks/backcast/solve_week_{week}_{variant}"
    threads: solver_threads
    resources:
        mem_mb=config_provider("solving", "mem_mb"),
    params:
        lead_in_days=config_provider("backcast", "lead_in_days"),
        timezone=config_provider("backcast", "timezone"),
        price_zone=config_provider("backcast", "price_zone"),
        load_shedding_cost=config_provider("backcast", "load_shedding_cost"),
        solving=config_provider("solving"),
        # switches read by workshop/calibration.py; listed so a change reruns the solves
        calibration_options=config_provider("backcast", "calibration_options", default={}),
    message:
        "Solving the week of {wildcards.week} ({wildcards.variant})"
    script:
        scripts("backcast/solve_week.py")


rule backcast_metrics:
    input:
        grid=BACKCAST_DIR + "weeks/{week}/solved_grid.nc",
        market=BACKCAST_DIR + "weeks/{week}/solved_market.nc",
        observed=backcast_observed,
    output:
        predictions=BACKCAST_DIR + "weeks/{week}/predictions.csv",
        metrics=BACKCAST_DIR + "weeks/{week}/metrics.csv",
        plot=BACKCAST_DIR + "weeks/{week}/comparison.png",
    log:
        BACKCAST_DIR + "weeks/{week}/logs/metrics.log",
    benchmark:
        RESULTS + "benchmarks/backcast/metrics_{week}"
    threads: 1
    resources:
        mem_mb=4000,
    params:
        lead_in_days=config_provider("backcast", "lead_in_days"),
        timezone=config_provider("backcast", "timezone"),
        price_zone=config_provider("backcast", "price_zone"),
        score_country=config_provider("backcast", "score_country"),
        curtailment_carriers=config_provider("backcast", "curtailment_carriers"),
    message:
        "Scoring the week of {wildcards.week}"
    script:
        scripts("backcast/compute_metrics.py")


def backcast_observed_extra(w):
    """Further observed series of the training weeks (generation, exchange), if fetched."""
    d = Path("data/backcast/observed_extra")
    return sorted(str(f) for week in BACKCAST["weeks"] for f in d.glob(f"{week}_*.csv"))


rule backcast_report:
    input:
        grid=expand(BACKCAST_DIR + "weeks/{week}/solved_grid.nc", week=BACKCAST["weeks"]),
        market=expand(BACKCAST_DIR + "weeks/{week}/solved_market.nc", week=BACKCAST["weeks"]),
        predictions=expand(BACKCAST_DIR + "weeks/{week}/predictions.csv", week=BACKCAST["weeks"]),
        observed_extra=backcast_observed_extra,
        country_shapes=resources("country_shapes.geojson"),
        onshore_regions=resources("onshore_regions.geojson"),
        offshore_regions=resources("offshore_regions.geojson"),
        script="scripts/backcast/report.py",
    output:
        directory=directory(BACKCAST_DIR + "report"),
    log:
        BACKCAST_DIR + "logs/report.log",
    threads: 1
    resources:
        mem_mb=6000,
    params:
        weeks=BACKCAST["weeks"],
        lead_in_days=config_provider("backcast", "lead_in_days"),
        timezone=config_provider("backcast", "timezone"),
        price_zone=config_provider("backcast", "price_zone"),
        observed_dir=config_provider("backcast", "observed_dir"),
        observed_extra_dir="data/backcast/observed_extra",
        label=BACKCAST_LABEL,
    message:
        "Writing the evaluation report of run '{params.label}'"
    script:
        scripts("backcast/report.py")


if BACKCAST_RUN_ID:

    rule backcast_archive:
        input:
            report=BACKCAST_DIR + "report",
            metrics=expand(BACKCAST_DIR + "weeks/{week}/metrics.csv", week=BACKCAST["weeks"]),
            predictions=expand(
                BACKCAST_DIR + "weeks/{week}/predictions.csv", week=BACKCAST["weeks"]
            ),
        output:
            directory=directory(f"workshop/reports/{BACKCAST_RUN_ID}"),
        params:
            weeks=BACKCAST["weeks"],
            label=BACKCAST_LABEL,
        message:
            "Archiving the report of run '{params.label}' to {output.directory}"
        run:
            import shutil

            import pandas as pd

            out = Path(output.directory)
            shutil.copytree(input.report, out, ignore=shutil.ignore_patterns(".snakemake*"))
            for week, met, pred in zip(params.weeks, input.metrics, input.predictions):
                (out / week).mkdir()
                shutil.copy(met, out / week / "metrics.csv")
                shutil.copy(pred, out / week / "predictions.csv")
            summary = pd.concat([pd.read_csv(fn) for fn in input.metrics])
            summary.insert(0, "run", params.label)
            summary.round(3).to_csv(out / "metrics_summary.csv", index=False)


rule backcast_all:
    input:
        metrics=expand(BACKCAST_DIR + "weeks/{week}/metrics.csv", week=BACKCAST["weeks"]),
        report=BACKCAST_DIR + "report",
        archive=(
            [f"workshop/reports/{BACKCAST_RUN_ID}"] if BACKCAST_RUN_ID else []
        ),
    output:
        summary=BACKCAST_DIR + "metrics_summary.csv",
    run:
        import pandas as pd

        pd.concat([pd.read_csv(fn) for fn in input.metrics]).to_csv(output.summary, index=False)


rule backcast_test:
    input:
        BACKCAST_DIR + f"weeks/{BACKCAST['test_week']}/predictions.csv",
    output:
        f"workshop/submission/{BACKCAST['test_week']}.csv",
    message:
        "Writing the predictions of the test week for handing in"
    run:
        import pandas as pd

        df = pd.read_csv(input[0], index_col="time_utc")
        df = df[["price_model", "curtailment_model"]].rename(
            columns={"price_model": "price_eur_mwh", "curtailment_model": "curtailment_mw"}
        )
        if len(df) != 168 or df.isna().any().any():
            raise ValueError(f"Expected 168 complete hours, got {len(df)} rows.")
        df.to_csv(output[0])
