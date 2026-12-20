#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_fpr.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent calibration and test-null FPR verification helper:
#            fit threshold only on calibration null scores, then score and
#            predict the independent test null cohort with strict > rule.
# Inputs   : Caller exposing score/fit_threshold_from_scores/predict,
#            five-key cal_obs and test_obs, target_fpr and validation band.
# Outputs  : JSON-safe dict with threshold, FPR counts/rates, band checks,
#            predict rule consistency and calibration-only provenance.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation import evaluate_calibration_and_test
# Notes    : Extra obs keys (including truth-like keys) are never forwarded;
#            test observations are never used to fit the threshold.
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.callers_common import (
    THRESHOLD_RULE_DESCRIPTION,
    CallerError,
    fit_threshold_from_scores,
    validate_scores,
    validate_target_fpr,
    validate_threshold,
)
from lib.evaluation_common import (
    OBS_KEYS,
    EvaluationError,
    is_real_scalar,
    project_obs_five_keys,
    validate_probability,
)
from lib.evaluation_config import load_evaluation_config

CAL_FPR_TOLERANCE = 1e-12


def _resolve_target_and_band(target_fpr, validation_band, project_root):
    """Resolve defaults from pipeline config and validate both values."""
    if target_fpr is None or validation_band is None:
        params = load_evaluation_config(project_root)["params"]
        if target_fpr is None:
            target_fpr = params["target_fpr"]
        if validation_band is None:
            validation_band = params["fpr_validation_band"]
    try:
        fpr = validate_target_fpr(target_fpr)
    except CallerError as exc:
        raise EvaluationError("invalid target_fpr: {}".format(exc)) from exc
    if not isinstance(validation_band, (list, tuple)) or len(validation_band) != 2:
        raise EvaluationError(
            "validation_band must be a two-element [low, high] sequence"
        )
    low = validate_probability(validation_band[0], "validation_band[0]", False)
    high = validate_probability(validation_band[1], "validation_band[1]", False)
    if low >= high:
        raise EvaluationError("validation_band must satisfy low < high")
    return fpr, [float(low), float(high)]


def _caller_scores(caller, obs, expected_len, label):
    """Call caller.score on five-key obs and validate finite 1D scores."""
    try:
        raw = caller.score(obs)
    except CallerError as exc:
        raise EvaluationError("{} scoring failed: {}".format(label, exc)) from exc
    try:
        return validate_scores(raw, expected_len, label)
    except CallerError as exc:
        raise EvaluationError(str(exc)) from exc


def _caller_threshold(caller, cal_scores, target_fpr):
    """Fit threshold via caller helper and verify canonical threshold rule."""
    try:
        threshold = validate_threshold(
            caller.fit_threshold_from_scores(cal_scores, target_fpr)
        )
        reference = fit_threshold_from_scores(cal_scores, target_fpr)
    except CallerError as exc:
        raise EvaluationError("threshold calibration failed: {}".format(exc)) from exc
    if not is_real_scalar(threshold) or not math.isfinite(float(threshold)):
        raise EvaluationError("caller threshold must be finite")
    return float(threshold), bool(float(threshold) == float(reference))


def _caller_predictions(caller, test_obs, threshold, n_test):
    """Call caller.predict on five-key obs and validate 0/1 output shape."""
    try:
        raw = caller.predict(test_obs, threshold)
        arr = np.asarray(raw)
    except CallerError as exc:
        raise EvaluationError("prediction failed: {}".format(exc)) from exc
    except Exception as exc:
        raise EvaluationError("predict output cannot be converted") from exc
    if arr.ndim != 1 or arr.shape[0] != int(n_test):
        raise EvaluationError(
            "predict must return 1D length {}, got shape {}".format(
                n_test, arr.shape
            )
        )
    if arr.dtype == bool:
        return arr.astype(bool)
    if not np.issubdtype(arr.dtype, np.integer):
        raise EvaluationError("predict output must be integer 0/1 or bool")
    if not np.all((arr == 0) | (arr == 1)):
        raise EvaluationError("predict output values must be 0/1")
    return arr.astype(bool)


def evaluate_calibration_and_test(
    caller,
    cal_obs,
    test_obs,
    target_fpr=None,
    validation_band=None,
    project_root=None,
):
    """Fit threshold on calibration null obs and verify independent test FPR.

    Threshold is fitted only from ``caller.score(cal_obs)`` via
    ``caller.fit_threshold_from_scores``; test obs are used only for scoring
    and ``predict``. Returns threshold/FPR counts/rates, band membership,
    strict-rule consistency and calibration-only provenance fields. Invalid
    inputs raise ``EvaluationError`` (caller errors are wrapped).
    """
    fpr, band = _resolve_target_and_band(
        target_fpr, validation_band, project_root
    )
    for name in ("score", "fit_threshold_from_scores", "predict"):
        if not callable(getattr(caller, name, None)):
            raise EvaluationError("caller lacks callable {}".format(name))
    cal_proj = project_obs_five_keys(cal_obs, "cal_obs")
    test_proj = project_obs_five_keys(test_obs, "test_obs")
    n_cal = int(cal_proj["D"].shape[0])
    n_test = int(test_proj["D"].shape[0])
    cal_scores = _caller_scores(caller, cal_proj, n_cal, "calibration scores")
    threshold, threshold_matches_rule = _caller_threshold(
        caller, cal_scores, fpr
    )
    test_scores = _caller_scores(caller, test_proj, n_test, "test scores")
    predicted = _caller_predictions(caller, test_proj, threshold, n_test)
    scores_gt = test_scores > threshold
    predict_matches = bool(np.array_equal(predicted, scores_gt))
    cal_fp = int(np.sum(cal_scores > threshold))
    test_fp = int(np.sum(predicted))
    cal_fpr = float(cal_fp) / float(n_cal)
    test_fpr = float(test_fp) / float(n_test)
    low, high = band
    cal_leq = bool(cal_fpr <= fpr + CAL_FPR_TOLERANCE)
    test_in_band = bool(low <= test_fpr <= high)
    return {
        "threshold": float(threshold),
        "target_fpr": float(fpr),
        "validation_band": [low, high],
        "n_cal": n_cal,
        "n_test": n_test,
        "cal_fp": cal_fp,
        "cal_fpr": cal_fpr,
        "test_fp": test_fp,
        "test_fpr": test_fpr,
        "calibration_leq_target": cal_leq,
        "test_in_band": test_in_band,
        "cal_fpr_tolerance": CAL_FPR_TOLERANCE,
        "predict_equals_score_gt_threshold": predict_matches,
        "test_scores_used_for_threshold": False,
        "threshold_source": "calibration_null_only",
        "threshold_recomputed_from_cal_scores": threshold_matches_rule,
        "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
        "obs_keys_forwarded": list(OBS_KEYS),
    }
