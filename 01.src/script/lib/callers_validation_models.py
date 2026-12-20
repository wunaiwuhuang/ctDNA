#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation_models.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Calibration/test null simulation, six-model FPR evaluation and
#            threshold calibration protocol checks for 03.callers.
# Inputs   : Loaded callers config, simulator and derived scenario seeds.
# Outputs  : Check records with JSON-safe metrics for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation_models import evaluate_all_models
# Notes    : Calibration and test null sets use distinct seeds; thresholds
#            are fitted only on calibration null scores.
# ============================================================================

from __future__ import annotations

import math
import time

import numpy as np

from lib.callers import (
    STATISTICAL_MODEL_IDS,
    CallerError,
    fit_threshold_from_scores,
    validate_obs,
)
from lib.callers_common import THRESHOLD_RULE_DESCRIPTION


def derive_scenario_seeds(project_seed):
    """Derive distinct calibration/test/complex-smoke seeds from project seed."""
    base = int(project_seed)
    return {
        "calibration": base + 3001,
        "test": base + 3002,
        "m3b_complex": base + 3003,
    }


def _exp1_null_setting(pipeline):
    """Read Exp1 clean/null simulation settings from pipeline.yaml."""
    core = pipeline.get("experiments", {}).get("exp1", {}).get("core")
    if not isinstance(core, dict):
        raise CallerError("pipeline lacks experiments.exp1.core mapping")
    for key in ("K", "input_ng", "umi_mode"):
        if key not in core:
            raise CallerError("experiments.exp1.core missing {}".format(key))
    depths = pipeline.get("wbc_filter", {}).get("mechanistic_depths")
    if not isinstance(depths, list) or not depths:
        raise CallerError("pipeline lacks wbc_filter.mechanistic_depths")
    wbc_depth = int(depths[0])
    return {
        "K": int(core["K"]),
        "input_ng": float(core["input_ng"]),
        "umi_mode": str(core["umi_mode"]),
        "wbc_depth": wbc_depth,
        "tracking_mode": "tumor_informed",
        "regime": "clean",
    }


def simulate_null(simulator, pipeline, n_samples, seed, regime=None, wbc_depth=None):
    """Simulate an independent null (tf=0) cohort using pipeline settings."""
    setting = _exp1_null_setting(pipeline)
    eff_regime = setting["regime"] if regime is None else str(regime)
    eff_depth = setting["wbc_depth"] if wbc_depth is None else int(wbc_depth)
    return simulator.simulate(
        n_samples=int(n_samples),
        K=setting["K"],
        tf=0.0,
        seed=int(seed),
        input_ng=setting["input_ng"],
        umi_mode=setting["umi_mode"],
        tracking_mode=setting["tracking_mode"],
        regime=eff_regime,
        wbc_depth=eff_depth,
    )


def slice_obs(obs, n_rows):
    """Return the first ``n_rows`` of a five-key observation dictionary."""
    validated = validate_obs(obs)
    out = {
        "D": validated["D"][:n_rows].copy(),
        "n": validated["n"][:n_rows].copy(),
        "e_hat": validated["e_hat"][:n_rows].copy(),
        "c": validated["c"][:n_rows].copy(),
        "keep": validated["keep"][:n_rows].copy(),
    }
    return out


def check_obs_and_seeds(cal_result, test_result, params, seeds):
    """Check observation-layer keys, shapes and independent-seed protocol."""
    cal_obs, test_obs = cal_result["obs"], test_result["obs"]
    cal_truth, test_truth = cal_result["truth"], test_result["truth"]
    expected_keys = sorted(["D", "n", "e_hat", "c", "keep"])
    cal_keys = sorted(cal_obs.keys())
    test_keys = sorted(test_obs.keys())
    overlap_cal = sorted(set(cal_obs.keys()) & set(cal_truth.keys()))
    overlap_test = sorted(set(test_obs.keys()) & set(test_truth.keys()))
    obs_ok = True
    try:
        validate_obs(cal_obs)
        validate_obs(test_obs)
    except CallerError:
        obs_ok = False
    cal_meta, test_meta = cal_result["meta"], test_result["meta"]
    cal_shape = list(cal_obs["D"].shape)
    test_shape = list(test_obs["D"].shape)
    metrics = {
        "calibration_seed": int(seeds["calibration"]),
        "test_seed": int(seeds["test"]),
        "seeds_distinct": int(seeds["calibration"] != seeds["test"]),
        "meta_seeds_match": bool(
            int(cal_meta["seed"]) == int(seeds["calibration"])
            and int(test_meta["seed"]) == int(seeds["test"])
        ),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "K": int(cal_meta["K"]),
        "tracking_mode": cal_meta["tracking_mode"],
        "regime": cal_meta["regime"],
        "umi_mode": cal_meta["umi_mode"],
        "calibration_shape": cal_shape,
        "test_shape": test_shape,
        "shape_matches_meta": bool(
            cal_shape == [int(params["n_calibration_null"]), int(cal_meta["K"])]
            and test_shape == [int(params["n_test_null"]), int(cal_meta["K"])]
        ),
        "calibration_obs_keys": cal_keys,
        "test_obs_keys": test_keys,
        "expected_obs_keys": expected_keys,
        "obs_keys_exact": cal_keys == expected_keys and test_keys == expected_keys,
        "calibration_truth_overlap": overlap_cal,
        "test_truth_overlap": overlap_test,
        "obs_valid": obs_ok,
        "first_rows_D_differ": bool(
            not np.array_equal(cal_obs["D"][0], test_obs["D"][0])
        ),
    }
    passed = bool(
        metrics["seeds_distinct"]
        and metrics["meta_seeds_match"]
        and metrics["shape_matches_meta"]
        and metrics["obs_keys_exact"]
        and not overlap_cal
        and not overlap_test
        and metrics["obs_valid"]
        and metrics["first_rows_D_differ"]
    )
    return {"name": "observation_layer_and_seeds", "passed": passed, "metrics": metrics}


