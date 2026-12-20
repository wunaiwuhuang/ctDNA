#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification_fn_tf.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of FN attribution counts/identities/
#            theory checks and TF* interpolation/statuses using fresh mock
#            geometries distinct from validation generators.
# Inputs   : Evaluation config (unused except API) and library functions.
# Outputs  : Verification check records with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification_fn_tf import (
#                check_independent_fn_mock_and_identities,
#                check_independent_tf_star,
#            )
# Notes    : Verification mocks use 10 samples (8 positive + 2 negative),
#            K=3 with keep=[True,True,False]; truth theory comes from the
#            independent closed-form exp(-sum D*f_chip... ) equivalent used
#            for this geometry (exp(-0.8) kept, exp(-1.2) pre-filter).
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    check_theoretical_zero,
    compute_tf_star,
)
from lib.simulator_common import find_nonfinite

VERIFY_N_SAMPLES = 10
VERIFY_N_POS = 8
VERIFY_K = 3
VERIFY_DEPTH = 80
VERIFY_F_TUMOR = 0.005


def _rejects_evaluation_error(function):
    """Return True iff calling function raises EvaluationError."""
    try:
        function()
    except EvaluationError:
        return True
    except Exception:
        return False
    return False


def _build_verify_mock():
    """Build 10-sample mock obs/truth/predictions with known 2x2 counts."""
    depth = np.full((VERIFY_N_SAMPLES, VERIFY_K), VERIFY_DEPTH, dtype=np.int64)
    keep = np.zeros((VERIFY_N_SAMPLES, VERIFY_K), dtype=bool)
    keep[:VERIFY_N_POS] = np.array([True, True, False])
    keep[VERIFY_N_POS:] = True
    f_tumor = np.zeros((VERIFY_N_SAMPLES, VERIFY_K), dtype=np.float64)
    f_tumor[:VERIFY_N_POS] = VERIFY_F_TUMOR
    tf = np.zeros(VERIFY_N_SAMPLES, dtype=np.float64)
    tf[:VERIFY_N_POS] = 100e-6
    physical_zero = np.zeros(VERIFY_N_SAMPLES, dtype=bool)
    physical_zero[:3] = True
    predictions = np.zeros(VERIFY_N_SAMPLES, dtype=np.int64)
    predictions[[1, 2, 5, 6, 7, 8, 9]] = 1
    kept = np.exp(-np.sum(depth * f_tumor * keep, axis=1))
    pre = np.exp(-np.sum(depth * f_tumor, axis=1))
    obs = {
        "D": depth, "n": np.zeros_like(depth),
        "e_hat": np.full((VERIFY_N_SAMPLES, VERIFY_K), 1e-4),
        "c": np.full((VERIFY_N_SAMPLES, VERIFY_K), 0.5),
        "keep": keep,
    }
    truth = {
        "tf": tf, "physical_zero": physical_zero, "f_tumor": f_tumor,
        "theoretical_zero_prob": kept,
        "theoretical_zero_prob_pre_filter": pre,
    }
    return obs, truth, predictions


