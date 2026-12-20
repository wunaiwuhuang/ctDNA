#!/usr/bin/env python3
# ============================================================================
# File     : callers_verification.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independently verify callers_validation.json schema/config md5,
#            required checks, six-model FPR band/metrics and edge-case
#            evidence for 03.callers.
# Inputs   : Loaded callers config and parsed validation JSON object.
# Outputs  : List of verification check records with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_verification import run_artifact_verification
# Notes    : Verification logic is independent of validation generators.
# ============================================================================

from __future__ import annotations

import math

from lib.callers import STATISTICAL_MODEL_IDS
from lib.callers_validation import REQUIRED_CHECK_NAMES
from lib.simulator_common import find_nonfinite


def _fail_record(name, exc):
    """Return a failed verification check carrying the exception text."""
    return {
        "name": name,
        "passed": False,
        "metrics": {
            "error": "{}: {}".format(type(exc).__name__, exc)
        },
    }


def _safe(name, function):
    """Run one verification check and convert exceptions to failed records."""
    try:
        return function()
    except Exception as exc:
        return _fail_record(name, exc)


def _check_schema_config(config, validation):
    """Check validation schema, config md5 match, seed and summary integrity."""
    required_top = (
        "schema_version", "generated_at", "run_date", "environment", "seed",
        "config", "validation_spec", "checks", "summary", "all_passed",
    )
    missing_top = [key for key in required_top if key not in validation]
    recorded_config = validation.get("config", {})
    config_md5_match = bool(
        recorded_config.get("paths_md5") == config["paths_md5"]
        and recorded_config.get("pipeline_md5") == config["pipeline_md5"]
        and recorded_config.get("priors_md5") == config["priors_md5"]
    )
    params = config["params"]
    spec = validation.get("validation_spec", {})
    spec_match = bool(
        spec.get("target_fpr") == float(params["target_fpr"])
        and spec.get("n_calibration_null") == int(params["n_calibration_null"])
        and spec.get("n_test_null") == int(params["n_test_null"])
        and list(spec.get("fpr_validation_band", []))
        == list(params["fpr_validation_band"])
        and list(spec.get("models", [])) == list(STATISTICAL_MODEL_IDS)
        and int(validation.get("seed", -1)) == int(params["seed"])
    )
    checks = validation.get("checks", [])
    summary = validation.get("summary", {})
    check_names = [item.get("name") for item in checks if isinstance(item, dict)]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    summary_match = bool(
        summary.get("n_checks") == len(checks)
        and summary.get("n_passed") == n_passed
        and summary.get("n_failed") == len(checks) - n_passed
        and summary.get("check_names") == check_names
    )
    nonfinite = find_nonfinite(validation)
    metrics = {
        "schema_version": validation.get("schema_version"),
        "missing_top_keys": missing_top,
        "recorded_paths_md5": recorded_config.get("paths_md5"),
        "current_paths_md5": config["paths_md5"],
        "recorded_pipeline_md5": recorded_config.get("pipeline_md5"),
        "current_pipeline_md5": config["pipeline_md5"],
        "recorded_priors_md5": recorded_config.get("priors_md5"),
        "current_priors_md5": config["priors_md5"],
        "config_md5_match": config_md5_match,
        "validation_spec_matches_config": spec_match,
        "summary_matches_checks": summary_match,
        "nonfinite_count": len(nonfinite),
        "n_checks": len(checks),
        "n_passed": int(n_passed),
        "all_passed_flag": validation.get("all_passed"),
    }
    passed = bool(
        not missing_top
        and validation.get("schema_version") == "1.0"
        and config_md5_match
        and spec_match
        and summary_match
        and len(nonfinite) == 0
        and validation.get("all_passed") is True
    )
    return {
        "name": "validation_schema_and_config",
        "passed": passed,
        "metrics": metrics,
    }


