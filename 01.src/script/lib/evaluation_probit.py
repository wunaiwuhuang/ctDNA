#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_probit.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Public Probit LoD95 implementation: boundary classification,
#            binomial Probit GLM fit on transition-region grid points,
#            formula inversion, algebraic boundary marking and reproducible
#            vectorized within-grid binomial Bootstrap 95% CI.
# Inputs   : Positive TF grid (ppm), detected counts, n per grid, target
#            response (default 0.95), bootstrap_iters/seed (pipeline defaults).
# Outputs  : JSON-safe result dict with LoD95, CI, status/note, beta, bootstrap
#            success/failure counts and provenance fields.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation import probit_lod95
# Notes    : TF=0/nonpositive/nonfinite grid entries are rejected with
#            EvaluationError; fit failures return not_estimable (no exception).
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.evaluation_common import (
    EvaluationError,
    validate_nonnegative_int,
)
from lib.evaluation_config import load_evaluation_config
from lib.evaluation_probit_core import (
    classify_lod_status,
    fit_probit_batch,
)

HETEROZYGOUS_C = 0.5
BOOTSTRAP_PERCENTILES = (2.5, 97.5)


def _resolve_defaults(bootstrap_iters, seed, project_root):
    """Resolve missing bootstrap_iters/seed from pipeline defaults."""
    if bootstrap_iters is None or seed is None:
        params = load_evaluation_config(project_root)["params"]
        if bootstrap_iters is None:
            bootstrap_iters = params["bootstrap_iters"]
        if seed is None:
            seed = params["seed"]
    iters = validate_nonnegative_int(bootstrap_iters, "bootstrap_iters")
    seed_value = validate_nonnegative_int(seed, "seed")
    return iters, seed_value


def _base_result(info, bootstrap_iters, seed):
    """Build the common probit result skeleton from classification output."""
    return {
        "tf_grid_positive": list(info["tf_grid_positive"]),
        "detected_counts": list(info["detected_counts"]),
        "n_per_grid": list(info["n_per_grid"]),
        "response_rates": list(info["response_rates"]),
        "core_indices": list(info["core_indices"]),
        "selected_indices": list(info["selected_indices"]),
        "lod95_ppm": None,
        "lod95_ci_low_ppm": None,
        "lod95_ci_high_ppm": None,
        "equivalent_vaf_pct": None,
        "lod95_status": "not_estimable",
        "lod95_status_note": "",
        "probit_beta0": None,
        "probit_beta1": None,
        "probit_converged": False,
        "bootstrap_iters": int(bootstrap_iters),
        "bootstrap_success": 0,
        "bootstrap_failed": 0,
        "bootstrap_percentiles": list(BOOTSTRAP_PERCENTILES),
        "target_response": float(info["target_response"]),
        "target_z": float(info["target_z"]),
        "seed": int(seed),
        "fit_method": "not_run",
        "equivalent_vaf_conversion": "lod95_ppm * 1e-6 * 0.5 * 100",
    }


def _finalize_lod(result, lod_ppm):
    """Set lod95_ppm and equivalent heterozygous VAF percent (if any)."""
    if lod_ppm is None:
        result["lod95_ppm"] = None
        result["equivalent_vaf_pct"] = None
        return
    value = float(lod_ppm)
    if not math.isfinite(value) or value <= 0.0:
        raise EvaluationError("computed lod95_ppm is not finite positive")
    result["lod95_ppm"] = value
    result["equivalent_vaf_pct"] = value * 1e-6 * HETEROZYGOUS_C * 100.0


def _bootstrap_ci(x_sel, k_sel, n_sel, target_z, iters, seed):
    """Compute within-grid binomial bootstrap LoD95 percentile CI."""
    rng = np.random.default_rng(int(seed))
    p_hat = k_sel.astype(np.float64) / n_sel.astype(np.float64)
    draws = rng.binomial(
        n_sel.astype(np.int64), p_hat, size=(int(iters), int(k_sel.size))
    )
    n_draw = np.broadcast_to(n_sel.astype(np.float64), draws.shape)
    fit = fit_probit_batch(x_sel, draws, n_draw, max_iter=80, tol=1e-8)
    beta0, beta1 = fit["beta0"], fit["beta1"]
    valid = (
        fit["converged"]
        & np.isfinite(beta0)
        & np.isfinite(beta1)
        & (beta1 > 0.0)
    )
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        log10_lod = np.where(valid, (target_z - beta0) / beta1, np.nan)
        lod_values = np.power(10.0, log10_lod)
    ok = valid & np.isfinite(lod_values) & (lod_values > 0.0)
    success = int(np.sum(ok))
    failed = int(iters) - success
    if success == 0:
        return None, None, success, failed, "bootstrap_all_failed"
    low, high = np.percentile(
        lod_values[ok], list(BOOTSTRAP_PERCENTILES), method="linear"
    )
    low_val, high_val = float(low), float(high)
    if not (math.isfinite(low_val) and math.isfinite(high_val)):
        return None, None, success, failed, "bootstrap_ci_nonfinite"
    return low_val, high_val, success, failed, "bootstrap_ok"