def _primary_mock_checks(obs, truth, predictions):
    """Check primary counts, rates, identities and theory values."""
    out = attribute_false_negatives(obs, truth, predictions)
    expected = {
        "n_pos": 8, "n_physical_zero": 3, "n_molecule_present": 5,
        "fn_phys": 1, "fn_algo": 2, "tp_true": 3, "lucky_fp": 2,
        "fn_total": 3,
    }
    counts_ok = all(out[key] == value for key, value in expected.items())
    rates_ok = bool(
        abs(out["fnr_total"] - 3.0 / 8.0) <= 1e-12
        and abs(out["fnr_phys"] - 1.0 / 8.0) <= 1e-12
        and abs(out["fnr_algo"] - 2.0 / 8.0) <= 1e-12
        and abs(out["sens_cond"] - 3.0 / 5.0) <= 1e-12
        and abs(out["share_phys"] - 1.0 / 3.0) <= 1e-12
        and abs(out["share_algo"] - 2.0 / 3.0) <= 1e-12
        and abs(
            out["fnr_total"] - (out["fnr_phys"] + out["fnr_algo"])
        ) <= 1e-12
    )
    theory_ok = bool(
        abs(out["theoretical_zero_prob"] - math.exp(-0.8)) <= 1e-12
        and abs(out["theoretical_zero_prob_pre_filter"] - math.exp(-1.2))
        <= 1e-12
        and out["theoretical_zero_prob_pre_filter"]
        < out["theoretical_zero_prob"]
        and abs(out["empirical_zero_prob"] - 3.0 / 8.0) <= 1e-12
        and out["max_truth_vs_recomputed_diff"] <= 1e-9
    )
    theo_check = check_theoretical_zero(obs, truth, tolerance=0.3)
    checks = {
        "counts_exact": bool(counts_ok),
        "rates_and_shares_exact": rates_ok,
        "identities_ok": bool(
            out["identities_ok"] is True
            and all(
                value is True
                for key, value in out["identity_checks"].items()
                if key.endswith(("_plus_algo", "_n_pos", "_split"))
            )
        ),
        "theory_values_and_pre_kept_order": theory_ok,
        "check_theoretical_zero_passes": bool(
            theo_check["passed"] is True
            and theo_check["n_pos"] == 8
            and theo_check["absolute_diff"] <= 0.3
            and theo_check["max_truth_vs_recomputed_diff"] <= 1e-9
        ),
    }
    metrics = {
        "counts": {key: out[key] for key in expected},
        "expected_counts": expected,
        "rates": {
            "fnr_total": out["fnr_total"], "fnr_phys": out["fnr_phys"],
            "fnr_algo": out["fnr_algo"], "sens_cond": out["sens_cond"],
            "share_phys": out["share_phys"], "share_algo": out["share_algo"],
        },
        "theory": {
            "kept": out["theoretical_zero_prob"],
            "pre": out["theoretical_zero_prob_pre_filter"],
            "empirical": out["empirical_zero_prob"],
            "max_diff": out["max_truth_vs_recomputed_diff"],
            "check_passed": theo_check["passed"],
        },
    }
    return checks, metrics, out, theo_check


def _boundary_mock_checks(obs, truth, predictions):
    """Check mask selection, n_pos=0, all-FN-zero and corrupt theory."""
    mask = np.zeros(VERIFY_N_SAMPLES, dtype=bool)
    mask[[0, 1, 3, 4]] = True
    masked = attribute_false_negatives(obs, truth, predictions, sample_mask=mask)
    mask_negative = np.zeros(VERIFY_N_SAMPLES, dtype=bool)
    mask_negative[8] = True
    zero_mask = attribute_false_negatives(
        obs, truth, predictions,
        sample_mask=np.zeros(VERIFY_N_SAMPLES, dtype=bool),
    )
    all_positive_pred = np.ones(VERIFY_N_SAMPLES, dtype=np.int64)
    zero_fn = attribute_false_negatives(obs, truth, all_positive_pred)
    corrupt = {
        key: np.array(value, copy=True) for key, value in truth.items()
    }
    corrupt["theoretical_zero_prob"][0] += 1e-6
    checks = {
        "mask_selection_counts": bool(
            masked["n_pos"] == 4 and masked["fn_phys"] == 1
            and masked["fn_algo"] == 2 and masked["lucky_fp"] == 1
            and masked["tp_true"] == 0
            and abs(masked["share_phys"] - 1.0 / 3.0) <= 1e-12
            and masked["sens_cond"] == 0.0
        ),
        "mask_with_negative_rejected": _rejects_evaluation_error(
            lambda: attribute_false_negatives(
                obs, truth, predictions, sample_mask=mask_negative
            )
        ),
        "n_pos_zero_safe": bool(
            zero_mask["n_pos"] == 0 and zero_mask["fnr_total"] is None
            and zero_mask["share_defined"] is False
            and zero_mask["identities_ok"] is True
        ),
        "all_fn_zero_share_none": bool(
            zero_fn["fn_total"] == 0 and zero_fn["share_defined"] is False
            and zero_fn["share_phys"] is None
            and zero_fn["tp_true"] == 5 and zero_fn["lucky_fp"] == 3
        ),
        "corrupt_theory_raises": _rejects_evaluation_error(
            lambda: attribute_false_negatives(obs, corrupt, predictions)
        ),
        "corrupt_theory_check_soft_fails": bool(
            check_theoretical_zero(obs, corrupt)["passed"] is False
        ),
        "masked_no_nonfinite": bool(not find_nonfinite([masked, zero_mask, zero_fn])),
    }
    return checks


