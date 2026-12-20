#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification_evidence.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Audit recorded validation metric evidence: Probit diffs/bootstrap,
#            8-model FPR counts/band and replay against 03.callers statistical
#            results, FN mock/simulated identities/theory, TF*, interface and
#            API/finite/large-matrix checks.
# Inputs   : Loaded evaluation config and parsed validation JSON.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification_evidence import (
#                check_validation_metric_evidence,
#            )
# Notes    : Independent recomputation is performed in
#            evaluation_verification_{probit,fn_tf,helper}.py.
# ============================================================================

from __future__ import annotations

import os

from lib.simulator_common import load_json_strict

STATISTICAL_MODELS = ("M1a", "M1b", "M2", "M3a", "M3b", "M3c")


def _checks_by_name(validation):
    """Map validation check name -> check record."""
    return {
        item.get("name"): item for item in validation.get("checks", [])
        if isinstance(item, dict)
    }


def _probit_evidence(by_name):
    """Audit probit numeric and boundary check metrics."""
    probit = by_name.get("probit_numeric_reference_and_bootstrap", {})
    metrics = probit.get("metrics", {})
    diff = metrics.get("diffs", {})
    boot = metrics.get("bootstrap", {})
    boundary = by_name.get("probit_boundaries_and_invalid_inputs", {})
    bmetrics = boundary.get("metrics", {})
    cases = bmetrics.get("boundary_cases", {})
    checks = {
        "probit_check_passed": bool(probit.get("passed") is True),
        "probit_internal_checks_all_true": bool(
            all(metrics.get("checks", {}).values())
            and len(metrics.get("checks", {})) > 0
        ),
        "probit_statsmodels_diff_within_tol": bool(
            diff.get("beta0_abs_diff", 1.0) <= 1e-6
            and diff.get("beta1_abs_diff", 1.0) <= 1e-6
            and diff.get("lod_vs_statsmodels_rel_diff", 1.0) <= 1e-8
        ),
        "probit_theory_error_within_10pct": bool(
            diff.get("lod_vs_theory_rel_error", 1.0) <= 0.10
        ),
        "probit_bootstrap_reproducible": bool(
            boot.get("reproducible_same_seed") is True
            and boot.get("success", 0) > 0
            and boot.get("success", 0) + boot.get("failed", 0)
            == boot.get("iters")
        ),
        "probit_elapsed_finite": bool(
            float(boot.get("elapsed_s_first_call", 0.0)) > 0.0
        ),
        "boundary_check_passed": bool(boundary.get("passed") is True),
        "boundary_internal_checks_all_true": bool(
            all(bmetrics.get("checks", {}).values())
            and len(bmetrics.get("checks", {})) > 0
        ),
        "boundary_gt_max_case": bool(
            cases.get("boundary_gt_max", {}).get("lod95_status")
            == "boundary_gt_max"
            and cases.get("boundary_gt_max", {}).get("lod95_ppm") == 80.0
        ),
        "boundary_lt_min_case": bool(
            cases.get("boundary_lt_min", {}).get("lod95_status")
            == "boundary_lt_min"
            and cases.get("boundary_lt_min", {}).get("lod95_ppm") == 10.0
        ),
        "boundary_separation_not_estimable": bool(
            cases.get("complete_separation", {}).get("lod95_status")
            == "not_estimable"
        ),
        "boundary_invalid_all_rejected": bool(
            bmetrics.get("n_invalid_rejected") == bmetrics.get("n_invalid_total")
            and bmetrics.get("n_invalid_total", 0) > 0
        ),
    }
    summary = {
        "lod95_ppm": metrics.get("probit_result", {}).get("lod95_ppm"),
        "beta0_abs_diff": diff.get("beta0_abs_diff"),
        "beta1_abs_diff": diff.get("beta1_abs_diff"),
        "lod_vs_theory_rel_error": diff.get("lod_vs_theory_rel_error"),
        "bootstrap": boot,
    }
    return checks, summary