def _fit_selected(result, info, bootstrap_iters, seed):
    """Fit selected grid points, classify algebraic bounds, run bootstrap."""
    tf = np.asarray(info["tf_grid_positive"], dtype=np.float64)
    detected = np.asarray(info["detected_counts"], dtype=np.int64)
    totals = np.asarray(info["n_per_grid"], dtype=np.int64)
    selected = list(info["selected_indices"])
    target_z = float(info["target_z"])
    result["fit_method"] = "fisher_scoring_probit_no_fit"
    if len(selected) < 2:
        result["lod95_status"] = "not_estimable"
        result["lod95_status_note"] = "insufficient_fit_points_after_transition_selection"
        return
    x_sel = np.log10(tf[selected])
    k_sel = detected[selected]
    n_sel = totals[selected]
    fit = fit_probit_batch(
        x_sel, k_sel, n_sel, max_iter=150, tol=1e-11
    )
    beta0 = float(fit["beta0"][0])
    beta1 = float(fit["beta1"][0])
    converged = bool(fit["converged"][0])
    finite = bool(math.isfinite(beta0) and math.isfinite(beta1))
    result["probit_beta0"] = beta0 if finite else None
    result["probit_beta1"] = beta1 if finite else None
    result["probit_converged"] = bool(converged and finite)
    result["fit_method"] = "fisher_scoring_probit"
    if not (converged and finite):
        result["lod95_status"] = "not_estimable"
        result["lod95_status_note"] = (
            "probit_fit_not_converged_or_separation"
        )
        return
    if beta1 <= 0.0:
        result["lod95_status"] = "not_estimable"
        result["lod95_status_note"] = "probit_beta1_nonpositive"
        return
    log10_lod = (target_z - beta0) / beta1
    if not math.isfinite(log10_lod):
        result["lod95_status"] = "not_estimable"
        result["lod95_status_note"] = "nonfinite_log10_lod95"
        return
    log_tf_min = float(np.log10(tf.min()))
    log_tf_max = float(np.log10(tf.max()))
    if log10_lod > log_tf_max:
        result["lod95_status"] = "boundary_gt_max"
        result["lod95_status_note"] = "extrapolated_lod95_above_tf_max_clipped"
        _finalize_lod(result, tf.max())
        return
    if log10_lod < log_tf_min:
        result["lod95_status"] = "boundary_lt_min"
        result["lod95_status_note"] = "extrapolated_lod95_below_tf_min_clipped"
        _finalize_lod(result, tf.min())
        return
    result["lod95_status"] = "ok"
    result["lod95_status_note"] = "fit_ok"
    _finalize_lod(result, float(10.0 ** log10_lod))
    if bootstrap_iters <= 0:
        result["lod95_status_note"] = "fit_ok;bootstrap_iters_zero"
        return
    low, high, success, failed, boot_note = _bootstrap_ci(
        x_sel, k_sel, n_sel, target_z, bootstrap_iters, seed
    )
    result["bootstrap_success"] = int(success)
    result["bootstrap_failed"] = int(failed)
    result["lod95_ci_low_ppm"] = low
    result["lod95_ci_high_ppm"] = high
    result["lod95_status_note"] = "fit_ok;" + boot_note


def probit_lod95(
    tf_ppm,
    detected_counts,
    n_per_grid,
    target_response=0.95,
    bootstrap_iters=None,
    seed=None,
    project_root=None,
):
    """Compute Probit LoD95 with boundary status and Bootstrap 95% CI.

    Model: ``Phi^{-1}(pi_g) = beta0 + beta1*log10(tf_ppm_g)`` fitted by
    binomial Probit Fisher scoring on transition-region grid points.
    LoD95 = ``10**((Phi^{-1}(target_response)-beta0)/beta1)``. Grid rates are
    checked against ``target_response`` first: max rate < target ->
    boundary_gt_max (LoD = max TF); min rate >= target -> boundary_lt_min
    (LoD = min TF). Fit failures (separation, non-convergence, beta1 <= 0)
    return ``not_estimable`` without raising. Post-fit LoD outside [min,max]
    is clipped to the grid boundary and marked boundary_gt_max/boundary_lt_min
    with beta diagnostics retained. Bootstrap resamples k*_g ~
    Binomial(n_g, k_g/n_g) on selected fit points using ``seed``; CI is None
    unless status == "ok". Invalid inputs raise ``EvaluationError``.
    """
    iters, seed_value = _resolve_defaults(bootstrap_iters, seed, project_root)
    info = classify_lod_status(
        tf_ppm, detected_counts, n_per_grid, target_response
    )
    result = _base_result(info, iters, seed_value)
    status = info["boundary_status"]
    if status == "boundary_gt_max":
        result["lod95_status"] = "boundary_gt_max"
        result["lod95_status_note"] = (
            "max_response_rate_below_target;lod95_set_to_max_tf"
        )
        result["fit_method"] = "boundary_precheck_no_fit"
        result["selected_indices"] = []
        _finalize_lod(result, max(info["tf_grid_positive"]))
        return result
    if status == "boundary_lt_min":
        result["lod95_status"] = "boundary_lt_min"
        result["lod95_status_note"] = (
            "min_response_rate_at_or_above_target;lod95_set_to_min_tf"
        )
        result["fit_method"] = "boundary_precheck_no_fit"
        result["selected_indices"] = []
        _finalize_lod(result, min(info["tf_grid_positive"]))
        return result
    result["lod95_status_note"] = info["note"]
    _fit_selected(result, info, iters, seed_value)
    return result
