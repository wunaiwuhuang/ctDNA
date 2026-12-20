#!/usr/bin/env python3
# ============================================================================
# File     : features_common.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Shared error type, fixed B8/A12 feature names, observation
#            canonicalisation, kappa resolution and cached statistical caller
#            construction for the 04.features_ml library.
# Inputs   : pipeline.yaml mappings, observation dicts (D,n,e_hat,c,keep).
# Outputs  : Validated canonical observation dicts, callers and FeatureMLError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.features_common import FeatureMLError, B8_NAMES
# Notes    : Canonical per-sample locus ordering depends only on the five
#            observation fields and makes all feature aggregations bitwise
#            permutation invariant without reading any truth field.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from lib.callers import (
    CallerError,
    M1bCaller,
    M2Caller,
    M3aCaller,
    M3bCaller,
    M3cCaller,
    validate_obs,
    validate_target_fpr,
)
from lib.callers_config import parse_caller_params

B8_NAMES = (
    "log1p_S_M3a",
    "log1p_S_M3b",
    "S_M1b",
    "S_M2",
    "max_to_sum",
    "frac_loci_positive",
    "frac_loci_single_locus_significant",
    "log10_theta_mle",
)
A12_NAMES = (
    "feat_01_total_alt",
    "feat_02_expected_bg",
    "feat_03_agg_snr",
    "feat_04_llr_full",
    "feat_05_theta_mle",
    "feat_06_llr_trimmed",
    "feat_07_pos_breadth_ge1",
    "feat_08_pos_breadth_ge2",
    "feat_09_max_locus_share",
    "feat_10_vaf_gini",
    "feat_11_gof_dispersion",
    "feat_12_total_hge_screened",
)
FEATURE_CALLER_KEYS = ("M1b", "M2", "M3a", "M3b", "M3c")
THETA_EPSILON = 1e-12
GOF_MAX = 1e12


class FeatureMLError(RuntimeError):
    """Project exception raised on invalid 04.features_ml input or checks."""


def validate_pipeline_feature_contract(pipeline):
    """Validate pipeline feature names/roles and return the contract dict."""
    if not isinstance(pipeline, Mapping):
        raise FeatureMLError("pipeline must be a mapping")
    features = pipeline.get("features")
    if not isinstance(features, Mapping):
        raise FeatureMLError("pipeline lacks features mapping")
    names = features.get("b8_names")
    if not isinstance(names, (list, tuple)) or list(names) != list(B8_NAMES):
        raise FeatureMLError(
            "pipeline features.b8_names must equal {}".format(list(B8_NAMES))
        )
    if "primary_set" in features and features.get("primary_set") != "b8":
        raise FeatureMLError("pipeline features.primary_set must be 'b8'")
    if "sensitivity_set" in features and features.get("sensitivity_set") != "a12":
        raise FeatureMLError("pipeline features.sensitivity_set must be 'a12'")
    return {
        "primary_set": "b8",
        "sensitivity_set": "a12",
        "b8_names": list(B8_NAMES),
        "a12_names": list(A12_NAMES),
    }


def resolve_target_fpr(pipeline, target_fpr=None):
    """Resolve target_fpr from an explicit value or pipeline global config."""
    if target_fpr is None:
        global_cfg = pipeline.get("global") if isinstance(pipeline, Mapping) else None
        if not isinstance(global_cfg, Mapping) or "target_fpr" not in global_cfg:
            raise FeatureMLError(
                "pipeline.global.target_fpr is required when target_fpr is None"
            )
        raw = global_cfg["target_fpr"]
    else:
        raw = target_fpr
    try:
        return validate_target_fpr(raw)
    except CallerError as exc:
        raise FeatureMLError("invalid target_fpr: {}".format(exc)) from exc


def resolve_feature_kappa(kappa):
    """Resolve feature kappa: None means clean/binomial, positive finite float
    means Beta-Binomial; the string 'auto' is rejected explicitly."""
    if kappa is None:
        return None
    if isinstance(kappa, bool) or not isinstance(
        kappa, (int, float, np.integer, np.floating)
    ):
        raise FeatureMLError(
            "kappa must be None (clean/binomial) or a positive finite number; "
            "resolve scenario kappa explicitly (got {!r})".format(kappa)
        )
    value = float(kappa)
    if not math.isfinite(value) or value <= 0.0:
        raise FeatureMLError(
            "kappa must be None or positive finite; got {!r}".format(kappa)
        )
    return value


def canonicalize_obs(obs):
    """Validate five-key obs and sort each sample's loci by obs-only keys.

    Sorting uses ``(keep, D, n, e_hat, c)`` (all five observation fields) so
    any column permutation of the input maps to the same canonical arrays.
    """
    try:
        validated = validate_obs(obs)
    except CallerError as exc:
        raise FeatureMLError("invalid observation input: {}".format(exc)) from exc
    D, n = validated["D"], validated["n"]
    e_hat, c, keep = validated["e_hat"], validated["c"], validated["keep"]
    n_samples, n_loci = D.shape
    if n_loci <= 1:
        return validated
    order = np.empty((n_samples, n_loci), dtype=np.int64)
    keep_key = keep.astype(np.int8)
    for idx in range(n_samples):
        order[idx] = np.lexsort(
            (c[idx], e_hat[idx], n[idx], D[idx], keep_key[idx])
        )
    rows = np.arange(n_samples)[:, None]
    return {
        "D": np.ascontiguousarray(D[rows, order]),
        "n": np.ascontiguousarray(n[rows, order]),
        "e_hat": np.ascontiguousarray(e_hat[rows, order]),
        "c": np.ascontiguousarray(c[rows, order]),
        "keep": np.ascontiguousarray(keep[rows, order]),
    }


