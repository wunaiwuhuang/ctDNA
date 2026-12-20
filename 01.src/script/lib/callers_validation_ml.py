#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation_ml.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Self-test MLCaller adapter (callable predictor, sklearn
#            predict_proba and decision_function paths) for 03.callers.
# Inputs   : Callers config and a reference observation dictionary.
# Outputs  : Check record with JSON-safe metrics for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation_ml import check_ml_caller_adapter
# Notes    : Demo features here are adapter fixtures only; B8/A12 features and
#            real M4a/M4b training are implemented by 04.features_ml.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import BaseMRDCaller, CallerError, MLCaller
from lib.callers_validation_models import slice_obs


def _demo_feature_fn(obs):
    """Adapter fixture: three simple features from kept loci only."""
    n = np.where(obs["keep"], obs["n"].astype(np.float64), 0.0)
    D = np.where(obs["keep"], obs["D"].astype(np.float64), 0.0)
    sum_n = np.sum(n, axis=1)
    k_valid = np.sum(obs["keep"], axis=1).astype(np.float64)
    if n.shape[1] > 0:
        max_frac = np.max(n / np.maximum(D, 1.0), axis=1)
    else:
        max_frac = np.zeros(n.shape[0], dtype=np.float64)
    return np.column_stack([sum_n, k_valid, max_frac])


def _demo_predict(features):
    """Adapter fixture: fixed linear continuous score."""
    return 0.5 * features[:, 0] - 0.25 * features[:, 1] + 0.125 * features[:, 2]


class _DecisionFunctionStub:
    """Fixture model exposing only decision_function."""

    def decision_function(self, features):
        """Return fixed linear decision score."""
        return 0.5 * features[:, 0] - 0.25 * features[:, 1] + 0.125 * features[:, 2]


class _BadProbaModel:
    """Fixture model returning an invalid three-column predict_proba."""

    def predict_proba(self, features):
        """Return shape (S,3) to trigger CallerError."""
        return np.ones((features.shape[0], 3), dtype=np.float64)


def _raises_caller_error(function):
    """Return True when calling ``function`` raises CallerError."""
    try:
        function()
    except CallerError:
        return True
    return False


def _test_callable_path(obs_small, obs_threshold, target_fpr):
    """Test MLCaller with callable predict_fn and inherited threshold API."""
    caller = MLCaller(
        feature_fn=_demo_feature_fn, predict_fn=_demo_predict, model_id="M4a"
    )
    scores = caller.score(obs_small)
    expected = _demo_predict(_demo_feature_fn(obs_small))
    threshold = caller.fit_threshold(obs_threshold, target_fpr)
    pred = caller.predict(obs_small, threshold)
    expected_pred = (scores > threshold).astype(np.int8)
    return {
        "is_base_subclass": bool(isinstance(caller, BaseMRDCaller)),
        "model_id": caller.model_id,
        "predictor_source": caller.predictor_source,
        "score_shape": list(scores.shape),
        "score_finite": bool(np.all(np.isfinite(scores))),
        "max_abs_diff_vs_expected": float(np.max(np.abs(scores - expected))),
        "threshold_python_float": isinstance(threshold, float),
        "threshold_finite": bool(np.isfinite(threshold)),
        "predict_matches_gt": bool(np.array_equal(pred, expected_pred)),
        "score_details_matches": bool(
            np.array_equal(caller.score_details(obs_small)["score"], scores)
        ),
    }


def _test_model_paths(config, obs_small):
    """Test fitted sklearn predict_proba and decision_function model paths."""
    from sklearn.linear_model import LogisticRegression

    ml_cfg = config["pipeline"].get("ml", {})
    logreg = ml_cfg.get("logreg", {})
    max_iter = int(logreg.get("max_iter"))
    c_value = float(logreg.get("C"))
    seed = int(config["params"]["seed"])
    rng = np.random.default_rng(seed)
    x_train = rng.normal(size=(200, 3))
    y_train = (x_train[:, 0] + 0.5 * x_train[:, 1] > 0.0).astype(int)
    model = LogisticRegression(
        C=c_value, max_iter=max_iter, random_state=seed
    )
    model.fit(x_train, y_train)
    proba_caller = MLCaller(
        feature_fn=_demo_feature_fn, model=model, model_id="M4a"
    )
    scores_proba = proba_caller.score(obs_small)
    features = _demo_feature_fn(obs_small)
    expected_proba = model.predict_proba(features)[:, 1]
    decision_caller = MLCaller(
        feature_fn=_demo_feature_fn, model=_DecisionFunctionStub(), model_id="M4b"
    )
    scores_decision = decision_caller.score(obs_small)
    expected_decision = _DecisionFunctionStub().decision_function(features)
    bad_model_caller = MLCaller(
        feature_fn=_demo_feature_fn, model=_BadProbaModel(), model_id="MLbad"
    )
    return {
        "sklearn_logistic_C": c_value,
        "sklearn_logistic_max_iter": max_iter,
        "sklearn_predict_proba_source": proba_caller.predictor_source,
        "sklearn_score_shape": list(scores_proba.shape),
        "sklearn_score_finite": bool(np.all(np.isfinite(scores_proba))),
        "sklearn_proba_max_abs_diff": float(
            np.max(np.abs(scores_proba - expected_proba))
        ),
        "sklearn_proba_in_01": bool(
            np.all(scores_proba >= 0.0) and np.all(scores_proba <= 1.0)
        ),
        "decision_function_source": decision_caller.predictor_source,
        "decision_score_finite": bool(np.all(np.isfinite(scores_decision))),
        "decision_max_abs_diff": float(
            np.max(np.abs(scores_decision - expected_decision))
        ),
        "bad_proba_raises": _raises_caller_error(
            lambda: bad_model_caller.score(obs_small)
        ),
    }