def _check_required_checks(validation):
    """Verify every required validation check exists and passed."""
    checks = validation.get("checks", [])
    by_name = {
        item.get("name"): item for item in checks if isinstance(item, dict)
    }
    per_name = {}
    all_present = True
    all_passed = True
    for name in REQUIRED_CHECK_NAMES:
        item = by_name.get(name)
        present = isinstance(item, dict)
        passed_flag = bool(present and item.get("passed") is True)
        per_name[name] = {"present": present, "passed": passed_flag}
        all_present = all_present and present
        all_passed = all_passed and passed_flag
    metrics = {
        "required_check_count": len(REQUIRED_CHECK_NAMES),
        "all_present": bool(all_present),
        "all_passed": bool(all_passed),
        "checks": per_name,
        "extra_check_names": sorted(
            str(name) for name in by_name if name not in REQUIRED_CHECK_NAMES
        ),
    }
    return {
        "name": "validation_required_checks_passed",
        "passed": bool(all_present and all_passed),
        "metrics": metrics,
    }


def _check_model_metrics(validation, params):
    """Recheck six-model FPR band, calibration counts and threshold fields."""
    by_name = {
        item.get("name"): item
        for item in validation.get("checks", [])
        if isinstance(item, dict)
    }
    check = by_name.get("six_models_calibration_and_fpr_band", {})
    metrics_block = check.get("metrics", {})
    models = metrics_block.get("models", {})
    band = params["fpr_validation_band"]
    target_fpr = params["target_fpr"]
    n_test = int(params["n_test_null"])
    per_model = {}
    all_ok = True
    for mid in STATISTICAL_MODEL_IDS:
        item = models.get(mid, {})
        threshold = item.get("threshold")
        fpr_cal = item.get("calibration_fpr")
        fpr_test = item.get("test_fpr")
        test_exceed = item.get("test_exceed_count")
        k = item.get("threshold_rule_k")
        ok = bool(
            isinstance(threshold, (int, float))
            and math.isfinite(float(threshold))
            and isinstance(fpr_cal, (int, float))
            and isinstance(fpr_test, (int, float))
            and band[0] <= float(fpr_test) <= band[1]
            and float(fpr_cal) <= target_fpr + 1e-12
            and isinstance(test_exceed, int)
            and abs(float(fpr_test) - float(test_exceed) / float(n_test)) <= 1e-12
            and isinstance(k, int)
            and int(item.get("calibration_exceed_count", 10**18)) <= k
            and item.get("test_fpr_in_band") is True
        )
        per_model[mid] = {
            "threshold": threshold,
            "calibration_fpr": fpr_cal,
            "test_fpr": fpr_test,
            "test_exceed_count": test_exceed,
            "threshold_rule_k": k,
            "in_band": band[0] <= float(fpr_test or -1.0) <= band[1],
        }
        all_ok = all_ok and ok
    metrics = {
        "models_in_band": int(metrics_block.get("models_in_band", 0)),
        "model_count": int(metrics_block.get("model_count", 0)),
        "fpr_validation_band": list(band),
        "target_fpr": float(target_fpr),
        "models": per_model,
    }
    passed = bool(
        check.get("passed") is True
        and all_ok
        and len(per_model) == len(STATISTICAL_MODEL_IDS)
        and metrics["models_in_band"] == len(STATISTICAL_MODEL_IDS)
    )
    return {
        "name": "validation_model_fpr_and_metrics",
        "passed": passed,
        "metrics": metrics,
    }


