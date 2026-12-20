#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation_rules.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Threshold-rule contract and M3b kappa/binomial mode checks for
#            the 03.callers validation suite.
# Inputs   : Loaded callers config, simulator, derived seeds and null obs.
# Outputs  : Check records with JSON-safe metrics for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation_rules import make_threshold_rule_check
# Notes    : All numeric defaults (grid, kappa) are read from pipeline.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import (
    M3bCaller,
    CallerError,
    fit_threshold_from_scores,
)
from lib.callers_common import THRESHOLD_RULE_DESCRIPTION
from lib.callers_config import get_scenario_kappa
from lib.callers_validation_models import simulate_null, slice_obs


def _expect_error(function):
    """Return True when calling ``function`` raises CallerError."""
    try:
        function()
    except CallerError:
        return True
    return False


def make_threshold_rule_check():
    """Verify the exact threshold rule, tie handling and invalid inputs."""
    scores = np.arange(100, dtype=np.float64)
    thr = fit_threshold_from_scores(scores, 0.10)
    case_main = bool(
        isinstance(thr, float)
        and thr == 89.0
        and int(np.count_nonzero(scores > thr)) == 10
    )
    thr_small = fit_threshold_from_scores(scores, 0.001)
    case_k0 = bool(
        thr_small == 99.0
        and int(np.count_nonzero(scores > thr_small)) == 0
    )
    ties = np.array([0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.0])
    thr_ties = fit_threshold_from_scores(ties, 0.20)
    case_ties = bool(
        thr_ties == 1.0 and int(np.count_nonzero(ties > thr_ties)) == 1
    )
    equal = np.full(100, 3.5, dtype=np.float64)
    thr_equal = fit_threshold_from_scores(equal, 0.05)
    case_all_equal = bool(
        thr_equal == 3.5 and int(np.count_nonzero(equal > thr_equal)) == 0
    )
    near_one = fit_threshold_from_scores(scores, 0.999)
    case_near_one = bool(
        near_one == 0.0 and int(np.count_nonzero(scores > near_one)) == 99
    )
    invalid_targets = [
        0.0, 1.0, -0.1, 1.2, float("nan"), float("inf"), True, "0.1", None,
    ]
    target_rejects = [
        _expect_error(lambda val=val: fit_threshold_from_scores(scores, val))
        for val in invalid_targets
    ]
    invalid_scores = [
        np.array([], dtype=np.float64),
        np.zeros((2, 2), dtype=np.float64),
        np.array([1.0, float("nan")]),
        np.array([1.0, float("inf")]),
        np.array(["a", "b"]),
        True,
    ]
    score_rejects = [
        _expect_error(
            lambda arr=arr: fit_threshold_from_scores(arr, 0.1)
        )
        for arr in invalid_scores
    ]
    metrics = {
        "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
        "exact_k_cut_case": case_main,
        "k_zero_uses_max_case": case_k0,
        "conservative_tie_case": case_ties,
        "all_equal_safe_case": case_all_equal,
        "near_one_boundary_case": case_near_one,
        "invalid_target_fpr_count": len(invalid_targets),
        "invalid_target_fpr_all_rejected": all(target_rejects),
        "invalid_scores_count": len(invalid_scores),
        "invalid_scores_all_rejected": all(score_rejects),
    }
    passed = bool(
        case_main and case_k0 and case_ties and case_all_equal
        and case_near_one and all(target_rejects) and all(score_rejects)
    )
    return {"name": "threshold_rule_contract", "passed": passed, "metrics": metrics}


def make_m3b_kappa_check(config, simulator, seeds, clean_obs):
    """Verify M3b kappa=None/binomial and finite complex kappa behavior."""
    params = config["params"]
    clean_subset = slice_obs(clean_obs, min(256, clean_obs["D"].shape[0]))
    binomial_caller = M3bCaller()
    details_bin = binomial_caller.score_details(clean_subset)
    scores_bin_clean = details_bin["score"]
    complex_result = simulate_null(
        simulator, config["pipeline"], 500, seeds["m3b_complex"],
        regime="complex", wbc_depth=0,
    )
    complex_obs = complex_result["obs"]
    kappa_complex = get_scenario_kappa(params, "complex")
    beta_caller = M3bCaller(kappa=kappa_complex)
    details_beta = beta_caller.score_details(complex_obs)
    scores_beta = details_beta["score"]
    scores_bin_complex = binomial_caller.score(complex_obs)
    different = int(
        np.count_nonzero(np.abs(scores_beta - scores_bin_complex) > 1e-12)
    )
    invalid_kappas = [0, -1, -0.5, float("nan"), float("inf"), True, "4"]
    kappa_rejects = [
        _expect_error(lambda val=val: M3bCaller(kappa=val))
        for val in invalid_kappas
    ]
    metrics = {
        "clean_kappa_effective": details_bin["kappa_effective"],
        "clean_mode_is_binomial": details_bin["kappa_effective"] == "binomial",
        "clean_score_finite": bool(np.all(np.isfinite(scores_bin_clean))),
        "clean_score_shape": list(scores_bin_clean.shape),
        "complex_kappa_configured": kappa_complex,
        "complex_kappa_effective": details_beta["kappa_effective"],
        "complex_kappa_effective_matches": bool(
            isinstance(details_beta["kappa_effective"], float)
            and details_beta["kappa_effective"] == float(kappa_complex)
        ),
        "complex_smoke_n": 500,
        "complex_smoke_seed": int(seeds["m3b_complex"]),
        "complex_smoke_wbc_depth": 0,
        "complex_score_finite": bool(np.all(np.isfinite(scores_beta))),
        "complex_score_shape": list(scores_beta.shape),
        "complex_score_max": float(np.max(scores_beta)),
        "samples_differing_from_binomial": different,
        "theta_grid_points": int(beta_caller.theta_grid_points),
        "theta_grid_log10_range": list(beta_caller.theta_grid_log10_range),
        "invalid_kappa_count": len(invalid_kappas),
        "invalid_kappa_all_rejected": all(kappa_rejects),
    }
    passed = bool(
        metrics["clean_mode_is_binomial"]
        and metrics["clean_score_finite"]
        and metrics["clean_score_shape"][0] == clean_subset["D"].shape[0]
        and metrics["complex_kappa_effective_matches"]
        and metrics["complex_score_finite"]
        and metrics["complex_score_shape"] == [500]
        and metrics["theta_grid_points"] == params["theta_grid_points"]
        and tuple(metrics["theta_grid_log10_range"])
        == tuple(params["theta_grid_log10_range"])
        and all(kappa_rejects)
    )
    return {
        "name": "m3b_kappa_and_binomial_mode",
        "passed": passed,
        "metrics": metrics,
    }