def evaluate_model(caller, cal_obs, test_obs, target_fpr, band):
    """Score calibration/test null obs, fit threshold and verify predictions."""
    start = time.perf_counter()
    cal_scores = caller.score(cal_obs)
    t_after_cal = time.perf_counter()
    threshold = caller.fit_threshold_from_scores(cal_scores, target_fpr)
    t_after_thr = time.perf_counter()
    test_scores = caller.score(test_obs)
    t_after_test = time.perf_counter()
    predictions = caller.predict(test_obs, threshold)
    t_after_pred = time.perf_counter()
    n_cal = cal_scores.shape[0]
    n_test = test_scores.shape[0]
    k = int(math.floor(target_fpr * n_cal))
    threshold_rule_value = fit_threshold_from_scores(cal_scores, target_fpr)
    cal_gt = int(np.count_nonzero(cal_scores > threshold))
    test_gt = int(np.count_nonzero(test_scores > threshold))
    pred_int = predictions.astype(np.int64)
    expected_pred = (test_scores > threshold).astype(np.int64)
    metrics = {
        "threshold": float(threshold),
        "threshold_is_python_float": isinstance(threshold, float),
        "threshold_finite": bool(math.isfinite(float(threshold))),
        "threshold_rule_k": k,
        "calibration_exceed_count": cal_gt,
        "test_exceed_count": test_gt,
        "target_fpr": float(target_fpr),
        "calibration_fpr": float(cal_gt / float(n_cal)),
        "test_fpr": float(test_gt / float(n_test)),
        "fpr_band": [float(band[0]), float(band[1])],
        "test_fpr_in_band": bool(band[0] <= (test_gt / float(n_test)) <= band[1]),
        "calibration_fpr_le_target": bool((cal_gt / float(n_cal)) <= target_fpr + 1e-12),
        "calibration_exceed_le_k": bool(cal_gt <= k),
        "threshold_recomputed_from_cal_scores": bool(
            threshold == threshold_rule_value
        ),
        "calibration_scores_finite": bool(np.all(np.isfinite(cal_scores))),
        "test_scores_finite": bool(np.all(np.isfinite(test_scores))),
        "calibration_score_shape": list(cal_scores.shape),
        "test_score_shape": list(test_scores.shape),
        "calibration_score_min": float(np.min(cal_scores)),
        "calibration_score_max": float(np.max(cal_scores)),
        "test_score_min": float(np.min(test_scores)),
        "test_score_max": float(np.max(test_scores)),
        "calibration_threshold_tie_count": int(
            np.count_nonzero(cal_scores == threshold)
        ),
        "predict_shape": list(predictions.shape),
        "predict_matches_score_gt": bool(
            np.array_equal(pred_int, expected_pred)
        ),
        "predict_values_subset_01": bool(
            set(np.unique(pred_int).tolist()).issubset({0, 1})
        ),
        "n_calibration": int(n_cal),
        "n_test": int(n_test),
        "elapsed_score_calibration_s": round(t_after_cal - start, 6),
        "elapsed_threshold_s": round(t_after_thr - t_after_cal, 6),
        "elapsed_score_test_s": round(t_after_test - t_after_thr, 6),
        "elapsed_predict_s": round(t_after_pred - t_after_test, 6),
        "elapsed_total_s": round(t_after_pred - start, 6),
    }
    return metrics


def evaluate_all_models(models, cal_obs, test_obs, params):
    """Evaluate every statistical model and return per-model metric dict."""
    results = {}
    for model_id in STATISTICAL_MODEL_IDS:
        caller = models[model_id]
        results[model_id] = evaluate_model(
            caller, cal_obs, test_obs, params["target_fpr"],
            params["fpr_validation_band"],
        )
    return results