def _validate_feature_callers(callers, resolved_kappa):
    """Validate a supplied caller mapping and its M3b kappa semantics."""
    if not isinstance(callers, Mapping):
        raise FeatureMLError("callers must be a mapping keyed by model id")
    missing = [key for key in FEATURE_CALLER_KEYS if key not in callers]
    if missing:
        raise FeatureMLError(
            "callers mapping missing keys: {}".format(", ".join(missing))
        )
    out = {}
    for key in FEATURE_CALLER_KEYS:
        caller = callers[key]
        if not callable(getattr(caller, "score", None)):
            raise FeatureMLError("caller {} lacks score()".format(key))
        if getattr(caller, "model_id", None) != key:
            raise FeatureMLError(
                "caller {} has model_id {!r}".format(
                    key, getattr(caller, "model_id", None)
                )
            )
        if key == "M3a" and not callable(getattr(caller, "score_details", None)):
            raise FeatureMLError("M3a caller lacks score_details()")
        if key == "M3b" and getattr(caller, "kappa", None) != resolved_kappa:
            raise FeatureMLError(
                "M3b caller kappa {!r} does not match requested kappa {!r}".format(
                    getattr(caller, "kappa", None), resolved_kappa
                )
            )
        out[key] = caller
    return out


def build_feature_callers(pipeline, kappa, callers=None):
    """Build or validate cached statistical callers from pipeline parameters.

    ``kappa=None`` selects Binomial M3b (clean); a positive float selects
    Beta-Binomial M3b with that scenario prior. All other parameters
    (min support/loci, theta grid, M3c trimming) come from pipeline.yaml.
    """
    resolved_kappa = resolve_feature_kappa(kappa)
    if callers is not None:
        return _validate_feature_callers(callers, resolved_kappa)
    try:
        params = parse_caller_params(pipeline)
    except CallerError as exc:
        raise FeatureMLError("invalid caller config: {}".format(exc)) from exc
    grid_range = params["theta_grid_log10_range"]
    grid_points = params["theta_grid_points"]
    try:
        return {
            "M1b": M1bCaller(
                min_loci=params["m1b_min_loci"],
                min_support=params["m1a_min_support"],
            ),
            "M2": M2Caller(),
            "M3a": M3aCaller(
                theta_grid_log10_range=grid_range,
                theta_grid_points=grid_points,
            ),
            "M3b": M3bCaller(
                kappa=resolved_kappa,
                theta_grid_log10_range=grid_range,
                theta_grid_points=grid_points,
            ),
            "M3c": M3cCaller(
                min_k=params["m3c_min_k"],
                trim_top_n=params["m3c_trim_top_n"],
                theta_grid_log10_range=grid_range,
                theta_grid_points=grid_points,
            ),
        }
    except CallerError as exc:
        raise FeatureMLError("failed to build feature callers: {}".format(exc)) from exc


def caller_score_vector(caller, obs, n_samples, label):
    """Evaluate a statistical caller on canonical obs and return finite scores."""
    try:
        raw = caller.score(obs)
    except Exception as exc:
        raise FeatureMLError("{} caller failed: {}".format(label, exc)) from exc
    try:
        arr = np.asarray(raw, dtype=np.float64)
    except Exception as exc:
        raise FeatureMLError("{} score cannot be converted".format(label)) from exc
    if arr.ndim != 1 or arr.shape[0] != int(n_samples):
        raise FeatureMLError(
            "{} score must be 1D length {}, got {}".format(
                label, n_samples, arr.shape
            )
        )
    if not np.all(np.isfinite(arr)):
        raise FeatureMLError("{} score contains non-finite values".format(label))
    return arr


def m3a_score_theta(caller, obs, n_samples):
    """Return validated M3a score and nonnegative theta_hat vectors."""
    try:
        details = caller.score_details(obs)
    except Exception as exc:
        raise FeatureMLError("M3a caller failed: {}".format(exc)) from exc
    if not isinstance(details, Mapping):
        raise FeatureMLError("M3a score_details must return a mapping")
    if "score" not in details or "theta_hat" not in details:
        raise FeatureMLError("M3a score_details missing score/theta_hat")
    score = np.asarray(details["score"], dtype=np.float64).reshape(-1)
    theta = np.asarray(details["theta_hat"], dtype=np.float64).reshape(-1)
    if score.shape[0] != int(n_samples) or theta.shape[0] != int(n_samples):
        raise FeatureMLError("M3a score/theta_hat length mismatch")
    if not np.all(np.isfinite(score)) or not np.all(np.isfinite(theta)):
        raise FeatureMLError("M3a score/theta_hat contains non-finite values")
    if np.any(theta < 0.0):
        raise FeatureMLError("M3a theta_hat must be nonnegative")
    return score, theta


def ensure_feature_matrix(matrix, columns, label):
    """Validate a finite float64 feature matrix and return contiguous values."""
    try:
        arr = np.asarray(matrix)
    except Exception as exc:
        raise FeatureMLError("{} cannot be converted to array".format(label)) from exc
    if arr.dtype == bool or not (
        np.issubdtype(arr.dtype, np.integer)
        or np.issubdtype(arr.dtype, np.floating)
    ):
        raise FeatureMLError("{} must be a numeric matrix".format(label))
    values = arr.astype(np.float64, copy=False)
    if values.ndim != 2 or values.shape[1] != int(columns):
        raise FeatureMLError(
            "{} must have shape (S,{}), got {}".format(
                label, int(columns), values.shape
            )
        )
    if values.shape[0] < 1:
        raise FeatureMLError("{} must contain at least one sample".format(label))
    if not np.all(np.isfinite(values)):
        raise FeatureMLError("{} contains non-finite values".format(label))
    return np.ascontiguousarray(values, dtype=np.float64)
