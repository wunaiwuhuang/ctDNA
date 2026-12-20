#!/usr/bin/env python3
# ============================================================================
# File     : callers_base.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Define BaseMRDCaller abstract interface and MLCaller adapter for
#            M4a/M4b feature/predictor pipelines supplied by 04.features_ml.
# Inputs   : Observation dicts (D,n,e_hat,c,keep), fitted models, callables.
# Outputs  : Continuous finite scores, calibrated thresholds and 0/1 calls.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : class MyCaller(BaseMRDCaller): ...
#            caller = MLCaller(feature_fn=fn, predict_fn=pred, model_id="M4a")
# Notes    : B8/A12 features and M4a/M4b training live in 04.features_ml;
#            this adapter only validates features and maps them to scores.
# ============================================================================

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from lib.callers_common import (
    DEFAULT_BATCH_SIZE,
    CallerError,
    fit_threshold_from_scores as _fit_threshold_from_scores,
    validate_obs,
    validate_positive_int,
    validate_scores,
    validate_target_fpr,
    validate_threshold,
)


class BaseMRDCaller(ABC):
    """Unified MRD caller interface: score, threshold calibration, predict.

    Subclasses implement ``score(obs)`` using only the five observation-layer
    keys. Thresholds are fitted on independent null observations and calls use
    the strict rule ``score > threshold``.
    """

    model_id = "base"

    def __init__(self, model_id=None, batch_size=None):
        """Initialize model identity and optional vectorized batch size."""
        if model_id is None:
            resolved = type(self).model_id
        else:
            if not isinstance(model_id, str) or not model_id:
                raise CallerError("model_id must be a non-empty string")
            resolved = model_id
        self.model_id = str(resolved)
        if batch_size is None:
            self.batch_size = int(DEFAULT_BATCH_SIZE)
        else:
            self.batch_size = validate_positive_int(batch_size, "batch_size")

    @abstractmethod
    def score(self, obs):
        """Return continuous finite scores of shape ``(S,)`` for ``obs``."""

    def score_details(self, obs):
        """Return ``{"score": ...}`` plus model-internal quantities.

        The default implementation returns only the score array; LLR callers
        (M3a/M3b/M3c) extend this with theta/status/trimming diagnostics.
        """
        return {"score": self.score(obs)}

    def fit_threshold_from_scores(self, null_scores, target_fpr):
        """Fit calibration threshold directly from precomputed null scores."""
        return _fit_threshold_from_scores(null_scores, target_fpr)

    def fit_threshold(self, null_obs, target_fpr):
        """Fit threshold on independent null ``obs`` at ``target_fpr``."""
        fpr = validate_target_fpr(target_fpr)
        scores = validate_scores(self.score(null_obs), label="null scores")
        return self.fit_threshold_from_scores(scores, fpr)

    def predict(self, obs, threshold):
        """Return int8 0/1 calls using the strict rule ``score > threshold``."""
        thr = validate_threshold(threshold)
        scores = validate_scores(self.score(obs), label="caller scores")
        return (scores > thr).astype(np.int8)


