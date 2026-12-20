#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_fpr.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: independent complex-OOD calibration (10,000
#            null) and test (5,000 null) FPR for saved M4a/M4b MLCallers
#            with threshold fitted only on calibration null via fit_threshold.
# Inputs   : feature/ml config, simulator, loaded complex-kappa callers, seeds.
# Outputs  : Check record with thresholds/FPRs/timings for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_fpr import check_independent_calibration_and_test_fpr
# Notes    : Calibration/test seeds are independent and disjoint from training
#            and sanity/permutation/verification seeds; test scores never
#            influence the threshold.
# ============================================================================

from __future__ import annotations

import math
import time

import numpy as np

from lib.callers import BaseMRDCaller, MLCaller
from lib.features_common import FeatureMLError
from lib.ml_data import evaluation_ood_scenario, simulate_complex_batch


def _scenario_checks(meta, scenario, expected_seed, expected_n):
    """Check simulator meta matches the complex OOD scenario spec."""
    return {
        "regime_complex": meta.get("regime") == "complex",
        "kappa_complex": meta.get("overdispersion_kappa")
        == float(scenario["kappa"]),
        "chip_prevalence_default": meta.get("chip_sample_prevalence")
        == float(scenario["chip_sample_prevalence"]),
        "wbc_depth_eval": meta.get("wbc_depth")
        == int(scenario["wbc_depth"]),
        "K_matches": meta.get("K") == int(scenario["K"]),
        "input_ng_matches": meta.get("input_ng")
        == float(scenario["input_ng"]),
        "umi_mode_matches": meta.get("umi_mode") == scenario["umi_mode"],
        "tracking_mode_matches": meta.get("tracking_mode")
        == scenario["tracking_mode"],
        "seed_matches": meta.get("seed") == int(expected_seed),
        "n_samples_matches": meta.get("n_samples") == int(expected_n),
    }


def _obs_isolation(obs_keys, truth_keys):
    """Check obs has exactly five keys and no overlap with truth keys."""
    expected = ["D", "c", "e_hat", "keep", "n"]
    return {
        "obs_keys": obs_keys,
        "obs_keys_exact": obs_keys == expected,
        "truth_key_overlap": sorted(set(obs_keys) & set(truth_keys)),
        "isolated": bool(
            obs_keys == expected and not (set(obs_keys) & set(truth_keys))
        ),
    }


def _score_caller(caller, cal_obs, test_obs, target_fpr):
    """Run sequential score/threshold/predict calls with timing."""
    start = time.perf_counter()
    cal_scores = caller.score(cal_obs)
    t_cal = time.perf_counter()
    threshold = caller.fit_threshold(cal_obs, target_fpr)
    t_thr = time.perf_counter()
    test_scores = caller.score(test_obs)
    t_test = time.perf_counter()
    predictions = caller.predict(test_obs, threshold)
    t_pred = time.perf_counter()
    recomputed = caller.fit_threshold_from_scores(cal_scores, target_fpr)
    return {
        "cal_scores": cal_scores,
        "threshold": threshold,
        "test_scores": test_scores,
        "predictions": predictions,
        "threshold_recomputed": recomputed,
        "timing": {
            "elapsed_score_cal_s": round(t_cal - start, 6),
            "elapsed_fit_threshold_s": round(t_thr - t_cal, 6),
            "elapsed_score_test_s": round(t_test - t_thr, 6),
            "elapsed_predict_s": round(t_pred - t_test, 6),
            "elapsed_total_s": round(t_pred - start, 6),
        },
    }