def _edge_flags(protocol, m3c, m3b, mask, invalid, ml):
    """Compute boolean evidence flags from validation check metrics."""
    return {
        "protocol_seeds_distinct": protocol.get("seeds_distinct") is True,
        "protocol_no_test_scores_for_threshold": all(
            item.get("test_scores_used_for_threshold") is False
            for item in protocol.get("models", {}).values()
        ),
        "m3c_m3a_positive": float(m3c.get("m3a_score", 0.0)) > 0.0,
        "m3c_score_zero": float(m3c.get("m3c_score", -1.0)) == 0.0,
        "m3c_trimmed_outlier_7": m3c.get("m3c_trimmed_indices") == [[7]],
        "m3c_tie_break_index_0": m3c.get("tie_break_trimmed_indices") == [[0]],
        "m3b_clean_binomial": m3b.get("clean_mode_is_binomial") is True,
        "m3b_complex_kappa_matches": m3b.get(
            "complex_kappa_effective_matches"
        ) is True,
        "m3b_complex_finite": m3b.get("complex_score_finite") is True,
        "mask_scores_invariant": all(
            val == 0.0
            for val in mask.get("partial_keep_max_abs_score_diff", {}).values()
        ),
        "isolation_scores_invariant": all(
            val == 0.0
            for val in mask.get("extra_key_max_abs_score_diff", {}).values()
        ),
        "invalid_obs_all_rejected": invalid.get("invalid_obs_all_rejected") is True,
        "invalid_constructor_all_rejected": invalid.get(
            "invalid_constructor_all_rejected"
        ) is True,
        "invalid_threshold_all_rejected": invalid.get(
            "invalid_threshold_all_rejected"
        ) is True,
        "invalid_target_all_rejected": invalid.get(
            "invalid_target_fpr_all_rejected"
        ) is True,
        "ml_callable_finite": ml.get("callable_path", {}).get(
            "score_finite"
        ) is True,
        "ml_sklearn_proba": ml.get("model_paths", {}).get(
            "sklearn_predict_proba_source"
        ) == "predict_proba",
        "ml_decision_function": ml.get("model_paths", {}).get(
            "decision_function_source"
        ) == "decision_function",
        "ml_invalid_all_rejected": ml.get("invalid_inputs", {}).get(
            "invalid_all_rejected"
        ) is True,
        "ml_isolation": ml.get("isolation", {}).get("values_identical") is True,
    }


def _edge_evidence(m3c, m3b, ml):
    """Select compact edge-case evidence values for the verification record."""
    return {
        "m3c": {
            "m3a_score": m3c.get("m3a_score"),
            "m3c_score": m3c.get("m3c_score"),
            "m3c_trimmed_indices": m3c.get("m3c_trimmed_indices"),
            "tie_break_trimmed_indices": m3c.get("tie_break_trimmed_indices"),
        },
        "m3b": {
            "clean_kappa_effective": m3b.get("clean_kappa_effective"),
            "complex_kappa_effective": m3b.get("complex_kappa_effective"),
            "complex_smoke_n": m3b.get("complex_smoke_n"),
        },
        "ml_predictor_sources": {
            "callable": ml.get("callable_path", {}).get("predictor_source"),
            "sklearn": ml.get("model_paths", {}).get(
                "sklearn_predict_proba_source"
            ),
            "decision": ml.get("model_paths", {}).get(
                "decision_function_source"
            ),
        },
    }


def _check_edge_evidence(validation):
    """Check explicit evidence for M3c, M3b kappa, masks, errors and ML."""
    blocks = {
        item.get("name"): item.get("metrics", {})
        for item in validation.get("checks", [])
        if isinstance(item, dict)
    }
    protocol = blocks.get("threshold_calibration_protocol", {})
    m3c = blocks.get("m3c_single_locus_chip_outlier", {})
    m3b = blocks.get("m3b_kappa_and_binomial_mode", {})
    mask = blocks.get("keep_mask_and_isolation", {})
    invalid = blocks.get("invalid_input_errors", {})
    ml = blocks.get("ml_caller_adapter", {})
    flags = _edge_flags(protocol, m3c, m3b, mask, invalid, ml)
    return {
        "name": "validation_edge_case_evidence",
        "passed": bool(flags and all(flags.values())),
        "metrics": {
            "flags": flags,
            "evidence": _edge_evidence(m3c, m3b, ml),
        },
    }


def run_artifact_verification(config, validation):
    """Run independent verification checks on parsed validation JSON."""
    params = config["params"]
    checks = [
        _safe(
            "validation_schema_and_config",
            lambda: _check_schema_config(config, validation),
        ),
        _safe(
            "validation_required_checks_passed",
            lambda: _check_required_checks(validation),
        ),
        _safe(
            "validation_model_fpr_and_metrics",
            lambda: _check_model_metrics(validation, params),
        ),
        _safe(
            "validation_edge_case_evidence",
            lambda: _check_edge_evidence(validation),
        ),
    ]
    return checks
