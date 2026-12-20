#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_probit_numeric.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of Probit LoD95 numeric correctness:
#            synthetic known-LoD recovery, statsmodels binomial Probit
#            reference agreement, formula inversion, equivalent VAF and
#            reproducible 500-iteration bootstrap 95% CI.
# Inputs   : Loaded evaluation config (pipeline bootstrap_iters, seeds).
# Outputs  : Check record with synthetic counts, fitted result, reference
#            statsmodels fit, diffs and bootstrap timings.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_probit_numeric import (
#                check_probit_numeric_reference_and_bootstrap,
#            )
# Notes    : Synthetic counts are generated with a fixed derived seed and
#            stored in metrics so verification can independently refit them.
# ============================================================================

from __future__ import annotations

import math
import time

import numpy as np
import statsmodels.api as sm
from scipy.special import ndtr
from scipy.stats import norm

from lib.evaluation import probit_lod95
from lib.simulator_common import find_nonfinite

SYNTH_TF_PPM = [10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 640.0]
SYNTH_N = 2000
TRUE_BETA1 = 1.5
TRUE_LOD_PPM = 100.0
XS_PARAMS_TOL = 1e-6
XS_LOD_REL_TOL = 1e-8
THEORY_LOD_REL_TOL = 0.10


def _synthetic_probit_case(seed):
    """Generate binomial counts from a known Probit curve (LoD95 = 100 ppm)."""
    target_z = float(norm.ppf(0.95))
    beta0 = target_z - TRUE_BETA1 * math.log10(TRUE_LOD_PPM)
    tf = np.asarray(SYNTH_TF_PPM, dtype=np.float64)
    totals = np.full(tf.size, SYNTH_N, dtype=np.int64)
    probs = ndtr(beta0 + TRUE_BETA1 * np.log10(tf))
    rng = np.random.default_rng(int(seed))
    counts = rng.binomial(totals, probs)
    return {
        "tf_ppm": tf.tolist(),
        "detected_counts": [int(x) for x in counts.tolist()],
        "n_per_grid": [int(x) for x in totals.tolist()],
        "response_rates": [
            float(k) / float(n)
            for k, n in zip(counts.tolist(), totals.tolist())
        ],
        "true_beta0": float(beta0),
        "true_beta1": float(TRUE_BETA1),
        "theoretical_lod95_ppm": float(TRUE_LOD_PPM),
        "target_response": 0.95,
        "target_z": target_z,
        "seed": int(seed),
    }


def _statsmodels_probit(tf_ppm, counts, totals):
    """Fit binomial Probit GLM via statsmodels for independent reference."""
    x = np.log10(np.asarray(tf_ppm, dtype=np.float64))
    exog = np.column_stack([np.ones_like(x), x])
    k_arr = np.asarray(counts, dtype=np.float64)
    n_arr = np.asarray(totals, dtype=np.float64)
    endog = np.column_stack([k_arr, n_arr - k_arr])
    family = sm.families.Binomial(link=sm.families.links.Probit())
    fit = sm.GLM(endog, exog, family=family).fit(maxiter=200)
    beta0, beta1 = float(fit.params[0]), float(fit.params[1])
    target_z = float(norm.ppf(0.95))
    lod = float(10.0 ** ((target_z - beta0) / beta1))
    return {
        "beta0": beta0,
        "beta1": beta1,
        "lod95_ppm": lod,
        "converged": bool(fit.converged),
        "iterations": int(fit.fit_history.get("iteration", -1))
        if isinstance(fit.fit_history, dict) else -1,
    }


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


