#!/usr/bin/env python3
# ============================================================================
# File     : 01.run_exp1.py
# Stage    : 06.exp1_benchmark (01.src/script/06.exp1_benchmark/)
# Purpose  : Production run for Exp1A (8 models x clean/complex independent
#            calibration/test FPR + Probit LoD95/Bootstrap CI) and Exp1B
#            (full configured K x input_ng x UMI sensitivity grid). Writes
#            exp1_lod95.csv, exp1b_sensitivity.csv, exp1_calibration_fpr.csv,
#            exp1_counts.json, exp1_metadata.json and PNG/PDF figures.
# Inputs   : $PROJECT_ROOT, $RUN, paths/pipeline/priors configs, upstream
#            stage 03/04/05 artifacts (read-only), ctdna_mrd_bench env.
# Outputs  : 05.results/06.exp1_benchmark/ stable artifacts and
#            $RUN/artifacts.txt; exits non-zero on structural errors only
#            (out-of-band test FPR is recorded honestly without retuning).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp1" \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 06.exp1_benchmark \
#            01.run_exp1.py
# Notes    : Matplotlib uses Agg with MPLCONFIGDIR inside project temp dir;
#            the mpl_exp1 cache directory is cleaned in a finally block.
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError, MODEL_IDS
from lib.evaluation import EvaluationError, load_evaluation_config
from lib.evaluation_config import require_project_and_run_dirs
from lib.features import FeatureMLError
from lib.simulator_common import SimulatorError, md5_file
from exp1_common import StageError, ensure_cleanup_dir
from exp1_schema import resolve_stage06_dirs


def _print_exp1a_summary(result_a, band):
    """Print Exp1A per-regime/model LoD95, status and FPR band lines."""
    for row in result_a["rows"]:
        in_band = "in_band" if float(band[0]) <= row["empirical_fpr_test"] <= float(band[1]) else "out_of_band"
        print(
            "exp1a {} {}: lod95={} status={} ci=[{},{}] cal_fpr={:.4f} "
            "test_fpr={:.4f} fpr_band={} converged={}".format(
                row["regime"], row["model"], row["lod95_ppm"],
                row["lod95_status"], row["lod95_ci_low_ppm"],
                row["lod95_ci_high_ppm"],
                row["empirical_fpr_calibration"], row["empirical_fpr_test"],
                in_band, row["probit_converged"]
            )
        )
    if result_a["violations"]:
        for item in result_a["violations"]:
            print(
                "FPR_BAND_VIOLATION regime={} model={} test_fpr={} band={}".format(
                    item["regime"], item["model"],
                    item["empirical_fpr_test"], item["band"]
                )
            )
    else:
        print("exp1a_fpr_band_violations: none (all 16 rows in band)")


def _print_run_summary(summary, config):
    """Print compact production summary and artifact digests to run log."""
    result_a = summary["result_a"]
    result_b = summary["result_b"]
    metadata = summary["metadata"]
    band = config["params"]["fpr_validation_band"]
    _print_exp1a_summary(result_a, band)
    print(
        "exp1b: conditions={} models={} rows={} reduction_applied={}".format(
            result_b["scope"]["n_conditions"], len(MODEL_IDS),
            len(result_b["rows"]),
            result_b["scope"]["reduction_applied"]
        )
    )
    print(
        "timings_seconds: exp1a={:.2f} exp1b={:.2f} total_production={:.2f}".format(
            summary["timings"]["exp1a_total"],
            summary["timings"]["exp1b_total"],
            summary["timings"]["total_production"]
        )
    )
    print(
        "probit_status_counts: exp1a={} exp1b={}".format(
            metadata["probit"]["status_counts"]["exp1a"],
            metadata["probit"]["status_counts"]["exp1b"]
        )
    )
    print(
        "feature_cache: exp1a={} exp1b={}".format(
            metadata["optimization"]["shared_b8_feature_cache"]["exp1a"],
            metadata["optimization"]["shared_b8_feature_cache"]["exp1b"]
        )
    )
    for key, rel in summary["artifact_paths"].items():
        path = os.path.join(config["project_root"], rel)
        print(
            "artifact: {} md5={} bytes={}".format(
                rel, md5_file(path), os.path.getsize(path)
            )
        )
    print("row_counts: {}".format(metadata["row_counts"]))


def main():
    """Run Exp1 production pipeline with project-local matplotlib cache."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    resolve_stage06_dirs(config)
    mpl_dir = os.path.join(config["temp_abs"], "mpl_exp1")
    os.makedirs(mpl_dir, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = mpl_dir
    try:
        from exp1_runner import run_production

        summary = run_production(config, run_dir)
        _print_run_summary(summary, config)
    finally:
        ensure_cleanup_dir(mpl_dir, config["temp_abs"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (StageError, EvaluationError, SimulatorError, CallerError,
            FeatureMLError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