class MLCaller(BaseMRDCaller):
    """Adapter wrapping a feature function and a callable/fitted ML model.

    ``feature_fn(obs)`` must return a finite 2D array ``(S,F)``; it receives a
    canonical five-key observation mapping (extra truth-like keys are never
    forwarded). Supply exactly one of ``predict_fn(features)`` or ``model``
    exposing ``predict_proba`` (positive-class column) or
    ``decision_function``. Scores must be finite 1D of length ``S``.
    """

    def __init__(
        self,
        feature_fn,
        predict_fn=None,
        model=None,
        model_id="ML",
        batch_size=None,
    ):
        """Store feature function and resolve the predictor source."""
        super().__init__(model_id=model_id, batch_size=batch_size)
        if not callable(feature_fn):
            raise CallerError("feature_fn must be callable")
        if (predict_fn is None) == (model is None):
            raise CallerError("provide exactly one of predict_fn or model")
        self.feature_fn = feature_fn
        if predict_fn is not None:
            if not callable(predict_fn):
                raise CallerError("predict_fn must be callable")
            self._predict = predict_fn
            self.predictor_source = "predict_fn"
        else:
            self._predict, self.predictor_source = self._resolve_model(model)

    @staticmethod
    def _resolve_model(model):
        """Return a callable predictor from predict_proba/decision_function."""
        if hasattr(model, "predict_proba") and callable(model.predict_proba):
            def _predict_proba(features):
                try:
                    raw = model.predict_proba(features)
                except CallerError:
                    raise
                except Exception as exc:
                    raise CallerError(
                        "model.predict_proba failed: {}".format(exc)
                    ) from exc
                arr = np.asarray(raw, dtype=np.float64)
                if arr.ndim == 2 and arr.shape[1] == 2:
                    return arr[:, 1]
                if arr.ndim == 1:
                    return arr
                raise CallerError(
                    "predict_proba must return shape (S,2) or (S,), got {}".format(
                        arr.shape
                    )
                )

            return _predict_proba, "predict_proba"
        if hasattr(model, "decision_function") and callable(model.decision_function):
            def _decision(features):
                try:
                    return model.decision_function(features)
                except CallerError:
                    raise
                except Exception as exc:
                    raise CallerError(
                        "model.decision_function failed: {}".format(exc)
                    ) from exc

            return _decision, "decision_function"
        raise CallerError("model must provide predict_proba or decision_function")

    @staticmethod
    def _validate_features(features, n_samples):
        """Validate feature matrix shape ``(S,F)``, numeric dtype and finiteness."""
        try:
            arr = np.asarray(features)
        except Exception as exc:
            raise CallerError("features cannot be converted to array") from exc
        if arr.dtype == bool or not (
            np.issubdtype(arr.dtype, np.integer)
            or np.issubdtype(arr.dtype, np.floating)
        ):
            raise CallerError("features must be a numeric matrix")
        values = arr.astype(np.float64, copy=False)
        if values.ndim != 2:
            raise CallerError(
                "features must be 2D (S,F), got shape {}".format(values.shape)
            )
        if values.shape[0] != n_samples:
            raise CallerError(
                "feature rows {} do not match samples {}".format(
                    values.shape[0], n_samples
                )
            )
        if values.shape[1] < 1:
            raise CallerError("features must contain at least one column")
        if not np.all(np.isfinite(values)):
            raise CallerError("features contain non-finite values")
        return values

    @staticmethod
    def _validate_output(raw, n_samples):
        """Validate predictor output as finite 1D scores of length S."""
        try:
            arr = np.asarray(raw)
        except Exception as exc:
            raise CallerError("predictor output cannot be converted") from exc
        if arr.dtype == bool or not (
            np.issubdtype(arr.dtype, np.integer)
            or np.issubdtype(arr.dtype, np.floating)
        ):
            raise CallerError("predictor output must be numeric")
        values = arr.astype(np.float64, copy=False)
        if values.ndim == 2 and values.shape[1] == 1:
            values = values.reshape(-1)
        if values.ndim != 1:
            raise CallerError(
                "predictor output must be 1D (S,), got shape {}".format(values.shape)
            )
        if values.shape[0] != n_samples:
            raise CallerError(
                "predictor output length {} does not match samples {}".format(
                    values.shape[0], n_samples
                )
            )
        if not np.all(np.isfinite(values)):
            raise CallerError("predictor output contains non-finite values")
        return np.asarray(values, dtype=np.float64)

    def score(self, obs):
        """Compute features from validated obs, then map to continuous scores."""
        validated = validate_obs(obs)
        n_samples = validated["D"].shape[0]
        try:
            raw_features = self.feature_fn(validated)
        except CallerError:
            raise
        except Exception as exc:
            raise CallerError("feature_fn failed: {}".format(exc)) from exc
        features = self._validate_features(raw_features, n_samples)
        try:
            raw_scores = self._predict(features)
        except CallerError:
            raise
        except Exception as exc:
            raise CallerError("predictor failed: {}".format(exc)) from exc
        return self._validate_output(raw_scores, n_samples)
