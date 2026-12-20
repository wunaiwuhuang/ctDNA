#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_common.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Shared error type, constants, seed derivation, observation-key
#            projection and input validation helpers for 05.evaluation.
# Inputs   : Observation/truth mappings, predictions, masks and project seed.
# Outputs  : Validated arrays, EvaluationError and derived evaluation seeds.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_common import EvaluationError, OBS_KEYS
# Notes    : Caller scoring helpers only ever forward the five obs keys.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from lib.callers_common import (
    REQUIRED_OBS_KEYS,
    CallerError,
    validate_obs,
)

OBS_KEYS = tuple(REQUIRED_OBS_KEYS)
LOD_STATUSES = ("ok", "boundary_gt_max", "boundary_lt_min", "not_estimable")
TF_STAR_STATUSES = ("ok", "crossing_out_of_range", "insufficient_points")
TRUTH_THEORY_TOLERANCE = 1e-9

EVALUATION_SEED_OFFSETS = {
    "probit_synthetic_counts": 5005,
    "probit_bootstrap": 5006,
    "fn_clean": 5003,
    "fn_complex": 5004,
    "complex_null_smoke": 5007,
    "verify_synthetic_helper": 5010,
    "verify_null_smoke_cal": 5011,
    "verify_probit_synthetic": 5012,
    "verify_null_smoke_test": 5013,
    "verify_bootstrap": 5014,
}


class EvaluationError(RuntimeError):
    """Project exception raised when evaluation input or validation fails."""


def is_real_scalar(value):
    """Return True for a non-bool plain/NumPy real scalar."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float, np.integer, np.floating))


def validate_real(value, label, allow_none=False):
    """Validate a finite real scalar (non-bool) and return Python float."""
    if value is None and allow_none:
        return None
    if not is_real_scalar(value):
        raise EvaluationError("{} must be a finite real number".format(label))
    out = float(value)
    if not math.isfinite(out):
        raise EvaluationError("{} must be finite".format(label))
    return out


def validate_nonnegative_int(value, label):
    """Validate a nonnegative integer (non-bool) and return Python int."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise EvaluationError("{} must be a nonnegative integer".format(label))
    out = int(value)
    if out < 0:
        raise EvaluationError("{} must be a nonnegative integer".format(label))
    return out


def validate_probability(value, label, strict_bounds=True):
    """Validate a finite probability; strict mode requires 0<p<1."""
    out = validate_real(value, label)
    if strict_bounds:
        if out <= 0.0 or out >= 1.0:
            raise EvaluationError("{} must lie strictly inside (0,1)".format(label))
    elif out < 0.0 or out > 1.0:
        raise EvaluationError("{} must lie inside [0,1]".format(label))
    return out


def derive_evaluation_seeds(project_seed):
    """Derive distinct 05.evaluation seeds as project.seed + offsets."""
    base = validate_nonnegative_int(project_seed, "project_seed")
    table = {
        key: base + offset for key, offset in EVALUATION_SEED_OFFSETS.items()
    }
    if len(set(table.values())) != len(table):
        raise EvaluationError("derived evaluation seeds are not distinct")
    return table


def project_obs_five_keys(obs, label="obs"):
    """Validate and return a canonical five-key observation dictionary.

    Extra keys (including truth-like keys) are ignored and never forwarded.
    Invalid mappings or arrays are converted to ``EvaluationError``.
    """
    if not isinstance(obs, Mapping):
        raise EvaluationError("{} must be a mapping with five obs keys".format(label))
    missing = [key for key in OBS_KEYS if key not in obs]
    if missing:
        raise EvaluationError(
            "{} missing required obs keys: {}".format(label, ", ".join(missing))
        )
    projection = {key: obs[key] for key in OBS_KEYS}
    try:
        return validate_obs(projection)
    except CallerError as exc:
        raise EvaluationError("{} invalid: {}".format(label, exc)) from exc


def validate_bool_mask(mask, n_samples, label="mask"):
    """Validate a 1D bool or 0/1 integer mask of length ``n_samples``."""
    try:
        arr = np.asarray(mask)
    except Exception as exc:
        raise EvaluationError("{} cannot be converted to array".format(label)) from exc
    if arr.ndim != 1 or arr.shape[0] != int(n_samples):
        raise EvaluationError(
            "{} must be 1D of length {}, got shape {}".format(
                label, n_samples, arr.shape
            )
        )
    if arr.dtype == bool:
        return arr.astype(bool, copy=True)
    if np.issubdtype(arr.dtype, np.integer):
        if not np.all((arr == 0) | (arr == 1)):
            raise EvaluationError("{} integer values must be 0/1".format(label))
        return arr.astype(bool)
    raise EvaluationError("{} must be a bool or 0/1 integer array".format(label))


def validate_predictions(predictions, n_samples):
    """Validate 0/1/bool predictions of shape ``(n_samples,)`` as bool array."""
    try:
        arr = np.asarray(predictions)
    except Exception as exc:
        raise EvaluationError(
            "predictions cannot be converted to array".format()
        ) from exc
    if arr.ndim != 1 or arr.shape[0] != int(n_samples):
        raise EvaluationError(
            "predictions must be 1D of length {}, got shape {}".format(
                n_samples, arr.shape
            )
        )
    if arr.dtype == bool:
        return arr.astype(bool, copy=True)
    if np.issubdtype(arr.dtype, np.integer):
        if not np.all((arr == 0) | (arr == 1)):
            raise EvaluationError("predictions values must be 0/1")
        return arr.astype(bool)
    raise EvaluationError(
        "predictions must be bool or 0/1 integer values (got {})".format(
            arr.dtype
        )
    )
