#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_model.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: independent complex sanity ROC AUC, reload
#            prediction consistency, importance presence and invalid-input
#            rejection through MLCaller for saved M4a/M4b models.
# Inputs   : feature/ml config, simulator, loaded callers, metadata, models.
# Outputs  : Check record for features_ml_validation.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_model import check_model_validity_and_data
# Notes    : Sanity AUC is a plausibility check only, not a LoD acceptance.
# ============================================================================

from __future__ import annotations

import numpy as np
from sklearn.metrics import roc_auc_score

from lib.callers import CallerError, MLCaller
from lib.features import B8_NAMES
from lib.features_common import FeatureMLError
from lib.ml_data import simulate_complex_batch

SANITY_TF = 200e-6
SANITY_N = 1000
RELOAD_TOLERANCE = 1e-12


def slice_obs(obs, n_rows):
    """Return the first n_rows of an obs mapping as fresh arrays."""
    out = {}
    for key in ("D", "n", "e_hat", "c", "keep"):
        out[key] = np.array(obs[key][:n_rows], copy=True)
    return out


def concatenate_obs(first, second):
    """Concatenate two five-key obs mappings along the sample axis."""
    return {
        key: np.concatenate((first[key], second[key]), axis=0)
        for key in ("D", "n", "e_hat", "c", "keep")
    }


def _sanity_metrics(callers, simulator, pipeline, seeds):
    """Simulate 1,000 null + 1,000 200-ppm complex and compute sanity AUC."""
    null_res = simulate_complex_batch(
        simulator, pipeline, SANITY_N, seeds["sanity_null"], tf=0.0
    )
    pos_res = simulate_complex_batch(
        simulator, pipeline, SANITY_N, seeds["sanity_positive"], tf=SANITY_TF
    )
    obs = concatenate_obs(null_res["obs"], pos_res["obs"])
    y = np.concatenate(
        (np.zeros(SANITY_N, dtype=np.int64), np.ones(SANITY_N, dtype=np.int64))
    )
    per_model = {}
    passed = True
    for model_id in ("M4a", "M4b"):
        scores = callers[model_id].score(obs)
        auc = float(roc_auc_score(y, scores))
        neg_mean = float(np.mean(scores[y == 0]))
        pos_mean = float(np.mean(scores[y == 1]))
        finite = bool(np.all(np.isfinite(scores)))
        ok = bool(finite and auc > 0.5)
        passed = passed and ok
        per_model[model_id] = {
            "roc_auc": auc,
            "mean_score_negative": neg_mean,
            "mean_score_positive": pos_mean,
            "positive_mean_gt_negative": bool(pos_mean > neg_mean),
            "score_finite": finite,
            "passed": ok,
        }
    return {
        "n_null": SANITY_N,
        "n_positive": SANITY_N,
        "positive_tf_ppm": SANITY_TF * 1e6,
        "scenario": "complex_kappa4_chip8.75pct_wbc300",
        "sanity_null_seed": int(seeds["sanity_null"]),
        "sanity_positive_seed": int(seeds["sanity_positive"]),
        "truth_tf_positive_null": null_res["truth_tf_positive"],
        "truth_tf_positive_positive": pos_res["truth_tf_positive"],
        "models": per_model,
        "passed": passed,
    }


def _reload_consistency(callers, trained_models, obs_slice):
    """Compare fresh-loaded callers against pre-save in-memory models."""
    features = callers["M4a"].feature_fn(obs_slice)
    out = {}
    passed = True
    for model_id in ("M4a", "M4b"):
        pre_save = np.asarray(
            trained_models[model_id].predict_proba(features)[:, 1],
            dtype=np.float64,
        )
        loaded = callers[model_id].score(obs_slice)
        diff = float(np.max(np.abs(pre_save - loaded)))
        ok = bool(diff <= RELOAD_TOLERANCE)
        passed = passed and ok
        out[model_id] = {
            "max_abs_diff_reloaded_vs_presave": diff,
            "array_equal": bool(np.array_equal(pre_save, loaded)),
            "tolerance": RELOAD_TOLERANCE,
            "passed": ok,
        }
    return out, passed


def _raises_expected(function):
    """Return True when function raises CallerError or FeatureMLError."""
    try:
        function()
    except (CallerError, FeatureMLError):
        return True
    except Exception:
        return False
    return False