def _numeric_checks(result, second, ref, case):
    """Compute numeric/statmodels/bootstrap checks and diff metrics."""
    target_z = float(case["target_z"])
    formula_lod = float(
        10.0 ** ((target_z - result["probit_beta0"]) / result["probit_beta1"])
    )
    beta0_diff = abs(result["probit_beta0"] - ref["beta0"])
    beta1_diff = abs(result["probit_beta1"] - ref["beta1"])
    xs_lod_rel_diff = (
        abs(result["lod95_ppm"] - ref["lod95_ppm"]) / ref["lod95_ppm"]
    )
    formula_rel_diff = (
        abs(result["lod95_ppm"] - formula_lod) / result["lod95_ppm"]
    )
    theory_rel_err = (
        abs(result["lod95_ppm"] - case["theoretical_lod95_ppm"])
        / case["theoretical_lod95_ppm"]
    )
    expected_vaf = result["lod95_ppm"] * 1e-6 * 0.5 * 100.0
    vaf_rel_diff = (
        abs(result["equivalent_vaf_pct"] - expected_vaf) / expected_vaf
    )
    ci_low = result["lod95_ci_low_ppm"]
    ci_high = result["lod95_ci_high_ppm"]
    ci_reproducible = bool(
        ci_low == second["lod95_ci_low_ppm"]
        and ci_high == second["lod95_ci_high_ppm"]
        and result["bootstrap_success"] == second["bootstrap_success"]
        and result["lod95_ppm"] == second["lod95_ppm"]
    )
    iters = result["bootstrap_iters"]
    checks = {
        "status_ok": bool(result["lod95_status"] == "ok"),
        "probit_converged": bool(result["probit_converged"] is True),
        "selected_all_transition_points": bool(
            result["selected_indices"] == list(range(len(SYNTH_TF_PPM)))
        ),
        "beta0_matches_statsmodels": bool(beta0_diff <= XS_PARAMS_TOL),
        "beta1_matches_statsmodels": bool(beta1_diff <= XS_PARAMS_TOL),
        "lod_matches_statsmodels_formula": bool(
            xs_lod_rel_diff <= XS_LOD_REL_TOL
        ),
        "formula_inversion_consistent": bool(formula_rel_diff <= 1e-12),
        "lod_within_10pct_of_truth": bool(theory_rel_err <= THEORY_LOD_REL_TOL),
        "equivalent_vaf_matches": bool(vaf_rel_diff <= 1e-12),
        "bootstrap_counts_sum": bool(
            result["bootstrap_success"] + result["bootstrap_failed"] == iters
        ),
        "bootstrap_has_success": bool(result["bootstrap_success"] > 0),
        "bootstrap_ci_finite_ordered": bool(
            ci_low is not None and ci_high is not None
            and math.isfinite(ci_low) and math.isfinite(ci_high)
            and ci_low <= ci_high
        ),
        "bootstrap_ci_brackets_point": bool(
            ci_low is not None and ci_high is not None
            and ci_low <= result["lod95_ppm"] <= ci_high
        ),
        "bootstrap_reproducible_same_seed": ci_reproducible,
        "no_nonfinite_values": bool(not find_nonfinite(result)),
        "statsmodels_converged": bool(ref["converged"]),
    }
    diffs = {
        "beta0_abs_diff": beta0_diff,
        "beta1_abs_diff": beta1_diff,
        "lod_vs_statsmodels_rel_diff": xs_lod_rel_diff,
        "formula_inversion_rel_diff": formula_rel_diff,
        "lod_vs_theory_rel_error": theory_rel_err,
        "equivalent_vaf_rel_diff": vaf_rel_diff,
    }
    return checks, diffs, ci_low, ci_high, ci_reproducible


def check_probit_numeric_reference_and_bootstrap(config):
    """Validate synthetic recovery, statsmodels agreement and bootstrap CI."""
    params = config["params"]
    seeds = params["seeds"]
    case = _synthetic_probit_case(seeds["probit_synthetic_counts"])
    iters = int(params["bootstrap_iters"])
    boot_seed = int(seeds["probit_bootstrap"])
    start = time.perf_counter()
    result = probit_lod95(
        case["tf_ppm"], case["detected_counts"], case["n_per_grid"],
        bootstrap_iters=iters, seed=boot_seed,
        project_root=config["project_root"],
    )
    elapsed = time.perf_counter() - start
    second = probit_lod95(
        case["tf_ppm"], case["detected_counts"], case["n_per_grid"],
        bootstrap_iters=iters, seed=boot_seed,
        project_root=config["project_root"],
    )
    ref = _statsmodels_probit(
        case["tf_ppm"], case["detected_counts"], case["n_per_grid"]
    )
    checks, diffs, ci_low, ci_high, ci_reproducible = _numeric_checks(
        result, second, ref, case
    )
    metrics = {
        "synthetic_case": case,
        "probit_result": _probit_call_summary(result),
        "statsmodels_reference": ref,
        "diffs": diffs,
        "bootstrap": {
            "iters": iters,
            "seed": boot_seed,
            "success": result["bootstrap_success"],
            "failed": result["bootstrap_failed"],
            "ci_low_ppm": ci_low,
            "ci_high_ppm": ci_high,
            "reproducible_same_seed": ci_reproducible,
            "elapsed_s_first_call": float(elapsed),
        },
        "checks": checks,
    }
    return {
        "name": "probit_numeric_reference_and_bootstrap",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
