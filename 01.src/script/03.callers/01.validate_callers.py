#!/usr/bin/env python3
# ============================================================================
# File     : 01.validate_callers.py
# Stage    : 03.callers (01.src/script/03.callers/)
# Purpose  : Run the 03.callers validation suite (6-model independent
#            calibration/test FPR, threshold rule, M3b kappa, M3c CHIP
#            outlier, masks/boundaries/errors and MLCaller adapter) and write
#            05.results/03.callers/callers_validation.json.
# Inputs   : $PROJECT_ROOT, $RUN, paths_<host>.yaml, pipeline.yaml and priors.
# Outputs  : 05.results/03.callers/callers_validation.json and
#            $RUN/artifacts.txt; exits non-zero if any check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHON=02.envs/ctdna_mrd_bench/bin/python bash \
#            01.src/script/lib/run_wrapper.sh 03.callers \
#            01.validate_callers.py
# Notes    : Uses the installed ctdna_mrd_bench Python 3.11 environment.
# ============================================================================

from __future__ import annotations

import os
import platform
import sys

import numpy as np
import yaml

sys.dont_write_bytecode = True

from lib.callers import CallerError, STATISTICAL_MODEL_IDS, THRESHOLD_RULE_DESCRIPTION
from lib.callers_config import load_callers_config, require_project_and_run_dirs
from lib.callers_validation import run_validation_suite
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    iso_utc_now,
    md5_file,
    relative_posix,
    to_builtin,
    write_artifacts,
)


def _environment_info():
    """Return Python and key library versions used by this validation run."""
    import scipy
    import sklearn

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "sklearn": sklearn.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _caller_param_subset(params):
    """Select pipeline-derived caller parameters for the validation record."""
    keys = (
        "m1a_min_support",
        "m1b_min_loci",
        "theta_grid_log10_range",
        "theta_grid_points",
        "m3c_min_k",
        "m3c_trim_top_n",
        "overdispersion",
    )
    out = {}
    for key in keys:
        value = params[key]
        if isinstance(value, tuple):
            value = list(value)
        out[key] = value
    return out


def _build_payload(config, suite):
    """Build the complete callers_validation.json payload."""
    generated_at = iso_utc_now()
    params = config["params"]
    check_names = [item["name"] for item in suite["checks"]]
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "environment": _environment_info(),
        "seed": int(params["seed"]),
        "config": {
            "paths_file": config["paths_rel"],
            "paths_md5": config["paths_md5"],
            "pipeline_file": config["pipeline_rel"],
            "pipeline_md5": config["pipeline_md5"],
            "priors_file": config["priors_rel"],
            "priors_md5": config["priors_md5"],
        },
        "validation_spec": {
            "models": list(STATISTICAL_MODEL_IDS),
            "target_fpr": float(params["target_fpr"]),
            "n_calibration_null": int(params["n_calibration_null"]),
            "n_test_null": int(params["n_test_null"]),
            "fpr_validation_band": list(params["fpr_validation_band"]),
            "scenario_seeds": {
                key: int(value) for key, value in suite["seeds"].items()
            },
            "caller_params": _caller_param_subset(params),
            "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
            "null_scenario": {
                "tracking_mode": "tumor_informed",
                "regime": "clean",
                "tf": 0.0,
            },
        },
        "checks": suite["checks"],
        "summary": {
            "n_checks": int(suite["n_checks"]),
            "n_passed": int(suite["n_passed"]),
            "n_failed": int(suite["n_failed"]),
            "check_names": check_names,
        },
        "all_passed": bool(suite["all_passed"]),
    }
    return to_builtin(payload)


def _print_summary(payload, target_path, project_root):
    """Print check outcomes and key FPR/threshold metrics to the run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    by_name = {item["name"]: item for item in payload["checks"]}
    fpr_check = by_name.get("six_models_calibration_and_fpr_band", {})
    models = fpr_check.get("metrics", {}).get("models", {})
    for model_id in STATISTICAL_MODEL_IDS:
        item = models.get(model_id, {})
        if item:
            print(
                "{}: threshold={:.6g} fpr_cal={:.6f} fpr_test={:.6f} "
                "in_band={} elapsed_s={}".format(
                    model_id, item.get("threshold", float("nan")),
                    item.get("calibration_fpr", float("nan")),
                    item.get("test_fpr", float("nan")),
                    item.get("test_fpr_in_band"),
                    item.get("elapsed_total_s"),
                )
            )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path), os.path.getsize(target_path),
        )
    )


def main():
    """Run validation suite, write JSON/artifact, fail non-zero on failure."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_callers_config(project_root)
    suite = run_validation_suite(config)
    payload = _build_payload(config, suite)
    target = os.path.join(config["stage03_abs"], "callers_validation.json")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise CallerError(
            "callers validation failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CallerError, SimulatorError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