def _test_isolation(obs_small):
    """Verify feature_fn receives only five observation keys."""
    seen_keys = []

    def _capture(obs):
        seen_keys.append(sorted(obs.keys()))
        return _demo_feature_fn(obs)

    caller = MLCaller(
        feature_fn=_capture, predict_fn=_demo_predict, model_id="MLiso"
    )
    base = {
        key: obs_small[key].copy()
        for key in ("D", "n", "e_hat", "c", "keep")
    }
    extra = {key: value.copy() for key, value in base.items()}
    extra["e_true"] = np.full_like(base["e_hat"], 0.05)
    extra["truth_shadow"] = np.full(base["n"].shape, 123)
    scores_base = caller.score(base)
    scores_extra = caller.score(extra)
    return {
        "seen_keys_first_call": seen_keys[0] if seen_keys else [],
        "seen_keys_second_call": seen_keys[1] if len(seen_keys) > 1 else [],
        "values_identical": bool(np.array_equal(scores_base, scores_extra)),
    }


def _test_invalid(obs_small):
    """Exercise invalid feature/predictor/constructor MLCaller inputs."""
    def _bad_feature_shape(obs):
        return np.zeros((obs["D"].shape[0],), dtype=np.float64)

    def _bad_feature_nan(obs):
        out = _demo_feature_fn(obs)
        out[0, 0] = np.nan
        return out

    def _bad_feature_rows(obs):
        return _demo_feature_fn(obs)[:-1]

    def _raising_feature(obs):
        raise RuntimeError("feature failure")

    def _bad_pred_len(features):
        return np.zeros(features.shape[0] - 1, dtype=np.float64)

    def _bad_pred_nan(features):
        out = _demo_predict(features)
        out[0] = np.nan
        return out

    def _bad_pred_shape(features):
        return np.ones((features.shape[0], 2), dtype=np.float64)

    specs = [
        ("feature_1d",
         lambda: MLCaller(_bad_feature_shape, predict_fn=_demo_predict).score(obs_small)),
        ("feature_nan",
         lambda: MLCaller(_bad_feature_nan, predict_fn=_demo_predict).score(obs_small)),
        ("feature_wrong_rows",
         lambda: MLCaller(_bad_feature_rows, predict_fn=_demo_predict).score(obs_small)),
        ("feature_raises",
         lambda: MLCaller(_raising_feature, predict_fn=_demo_predict).score(obs_small)),
        ("pred_wrong_len",
         lambda: MLCaller(_demo_feature_fn, predict_fn=_bad_pred_len).score(obs_small)),
        ("pred_nan",
         lambda: MLCaller(_demo_feature_fn, predict_fn=_bad_pred_nan).score(obs_small)),
        ("pred_2d",
         lambda: MLCaller(_demo_feature_fn, predict_fn=_bad_pred_shape).score(obs_small)),
        ("constructor_bad_feature_fn",
         lambda: MLCaller("not_callable", predict_fn=_demo_predict)),
        ("constructor_both_sources",
         lambda: MLCaller(_demo_feature_fn, predict_fn=_demo_predict,
                          model=_DecisionFunctionStub())),
        ("constructor_no_source",
         lambda: MLCaller(_demo_feature_fn)),
        ("constructor_bad_model",
         lambda: MLCaller(_demo_feature_fn, model=object())),
    ]
    results = {name: _raises_caller_error(fn) for name, fn in specs}
    return {
        "invalid_case_results": results,
        "invalid_case_count": len(results),
        "invalid_all_rejected": all(results.values()),
    }


def check_ml_caller_adapter(config, reference_obs):
    """Run MLCaller adapter self-tests and return the check record."""
    obs_small = slice_obs(reference_obs, 64)
    obs_threshold = slice_obs(reference_obs, 256)
    target_fpr = float(config["params"]["target_fpr"])
    callable_res = _test_callable_path(obs_small, obs_threshold, target_fpr)
    model_res = _test_model_paths(config, obs_small)
    iso_res = _test_isolation(obs_small)
    invalid_res = _test_invalid(obs_small)
    metrics = {
        "callable_path": callable_res,
        "model_paths": model_res,
        "isolation": iso_res,
        "invalid_inputs": invalid_res,
        "demo_features_note": "fixture features only; B8/A12 live in 04.features_ml",
    }
    passed = bool(
        callable_res["is_base_subclass"]
        and callable_res["model_id"] == "M4a"
        and callable_res["score_shape"] == [64]
        and callable_res["score_finite"]
        and callable_res["max_abs_diff_vs_expected"] <= 1e-12
        and callable_res["threshold_python_float"]
        and callable_res["threshold_finite"]
        and callable_res["predict_matches_gt"]
        and callable_res["score_details_matches"]
        and model_res["sklearn_predict_proba_source"] == "predict_proba"
        and model_res["sklearn_score_finite"]
        and model_res["sklearn_proba_max_abs_diff"] <= 1e-12
        and model_res["sklearn_proba_in_01"]
        and model_res["decision_function_source"] == "decision_function"
        and model_res["decision_score_finite"]
        and model_res["decision_max_abs_diff"] <= 1e-12
        and model_res["bad_proba_raises"]
        and iso_res["seen_keys_first_call"] == ["D", "c", "e_hat", "keep", "n"]
        and iso_res["seen_keys_second_call"] == ["D", "c", "e_hat", "keep", "n"]
        and iso_res["values_identical"]
        and invalid_res["invalid_all_rejected"]
    )
    return {"name": "ml_caller_adapter", "passed": passed, "metrics": metrics}