def _evaluate_caller(caller, model_id, cal_obs, test_obs, target_fpr, band):
    """Score cal/test null, fit threshold on cal only and verify predict rule."""
    run = _score_caller(caller, cal_obs, test_obs, target_fpr)
    cal_scores, test_scores = run["cal_scores"], run["test_scores"]
    threshold, predictions = run["threshold"], run["predictions"]
    n_cal = int(cal_scores.shape[0])
    n_test = int(test_scores.shape[0])
    k = int(math.floor(float(target_fpr) * n_cal))
    cal_gt = int(np.count_nonzero(cal_scores > threshold))
    test_gt = int(np.count_nonzero(test_scores > threshold))
    cal_fpr = float(cal_gt / float(n_cal))
    test_fpr = float(test_gt / float(n_test))
    expected_pred = (test_scores > threshold).astype(np.int64)
    metrics = {
        "model_id": model_id,
        "caller_class": type(caller).__name__,
        "is_ml_caller": isinstance(caller, MLCaller),
        "is_base_mrd_caller": isinstance(caller, BaseMRDCaller),
        "predictor_source": getattr(caller, "predictor_source", None),
        "threshold": float(threshold),
        "threshold_is_python_float": isinstance(threshold, float),
        "threshold_finite": bool(math.isfinite(float(threshold))),
        "threshold_rule_k": k,
        "threshold_recomputed_from_cal_only": bool(
            threshold == run["threshold_recomputed"]
        ),
        "calibration_exceed_count": cal_gt,
        "test_exceed_count": test_gt,
        "target_fpr": float(target_fpr),
        "calibration_fpr": cal_fpr,
        "test_fpr": test_fpr,
        "fpr_band": [float(band[0]), float(band[1])],
        "test_fpr_in_band": bool(band[0] <= test_fpr <= band[1]),
        "calibration_fpr_le_target": bool(cal_fpr <= target_fpr + 1e-12),
        "calibration_exceed_le_k": bool(cal_gt <= k),
        "score_finite": bool(
            np.all(np.isfinite(cal_scores)) and np.all(np.isfinite(test_scores))
        ),
        "score_min": float(min(np.min(cal_scores), np.min(test_scores))),
        "score_max": float(max(np.max(cal_scores), np.max(test_scores))),
        "score_in_01": bool(
            np.all((cal_scores >= 0.0) & (cal_scores <= 1.0))
            and np.all((test_scores >= 0.0) & (test_scores <= 1.0))
        ),
        "predict_shape": list(predictions.shape),
        "predict_matches_score_gt": bool(
            np.array_equal(predictions.astype(np.int64), expected_pred)
        ),
        "predict_values_subset_01": bool(
            set(np.unique(predictions).astype(int).tolist()).issubset({0, 1})
        ),
        "threshold_source": "calibration_null_only",
        "test_scores_used_for_threshold": False,
        "n_calibration": n_cal,
        "n_test": n_test,
    }
    metrics.update(run["timing"])
    passed = bool(
        metrics["is_ml_caller"]
        and metrics["is_base_mrd_caller"]
        and metrics["model_id"] == model_id
        and metrics["threshold_is_python_float"]
        and metrics["threshold_finite"]
        and metrics["threshold_recomputed_from_cal_only"]
        and metrics["calibration_fpr_le_target"]
        and metrics["calibration_exceed_le_k"]
        and metrics["test_fpr_in_band"]
        and metrics["score_finite"]
        and metrics["score_in_01"]
        and metrics["predict_matches_score_gt"]
        and metrics["predict_values_subset_01"]
    )
    return passed, metrics


def check_independent_calibration_and_test_fpr(config, simulator,
                                               callers_complex, seeds):
    """Run independent complex-OOD calibration/test FPR check."""
    pipeline = config["pipeline"]
    params = config["caller_params"]
    target_fpr = config["target_fpr"]
    band = params["fpr_validation_band"]
    scenario = evaluation_ood_scenario(pipeline)
    n_cal = int(params["n_calibration_null"])
    n_test = int(params["n_test_null"])
    start_all = time.perf_counter()
    cal_res = simulate_complex_batch(
        simulator, pipeline, n_cal, seeds["calibration_null"], tf=0.0
    )
    test_res = simulate_complex_batch(
        simulator, pipeline, n_test, seeds["test_null"], tf=0.0
    )
    cal_meta = cal_res["meta_summary"]
    test_meta = test_res["meta_summary"]
    cal_meta_checks = _scenario_checks(
        cal_meta, scenario, seeds["calibration_null"], n_cal
    )
    test_meta_checks = _scenario_checks(
        test_meta, scenario, seeds["test_null"], n_test
    )
    cal_iso = _obs_isolation(cal_res["obs_keys"], cal_res["truth_keys"])
    test_iso = _obs_isolation(test_res["obs_keys"], test_res["truth_keys"])
    shapes_ok = bool(
        cal_res["obs"]["D"].shape == (n_cal, scenario["K"])
        and test_res["obs"]["D"].shape == (n_test, scenario["K"])
    )
    model_results = {}
    models_passed = True
    for model_id in ("M4a", "M4b"):
        caller = callers_complex.get(model_id) if isinstance(callers_complex, dict) else None
        if caller is None:
            raise FeatureMLError("loaded callers missing {}".format(model_id))
        passed, metrics = _evaluate_caller(
            caller, model_id, cal_res["obs"], test_res["obs"], target_fpr, band
        )
        models_passed = models_passed and passed
        model_results[model_id] = metrics
    total_elapsed = time.perf_counter() - start_all
    metrics = {
        "callers_source": "lib.ml.load_trained_m4_callers",
        "scenario": scenario,
        "calibration_seed": int(seeds["calibration_null"]),
        "test_seed": int(seeds["test_null"]),
        "seeds_distinct": bool(
            seeds["calibration_null"] != seeds["test_null"]
        ),
        "target_fpr": float(target_fpr),
        "fpr_validation_band": [float(band[0]), float(band[1])],
        "calibration_meta": cal_meta,
        "test_meta": test_meta,
        "calibration_meta_checks": cal_meta_checks,
        "test_meta_checks": test_meta_checks,
        "calibration_obs_isolation": cal_iso,
        "test_obs_isolation": test_iso,
        "shapes_match": shapes_ok,
        "models": model_results,
        "threshold_source": "calibration_null_only",
        "test_scores_used_for_threshold": False,
        "total_elapsed_s": round(total_elapsed, 6),
    }
    passed = bool(
        metrics["seeds_distinct"]
        and all(cal_meta_checks.values())
        and all(test_meta_checks.values())
        and cal_iso["isolated"]
        and test_iso["isolated"]
        and shapes_ok
        and models_passed
    )
    return {
        "name": "independent_calibration_and_test_fpr",
        "passed": passed,
        "metrics": metrics,
    }
