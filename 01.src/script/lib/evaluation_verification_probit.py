#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification_probit.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of Probit LoD95 evidence: refit the
#            recorded synthetic counts with statsmodels and check formula;
#            generate a fresh synthetic count case (verification seed 5012)
#            and compare probit_lod95 to statsmodels, test bootstrap CI
#            reproducibility; independently check boundary/separation states.
# Inputs   : Loaded evaluation config and validation JSON dict.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification_probit import (
#                check_independent_probit_reference_and_boundaries,
#            )
# Notes    : Independent code path: does not import validation generator
#            modules; statsmodels GLM is the external reference.
# ============================================================================

from __future__ import annotations

import math

import numpy as np
import statsmodels.api as sm
from scipy.special import ndtr
from scipy.stats import norm

from lib.evaluation import probit_lod95
from lib.simulator_common import find_nonfinite

VERIFY_BETA0 = -1.0
VERIFY_BETA1 = 1.2
VERIFY_TF_PPM = [5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 640.0]
VERIFY_N = 2000
VERIFY_BOOT_ITERS = 200


def _formula_lod(beta0, beta1, target_response=0.95):
    """Compute Probit LoD95 from beta coefficients and target response."""
    return float(
        10.0 ** ((float(norm.ppf(target_response)) - beta0) / beta1)
    )


def _statsmodels_fit(tf_ppm, counts, totals):
    """Independent statsmodels binomial Probit GLM reference fit."""
    x = np.log10(np.asarray(tf_ppm, dtype=np.float64))
    exog = np.column_stack([np.ones_like(x), x])
    k = np.asarray(counts, dtype=np.float64)
    n = np.asarray(totals, dtype=np.float64)
    fit = sm.GLM(
        np.column_stack([k, n - k]), exog,
        family=sm.families.Binomial(link=sm.families.links.Probit()),
    ).fit(maxiter=200)
    beta0, beta1 = float(fit.params[0]), float(fit.params[1])
    return {
        "beta0": beta0,
        "beta1": beta1,
        "lod95_ppm": _formula_lod(beta0, beta1),
        "converged": bool(fit.converged),
    }


def _finding_metrics(validation):
    """Return named check dict from validation payload."""
    return {
        item.get("name"): item for item in validation.get("checks", [])
        if isinstance(item, dict)
    }


def _verify_recorded_probit(config, validation):
    """Refit recorded synthetic counts and check recorded probit metrics."""
    by_name = _finding_metrics(validation)
    probit_check = by_name.get("probit_numeric_reference_and_bootstrap", {})
    metrics = probit_check.get("metrics", {})
    case = metrics.get("synthetic_case", {})
    recorded = metrics.get("probit_result", {})
    ref = _statsmodels_fit(
        case["tf_ppm"], case["detected_counts"], case["n_per_grid"]
    )
    beta0_diff = abs(recorded["probit_beta0"] - ref["beta0"])
    beta1_diff = abs(recorded["probit_beta1"] - ref["beta1"])
    lod_rel = (
        abs(recorded["lod95_ppm"] - ref["lod95_ppm"]) / ref["lod95_ppm"]
    )
    formula_rel = (
        abs(
            recorded["lod95_ppm"]
            - _formula_lod(recorded["probit_beta0"], recorded["probit_beta1"])
        )
        / recorded["lod95_ppm"]
    )
    bootstrap = metrics.get("bootstrap", {})
    checks = {
        "recorded_statsmodels_matches_beta0": bool(beta0_diff <= 1e-6),
        "recorded_statsmodels_matches_beta1": bool(beta1_diff <= 1e-6),
        "recorded_statsmodels_matches_lod": bool(lod_rel <= 1e-8),
        "recorded_formula_inversion_matches": bool(formula_rel <= 1e-12),
        "recorded_status_ok": bool(recorded.get("lod95_status") == "ok"),
        "recorded_bootstrap_reproducible": bool(
            bootstrap.get("reproducible_same_seed") is True
        ),
        "recorded_bootstrap_success_positive": bool(
            bootstrap.get("success", 0) > 0
            and bootstrap.get("success") + bootstrap.get("failed")
            == bootstrap.get("iters")
        ),
        "recorded_no_nonfinite": bool(not find_nonfinite(metrics)),
    }
    return checks, {
        "statsmodels_refit": ref,
        "beta0_abs_diff": beta0_diff,
        "beta1_abs_diff": beta1_diff,
        "lod_rel_diff": lod_rel,
        "formula_rel_diff": formula_rel,
    }


