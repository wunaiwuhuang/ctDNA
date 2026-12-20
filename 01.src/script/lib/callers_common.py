#!/usr/bin/env python3
# ============================================================================
# File     : callers_common.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Shared error type, model registry, observation validation and
#            threshold-rule utilities for the 03.callers library.
# Inputs   : Observation dicts with keys D, n, e_hat, c, keep; score arrays.
# Outputs  : Validated arrays, Python float thresholds and CallerError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_common import CallerError, validate_obs
# Notes    : Callers only ever read the five observation-layer fields.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

MODEL_IDS = ("M1a", "M1b", "M2", "M3a", "M3b", "M3c", "M4a", "M4b")
STATISTICAL_MODEL_IDS = ("M1a", "M1b", "M2", "M3a", "M3b", "M3c")
REQUIRED_OBS_KEYS = ("D", "n", "e_hat", "c", "keep")
DEFAULT_BATCH_SIZE = 256
LOG_MIDP_FLOOR = -700.0
THRESHOLD_RULE_DESCRIPTION = (
    "k=floor(target_fpr*N); k<=0 -> threshold=max(null_scores); "
    "otherwise threshold=sorted_ascending[N-k-1]; predict iff score > threshold"
)


class CallerError(RuntimeError):
    """Project exception raised on invalid caller input or failed checks."""


def _extract_obs_arrays(obs):
    """Extract the five required 2D observation arrays with shape checks."""
    if not isinstance(obs, Mapping):
        raise CallerError("obs must be a mapping with five observation keys")
    missing = [key for key in REQUIRED_OBS_KEYS if key not in obs]
    if missing:
        raise CallerError(
            "obs missing required keys: {}".format(", ".join(missing))
        )
    arrays = {}
    for key in REQUIRED_OBS_KEYS:
        try:
            arr = np.asarray(obs[key])
        except Exception as exc:
            raise CallerError("obs[{}] cannot be converted to array".format(key)) from exc
        if arr.ndim != 2:
            raise CallerError(
                "obs[{}] must be 2D (S,K), got shape {}".format(key, arr.shape)
            )
        arrays[key] = arr
    shape = arrays["D"].shape
    if shape[0] < 1:
        raise CallerError("obs must contain at least one sample")
    for key in REQUIRED_OBS_KEYS:
        if arrays[key].shape != shape:
            raise CallerError(
                "obs[{}] shape {} does not match obs[D] shape {}".format(
                    key, arrays[key].shape, shape
                )
            )
    return arrays, shape


def _validate_counts(arr, key):
    """Validate nonnegative integer-valued counts and return int64 values."""
    if arr.dtype == bool or not (
        np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)
    ):
        raise CallerError("obs[{}] must be a numeric count array".format(key))
    if np.issubdtype(arr.dtype, np.integer):
        if np.any(arr < 0):
            raise CallerError("obs[{}] must be nonnegative".format(key))
        return arr.astype(np.int64, copy=False)
    values = arr.astype(np.float64, copy=False)
    if not np.all(np.isfinite(values)):
        raise CallerError("obs[{}] contains non-finite values".format(key))
    if np.any(values < 0):
        raise CallerError("obs[{}] must be nonnegative".format(key))
    if not np.all(values == np.floor(values)):
        raise CallerError("obs[{}] must be integer-valued".format(key))
    if np.any(values > 9.0e15):
        raise CallerError("obs[{}] values are too large".format(key))
    return np.rint(values).astype(np.int64)


def _validate_float_matrix(arr, key):
    """Validate a finite numeric matrix and return float64 values."""
    if arr.dtype == bool or not (
        np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)
    ):
        raise CallerError("obs[{}] must be a numeric array".format(key))
    values = arr.astype(np.float64, copy=False)
    if not np.all(np.isfinite(values)):
        raise CallerError("obs[{}] contains non-finite values".format(key))
    return values


def _validate_keep(arr):
    """Validate a boolean or 0/1 integer keep mask."""
    if arr.dtype == bool:
        return arr.astype(bool, copy=False)
    if np.issubdtype(arr.dtype, np.integer):
        if not np.all((arr == 0) | (arr == 1)):
            raise CallerError("obs[keep] integer mask must contain only 0/1")
        return arr.astype(bool)
    raise CallerError("obs[keep] must be a bool or 0/1 integer mask")


