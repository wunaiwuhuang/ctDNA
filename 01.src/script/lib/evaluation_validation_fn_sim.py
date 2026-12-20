#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_fn_sim.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation simulated validation of FN attribution and
#            theoretical physical-zero checks: clean M3a cohort (n=2000,
#            TF=100ppm) and complex WBC-300 M3b(kappa=4) cohort comparing
#            pre-filter vs kept theoretical zero probabilities.
# Inputs   : Loaded evaluation config, simulator, and ctx["fpr"] thresholds.
# Outputs  : Check record with counts, identities, theoretical/empirical values
#            and pre/kept WBC comparison metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_fn_sim import (
#                check_fn_simulated_and_theoretical_zero,
#            )
# Notes    : Fixed derived seeds (50xx offsets) are disjoint from 03/04
#            seeds; complex M3b threshold uses a complex null smoke cohort
#            (n=2000, tf=0) and is not part of the formal FPR acceptance check.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import build_statistical_caller
from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    check_theoretical_zero,
)

SIM_N = 2000
SIM_TF = 100e-6
SIM_TOLERANCE = 0.05


def _simulate_cohort(simulator, scenario, n_samples, tf, seed):
    """Simulate one cohort from a resolved evaluation scenario."""
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(scenario["K"]),
        tf=float(tf),
        seed=int(seed),
        input_ng=float(scenario["input_ng"]),
        umi_mode=scenario["umi_mode"],
        tracking_mode=scenario["tracking_mode"],
        regime=scenario["regime"],
        wbc_depth=int(scenario["wbc_depth"]),
    )


def _identity_metrics(attribution, theory_check):
    """Extract common identity/theory pass flags and scalar metrics."""
    identity_checks = attribution["identity_checks"]
    return {
        "identities_ok": bool(attribution["identities_ok"]),
        "count_identities_ok": bool(
            identity_checks["fn_total_equals_phys_plus_algo"]
            and identity_checks["counts_sum_to_n_pos"]
            and identity_checks["physical_zero_split"]
            and identity_checks["molecule_present_split"]
        ),
        "fnr_identity_abs_error": float(
            identity_checks["fnr_identity_abs_error"]
        ),
        "fnr_identity_within_tol": bool(
            identity_checks["fnr_identity_abs_error"] <= 1e-12
        ),
        "share_identity_ok": bool(
            not attribution["share_defined"]
            or identity_checks["share_identity_abs_error"] <= 1e-12
        ),
        "fnr_total_equals_phys_plus_algo": bool(
            attribution["fnr_total"] is not None
            and abs(
                attribution["fnr_total"]
                - (attribution["fnr_phys"] + attribution["fnr_algo"])
            ) <= 1e-12
        ),
        "theory_recompute_max_abs_diff": attribution[
            "max_truth_vs_recomputed_diff"
        ],
        "theory_recompute_within_1e9": bool(
            attribution["max_truth_vs_recomputed_diff"] is not None
            and attribution["max_truth_vs_recomputed_diff"] <= 1e-9
        ),
        "truth_theory_fields_present": attribution[
            "truth_theory_fields_present"
        ],
        "empirical_zero_prob": attribution["empirical_zero_prob"],
        "theoretical_zero_prob": attribution["theoretical_zero_prob"],
        "theoretical_zero_prob_pre_filter": attribution[
            "theoretical_zero_prob_pre_filter"
        ],
        "theory_minus_empirical": attribution["theory_minus_empirical"],
        "abs_theory_minus_empirical": attribution[
            "abs_theory_minus_empirical"
        ],
        "theory_within_tolerance": bool(
            attribution["theory_within_tolerance"]
        ),
        "check_theoretical_passed": bool(theory_check["passed"]),
        "check_theoretical_absolute_diff": theory_check["absolute_diff"],
        "check_theoretical_max_diff": theory_check[
            "max_truth_vs_recomputed_diff"
        ],
        "check_theoretical_pre_minus_kept": theory_check[
            "theoretical_pre_minus_kept"
        ],
    }


def _attribution_core_fields(attribution):
    """Extract common FN counts and rates from an attribution payload."""
    keys = (
        "n_pos", "n_physical_zero", "n_molecule_present", "fn_phys",
        "fn_algo", "tp_true", "lucky_fp", "fn_total", "fnr_total",
        "fnr_phys", "fnr_algo", "sens_cond", "share_phys", "share_algo",
        "share_defined", "note",
    )
    return {key: attribution[key] for key in keys}


def _common_checks(metrics):
    """Build identity/theory checks shared by clean and complex cohorts."""
    return {
        "identities_ok": metrics["identities_ok"],
        "count_identities_ok": metrics["count_identities_ok"],
        "fnr_identity_within_tol": metrics["fnr_identity_within_tol"],
        "theory_recompute_within_1e9": metrics["theory_recompute_within_1e9"],
        "theory_within_tolerance": metrics["theory_within_tolerance"],
        "check_theoretical_passed": metrics["check_theoretical_passed"],
        "n_pos_matches_sim": bool(metrics["n_pos"] == SIM_N),
    }


