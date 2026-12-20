#!/usr/bin/env python3
# ============================================================================
# File     : features_b8.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Implement the primary 8-dimensional permutation-invariant B8
#            sample features using only the five observation-layer fields.
# Inputs   : obs mapping (D,n,e_hat,c,keep), pipeline/kappa/target_fpr or
#            cached statistical callers.
# Outputs  : float64 array of shape (S,8) with columns in B8_NAMES order, or
#            FeatureMLError on invalid input.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.features import compute_b8, make_b8_feature_fn
# Notes    : Loci are canonically sorted by the five observation keys before
#            aggregation so scores are bitwise invariant to locus permutation.
# ============================================================================

from __future__ import annotations

import numpy as np
from scipy.stats import binom

from lib.callers_common import log_midp_from_logs
from lib.features_common import (
    THETA_EPSILON,
    FeatureMLError,
    build_feature_callers,
    caller_score_vector,
    canonicalize_obs,
    ensure_feature_matrix,
    m3a_score_theta,
    resolve_feature_kappa,
    resolve_target_fpr,
    validate_pipeline_feature_contract,
)
from lib.features_config import load_feature_ml_config


def _resolve_pipeline(pipeline):
    """Return a validated pipeline mapping, loading project config if needed."""
    if pipeline is None:
        return load_feature_ml_config()["pipeline"]
    validate_pipeline_feature_contract(pipeline)
    return pipeline


def _midp_significant_fraction(obs, target_fpr, k_valid, safe_k):
    """Fraction of valid loci with binomial mid-P < target_fpr (no n_min)."""
    keep = obs["keep"]
    n_samples, n_loci = keep.shape
    out = np.zeros(n_samples, dtype=np.float64)
    if n_loci == 0 or not np.any(keep):
        return out
    rows, cols = np.nonzero(keep)
    D_sel = obs["D"][rows, cols].astype(np.float64)
    n_sel = obs["n"][rows, cols].astype(np.float64)
    e_sel = obs["e_hat"][rows, cols]
    log_pmf = binom.logpmf(n_sel, D_sel, e_sel)
    log_sf = binom.logsf(n_sel - 1.0, D_sel, e_sel)
    log_pmid = log_midp_from_logs(log_sf, log_pmf)
    significant = np.exp(log_pmid) < float(target_fpr)
    counts = np.bincount(rows[significant], minlength=n_samples).astype(np.float64)
    return np.where(k_valid > 0, counts / safe_k, 0.0)


def _max_to_sum(n_keep, n_loci):
    """Compute max_keep(n_i) / max(1, sum_keep(n_i)) safely."""
    n_samples = n_keep.shape[0]
    if n_loci == 0:
        return np.zeros(n_samples, dtype=np.float64)
    max_n = np.max(n_keep, axis=1).astype(np.float64)
    sum_n = n_keep.sum(axis=1, dtype=np.int64).astype(np.float64)
    share = np.where(sum_n > 0.0, max_n / np.maximum(1.0, sum_n), 0.0)
    return np.asarray(share, dtype=np.float64)


def compute_b8_from_canonical(obs, callers, target_fpr):
    """Compute B8 from a canonical validated obs mapping and cached callers."""
    D = obs["D"]
    n = obs["n"]
    keep = obs["keep"]
    n_samples, n_loci = D.shape
    k_valid = keep.sum(axis=1).astype(np.int64)
    safe_k = np.where(k_valid > 0, k_valid, 1).astype(np.float64)
    s_m3a, theta_m3a = m3a_score_theta(callers["M3a"], obs, n_samples)
    s_m3b = caller_score_vector(callers["M3b"], obs, n_samples, "M3b")
    s_m1b = caller_score_vector(callers["M1b"], obs, n_samples, "M1b")
    s_m2 = caller_score_vector(callers["M2"], obs, n_samples, "M2")
    n_keep = np.where(keep, n, 0).astype(np.int64)
    max_to_sum = _max_to_sum(n_keep, n_loci)
    frac_positive = np.where(
        k_valid > 0,
        (keep & (n >= 1)).sum(axis=1).astype(np.float64) / safe_k,
        0.0,
    )
    frac_significant = _midp_significant_fraction(
        obs, target_fpr, k_valid, safe_k
    )
    log1p_m3a = np.log1p(np.maximum(s_m3a, 0.0))
    log1p_m3b = np.log1p(np.maximum(s_m3b, 0.0))
    log10_theta = np.log10(theta_m3a + THETA_EPSILON)
    matrix = np.column_stack(
        (
            log1p_m3a,
            log1p_m3b,
            s_m1b,
            s_m2,
            max_to_sum,
            frac_positive,
            frac_significant,
            log10_theta,
        )
    )
    return ensure_feature_matrix(matrix, 8, "B8 features")


def compute_b8(obs, pipeline=None, kappa=None, target_fpr=None, callers=None):
    """Compute the primary B8 feature matrix ``(S,8)`` float64 from obs.

    Only the five observation keys are used. ``kappa=None`` means clean /
    Binomial M3b; a positive finite kappa selects Beta-Binomial M3b (e.g.
    pipeline ``overdispersion.complex``/``mild``). ``target_fpr`` defaults to
    pipeline ``global.target_fpr``. ``callers`` may supply cached statistical
    caller instances keyed by M1b/M2/M3a/M3b/M3c.
    """
    resolved_pipeline = _resolve_pipeline(pipeline)
    fpr = resolve_target_fpr(resolved_pipeline, target_fpr)
    resolved_kappa = resolve_feature_kappa(kappa)
    caller_set = build_feature_callers(
        resolved_pipeline, resolved_kappa, callers=callers
    )
    canonical = canonicalize_obs(obs)
    return compute_b8_from_canonical(canonical, caller_set, fpr)
