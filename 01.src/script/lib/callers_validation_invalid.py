#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation_invalid.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Invalid-input validation for 03.callers: malformed observation
#            mappings/arrays, invalid constructor parameters, thresholds and
#            target FPR values must raise CallerError.
# Inputs   : Statistical caller instances.
# Outputs  : Check record with JSON-safe metrics for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation_invalid import check_invalid_inputs
# Notes    : No invalid input is silently accepted or coerced.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import (
    M1aCaller,
    M1bCaller,
    M2Caller,
    M3aCaller,
    M3bCaller,
    M3cCaller,
    STATISTICAL_MODEL_IDS,
    CallerError,
    build_statistical_caller,
)
from lib.callers_validation_cases import make_obs


def _raises_caller_error(function):
    """Return True when calling ``function`` raises CallerError."""
    try:
        function()
    except CallerError:
        return True
    return False


def _invalid_obs_cases():
    """Build named invalid observation dictionaries for validation."""
    base = make_obs(
        np.full((2, 4), 100, dtype=np.int64),
        np.array([[0, 1, 0, 0], [2, 0, 0, 0]], dtype=np.int64),
        np.full((2, 4), 0.01), np.full((2, 4), 0.5),
        np.ones((2, 4), dtype=bool),
    )
    cases = [("not_mapping", None)]
    missing = dict(base)
    del missing["keep"]
    cases.append(("missing_keep", missing))
    one_d = dict(base)
    one_d["D"] = base["D"][0]
    cases.append(("one_dimensional_D", one_d))
    mismatch = dict(base)
    mismatch["n"] = base["n"][:, :3]
    cases.append(("shape_mismatch", mismatch))
    neg_d = dict(base)
    neg_d["D"] = base["D"].copy()
    neg_d["D"][0, 0] = -1
    cases.append(("negative_D", neg_d))
    neg_n = dict(base)
    neg_n["n"] = base["n"].copy()
    neg_n["n"][0, 0] = -1
    cases.append(("negative_n", neg_n))
    frac_d = dict(base)
    frac_d["D"] = base["D"].astype(np.float64) + 0.5
    cases.append(("fractional_D", frac_d))
    frac_n = dict(base)
    frac_n["n"] = base["n"].astype(np.float64) + 0.5
    cases.append(("fractional_n", frac_n))
    n_gt = dict(base)
    n_gt["D"] = np.ones((2, 4), dtype=np.int64)
    n_gt["n"] = np.full((2, 4), 2, dtype=np.int64)
    cases.append(("n_greater_than_D", n_gt))
    e_zero = dict(base)
    e_zero["e_hat"] = base["e_hat"].copy()
    e_zero["e_hat"][0, 0] = 0.0
    cases.append(("e_hat_zero", e_zero))
    e_one = dict(base)
    e_one["e_hat"] = base["e_hat"].copy()
    e_one["e_hat"][0, 0] = 1.0
    cases.append(("e_hat_one", e_one))
    e_nan = dict(base)
    e_nan["e_hat"] = base["e_hat"].copy()
    e_nan["e_hat"][0, 0] = np.nan
    cases.append(("e_hat_nan", e_nan))
    d_nan = dict(base)
    d_nan["D"] = base["D"].astype(np.float64)
    d_nan["D"][0, 0] = np.nan
    cases.append(("D_nan", d_nan))
    d_bool = dict(base)
    d_bool["D"] = base["D"].astype(bool)
    cases.append(("D_bool", d_bool))
    c_neg = dict(base)
    c_neg["c"] = base["c"].copy()
    c_neg["c"][0, 0] = -0.1
    cases.append(("c_negative", c_neg))
    c_inf = dict(base)
    c_inf["c"] = base["c"].copy()
    c_inf["c"][0, 0] = np.inf
    cases.append(("c_inf", c_inf))
    keep_val = dict(base)
    keep_val["keep"] = np.full((2, 4), 2, dtype=np.int64)
    cases.append(("keep_non_binary", keep_val))
    keep_float = dict(base)
    keep_float["keep"] = base["keep"].astype(np.float64)
    cases.append(("keep_float", keep_float))
    return cases, base


def check_invalid_inputs(models):
    """Verify invalid obs/threshold/constructor inputs raise CallerError."""
    cases, valid_base = _invalid_obs_cases()
    case_results = {}
    for name, obs in cases:
        case_results[name] = _raises_caller_error(
            lambda obs=obs: models["M1a"].score(obs)
        )
    model_reject = {}
    for model_id in STATISTICAL_MODEL_IDS:
        bad_missing = dict(valid_base)
        del bad_missing["keep"]
        bad_neg = dict(valid_base)
        bad_neg["n"] = valid_base["n"].copy()
        bad_neg["n"][0, 0] = -1
        model_reject[model_id] = bool(
            _raises_caller_error(
                lambda mid=model_id, o=bad_missing: models[mid].score(o)
            )
            and _raises_caller_error(
                lambda mid=model_id, o=bad_neg: models[mid].score(o)
            )
        )
    constructor_specs = [
        ("M1a_min_support_0", lambda: M1aCaller(min_support=0)),
        ("M1a_min_support_bool", lambda: M1aCaller(min_support=True)),
        ("M1b_min_loci_0", lambda: M1bCaller(min_loci=0)),
        ("M3a_points_1", lambda: M3aCaller(theta_grid_points=1)),
        ("M3a_range_reversed", lambda: M3aCaller(theta_grid_log10_range=[-1, -6.5])),
        ("M3b_kappa_negative", lambda: M3bCaller(kappa=-1.0)),
        ("M3c_min_k_0", lambda: M3cCaller(min_k=0)),
        ("M3c_trim_0", lambda: M3cCaller(trim_top_n=0)),
        ("unknown_model_id", lambda: build_statistical_caller("M9")),
    ]
    constructor_results = {
        name: _raises_caller_error(fn) for name, fn in constructor_specs
    }
    threshold_values = [float("nan"), float("inf"), -float("inf"), "x", None, True]
    threshold_results = [
        _raises_caller_error(
            lambda val=val: models["M2"].predict(valid_base, val)
        )
        for val in threshold_values
    ]
    target_values = [0.0, 1.0, -0.1, float("nan"), True]
    target_results = [
        _raises_caller_error(
            lambda val=val: models["M2"].fit_threshold(valid_base, val)
        )
        for val in target_values
    ]
    metrics = {
        "invalid_obs_case_results": case_results,
        "invalid_obs_count": len(case_results),
        "invalid_obs_all_rejected": all(case_results.values()),
        "models_rejecting_missing_keep_and_negative_n": model_reject,
        "all_models_reject_invalid_obs": all(model_reject.values()),
        "invalid_constructor_results": constructor_results,
        "invalid_constructor_count": len(constructor_results),
        "invalid_constructor_all_rejected": all(constructor_results.values()),
        "invalid_threshold_count": len(threshold_values),
        "invalid_threshold_all_rejected": all(threshold_results),
        "invalid_target_fpr_count": len(target_values),
        "invalid_target_fpr_all_rejected": all(target_results),
    }
    passed = bool(
        metrics["invalid_obs_all_rejected"]
        and metrics["all_models_reject_invalid_obs"]
        and metrics["invalid_constructor_all_rejected"]
        and metrics["invalid_threshold_all_rejected"]
        and metrics["invalid_target_fpr_all_rejected"]
    )
    return {
        "name": "invalid_input_errors",
        "passed": passed,
        "metrics": metrics,
    }