def make_fpr_band_check(model_metrics, params):
    """Build the six-model calibration/test FPR band check record."""
    summary = {}
    all_ok = True
    for model_id in STATISTICAL_MODEL_IDS:
        m = model_metrics.get(model_id, {})
        ok = bool(
            m.get("test_fpr_in_band")
            and m.get("calibration_fpr_le_target")
            and m.get("calibration_scores_finite")
            and m.get("test_scores_finite")
            and m.get("threshold_is_python_float")
            and m.get("calibration_score_shape")
            and len(m.get("calibration_score_shape", [])) == 1
        )
        summary[model_id] = {
            "threshold": m.get("threshold"),
            "calibration_fpr": m.get("calibration_fpr"),
            "test_fpr": m.get("test_fpr"),
            "test_fpr_in_band": m.get("test_fpr_in_band"),
            "calibration_exceed_count": m.get("calibration_exceed_count"),
            "test_exceed_count": m.get("test_exceed_count"),
            "threshold_rule_k": m.get("threshold_rule_k"),
            "elapsed_total_s": m.get("elapsed_total_s"),
        }
        all_ok = all_ok and ok
    in_band = sum(
        1 for model_id in STATISTICAL_MODEL_IDS
        if model_metrics.get(model_id, {}).get("test_fpr_in_band")
    )
    metrics = {
        "target_fpr": float(params["target_fpr"]),
        "fpr_validation_band": list(params["fpr_validation_band"]),
        "model_count": len(STATISTICAL_MODEL_IDS),
        "models_in_band": int(in_band),
        "models": summary,
    }
    return {
        "name": "six_models_calibration_and_fpr_band",
        "passed": bool(all_ok and in_band == len(STATISTICAL_MODEL_IDS)),
        "metrics": metrics,
    }


def make_protocol_check(model_metrics, params, seeds):
    """Check threshold calibration uses only calibration null scores."""
    expected_k = int(
        math.floor(params["target_fpr"] * params["n_calibration_null"])
    )
    per_model = {}
    all_ok = seeds["calibration"] != seeds["test"]
    for model_id in STATISTICAL_MODEL_IDS:
        m = model_metrics.get(model_id, {})
        n_cal = m.get("n_calibration", 0)
        fpr_calc = (
            m.get("calibration_exceed_count", 0) / float(n_cal) if n_cal else -1.0
        )
        ok = bool(
            m.get("threshold_finite")
            and m.get("threshold_recomputed_from_cal_scores")
            and m.get("calibration_exceed_le_k")
            and m.get("threshold_rule_k") == expected_k
            and abs(fpr_calc - m.get("calibration_fpr", -1.0)) <= 1e-12
        )
        per_model[model_id] = {
            "threshold": m.get("threshold"),
            "threshold_rule_k": m.get("threshold_rule_k"),
            "expected_k": expected_k,
            "calibration_exceed_count": m.get("calibration_exceed_count"),
            "threshold_recomputed_from_cal_scores": m.get(
                "threshold_recomputed_from_cal_scores"
            ),
            "threshold_source": "calibration_null_only",
            "test_scores_used_for_threshold": False,
        }
        all_ok = all_ok and ok
    metrics = {
        "calibration_seed": int(seeds["calibration"]),
        "test_seed": int(seeds["test"]),
        "seeds_distinct": bool(seeds["calibration"] != seeds["test"]),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
        "models": per_model,
    }
    return {
        "name": "threshold_calibration_protocol",
        "passed": bool(all_ok),
        "metrics": metrics,
    }


def make_interface_check(models, cal_obs, model_metrics, target_fpr):
    """Verify score/predict/fit_threshold interfaces on calibration subset."""
    subset = slice_obs(cal_obs, min(64, cal_obs["D"].shape[0]))
    per_model = {}
    all_ok = True
    for model_id in STATISTICAL_MODEL_IDS:
        caller = models[model_id]
        scores = caller.score(subset)
        thr_api = caller.fit_threshold(subset, target_fpr)
        thr_scores = caller.fit_threshold_from_scores(scores, target_fpr)
        pred_sub = caller.predict(subset, thr_api)
        expected_sub = (scores > thr_api).astype(np.int8)
        predict_max_thr = caller.predict(subset, float(np.max(scores)))
        ok = bool(
            isinstance(thr_api, float)
            and math.isfinite(thr_api)
            and thr_api == thr_scores
            and np.array_equal(pred_sub, expected_sub)
            and int(np.count_nonzero(predict_max_thr)) == 0
            and scores.shape == (subset["D"].shape[0],)
            and bool(np.all(np.isfinite(scores)))
            and model_metrics.get(model_id, {}).get("predict_matches_score_gt")
            and model_metrics.get(model_id, {}).get("threshold_is_python_float")
        )
        per_model[model_id] = {
            "subset_size": int(subset["D"].shape[0]),
            "fit_threshold_equals_from_scores": bool(thr_api == thr_scores),
            "fit_threshold_returns_python_float": isinstance(thr_api, float),
            "subset_predict_matches_score_gt": bool(
                np.array_equal(pred_sub, expected_sub)
            ),
            "strict_gt_at_max_score_all_zero": bool(
                int(np.count_nonzero(predict_max_thr)) == 0
            ),
            "full_test_predict_matches": model_metrics.get(
                model_id, {}
            ).get("predict_matches_score_gt"),
        }
        all_ok = all_ok and ok
    return {
        "name": "interface_and_predict_consistency",
        "passed": bool(all_ok),
        "metrics": {"models": per_model},
    }
