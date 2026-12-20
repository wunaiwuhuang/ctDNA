#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_probit.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of Probit boundary states, transition
#            point selection, separation/non-positive-slope robustness,
#            classify_lod_status independent checks and invalid input
#            rejection with EvaluationError.
# Inputs   : Loaded evaluation config (seeds for bootstrap draws).
# Outputs  : Check record with boundary case results and rejection counts.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_probit import (
#                check_probit_boundaries_and_invalid_inputs,
#            )
# Notes    : Boundary/not_estimable paths must never raise or emit NaN/Inf;
#            malformed inputs must raise EvaluationError.
# ============================================================================

from __future__ import annotations

from lib.evaluation import (
    EvaluationError,
    LOD_STATUSES,
    classify_lod_status,
    probit_lod95,
)
from lib.simulator_common import find_nonfinite


def _probit_call_summary(result):
    """Select compact JSON-safe summary fields from a probit_lod95 result."""
    keys = (
        "lod95_status", "lod95_status_note", "lod95_ppm",
        "lod95_ci_low_ppm", "lod95_ci_high_ppm", "equivalent_vaf_pct",
        "probit_beta0", "probit_beta1", "probit_converged",
        "bootstrap_iters", "bootstrap_success", "bootstrap_failed",
        "selected_indices", "core_indices", "seed", "fit_method",
        "target_response", "target_z",
    )
    return {key: result.get(key) for key in keys}


def _boundary_case_specs():
    """Return synthetic Probit boundary/robustness case specifications."""
    return [
        {
            "name": "boundary_gt_max", "tf": [10, 20, 40, 80],
            "k": [10, 50, 100, 200], "n": [500, 500, 500, 500],
            "expected_status": "boundary_gt_max", "expected_lod": 80.0,
            "expect_ci_none": True,
        },
        {
            "name": "boundary_lt_min", "tf": [10, 20, 40, 80],
            "k": [490, 495, 498, 500], "n": [500, 500, 500, 500],
            "expected_status": "boundary_lt_min", "expected_lod": 10.0,
            "expect_ci_none": True,
        },
        {
            "name": "all_zero_counts", "tf": [10, 20, 40],
            "k": [0, 0, 0], "n": [100, 100, 100],
            "expected_status": "boundary_gt_max", "expected_lod": 40.0,
            "expect_ci_none": True,
        },
        {
            "name": "all_full_counts", "tf": [10, 20, 40],
            "k": [100, 100, 100], "n": [100, 100, 100],
            "expected_status": "boundary_lt_min", "expected_lod": 10.0,
            "expect_ci_none": True,
        },
        {
            "name": "nonmonotone_negative_beta1", "tf": [10, 20, 40, 80],
            "k": [950, 900, 100, 50], "n": [1000, 1000, 1000, 1000],
            "expected_status": "not_estimable", "expected_lod": None,
            "expect_ci_none": True,
        },
        {
            "name": "complete_separation", "tf": [10, 20, 40, 80],
            "k": [0, 0, 1000, 1000], "n": [1000, 1000, 1000, 1000],
            "expected_status": "not_estimable", "expected_lod": None,
            "expect_ci_none": True, "expected_selected": [1, 2],
        },
        {
            "name": "core_plus_adjacent_neighbors", "tf": [10, 20, 40, 80],
            "k": [0, 500, 970, 999], "n": [1000, 1000, 1000, 1000],
            "expected_status": "ok", "expected_lod": None,
            "expect_ci_none": False, "expected_selected": [0, 1, 2, 3],
            "expected_core": [1, 2],
        },
        {
            "name": "quasi_separation_robust", "tf": [10, 20, 40, 80],
            "k": [0, 0, 999, 1000], "n": [1000, 1000, 1000, 1000],
            "expected_status": None, "expected_lod": None,
            "expect_ci_none": None,
        },
    ]


def _evaluate_boundary_specs(config, specs):
    """Run each boundary/robustness spec and check expected invariants."""
    seeds = config["params"]["seeds"]
    results = {}
    checks = {}
    nonfinite = []
    for spec in specs:
        name = spec["name"]
        result = probit_lod95(
            spec["tf"], spec["k"], spec["n"],
            bootstrap_iters=50, seed=int(seeds["probit_bootstrap"]),
            project_root=config["project_root"],
        )
        nonfinite.extend(
            "{}.{}".format(name, path) for path in find_nonfinite(result)
        )
        expected_status = spec["expected_status"]
        status_ok = True if expected_status is None else (
            result["lod95_status"] == expected_status
        )
        lod_ok = True
        if spec["expected_lod"] is not None:
            lod_ok = bool(
                result["lod95_ppm"] is not None
                and abs(result["lod95_ppm"] - spec["expected_lod"]) <= 1e-12
            )
        ci_ok = True
        if spec["expect_ci_none"] is True:
            ci_ok = bool(
                result["lod95_ci_low_ppm"] is None
                and result["lod95_ci_high_ppm"] is None
            )
        elif spec["expect_ci_none"] is False:
            ci_ok = bool(
                result["lod95_ci_low_ppm"] is not None
                and result["lod95_ci_high_ppm"] is not None
                and result["lod95_ci_low_ppm"] <= result["lod95_ci_high_ppm"]
            )
        selected_ok = True
        if "expected_selected" in spec:
            selected_ok = bool(
                result["selected_indices"] == spec["expected_selected"]
            )
        core_ok = True
        if "expected_core" in spec:
            core_ok = bool(result["core_indices"] == spec["expected_core"])
        checks[name + "_status"] = bool(status_ok)
        checks[name + "_lod"] = lod_ok
        checks[name + "_ci"] = ci_ok
        checks[name + "_selected"] = selected_ok
        checks[name + "_core"] = core_ok
        checks[name + "_allowed_status"] = bool(
            result["lod95_status"] in LOD_STATUSES
        )
        results[name] = _probit_call_summary(result)
    checks["no_nonfinite_values"] = bool(not nonfinite)
    return results, checks, nonfinite