def _stage03_fpr_matches(config, models_fpr):
    """Compare 6 statistical model thresholds/FPRs with 03 validation JSON."""
    path = os.path.join(config["stage03_abs"], "callers_validation.json")
    stage03 = load_json_strict(path, "callers_validation.json")
    by_name = {item["name"]: item for item in stage03["checks"]}
    ref_models = by_name[
        "six_models_calibration_and_fpr_band"
    ]["metrics"]["models"]
    max_threshold_diff = 0.0
    max_test_fpr_diff = 0.0
    max_cal_fpr_diff = 0.0
    for model_id in STATISTICAL_MODELS:
        ref = ref_models[model_id]
        got = models_fpr[model_id]
        max_threshold_diff = max(
            max_threshold_diff, abs(got["threshold"] - ref["threshold"])
        )
        max_test_fpr_diff = max(
            max_test_fpr_diff, abs(got["test_fpr"] - ref["test_fpr"])
        )
        max_cal_fpr_diff = max(
            max_cal_fpr_diff, abs(got["cal_fpr"] - ref["calibration_fpr"])
        )
    return {
        "stage03_replay_matches": bool(
            max_threshold_diff <= 1e-12
            and max_test_fpr_diff <= 1e-12
            and max_cal_fpr_diff <= 1e-12
        ),
        "max_threshold_diff": max_threshold_diff,
        "max_test_fpr_diff": max_test_fpr_diff,
        "max_cal_fpr_diff": max_cal_fpr_diff,
    }


def _fpr_evidence(config, by_name):
    """Audit 8-model FPR check metrics and reproduce counts/band criteria."""
    fpr = by_name.get("eight_models_calibration_and_test_fpr", {})
    metrics = fpr.get("metrics", {})
    models = metrics.get("models", {})
    band = metrics.get("validation_band", [0.0, 0.0])
    checks = {
        "fpr_check_passed": bool(fpr.get("passed") is True),
        "eight_models_present": bool(len(models) == 8),
        "all_models_in_band_flag": bool(
            metrics.get("n_models_in_band") == 8
            and metrics.get("all_in_band") is True
        ),
        "target_fpr_pipeline": bool(metrics.get("target_fpr") == 0.01),
        "band_pipeline": bool(
            [float(x) for x in band] == [0.0075, 0.0125]
        ),
        "n_cal_test_pipeline": bool(
            metrics.get("n_calibration_null") == 10000
            and metrics.get("n_test_null") == 5000
        ),
    }
    counts_ok = True
    flag_ok = True
    for item in models.values():
        if not (
            item["cal_fp"] >= 0 and item["test_fp"] >= 0
            and abs(item["cal_fpr"] - item["cal_fp"] / 10000.0) <= 1e-12
            and abs(item["test_fpr"] - item["test_fp"] / 5000.0) <= 1e-12
            and band[0] <= item["test_fpr"] <= band[1]
            and item["cal_fpr"] <= 0.01 + 1e-12
            and item["checks"].get("predict_equals_score_gt_threshold") is True
            and item["checks"].get("test_scores_used_for_threshold_false")
            is True
            and item["test_in_band"] is True
        ):
            counts_ok = False
        if not all(item["checks"].values()):
            flag_ok = False
    checks["all_model_counts_and_band_recomputed"] = bool(counts_ok)
    checks["all_model_internal_checks_true"] = bool(flag_ok)
    if len(models) == 8:
        stage03 = _stage03_fpr_matches(config, models)
        checks["stage03_six_model_replay"] = stage03["stage03_replay_matches"]
    else:
        stage03 = {}
        checks["stage03_six_model_replay"] = False
    summary = {
        "models": {
            model_id: {
                "threshold": item["threshold"],
                "cal_fpr": item["cal_fpr"],
                "test_fpr": item["test_fpr"],
                "in_band": item["test_in_band"],
            }
            for model_id, item in models.items()
        },
        "stage03_replay": stage03,
    }
    return checks, summary