def _verify_new_synthetic(config):
    """Generate fresh synthetic counts and verify Probit fit/bootstrap."""
    seeds = config["params"]["seeds"]
    target_z = float(norm.ppf(0.95))
    tf = np.asarray(VERIFY_TF_PPM, dtype=np.float64)
    totals = np.full(tf.size, VERIFY_N, dtype=np.int64)
    probs = ndtr(VERIFY_BETA0 + VERIFY_BETA1 * np.log10(tf))
    rng = np.random.default_rng(int(seeds["verify_probit_synthetic"]))
    counts = rng.binomial(totals, probs)
    boot_seed = int(seeds["verify_bootstrap"])
    result = probit_lod95(
        tf.tolist(), counts.tolist(), totals.tolist(),
        bootstrap_iters=VERIFY_BOOT_ITERS, seed=boot_seed,
        project_root=config["project_root"],
    )
    repeat = probit_lod95(
        tf.tolist(), counts.tolist(), totals.tolist(),
        bootstrap_iters=VERIFY_BOOT_ITERS, seed=boot_seed,
        project_root=config["project_root"],
    )
    ref = _statsmodels_fit(tf, counts, totals)
    beta0_diff = abs(result["probit_beta0"] - ref["beta0"])
    beta1_diff = abs(result["probit_beta1"] - ref["beta1"])
    lod_rel = abs(result["lod95_ppm"] - ref["lod95_ppm"]) / ref["lod95_ppm"]
    truth_lod = _formula_lod(VERIFY_BETA0, VERIFY_BETA1)
    theory_err = abs(result["lod95_ppm"] - truth_lod) / truth_lod
    ci_repro = bool(
        result["lod95_ci_low_ppm"] == repeat["lod95_ci_low_ppm"]
        and result["lod95_ci_high_ppm"] == repeat["lod95_ci_high_ppm"]
        and result["bootstrap_success"] == repeat["bootstrap_success"]
    )
    checks = {
        "new_case_status_ok": bool(result["lod95_status"] == "ok"),
        "new_case_beta0_matches_statsmodels": bool(beta0_diff <= 1e-6),
        "new_case_beta1_matches_statsmodels": bool(beta1_diff <= 1e-6),
        "new_case_lod_matches_statsmodels": bool(lod_rel <= 1e-8),
        "new_case_lod_within_15pct_theory": bool(theory_err <= 0.15),
        "new_case_bootstrap_ci_reproducible": ci_repro,
        "new_case_bootstrap_counts": bool(
            result["bootstrap_success"] + result["bootstrap_failed"]
            == VERIFY_BOOT_ITERS
            and result["bootstrap_success"] > 0
        ),
        "new_case_no_nonfinite": bool(not find_nonfinite(result)),
    }
    metrics = {
        "seed": int(seeds["verify_probit_synthetic"]),
        "bootstrap_seed": boot_seed,
        "true_beta0": VERIFY_BETA0,
        "true_beta1": VERIFY_BETA1,
        "theoretical_lod95_ppm": truth_lod,
        "fitted": {
            "lod95_status": result["lod95_status"],
            "lod95_ppm": result["lod95_ppm"],
            "ci_low": result["lod95_ci_low_ppm"],
            "ci_high": result["lod95_ci_high_ppm"],
            "beta0": result["probit_beta0"],
            "beta1": result["probit_beta1"],
            "bootstrap_success": result["bootstrap_success"],
            "bootstrap_failed": result["bootstrap_failed"],
        },
        "statsmodels_refit": ref,
        "diffs": {
            "beta0_abs_diff": beta0_diff,
            "beta1_abs_diff": beta1_diff,
            "lod_rel_diff": lod_rel,
            "theory_rel_error": theory_err,
        },
    }
    return checks, metrics


