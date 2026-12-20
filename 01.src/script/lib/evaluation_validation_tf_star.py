#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_tf_star.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of TF* phase-transition computation:
#            monotone crossing, exact 0.5 hit, no crossing/out-of-range,
#            None/NaN dropping, insufficient points, share_algo complement
#            checks, unsorted input handling and malformed input rejection.
# Inputs   : Synthetic TF grids and share_phys/share_algo sequences.
# Outputs  : Check record with expected vs actual TF* and status checks.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_tf_star import check_tf_star_scenarios
# Notes    : Expected values are independently recomputed from the log10
#            linear interpolation formula.
# ============================================================================

from __future__ import annotations

import math

from lib.evaluation import EvaluationError, compute_tf_star
from lib.simulator_common import find_nonfinite


def _expected_log10_crossing(tf0, sp0, tf1, sp1):
    """Independently compute log10-TF linear crossing at share_phys=0.5."""
    x0, x1 = math.log10(tf0), math.log10(tf1)
    x_star = x0 + (0.5 - sp0) * (x1 - x0) / (sp1 - sp0)
    return 10.0 ** x_star


def _expect_error(function):
    """Return True iff function raises EvaluationError."""
    try:
        function()
    except EvaluationError:
        return True
    except Exception:
        return False
    return False


def _tf_shares_cases():
    """Build synthetic TF* scenario specs with expected values."""
    nan = float("nan")
    expected_none = _expected_log10_crossing(20, 0.7, 40, 0.3)
    return [
        {
            "name": "monotone_crossing",
            "tf": [10, 100, 1000], "share": [0.8, 0.6, 0.2],
            "expected_tf": _expected_log10_crossing(100, 0.6, 1000, 0.2),
            "expected_status": "ok", "expected_interval": [100.0, 1000.0],
            "expected_indices": [1, 2],
        },
        {
            "name": "exact_hit_middle",
            "tf": [10, 100, 1000], "share": [0.8, 0.5, 0.2],
            "expected_tf": 100.0, "expected_status": "ok",
            "expected_interval": [100.0, 100.0],
            "expected_indices": [1, 1],
        },
        {
            "name": "exact_hit_first_boundary",
            "tf": [10, 100, 1000], "share": [0.5, 0.7, 0.9],
            "expected_tf": 10.0, "expected_status": "ok",
            "expected_interval": [10.0, 10.0],
            "expected_indices": [0, 0],
        },
        {
            "name": "no_crossing_above_half",
            "tf": [10, 100, 1000], "share": [0.9, 0.8, 0.6],
            "expected_tf": None, "expected_status": "crossing_out_of_range",
            "expected_interval": None, "expected_indices": None,
        },
        {
            "name": "no_crossing_below_half",
            "tf": [10, 100, 1000], "share": [0.4, 0.3, 0.1],
            "expected_tf": None, "expected_status": "crossing_out_of_range",
            "expected_interval": None, "expected_indices": None,
        },
        {
            "name": "none_nan_dropped",
            "tf": [10, 20, 40, 80], "share": [None, 0.7, 0.3, nan],
            "expected_tf": expected_none, "expected_status": "ok",
            "expected_interval": [20.0, 40.0],
            "expected_indices": [1, 2],
        },
        {
            "name": "insufficient_points_after_drop",
            "tf": [10, 20, 40], "share": [None, 0.5, None],
            "expected_tf": None, "expected_status": "insufficient_points",
            "expected_interval": None, "expected_indices": None,
        },
        {
            "name": "unsorted_input_sorted_by_tf",
            "tf": [100, 10], "share": [0.3, 0.7],
            "expected_tf": _expected_log10_crossing(10, 0.7, 100, 0.3),
            "expected_status": "ok", "expected_interval": [10.0, 100.0],
            "expected_indices": [1, 0],
        },
    ]


def _run_cases():
    """Run all TF* scenario specs and compare with expected values."""
    checks = {}
    records = {}
    nonfinite = []
    for spec in _tf_shares_cases():
        name = spec["name"]
        result = compute_tf_star(spec["tf"], spec["share"])
        nonfinite.extend(
            "{}.{}".format(name, path) for path in find_nonfinite(result)
        )
        if spec["expected_tf"] is None:
            tf_ok = result["tf_star_ppm"] is None
        else:
            tf_ok = bool(
                result["tf_star_ppm"] is not None
                and abs(result["tf_star_ppm"] - spec["expected_tf"])
                <= 1e-9 * max(1.0, spec["expected_tf"])
            )
        checks[name + "_tf"] = tf_ok
        checks[name + "_status"] = bool(
            result["tf_star_status"] == spec["expected_status"]
        )
        checks[name + "_interval"] = bool(
            result["crossing_interval"] == spec["expected_interval"]
        )
        checks[name + "_indices"] = bool(
            result["crossing_indices"] == spec["expected_indices"]
        )
        checks[name + "_dropped"] = bool(
            result["n_dropped"] == len(spec["tf"]) - result["n_valid"]
        )
        records[name] = {
            "result": result,
            "expected_tf_ppm": spec["expected_tf"],
            "expected_status": spec["expected_status"],
            "expected_interval": spec["expected_interval"],
            "expected_indices": spec["expected_indices"],
        }
    checks["no_nonfinite_values"] = bool(not nonfinite)
    return records, checks, nonfinite


def _share_algo_and_invalid_checks():
    """Check share_algo complement validation and malformed-input rejection."""
    checks = {}
    valid = compute_tf_star([10, 100], [0.8, 0.2], share_algo=[0.2, 0.8])
    checks["share_algo_complement_valid"] = bool(
        valid["tf_star_status"] == "ok"
        and valid["tf_star_ppm"] is not None
    )
    checks["share_algo_mismatch_rejected"] = _expect_error(
        lambda: compute_tf_star([10, 100], [0.8, 0.2], share_algo=[0.1, 0.2])
    )
    invalid_cases = {
        "length_mismatch": lambda: compute_tf_star([10, 100], [0.5]),
        "share_out_of_range": lambda: compute_tf_star([10, 100], [1.5, 0.2]),
        "tf_zero": lambda: compute_tf_star([0, 100], [0.8, 0.2]),
        "tf_negative": lambda: compute_tf_star([-10, 100], [0.8, 0.2]),
        "empty_input": lambda: compute_tf_star([], []),
        "duplicate_tf": lambda: compute_tf_star([10, 10, 100], [0.8, 0.7, 0.2]),
        "nonnumeric_share": lambda: compute_tf_star([10, 100], ["a", 0.2]),
        "two_dimensional": lambda: compute_tf_star([[10, 100]], [0.8, 0.2]),
        "scalar_input": lambda: compute_tf_star(10, 0.5),
    }
    rejected = {}
    for name, fn in invalid_cases.items():
        rejected[name] = _expect_error(fn)
    checks["all_invalid_rejected"] = bool(all(rejected.values()))
    return checks, rejected


def check_tf_star_scenarios(config=None):
    """Validate TF* crossing scenarios, interpolation, statuses and errors."""
    records, case_checks, nonfinite = _run_cases()
    extra_checks, rejected = _share_algo_and_invalid_checks()
    checks = {**case_checks, **extra_checks}
    metrics = {
        "cases": records,
        "invalid_rejections": rejected,
        "n_invalid_rejected": int(sum(1 for v in rejected.values() if v)),
        "n_invalid_total": int(len(rejected)),
        "nonfinite_paths": nonfinite,
        "checks": checks,
    }
    return {
        "name": "tf_star_scenarios",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