def _fn_evidence(by_name):
    """Audit FN mock and simulated attribution/theory check metrics."""
    fn_mock = by_name.get("fn_attribution_mock_and_identities", {})
    fn_sim = by_name.get("fn_attribution_simulated_and_theoretical_zero", {})
    metrics = fn_sim.get("metrics", {})
    clean = metrics.get("clean", {})
    complex_m = metrics.get("complex_wbc300", {})
    mock_counts = (
        fn_mock.get("metrics", {}).get("checks", {})
        .get("primary_counts_exact")
    )
    checks = {
        "fn_mock_passed": bool(fn_mock.get("passed") is True),
        "fn_mock_counts_exact": bool(mock_counts is True),
        "fn_sim_passed": bool(fn_sim.get("passed") is True),
        "fn_clean_identities_and_theory": bool(
            clean.get("identities_ok") is True
            and clean.get("fnr_identity_within_tol") is True
            and clean.get("theory_recompute_within_1e9") is True
            and clean.get("check_theoretical_passed") is True
            and clean.get("theory_within_tolerance") is True
        ),
        "fn_complex_wbc_pre_kept_and_theory": bool(
            complex_m.get("identities_ok") is True
            and complex_m.get("fnr_identity_within_tol") is True
            and complex_m.get("theory_recompute_within_1e9") is True
            and complex_m.get("check_theoretical_passed") is True
            and complex_m.get("n_keep_false_loci", 0) > 0
            and complex_m.get("theoretical_zero_prob_pre_filter", 1.0)
            < complex_m.get("theoretical_zero_prob", 0.0)
        ),
    }
    summary = {
        "fn_clean": {
            "n_pos": clean.get("n_pos"),
            "fn_phys": clean.get("fn_phys"),
            "fn_algo": clean.get("fn_algo"),
            "theoretical_zero_prob": clean.get("theoretical_zero_prob"),
            "empirical_zero_prob": clean.get("empirical_zero_prob"),
            "max_diff": clean.get("theory_recompute_max_abs_diff"),
        },
        "fn_complex": {
            "n_pos": complex_m.get("n_pos"),
            "fn_phys": complex_m.get("fn_phys"),
            "fn_algo": complex_m.get("fn_algo"),
            "n_keep_false_loci": complex_m.get("n_keep_false_loci"),
            "pre_theory": complex_m.get("theoretical_zero_prob_pre_filter"),
            "kept_theory": complex_m.get("theoretical_zero_prob"),
            "empirical": complex_m.get("empirical_zero_prob"),
            "max_diff": complex_m.get("theory_recompute_max_abs_diff"),
        },
    }
    return checks, summary


def _interface_api_evidence(by_name):
    """Audit TF*, interface/isolation/performance and API/finite checks."""
    tf_star = by_name.get("tf_star_scenarios", {})
    interface = by_name.get(
        "interface_isolation_invalid_inputs_and_performance", {}
    )
    api = by_name.get("api_exports_finite_outputs_and_no_large_matrices", {})
    iface_metrics = interface.get("metrics", {})
    perf = iface_metrics.get("probit_bootstrap_500", {})
    checks = {
        "tf_star_passed": bool(tf_star.get("passed") is True),
        "interface_passed": bool(interface.get("passed") is True),
        "interface_invalid_all_rejected": bool(
            iface_metrics.get("n_invalid_rejected")
            == iface_metrics.get("n_invalid_total")
            and iface_metrics.get("n_invalid_total", 0) > 0
        ),
        "interface_bootstrap_500_perf": bool(
            perf.get("bootstrap_iters") == 500
            and perf.get("bootstrap_success", 0) > 0
            and float(perf.get("elapsed_s", 0.0)) > 0.0
        ),
        "api_check_passed": bool(api.get("passed") is True),
        "api_no_missing_symbols_or_docs": bool(
            not api.get("metrics", {}).get("missing_symbols")
            and not api.get("metrics", {}).get("missing_docstrings")
        ),
        "api_finite_and_no_large_matrices": bool(
            not api.get("metrics", {}).get("nonfinite_paths")
            and not api.get("metrics", {}).get("stage05_large_matrix_files")
        ),
    }
    return checks, {"probit_bootstrap_500": perf}


def check_validation_metric_evidence(config, validation):
    """Audit validation metric evidence and 03.callers statistical replay."""
    by_name = _checks_by_name(validation)
    probit_checks, probit_summary = _probit_evidence(by_name)
    fpr_checks, fpr_summary = _fpr_evidence(config, by_name)
    fn_checks, fn_summary = _fn_evidence(by_name)
    misc_checks, misc_summary = _interface_api_evidence(by_name)
    checks = {**probit_checks, **fpr_checks, **fn_checks, **misc_checks}
    metrics = {
        "probit": probit_summary,
        "fpr": fpr_summary,
        "fn_and_misc": {**fn_summary, **misc_summary},
        "checks": checks,
    }
    return {
        "name": "validation_metric_evidence_consistency",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