def _clean_metrics(config, ctx):
    """Attribute FNs on a clean n=2000 TF=100ppm cohort using M3a threshold."""
    if not ctx.get("fpr"):
        raise EvaluationError("clean FPR context/thresholds unavailable")
    params = config["params"]
    seeds = params["seeds"]
    scenario = config["scenario_clean"]
    batch = _simulate_cohort(
        ctx["simulator"], scenario, SIM_N, SIM_TF, seeds["fn_clean"]
    )
    obs, truth = batch["obs"], batch["truth"]
    caller = build_statistical_caller("M3a")
    threshold = float(ctx["fpr"]["thresholds"]["M3a"])
    predictions = caller.predict(obs, threshold)
    attribution = attribute_false_negatives(
        obs, truth, predictions, theoretical_tolerance=SIM_TOLERANCE
    )
    theory_check = check_theoretical_zero(
        obs, truth, tolerance=SIM_TOLERANCE
    )
    keep = np.asarray(obs["keep"], dtype=bool)
    metrics = {
        "model": "M3a",
        "threshold_from_clean_calibration_null": threshold,
        "seed": int(seeds["fn_clean"]),
        "n_samples": SIM_N,
        "tf_ppm": SIM_TF * 1e6,
        "regime": "clean",
        "wbc_depth": int(scenario["wbc_depth"]),
        "keep_all_true": bool(np.all(keep)),
        "n_keep_false_loci": int(np.sum(~keep)),
        "theoretical_tolerance": SIM_TOLERANCE,
    }
    metrics.update(_attribution_core_fields(attribution))
    metrics.update(_identity_metrics(attribution, theory_check))
    checks = _common_checks(metrics)
    checks["pre_equals_kept_without_wbc"] = bool(
        abs(
            metrics["theoretical_zero_prob_pre_filter"]
            - metrics["theoretical_zero_prob"]
        ) <= 1e-12
    )
    return metrics, checks


def _complex_metrics(config, ctx):
    """Evaluate complex WBC-300 cohort and pre/kept theory difference."""
    params = config["params"]
    seeds = params["seeds"]
    scenario = config["scenario_complex"]
    null_batch = _simulate_cohort(
        ctx["simulator"], scenario, SIM_N, 0.0, seeds["complex_null_smoke"]
    )
    caller = build_statistical_caller("M3b", kappa=scenario["kappa"])
    threshold = float(
        caller.fit_threshold(null_batch["obs"], params["target_fpr"])
    )
    batch = _simulate_cohort(
        ctx["simulator"], scenario, SIM_N, SIM_TF, seeds["fn_complex"]
    )
    obs, truth = batch["obs"], batch["truth"]
    predictions = caller.predict(obs, threshold)
    attribution = attribute_false_negatives(
        obs, truth, predictions, theoretical_tolerance=SIM_TOLERANCE
    )
    theory_check = check_theoretical_zero(
        obs, truth, tolerance=SIM_TOLERANCE
    )
    keep = np.asarray(obs["keep"], dtype=bool)
    n_keep_false = int(keep.size - int(np.sum(keep)))
    truth_kept_mean = float(np.mean(truth["theoretical_zero_prob"]))
    truth_pre_mean = float(np.mean(truth["theoretical_zero_prob_pre_filter"]))
    metrics = {
        "model": "M3b",
        "kappa": scenario["kappa"],
        "null_smoke_seed": int(seeds["complex_null_smoke"]),
        "null_smoke_n": SIM_N,
        "threshold_from_complex_null_smoke": threshold,
        "seed": int(seeds["fn_complex"]),
        "n_samples": SIM_N,
        "tf_ppm": SIM_TF * 1e6,
        "regime": "complex",
        "wbc_depth": int(scenario["wbc_depth"]),
        "n_loci_total": int(keep.size),
        "n_keep_true": int(np.sum(keep)),
        "n_keep_false_loci": n_keep_false,
        "truth_theory_kept_mean": truth_kept_mean,
        "truth_theory_pre_mean": truth_pre_mean,
        "truth_pre_less_than_kept": bool(truth_pre_mean < truth_kept_mean),
        "theoretical_tolerance": SIM_TOLERANCE,
    }
    metrics.update(_attribution_core_fields(attribution))
    metrics.update(_identity_metrics(attribution, theory_check))
    checks = _common_checks(metrics)
    checks["wbc_removed_loci_present"] = bool(n_keep_false > 0)
    checks["pre_less_than_kept_theory"] = bool(
        truth_pre_mean < truth_kept_mean
        and metrics["theoretical_zero_prob_pre_filter"]
        < metrics["theoretical_zero_prob"]
        and metrics["check_theoretical_pre_minus_kept"] < 0.0
    )
    checks["truth_matches_recomputed_means"] = bool(
        abs(truth_kept_mean - metrics["theoretical_zero_prob"]) <= 1e-12
        and abs(
            truth_pre_mean - metrics["theoretical_zero_prob_pre_filter"]
        ) <= 1e-12
    )
    return metrics, checks


def check_fn_simulated_and_theoretical_zero(config, ctx):
    """Run clean M3a and complex WBC-300 M3b FN/theory validation checks."""
    clean_metrics, clean_checks = _clean_metrics(config, ctx)
    complex_metrics, complex_checks = _complex_metrics(config, ctx)
    checks = {
        **{"clean_" + key: value for key, value in clean_checks.items()},
        **{"complex_" + key: value for key, value in complex_checks.items()},
    }
    metrics = {
        "clean": clean_metrics,
        "complex_wbc300": complex_metrics,
        "tolerance": SIM_TOLERANCE,
        "checks": checks,
    }
    return {
        "name": "fn_attribution_simulated_and_theoretical_zero",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
