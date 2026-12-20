#!/usr/bin/env python3
# ============================================================================
# File     : callers_m3_core.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Vectorized likelihood-grid kernels shared by M3a, M3b and M3c:
#            Poisson LLR, Binomial/Beta-Binomial LLR, derivative at zero and
#            deterministic M3c trimming.
# Inputs   : Validated batch arrays D,n,e_hat,c,keep and theta grid.
# Outputs  : Batch score arrays with theta/status/log-likelihood diagnostics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_m3_core import evaluate_m3a_batch
# Notes    : theta=0 is the first grid column; positive grid follows the
#            configured log10 range. All masks only use keep=True loci.
# ============================================================================

from __future__ import annotations

import numpy as np
from scipy.special import digamma, gammaln, xlogy

from lib.callers_common import CallerError

STATUS_OK = "ok"
STATUS_NO_VALID = "no_valid_loci"
STATUS_INSUFFICIENT = "insufficient_loci"
BOUNDARY_ZERO = "boundary_zero"
BOUNDARY_LOWER = "boundary_lower_grid"
BOUNDARY_UPPER = "boundary_upper_grid"
PROB_CLIP_EPS = 1e-12


def validate_kappa(kappa):
    """Validate M3b kappa as None (binomial) or positive finite float."""
    if kappa is None:
        return None
    if isinstance(kappa, bool) or not isinstance(
        kappa, (int, float, np.integer, np.floating)
    ):
        raise CallerError("kappa must be None or a finite positive real number")
    value = float(kappa)
    if not np.isfinite(value) or value <= 0.0:
        raise CallerError("kappa must be None or a finite positive real number")
    return value


def _poisson_ell_grid(D, n, e_hat, c, keep, theta_all):
    """Poisson joint log-likelihood ell(theta) for a batch, shape (B,G)."""
    D3 = D.astype(np.float64)[:, None, :]
    n3 = n.astype(np.float64)[:, None, :]
    e3 = e_hat[:, None, :]
    c3 = c[:, None, :]
    theta3 = theta_all[None, :, None]
    lam = D3 * (theta3 * c3 + e3)
    term = xlogy(n3, lam) - lam
    weight = keep[:, None, :].astype(np.float64)
    return np.sum(term * weight, axis=2)


def _binomial_ell_grid(D, n, e_hat, c, keep, theta_all):
    """Binomial log-likelihood ell(theta) for a batch, shape (B,G)."""
    D3 = D.astype(np.float64)[:, None, :]
    n3 = n.astype(np.float64)[:, None, :]
    e3 = e_hat[:, None, :]
    c3 = c[:, None, :]
    theta3 = theta_all[None, :, None]
    p = np.clip(theta3 * c3 + e3, PROB_CLIP_EPS, 1.0 - PROB_CLIP_EPS)
    comb = gammaln(D3 + 1.0) - gammaln(n3 + 1.0) - gammaln(D3 - n3 + 1.0)
    term = comb + xlogy(n3, p) + xlogy(D3 - n3, 1.0 - p)
    weight = keep[:, None, :].astype(np.float64)
    return np.sum(term * weight, axis=2)


def _betabinomial_ell_grid(D, n, e_hat, c, keep, theta_all, kappa):
    """Beta-Binomial marginal log-likelihood ell(theta), shape (B,G)."""
    D3 = D.astype(np.float64)[:, None, :]
    n3 = n.astype(np.float64)[:, None, :]
    e3 = e_hat[:, None, :]
    c3 = c[:, None, :]
    theta3 = theta_all[None, :, None]
    p = np.clip(theta3 * c3 + e3, PROB_CLIP_EPS, 1.0 - PROB_CLIP_EPS)
    a = kappa * p
    b = kappa * (1.0 - p)
    base = (
        gammaln(D3 + 1.0)
        - gammaln(n3 + 1.0)
        - gammaln(D3 - n3 + 1.0)
        - gammaln(D3 + kappa)
        + gammaln(kappa)
    )
    term = base + gammaln(n3 + a) + gammaln(D3 - n3 + b) - gammaln(a) - gammaln(b)
    weight = keep[:, None, :].astype(np.float64)
    return np.sum(term * weight, axis=2)