def _verify_mock_case():
    """Run independent FN mock counts/identities/theory verification."""
    obs, truth, predictions = _build_verify_mock()
    primary_checks, primary_metrics, out, theo_check = _primary_mock_checks(
        obs, truth, predictions
    )
    boundary_checks = _boundary_mock_checks(obs, truth, predictions)
    checks = {**primary_checks, **boundary_checks}
    checks["no_nonfinite"] = bool(
        not find_nonfinite([out, theo_check])
    )
    metrics = {
        **primary_metrics,
        "checks": checks,
    }
    return checks, metrics


def _verify_tf_cases():
    """Run independent TF* interpolation/status/error verification cases."""
    checks = {}
    records = {}
    nonfinite = []
    cases = [
        {
            "name": "midpoint_crossing", "tf": [10, 100], "share": [0.7, 0.3],
            "expected_tf": 10.0 ** 1.5, "expected_status": "ok",
            "expected_interval": [10.0, 100.0],
        },
        {
            "name": "exact_upper_hit", "tf": [10, 100], "share": [0.4, 0.5],
            "expected_tf": 100.0, "expected_status": "ok",
            "expected_interval": [100.0, 100.0],
        },
        {
            "name": "crossing_out_of_range", "tf": [10, 100],
            "share": [0.6, 0.7], "expected_tf": None,
            "expected_status": "crossing_out_of_range",
            "expected_interval": None,
        },
        {
            "name": "insufficient_valid_points", "tf": [10, 20],
            "share": [None, 0.5], "expected_tf": None,
            "expected_status": "insufficient_points",
            "expected_interval": None,
        },
        {
            "name": "drop_none_valid_crossing", "tf": [10, 20, 40],
            "share": [0.8, None, 0.2], "expected_tf": 20.0,
            "expected_status": "ok", "expected_interval": [10.0, 40.0],
        },
    ]
    for spec in cases:
        name = spec["name"]
        result = compute_tf_star(spec["tf"], spec["share"])
        nonfinite.extend(find_nonfinite(result))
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
        records[name] = {
            "tf_star_ppm": result["tf_star_ppm"],
            "status": result["tf_star_status"],
            "interval": result["crossing_interval"],
            "expected_tf": spec["expected_tf"],
            "expected_status": spec["expected_status"],
        }
    checks["share_algo_mismatch_rejected"] = _rejects_evaluation_error(
        lambda: compute_tf_star([10, 100], [0.7, 0.3], share_algo=[0.1, 0.1])
    )
    checks["length_mismatch_rejected"] = _rejects_evaluation_error(
        lambda: compute_tf_star([10, 100], [0.5])
    )
    checks["no_nonfinite"] = bool(not nonfinite)
    return checks, {"cases": records}


def check_independent_fn_mock_and_identities(config=None):
    """Independently verify FN attribution counts, identities and theory."""
    checks, metrics = _verify_mock_case()
    return {
        "name": "independent_fn_mock_and_identities",
        "passed": bool(all(checks.values())),
        "metrics": {"mock": metrics, "checks": checks},
    }


def check_independent_tf_star(config=None):
    """Independently verify TF* interpolation, statuses and error handling."""
    checks, metrics = _verify_tf_cases()
    return {
        "name": "independent_tf_star",
        "passed": bool(all(checks.values())),
        "metrics": {"tf_star": metrics, "checks": checks},
    }
