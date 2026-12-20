#!/usr/bin/env python3
# ============================================================================
# File     : 01.run_exp2.py
# Stage    : 07.exp2_chip_filter
# Purpose  : Run the Exp2 production pipeline: five CHIP filtering strategies
#            on the fixed 50-locus Panel with M3a (fixed_panel, clean SSCS),
#            recalibrated/no-CHIP thresholds, positive TF classification and
#            gene_group stratified recalibrated LoD95; write main CSV, aux
#            calibration CSV, LoD counts JSON, metadata JSON and figures.
# Inputs   : $PROJECT_ROOT, $RUN, config files, 02-05 shared libs (read-only).
# Outputs  : 05.results/07.exp2_chip_filter/exp2_chip_benefit.csv,
#            exp2_metadata.json, exp2_calibration_fpr.csv, exp2_lod_counts.json,
#            exp2_chip_benefit.png/pdf and $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter \
#            01.run_exp2.py
# Notes    : All results are computed live; non-finite values are rejected;
#            production exits non-zero on any internal consistency failure.
# ============================================================================

from __future__ import annotations

import os
import shutil
import sys
import time

sys.dont_write_bytecode = True

_ROOT_ENV = os.environ.get("PROJECT_ROOT", "").strip()
if _ROOT_ENV:
    os.environ.setdefault(
        "MPLCONFIGDIR", os.path.join(_ROOT_ENV, "99.temp", "mpl_exp2")
    )

from exp2_common import (
    CALIBRATION_COLUMNS,
    MAIN_COLUMNS,
    Exp2Error,
    require_project_and_run_dirs,
)
from exp2_config import load_exp2_config
from exp2_cohorts import (
    artifact_info,
    write_csv_atomic,
    write_json_atomic,
)
from exp2_experiment import run_exp2_experiment
from exp2_metadata import build_metadata_payload
from exp2_plots import save_exp2_figure
from exp2_report import (
    build_calibration_rows,
    build_lod_payload,
    build_main_rows,
)
from lib.callers import CallerError
from lib.evaluation import EvaluationError
from lib.simulator_common import (
    SimulatorError,
    iso_utc_now,
    relative_posix,
    write_artifacts,
)


def _output_paths(stage_dir):
    """Return result file paths inside the stage results directory."""
    return {
        "main_csv": os.path.join(stage_dir, "exp2_chip_benefit.csv"),
        "metadata": os.path.join(stage_dir, "exp2_metadata.json"),
        "calibration_csv": os.path.join(stage_dir, "exp2_calibration_fpr.csv"),
        "lod_counts": os.path.join(stage_dir, "exp2_lod_counts.json"),
        "figure_png": os.path.join(stage_dir, "exp2_chip_benefit.png"),
        "figure_pdf": os.path.join(stage_dir, "exp2_chip_benefit.pdf"),
    }


def _write_products(config, project_root, run_dir, result, start_iso, t0):
    """Write all Exp2 products, metadata, and register run artifacts."""
    paths = _output_paths(config["stage07_abs"])
    main_rows = build_main_rows(config, result)
    if len(main_rows) != 40:
        raise Exp2Error("main table must have exactly 40 rows, got {}".format(len(main_rows)))
    calibration_rows = build_calibration_rows(config, result)
    lod_payload = build_lod_payload(config, result)
    temp_dir = config["temp_abs"]
    n_rows = write_csv_atomic(
        paths["main_csv"], MAIN_COLUMNS, main_rows, temp_dir
    )
    n_cal = write_csv_atomic(
        paths["calibration_csv"], CALIBRATION_COLUMNS, calibration_rows, temp_dir
    )
    write_json_atomic(paths["lod_counts"], lod_payload, temp_dir)
    save_exp2_figure(
        config, main_rows, calibration_rows, paths["figure_png"],
        paths["figure_pdf"], temp_dir,
    )
    artifact_infos = {
        "exp2_chip_benefit_csv": artifact_info(
            paths["main_csv"], project_root, rows=n_rows
        ),
        "exp2_calibration_fpr_csv": artifact_info(
            paths["calibration_csv"], project_root, rows=n_cal
        ),
        "exp2_lod_counts_json": artifact_info(paths["lod_counts"], project_root),
        "exp2_chip_benefit_png": artifact_info(paths["figure_png"], project_root),
        "exp2_chip_benefit_pdf": artifact_info(paths["figure_pdf"], project_root),
    }
    end_iso = iso_utc_now()
    elapsed = time.perf_counter() - t0
    metadata = build_metadata_payload(
        config, result, main_rows, calibration_rows, artifact_infos,
        run_dir, start_iso, end_iso, elapsed,
    )
    write_json_atomic(paths["metadata"], metadata, temp_dir)
    rel_paths = [
        relative_posix(paths[key], project_root)
        for key in (
            "main_csv", "metadata", "calibration_csv", "lod_counts",
            "figure_png", "figure_pdf",
        )
    ]
    try:
        write_artifacts(run_dir, rel_paths)
    except SimulatorError as exc:
        raise Exp2Error(str(exc)) from exc
    for name, info in artifact_infos.items():
        print(
            "[exp2] artifact {} {} md5={} bytes={}".format(
                name, info["path"], info["md5"], info["bytes"]
            ),
            flush=True,
        )
    print(
        "[exp2] wrote {} main rows, {} calibration rows, elapsed={:.2f}s".format(
            len(main_rows), len(calibration_rows), elapsed
        ),
        flush=True,
    )
    return metadata


def _cleanup_mpl_dir(temp_dir):
    """Remove the stage-local matplotlib cache directory if present."""
    mpl_dir = os.path.join(temp_dir, "mpl_exp2")
    if os.path.isdir(mpl_dir):
        shutil.rmtree(mpl_dir, ignore_errors=True)


def main():
    """Run Exp2 production, write stable products and register artifacts."""
    start_iso = iso_utc_now()
    t0 = time.perf_counter()
    project_root, run_dir = require_project_and_run_dirs()
    config = load_exp2_config(project_root)
    print(
        "[exp2] config paths_md5={} pipeline_md5={} workflow_md5={} "
        "model={} K={} strategies={}".format(
            config["paths_md5"], config["pipeline_md5"],
            config["workflow_md5"], config["model_id"],
            config["panel"]["K"],
            [item["strategy"] for item in config["strategy_defs"]],
        ),
        flush=True,
    )
    result = run_exp2_experiment(config)
    _write_products(config, project_root, run_dir, result, start_iso, t0)
    _cleanup_mpl_dir(config["temp_abs"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exp2Error, EvaluationError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