def _verify_boundaries():
    """Independently check boundary and not_estimable Probit states."""
    gt_max = probit_lod95(
        [10, 20, 40], [1, 5, 10], [100, 100, 100],
        bootstrap_iters=20, seed=7,
    )
    lt_min = probit_lod95(
        [10, 20, 40], [95, 99, 100], [100, 100, 100],
        bootstrap_iters=20, seed=7,
    )
    separation = probit_lod95(
        [10, 20, 40, 80], [0, 0, 10, 10], [10, 10, 10, 10],
        bootstrap_iters=20, seed=7,
    )
    negative_slope = probit_lod95(
        [10, 20, 40, 80], [95, 90, 10, 5], [100, 100, 100, 100],
        bootstrap_iters=20, seed=7,
    )
    checks = {
        "gt_max_status_and_lod": bool(
            gt_max["lod95_status"] == "boundary_gt_max"
            and gt_max["lod95_ppm"] == 40.0
            and gt_max["lod95_ci_low_ppm"] is None
        ),
        "lt_min_status_and_lod": bool(
            lt_min["lod95_status"] == "boundary_lt_min"
            and lt_min["lod95_ppm"] == 10.0
            and lt_min["lod95_ci_high_ppm"] is None
        ),
        "separation_not_estimable": bool(
            separation["lod95_status"] == "not_estimable"
            and separation["lod95_ppm"] is None
            and separation["lod95_ci_low_ppm"] is None
        ),
        "negative_slope_not_estimable": bool(
            negative_slope["lod95_status"] == "not_estimable"
            and negative_slope["lod95_ppm"] is None
            and negative_slope["lod95_ci_low_ppm"] is None
        ),
        "boundary_outputs_finite": bool(
            not find_nonfinite([gt_max, lt_min, separation, negative_slope])
        ),
    }
    metrics = {
        "gt_max": {
            "status": gt_max["lod95_status"], "lod": gt_max["lod95_ppm"]
        },
        "lt_min": {
            "status": lt_min["lod95_status"], "lod": lt_min["lod95_ppm"]
        },
        "separation": {
            "status": separation["lod95_status"],
            "lod": separation["lod95_ppm"],
            "selected_indices": separation["selected_indices"],
        },
        "negative_slope": {
            "status": negative_slope["lod95_status"],
            "lod": negative_slope["lod95_ppm"],
            "beta1": negative_slope["probit_beta1"],
        },
    }
    return checks, metrics


def check_independent_probit_reference_and_boundaries(config, validation):
    """Independently verify recorded/new Probit fits and boundary states."""
    recorded_checks, recorded_metrics = _verify_recorded_probit(
        config, validation
    )
    new_checks, new_metrics = _verify_new_synthetic(config)
    boundary_checks, boundary_metrics = _verify_boundaries()
    checks = {
        **{"recorded_" + key if not key.startswith("recorded_") else key: value
           for key, value in recorded_checks.items()},
        **{"new_" + key if not key.startswith("new_") else key: value
           for key, value in new_checks.items()},
        **{"boundary_" + key if not key.startswith("boundary_") else key: value
           for key, value in boundary_checks.items()},
    }
    metrics = {
        "recorded_case": recorded_metrics,
        "new_synthetic_case": new_metrics,
        "boundaries": boundary_metrics,
        "checks": checks,
    }
    return {
        "name": "independent_probit_reference_and_boundaries",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