def validate_obs(obs):
    """Validate an observation mapping and return canonical five-key arrays.

    Required keys are ``D,n,e_hat,c,keep`` with identical shapes ``(S,K)``.
    ``D``/``n`` are nonnegative integer counts with ``n <= D``; ``e_hat`` is
    finite in ``(0,1)``; ``c`` is finite and nonnegative; ``keep`` is boolean.
    Extra keys are ignored (never read); invalid input raises ``CallerError``.
    """
    arrays, _ = _extract_obs_arrays(obs)
    D = _validate_counts(arrays["D"], "D")
    n = _validate_counts(arrays["n"], "n")
    if np.any(n > D):
        raise CallerError("obs[n] must not exceed obs[D] at any locus")
    e_hat = _validate_float_matrix(arrays["e_hat"], "e_hat")
    if np.any(e_hat <= 0.0) or np.any(e_hat >= 1.0):
        raise CallerError("obs[e_hat] must be strictly inside (0,1)")
    c = _validate_float_matrix(arrays["c"], "c")
    if np.any(c < 0.0):
        raise CallerError("obs[c] must be nonnegative")
    keep = _validate_keep(arrays["keep"])
    return {"D": D, "n": n, "e_hat": e_hat, "c": c, "keep": keep}


def validate_positive_int(value, label):
    """Validate a strictly positive plain/NumPy integer and return int."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise CallerError("{} must be a positive integer".format(label))
    if int(value) <= 0:
        raise CallerError("{} must be a positive integer".format(label))
    return int(value)


def validate_target_fpr(target_fpr):
    """Validate target FPR as a real number strictly inside (0,1)."""
    if isinstance(target_fpr, bool) or not isinstance(
        target_fpr, (int, float, np.integer, np.floating)
    ):
        raise CallerError("target_fpr must be a real number in (0,1)")
    value = float(target_fpr)
    if not math.isfinite(value) or value <= 0.0 or value >= 1.0:
        raise CallerError("target_fpr must be finite and strictly inside (0,1)")
    return value


def validate_threshold(threshold):
    """Validate a scalar finite threshold and return Python float."""
    if isinstance(threshold, bool) or not isinstance(
        threshold, (int, float, np.integer, np.floating)
    ):
        raise CallerError("threshold must be a finite scalar real number")
    value = float(threshold)
    if not math.isfinite(value):
        raise CallerError("threshold must be finite")
    return value


def validate_scores(scores, expected_len=None, label="scores"):
    """Validate a 1D finite numeric score vector and return float64 copy."""
    try:
        arr = np.asarray(scores)
    except Exception as exc:
        raise CallerError("{} cannot be converted to array".format(label)) from exc
    if arr.dtype == bool or not (
        np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)
    ):
        raise CallerError("{} must be a numeric 1D array".format(label))
    values = arr.astype(np.float64, copy=False)
    if values.ndim != 1:
        raise CallerError("{} must be 1D, got shape {}".format(label, values.shape))
    if values.shape[0] < 1:
        raise CallerError("{} must be non-empty".format(label))
    if expected_len is not None and values.shape[0] != int(expected_len):
        raise CallerError(
            "{} length {} does not match expected {}".format(
                label, values.shape[0], expected_len
            )
        )
    if not np.all(np.isfinite(values)):
        raise CallerError("{} contains non-finite values".format(label))
    return np.asarray(values, dtype=np.float64)


def log_midp_from_logs(log_sf, log_pmf, floor=LOG_MIDP_FLOOR):
    """Compute log(P(X>=n) - 0.5*P(X=n)) stably from log survival/log pmf.

    Inputs are arrays of log survival and log point mass with ``pmf <= sf``.
    Returns finite log mid-P values clipped at ``floor`` to avoid -Inf.
    """
    log_sf_arr = np.asarray(log_sf, dtype=np.float64)
    log_pmf_arr = np.asarray(log_pmf, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw_ratio = log_pmf_arr - log_sf_arr
    finite_sf = np.isfinite(log_sf_arr)
    log_ratio = np.where(finite_sf, raw_ratio, -np.inf)
    log_ratio = np.clip(log_ratio, -745.0, 0.0)
    log_corr = np.log1p(-0.5 * np.exp(log_ratio))
    with np.errstate(invalid="ignore"):
        log_pmid = log_sf_arr + log_corr
    log_pmid = np.where(np.isfinite(log_pmid), log_pmid, floor)
    return np.clip(log_pmid, floor, 0.0)


def fit_threshold_from_scores(null_scores, target_fpr):
    """Fit the conservative FPR threshold from null scores.

    Rule: N=len(scores), k=floor(target_fpr*N). If k<=0, threshold=max(scores);
    if k>=N raise CallerError; otherwise threshold is the ascending 0-based
    element N-k-1. Because prediction is strict ``score > threshold``, ties at
    the threshold are excluded and calibration FPR never exceeds target_fpr.
    """
    fpr = validate_target_fpr(target_fpr)
    values = validate_scores(null_scores, label="null_scores")
    total = values.shape[0]
    k = int(math.floor(fpr * total))
    if k <= 0:
        return float(np.max(values))
    if k >= total:
        raise CallerError("target_fpr yields k >= N for null_scores")
    sorted_scores = np.sort(values, kind="mergesort")
    threshold = float(sorted_scores[total - k - 1])
    if not math.isfinite(threshold):
        raise CallerError("computed threshold is not finite")
    return threshold