def _classify_checks():
    """Independently test classify_lod_status boundary and selection rules."""
    cases = {
        "gt_max": ([10, 20, 40], [1, 10, 20], [100, 100, 100], "boundary_gt_max", []),
        "lt_min": ([10, 20, 40], [98, 99, 100], [100, 100, 100], "boundary_lt_min", []),
        "fit_required": ([10, 20, 40, 80], [0, 500, 970, 999], [1000] * 4, "fit_required", [0, 1, 2, 3]),
        "core_empty": ([10, 20, 40, 80], [0, 0, 1000, 1000], [1000] * 4, "fit_required", [1, 2]),
    }
    records = {}
    checks = {}
    for name, (tf, k, n, expected_status, expected_selected) in cases.items():
        info = classify_lod_status(tf, k, n, target_response=0.95)
        checks[name + "_status"] = bool(
            info["boundary_status"] == expected_status
        )
        checks[name + "_selected"] = bool(
            info["selected_indices"] == expected_selected
        )
        records[name] = {
            "boundary_status": info["boundary_status"],
            "core_indices": info["core_indices"],
            "selected_indices": info["selected_indices"],
            "response_rates": info["response_rates"],
            "note": info["note"],
        }
    return records, checks


def _invalid_probit_rejections():
    """Check all invalid Probit inputs raise EvaluationError."""
    cases = {
        "tf_contains_zero": lambda: probit_lod95(
            [0, 10, 20], [1, 5, 10], [10, 10, 10], bootstrap_iters=5, seed=1
        ),
        "tf_contains_negative": lambda: probit_lod95(
            [-1, 10, 20], [1, 5, 10], [10, 10, 10], bootstrap_iters=5, seed=1
        ),
        "tf_nan": lambda: probit_lod95(
            [10, float("nan"), 20], [1, 5, 10], [10, 10, 10],
            bootstrap_iters=5, seed=1,
        ),
        "tf_empty": lambda: probit_lod95(
            [], [], [], bootstrap_iters=5, seed=1
        ),
        "tf_duplicate": lambda: probit_lod95(
            [10, 10, 20], [1, 5, 10], [10, 10, 10], bootstrap_iters=5, seed=1
        ),
        "length_mismatch": lambda: probit_lod95(
            [10, 20, 40], [1, 5], [10, 10, 10], bootstrap_iters=5, seed=1
        ),
        "k_gt_n": lambda: probit_lod95(
            [10, 20], [11, 5], [10, 10], bootstrap_iters=5, seed=1
        ),
        "n_zero": lambda: probit_lod95(
            [10, 20], [1, 5], [0, 10], bootstrap_iters=5, seed=1
        ),
        "k_negative": lambda: probit_lod95(
            [10, 20], [-1, 5], [10, 10], bootstrap_iters=5, seed=1
        ),
        "k_noninteger": lambda: probit_lod95(
            [10, 20], [1.5, 5], [10, 10], bootstrap_iters=5, seed=1
        ),
        "target_response_zero": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], target_response=0.0,
            bootstrap_iters=5, seed=1,
        ),
        "target_response_one": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], target_response=1.0,
            bootstrap_iters=5, seed=1,
        ),
        "bootstrap_iters_negative": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], bootstrap_iters=-1, seed=1
        ),
        "bootstrap_iters_bool": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], bootstrap_iters=True, seed=1
        ),
        "seed_negative": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], bootstrap_iters=5, seed=-3
        ),
        "seed_bool": lambda: probit_lod95(
            [10, 20], [1, 5], [10, 10], bootstrap_iters=5, seed=True
        ),
    }
    rejected = {}
    for name, fn in cases.items():
        try:
            fn()
            rejected[name] = False
        except EvaluationError:
            rejected[name] = True
        except Exception:
            rejected[name] = False
    return rejected


def check_probit_boundaries_and_invalid_inputs(config):
    """Validate boundary states, separation robustness and invalid inputs."""
    specs = _boundary_case_specs()
    results, case_checks, nonfinite = _evaluate_boundary_specs(config, specs)
    classify_records, classify_checks = _classify_checks()
    rejected = _invalid_probit_rejections()
    checks = {
        **case_checks,
        **classify_checks,
        "all_invalid_rejected": bool(all(rejected.values())),
    }
    metrics = {
        "boundary_cases": results,
        "classify_lod_status": classify_records,
        "invalid_rejections": rejected,
        "n_invalid_rejected": int(sum(1 for value in rejected.values() if value)),
        "n_invalid_total": int(len(rejected)),
        "nonfinite_paths": nonfinite,
        "checks": checks,
    }
    return {
        "name": "probit_boundaries_and_invalid_inputs",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