def m3a_ell_prime_zero(D, n, e_hat, c, keep):
    """Analytic derivative ell'(0) for the Poisson LLR, shape (B,)."""
    n_f = n.astype(np.float64)
    D_f = D.astype(np.float64)
    term = n_f * c / e_hat - D_f * c
    term = np.where(keep, term, 0.0)
    return np.sum(term, axis=1)


def m3b_ell_prime_zero(D, n, e_hat, c, keep, kappa):
    """Analytic derivative ell'(0) for Binomial/Beta-Binomial LLR, shape (B,)."""
    n_f = n.astype(np.float64)
    D_f = D.astype(np.float64)
    if kappa is None:
        term = c * (n_f / e_hat - (D_f - n_f) / (1.0 - e_hat))
    else:
        a0 = kappa * e_hat
        b0 = kappa * (1.0 - e_hat)
        expr = kappa * (
            digamma(n_f + a0)
            - digamma(a0)
            - digamma((D_f - n_f) + b0)
            + digamma(b0)
        )
        term = c * expr
    term = np.where(keep, term, 0.0)
    return np.sum(term, axis=1)


def _m3a_stats(ell, theta_all, k_valid, ell_prime):
    """Convert Poisson ell grid into score/theta/status arrays for a batch."""
    n_samples = ell.shape[0]
    n_grid = theta_all.shape[0]
    ell0 = ell[:, 0]
    pos_ell = ell[:, 1:]
    best_pos_idx = np.argmax(pos_ell, axis=1)
    best_pos_ell = pos_ell[np.arange(n_samples), best_pos_idx]
    best_theta = theta_all[best_pos_idx + 1]
    score = np.zeros(n_samples, dtype=np.float64)
    theta = np.zeros(n_samples, dtype=np.float64)
    ll_hat = ell0.copy()
    grid_index = np.zeros(n_samples, dtype=np.int64)
    statuses = [STATUS_NO_VALID] * n_samples
    for idx in range(n_samples):
        if int(k_valid[idx]) == 0:
            statuses[idx] = STATUS_NO_VALID
            continue
        if ell_prime[idx] <= 0.0 or best_pos_ell[idx] <= ell0[idx]:
            statuses[idx] = BOUNDARY_ZERO
            continue
        grid_index[idx] = int(best_pos_idx[idx]) + 1
        theta[idx] = float(best_theta[idx])
        ll_hat[idx] = float(best_pos_ell[idx])
        score[idx] = max(2.0 * float(best_pos_ell[idx] - ell0[idx]), 0.0)
        if grid_index[idx] == n_grid - 1:
            statuses[idx] = BOUNDARY_UPPER
        elif grid_index[idx] == 1:
            statuses[idx] = BOUNDARY_LOWER
        else:
            statuses[idx] = STATUS_OK
    return {
        "score": score,
        "theta_hat": theta,
        "theta_hat_grid": theta.copy(),
        "theta_status": statuses,
        "log_likelihood_0": ell0.copy(),
        "log_likelihood_hat": ll_hat,
        "ell_prime_0": ell_prime.copy(),
        "grid_index": grid_index,
        "K_valid": k_valid.copy(),
    }


