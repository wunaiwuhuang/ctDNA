#!/usr/bin/env python3
# ============================================================================
# File     : features_a12.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Implement the 12-dimensional planning-A sensitivity feature set
#            A12 using only the five observation-layer fields (sensitivity
#            analysis only; never used for primary model training).
# Inputs   : obs mapping (D,n,e_hat,c,keep), pipeline/kappa/target_fpr or
#            cached statistical callers.
# Outputs  : float64 array of shape (S,12) in A12_NAMES order or FeatureMLError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.features import compute_a12, make_a12_feature_fn
# Notes    : Loci are canonically sorted by the five observation keys before
#            aggregation; executable definitions are documented in README.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.features_common import (
    GOF_MAX,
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


def _masked_sum(values, keep):
    """Sum values over keep=True loci returning float64 per sample."""
    if values.shape[1] == 0:
        return np.zeros(values.shape[0], dtype=np.float64)
    return np.where(keep, values.astype(np.float64), 0.0).sum(axis=1)


def _max_locus_share(obs, keep, k_valid):
    """Compute max_keep(n_i)/max(1,sum_keep n_i), safe for empty masks."""
    n_samples, n_loci = obs["n"].shape
    out = np.zeros(n_samples, dtype=np.float64)
    if n_loci == 0 or not np.any(keep):
        return out
    n_keep = np.where(keep, obs["n"], 0).astype(np.int64)
    max_n = np.max(n_keep, axis=1).astype(np.float64)
    sum_n = n_keep.sum(axis=1, dtype=np.int64).astype(np.float64)
    return np.where(
        (k_valid > 0) & (sum_n > 0.0),
        max_n / np.maximum(1.0, sum_n),
        0.0,
    )


def _vaf_gini(n, D, keep):
    """Standard Gini of v_i=n_i/D_i over valid loci with D_i>0.

    m = number of keep=True loci with D_i>0. Returns 0 when m<2 or
    mean(v)=0. Uses the sorted O(m log m) identity equivalent to
    sum_{i,j}|v_i-v_j| / (2 m^2 mean(v)).
    """
    n_float = n.astype(np.float64)
    D_float = D.astype(np.float64)
    n_samples, n_loci = n_float.shape
    out = np.zeros(n_samples, dtype=np.float64)
    if n_loci < 2:
        return out
    valid = keep & (D > 0)
    safe_D = np.where(D_float > 0.0, D_float, 1.0)
    v = np.where(valid, n_float / safe_D, 0.0)
    m = valid.sum(axis=1).astype(np.int64)
    total = v.sum(axis=1)
    sorted_v = np.sort(v, axis=1)
    columns = np.arange(n_loci, dtype=np.int64)[None, :]
    take = columns >= (n_loci - m)[:, None]
    ranks = (columns - (n_loci - m)[:, None] + 1).astype(np.float64)
    weighted = np.sum(np.where(take, ranks * sorted_v, 0.0), axis=1)
    m_float = m.astype(np.float64)
    denom = m_float * total
    good = (m >= 2) & (total > 0.0) & (denom > 0.0)
    raw = np.zeros(n_samples, dtype=np.float64)
    raw[good] = (
        2.0 * weighted[good] / denom[good]
        - (m_float[good] + 1.0) / m_float[good]
    )
    raw = np.nan_to_num(raw, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(raw, 0.0, 1.0)


def _gof_dispersion(obs, keep, theta_hat, k_valid):
    """Pearson chi-square/df at theta_hat over valid loci; df=max(1,Kvalid-1)."""
    D = obs["D"].astype(np.float64)
    n = obs["n"].astype(np.float64)
    e_hat = obs["e_hat"]
    c = obs["c"]
    mu = D * (theta_hat[:, None] * c + e_hat)
    valid = keep & (mu > 0.0)
    safe_mu = np.where(valid, mu, 1.0)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        terms = np.where(valid, (n - mu) ** 2 / safe_mu, 0.0)
    chi2 = terms.sum(axis=1)
    df = np.maximum(1, k_valid - 1).astype(np.float64)
    raw = chi2 / df
    raw = np.nan_to_num(raw, nan=0.0, posinf=GOF_MAX, neginf=0.0)
    return np.clip(raw, 0.0, GOF_MAX)


def compute_a12_from_canonical(obs, callers, _target_fpr=None):
    """Compute A12 from a canonical validated obs mapping and cached callers."""
    D = obs["D"]
    n = obs["n"]
    keep = obs["keep"]
    n_samples, n_loci = D.shape
    k_valid = keep.sum(axis=1).astype(np.int64)
    safe_k = np.where(k_valid > 0, k_valid, 1).astype(np.float64)
    s_m3a, theta_m3a = m3a_score_theta(callers["M3a"], obs, n_samples)
    s_m2 = caller_score_vector(callers["M2"], obs, n_samples, "M2")
    s_m3c = caller_score_vector(callers["M3c"], obs, n_samples, "M3c")
    total_alt = _masked_sum(n, keep)
    expected_bg = _masked_sum(
        D.astype(np.float64) * obs["e_hat"].astype(np.float64), keep
    )
    pos_ge1 = np.where(
        k_valid > 0,
        (keep & (n >= 1)).sum(axis=1).astype(np.float64) / safe_k,
        0.0,
    )
    pos_ge2 = np.where(
        k_valid > 0,
        (keep & (n >= 2)).sum(axis=1).astype(np.float64) / safe_k,
        0.0,
    )
    max_share = _max_locus_share(obs, keep, k_valid)
    gini = _vaf_gini(n, D, keep)
    gof = _gof_dispersion(obs, keep, theta_m3a, k_valid)
    total_D = _masked_sum(D, keep)
    total_hge = np.where(
        total_D > 0.0,
        np.log10(np.where(total_D > 0.0, total_D, 1.0)),
        0.0,
    )
    matrix = np.column_stack(
        (
            total_alt,
            expected_bg,
            s_m2,
            s_m3a,
            theta_m3a,
            s_m3c,
            pos_ge1,
            pos_ge2,
            max_share,
            gini,
            gof,
            total_hge,
        )
    )
    return ensure_feature_matrix(matrix, 12, "A12 features")


def compute_a12(obs, pipeline=None, kappa=None, target_fpr=None, callers=None):
    """Compute the 12-dimensional sensitivity feature matrix ``(S,12)``.

    A12 implements planning-A section 5 definitions over valid loci only
    (keep=True) and is sensitivity-only. ``kappa``/``target_fpr`` follow the
    same semantics as ``compute_b8``; A12 itself does not use M3b.
    """
    resolved_pipeline = _resolve_pipeline(pipeline)
    fpr = resolve_target_fpr(resolved_pipeline, target_fpr)
    resolved_kappa = resolve_feature_kappa(kappa)
    caller_set = build_feature_callers(
        resolved_pipeline, resolved_kappa, callers=callers
    )
    canonical = canonicalize_obs(obs)
    return compute_a12_from_canonical(canonical, caller_set, fpr)
