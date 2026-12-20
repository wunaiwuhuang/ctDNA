#!/usr/bin/env python3
# ============================================================================
# File     : 01.run_simulator_validation.py
# Stage    : 02.simulator (01.src/script/02.simulator/)
# Purpose  : Run the 4-layer simulator validation suite and write
#            05.results/02.simulator/simulator_validation.json.
# Inputs   : $PROJECT_ROOT, $RUN, paths_<host>.yaml, pipeline.yaml and
#            05.results/01.priors/priors.json (read-only).
# Outputs  : 05.results/02.simulator/simulator_validation.json and
#            $RUN/artifacts.txt; exits non-zero if any check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHON=02.envs/ctdna_mrd_bench/bin/python bash \
#            01.src/script/lib/run_wrapper.sh 02.simulator \
#            01.run_simulator_validation.py
# Notes    : Uses the installed ctdna_mrd_bench Python 3.11 environment.
# ============================================================================

from __future__ import annotations

import os
import platform
import sys

import numpy as np
import yaml

sys.dont_write_bytecode = True

from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    iso_utc_now,
    md5_file,
    relative_posix,
    require_env_dir,
    to_builtin,
    write_artifacts,
)
from lib.simulator_config import load_simulator_config
from lib.simulator_validation import run_validation_suite
from lib.simulator_validation_core import (
    TEN_MINUTE_BUDGET_S,
    ZERO_ABS_DIFF_THRESHOLD,
)


def _environment_info():
    """Return Python/numpy/scipy/yaml versions used for this run."""
    import scipy

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _build_payload(config, suite):
    """Build the complete simulator_validation.json payload."""
    generated_at = iso_utc_now()
    check_names = [item["name"] for item in suite["checks"]]
    params = suite["params"]
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "environment": _environment_info(),
        "seed": int(suite["seed"]),
        "config": {
            "paths_file": config["paths_rel"],
            "paths_md5": config["paths_md5"],
            "pipeline_file": config["pipeline_rel"],
            "pipeline_md5": config["pipeline_md5"],
            "priors_file": config["priors_rel"],
            "priors_md5": config["priors_md5"],
        },
        "validation_spec": {
            "n_zero_samples": int(params["n_zero"]),
            "physical_zero_abs_diff_threshold": float(ZERO_ABS_DIFF_THRESHOLD),
            "performance_budget_s": float(TEN_MINUTE_BUDGET_S),
            "K_core": int(params["K_core"]),
            "panel_K": int(params["panel_K"]),
            "input_ng": float(params["input_ng"]),
            "tf": float(params["tf"]),
            "umi_mode": params["umi_mode"],
            "wbc_depth_300": int(params["wbc_depth_300"]),
            "wbc_depth_3000": int(params["wbc_depth_3000"]),
            "scenario_seeds": {key: int(val) for key, val in suite["seeds"].items()},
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
    """Print check conclusions and key metrics to the run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    by_name = {item["name"]: item["metrics"] for item in payload["checks"]}
    clean = by_name["clean_physical_zero_analytical"]
    complex_m = by_name["complex_wbc_physical_zero_analytical"]
    perf = by_name["performance_benchmark"]
    print(
        "clean zero: empirical={:.6f} theory={:.6f} abs_diff={:.6f} thresh={}".format(
            clean["empirical_zero_prob"], clean["theoretical_zero_prob_mean"],
            clean["abs_diff"], clean["threshold_abs_diff"],
        )
    )
    print(
        "complex zero: empirical={:.6f} theory={:.6f} abs_diff={:.6f} "
        "pre_abs_diff={:.6f}".format(
            complex_m["empirical_zero_prob"],
            complex_m["theoretical_zero_prob_mean"], complex_m["abs_diff"],
            complex_m["abs_diff_pre_filter"],
        )
    )
    print(
        "performance: clean_10k_k16_elapsed_s={:.6f} total_bytes={}".format(
            perf["clean_10k_k16_elapsed_s"], perf["total_result_bytes"]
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
    """Run validation suite, write JSON/artifact, fail non-zero on any failure."""
    project_root = require_env_dir("PROJECT_ROOT")
    run_dir = require_env_dir("RUN")
    config = load_simulator_config(project_root)
    suite = run_validation_suite(config)
    payload = _build_payload(config, suite)
    target = os.path.join(config["stage02_abs"], "simulator_validation.json")
    if not os.path.isdir(config["stage02_abs"]):
        raise SimulatorError("stage 02 results directory missing")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [item["name"] for item in payload["checks"] if not item["passed"]]
        raise SimulatorError(
            "simulator validation failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SimulatorError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