def _invalid_input_checks(callers, trained_models, obs_slice):
    """Exercise missing-key, wrong-dimension and non-finite feature errors."""
    results = {}
    for model_id in ("M4a", "M4b"):
        caller = callers[model_id]
        model = trained_models[model_id]
        missing = {
            key: obs_slice[key] for key in ("D", "n", "e_hat", "c")
        }
        bad7 = MLCaller(
            feature_fn=lambda obs, _n=obs_slice["D"].shape[0]: np.zeros(
                (_n, 7), dtype=np.float64
            ),
            model=model,
            model_id=model_id,
        )
        bad16 = MLCaller(
            feature_fn=lambda obs, _n=obs_slice["D"].shape[0]: np.zeros(
                (_n, 16), dtype=np.float64
            ),
            model=model,
            model_id=model_id,
        )
        nonfinite = MLCaller(
            feature_fn=lambda obs, _n=obs_slice["D"].shape[0]: np.full(
                (_n, 8), np.nan, dtype=np.float64
            ),
            model=model,
            model_id=model_id,
        )
        results[model_id] = {
            "missing_obs_key_rejected": _raises_expected(
                lambda: caller.score(missing)
            ),
            "wrong_feature_dim_7_rejected": _raises_expected(
                lambda: bad7.score(obs_slice)
            ),
            "raw_locus_dim_16_rejected": _raises_expected(
                lambda: bad16.score(obs_slice)
            ),
            "nonfinite_feature_rejected": _raises_expected(
                lambda: nonfinite.score(obs_slice)
            ),
        }
    all_rejected = all(
        all(flags.values()) for flags in results.values()
    )
    return {
        "per_model": results,
        "all_rejected": bool(all_rejected),
        "error_types": ["CallerError", "FeatureMLError"],
    }


def _importance_checks(metadata):
    """Validate persisted M4a coefficients and M4b gain/weight importances."""
    specs = metadata.get("model_specs", {})
    coef = np.asarray(specs.get("M4a", {}).get("coefficients", []), dtype=float)
    m4b = specs.get("M4b", {})
    imp = np.asarray(m4b.get("feature_importances", []), dtype=float)
    gain = np.asarray(m4b.get("gain", []), dtype=float)
    weight = np.asarray(m4b.get("weight", []), dtype=float)
    valid = bool(
        coef.shape == (len(B8_NAMES),)
        and np.all(np.isfinite(coef))
        and imp.shape == (len(B8_NAMES),)
        and gain.shape == (len(B8_NAMES),)
        and weight.shape == (len(B8_NAMES),)
        and np.all(np.isfinite(imp))
        and np.all(np.isfinite(gain))
        and np.all(np.isfinite(weight))
        and np.all(imp >= 0.0)
        and np.all(gain >= 0.0)
        and np.all(weight >= 0.0)
        and m4b.get("feature_names") == list(B8_NAMES)
    )
    top_idx = int(np.argmax(gain)) if gain.size else 0
    return {
        "feature_names": list(B8_NAMES),
        "m4a_coefficients": coef.tolist(),
        "m4b_feature_importances": imp.tolist(),
        "m4b_gain": gain.tolist(),
        "m4b_weight": weight.tolist(),
        "top_gain_feature": B8_NAMES[top_idx],
        "top_gain_value": float(gain[top_idx]) if gain.size else 0.0,
        "valid": valid,
    }


def check_model_validity_and_data_checks(config, simulator, callers_complex,
                                         metadata, trained_models, seeds):
    """Run sanity AUC, reload consistency, importance and invalid checks."""
    if not isinstance(trained_models, dict):
        raise FeatureMLError("trained_models missing for model validity check")
    pipeline = config["pipeline"]
    sanity = _sanity_metrics(callers_complex, simulator, pipeline, seeds)
    obs_slice = slice_obs(
        simulate_complex_batch(
            simulator, pipeline, 64, seeds["sanity_null"], tf=0.0
        )["obs"],
        64,
    )
    reload_info, reload_passed = _reload_consistency(
        callers_complex, trained_models, obs_slice
    )
    invalid = _invalid_input_checks(callers_complex, trained_models, obs_slice)
    importance = _importance_checks(metadata)
    training_metrics = metadata.get("training_metrics", {})
    elapsed = training_metrics.get("total_training_elapsed_s")
    elapsed_ok = bool(
        isinstance(elapsed, (int, float))
        and np.isfinite(float(elapsed))
        and float(elapsed) >= 0.0
    )
    metrics = {
        "sanity_auc": sanity,
        "reload_consistency": reload_info,
        "reload_consistency_passed": reload_passed,
        "invalid_inputs": invalid,
        "feature_importance": importance,
        "training_elapsed_s": elapsed,
        "training_elapsed_recorded": elapsed_ok,
        "training_metrics": training_metrics,
    }
    passed = bool(
        sanity["passed"]
        and reload_passed
        and invalid["all_rejected"]
        and importance["valid"]
        and elapsed_ok
    )
    return {
        "name": "model_validity_and_data_checks",
        "passed": passed,
        "metrics": metrics,
    }