def _m3b_stats(ell, theta_all, k_valid, ell_prime):
    """Convert Binomial/Beta-Binomial ell grid into score/theta/status."""
    n_samples = ell.shape[0]
    n_grid = theta_all.shape[0]
    ell0 = ell[:, 0]
    best_idx = np.argmax(ell, axis=1)
    best_ell = ell[np.arange(n_samples), best_idx]
    best_theta = theta_all[best_idx]
    score = np.maximum(2.0 * (best_ell - ell0), 0.0)
    theta = best_theta.astype(np.float64, copy=True)
    ll_hat = best_ell.astype(np.float64, copy=True)
    statuses = [STATUS_NO_VALID] * n_samples
    for idx in range(n_samples):
        if int(k_valid[idx]) == 0:
            statuses[idx] = STATUS_NO_VALID
            theta[idx] = 0.0
            ll_hat[idx] = ell0[idx]
            score[idx] = 0.0
        elif int(best_idx[idx]) == 0:
            statuses[idx] = BOUNDARY_ZERO
            theta[idx] = 0.0
            ll_hat[idx] = ell0[idx]
            score[idx] = 0.0
        elif int(best_idx[idx]) == n_grid - 1:
            statuses[idx] = BOUNDARY_UPPER
        elif int(best_idx[idx]) == 1:
            statuses[idx] = BOUNDARY_LOWER
        else:
            statuses[idx] = STATUS_OK
    return {
        "score": score,
        "theta_hat": theta,
        "theta_hat_grid": theta.copy(),
        "theta_status": statuses,
        "log_likelihood_0": ell0.copy(),
        "log_likelihood_hat": ll_hat,
        "ell_prime_0": ell_prime.copy(),
        "grid_index": best_idx.astype(np.int64),
        "K_valid": k_valid.copy(),
    }


def evaluate_m3a_batch(D, n, e_hat, c, keep, theta_all):
    """Evaluate M3a on one batch and return score/detail arrays."""
    k_valid = keep.sum(axis=1).astype(np.int64)
    ell = _poisson_ell_grid(D, n, e_hat, c, keep, theta_all)
    if not np.all(np.isfinite(ell)):
        raise CallerError("M3a log-likelihood grid contains non-finite values")
    ell_prime = m3a_ell_prime_zero(D, n, e_hat, c, keep)
    if not np.all(np.isfinite(ell_prime)):
        raise CallerError("M3a ell_prime_0 contains non-finite values")
    return _m3a_stats(ell, theta_all, k_valid, ell_prime)


def evaluate_m3b_batch(D, n, e_hat, c, keep, theta_all, kappa):
    """Evaluate M3b on one batch and return score/detail arrays."""
    k_valid = keep.sum(axis=1).astype(np.int64)
    if kappa is None:
        ell = _binomial_ell_grid(D, n, e_hat, c, keep, theta_all)
    else:
        ell = _betabinomial_ell_grid(D, n, e_hat, c, keep, theta_all, kappa)
    if not np.all(np.isfinite(ell)):
        raise CallerError("M3b log-likelihood grid contains non-finite values")
    ell_prime = m3b_ell_prime_zero(D, n, e_hat, c, keep, kappa)
    if not np.all(np.isfinite(ell_prime)):
        raise CallerError("M3b ell_prime_0 contains non-finite values")
    return _m3b_stats(ell, theta_all, k_valid, ell_prime)


def trim_for_m3c_batch(n, keep, min_k, trim_top_n):
    """Trim top-n loci per sample deterministically by (-n, locus_index).

    Returns ``(trimmed_keep, trimmed_indices, K_valid)``. Samples with
    K_valid < min_k receive an all-False evaluation mask and an empty trim
    list. Ties in observed count n are broken by smaller locus index first.
    """
    n_samples, n_loci = n.shape
    trimmed_keep = np.zeros((n_samples, n_loci), dtype=bool)
    trimmed_indices = []
    k_valid = keep.sum(axis=1).astype(np.int64)
    for idx in range(n_samples):
        valid = np.flatnonzero(keep[idx])
        if valid.size < int(min_k):
            trimmed_indices.append([])
            continue
        order = valid[np.lexsort((valid, -n[idx, valid]))]
        chosen = order[: min(int(trim_top_n), int(valid.size))]
        row_keep = keep[idx].copy()
        row_keep[chosen] = False
        trimmed_keep[idx] = row_keep
        trimmed_indices.append([int(col) for col in chosen])
    return trimmed_keep, trimmed_indices, k_valid
