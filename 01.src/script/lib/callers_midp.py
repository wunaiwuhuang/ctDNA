#!/usr/bin/env python3
# ============================================================================
# File     : callers_midp.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Implement mid-P statistical callers M1a (single-locus max),
#            M1b (second-order consensus) and M2 (joint Poisson count).
# Inputs   : Validated observation dicts with D,n,e_hat,c,keep arrays.
# Outputs  : Continuous finite score arrays and score_details diagnostics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers import M1aCaller, M1bCaller, M2Caller
# Notes    : Only keep=True loci contribute; mid-P uses log-survival/log-pmf
#            to avoid 1-cdf underflow. Default thresholds come from pipeline.
# ============================================================================

from __future__ import annotations

import numpy as np
from scipy.stats import binom, poisson

from lib.callers_base import BaseMRDCaller
from lib.callers_common import (
    CallerError,
    log_midp_from_logs,
    validate_obs,
    validate_positive_int,
    validate_scores,
)
from lib.callers_config import load_caller_params


def _single_locus_scores(D, n, e_hat, keep, min_support):
    """Compute per-locus M1a/M1b scores s_i and K_valid per sample.

    Returns ``(s_matrix, K_valid)``. Significant valid loci (``n>=min_support``)
    carry ``-log10(K_valid * p_mid)``; other valid loci get 0; keep=False loci
    are 0 and must be masked out by callers before max/order statistics.
    """
    n_samples, n_loci = D.shape
    k_valid = keep.sum(axis=1).astype(np.int64)
    s_matrix = np.zeros((n_samples, n_loci), dtype=np.float64)
    if n_loci == 0:
        return s_matrix, k_valid
    sig_mask = keep & (n >= int(min_support))
    if not np.any(sig_mask):
        return s_matrix, k_valid
    rows, cols = np.nonzero(sig_mask)
    D_sel = D[rows, cols].astype(np.float64)
    n_sel = n[rows, cols].astype(np.float64)
    e_sel = e_hat[rows, cols]
    log_pmf = binom.logpmf(n_sel, D_sel, e_sel)
    log_sf = binom.logsf(n_sel - 1.0, D_sel, e_sel)
    log_pmid = log_midp_from_logs(log_sf, log_pmf)
    k_sel = k_valid[rows].astype(np.float64)
    s_vals = -(np.log(k_sel) + log_pmid) / np.log(10.0)
    s_matrix[rows, cols] = s_vals
    return s_matrix, k_valid


def _masked_locus_scores(s_matrix, keep):
    """Set keep=False loci to -Inf for valid-locus-only aggregations."""
    return np.where(keep, s_matrix, -np.inf)


class M1aCaller(BaseMRDCaller):
    """Single-locus mid-P caller: max_i s_i over valid loci (M1a)."""

    model_id = "M1a"

    def __init__(self, min_support=None, batch_size=None):
        """Initialize min_support from argument or pipeline default."""
        super().__init__(batch_size=batch_size)
        if min_support is None:
            min_support = load_caller_params()["m1a_min_support"]
        self.min_support = validate_positive_int(min_support, "m1a_min_support")

    def _evaluate(self, obs):
        """Validate obs and compute M1a score plus locus diagnostics."""
        validated = validate_obs(obs)
        D, n = validated["D"], validated["n"]
        e_hat, keep = validated["e_hat"], validated["keep"]
        s_matrix, k_valid = _single_locus_scores(
            D, n, e_hat, keep, self.min_support
        )
        n_samples, n_loci = D.shape
        score = np.zeros(n_samples, dtype=np.float64)
        max_locus = np.full(n_samples, -1, dtype=np.int64)
        if n_loci > 0:
            masked = _masked_locus_scores(s_matrix, keep)
            has_valid = k_valid > 0
            if np.any(has_valid):
                score[has_valid] = np.max(masked[has_valid], axis=1)
                max_locus[has_valid] = np.argmax(masked[has_valid], axis=1)
        score = validate_scores(score, n_samples, "{}.score".format(self.model_id))
        n_sig = (keep & (n >= self.min_support)).sum(axis=1).astype(np.int64)
        return {
            "score": score,
            "K_valid": k_valid,
            "n_significant_loci": n_sig,
            "max_locus_index": max_locus,
            "min_support": int(self.min_support),
        }

    def score(self, obs):
        """Return continuous M1a scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M1a score, K_valid, significant count and max locus."""
        return self._evaluate(obs)


class M1bCaller(BaseMRDCaller):
    """Second-order consensus caller using the shared M1a per-locus scores."""

    model_id = "M1b"

    def __init__(self, min_loci=None, min_support=None, batch_size=None):
        """Initialize min_loci/min_support from arguments or pipeline."""
        super().__init__(batch_size=batch_size)
        if min_loci is None or min_support is None:
            params = load_caller_params()
            if min_loci is None:
                min_loci = params["m1b_min_loci"]
            if min_support is None:
                min_support = params["m1a_min_support"]
        self.min_loci = validate_positive_int(min_loci, "m1b_min_loci")
        self.min_support = validate_positive_int(min_support, "m1a_min_support")

    def _evaluate(self, obs):
        """Validate obs and compute second-order statistic over valid loci."""
        validated = validate_obs(obs)
        D, n = validated["D"], validated["n"]
        e_hat, keep = validated["e_hat"], validated["keep"]
        s_matrix, k_valid = _single_locus_scores(
            D, n, e_hat, keep, self.min_support
        )
        n_samples, n_loci = D.shape
        score = np.zeros(n_samples, dtype=np.float64)
        if n_loci >= self.min_loci:
            masked = _masked_locus_scores(s_matrix, keep)
            sorted_desc = np.sort(masked, axis=1)[:, ::-1]
            eligible = k_valid >= self.min_loci
            if np.any(eligible):
                score[eligible] = sorted_desc[eligible, self.min_loci - 1]
        score = validate_scores(score, n_samples, "{}.score".format(self.model_id))
        eligible = k_valid >= self.min_loci
        status = [
            "ok" if bool(flag) else "insufficient_loci" for flag in eligible
        ]
        n_sig = (keep & (n >= self.min_support)).sum(axis=1).astype(np.int64)
        return {
            "score": score,
            "K_valid": k_valid,
            "status": status,
            "min_loci": int(self.min_loci),
            "min_support": int(self.min_support),
            "n_significant_loci": n_sig,
        }

    def score(self, obs):
        """Return continuous M1b scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M1b score, K_valid, status and significant-locus counts."""
        return self._evaluate(obs)


class M2Caller(BaseMRDCaller):
    """Joint-count mid-P caller using Poisson null sum (M2)."""

    model_id = "M2"

    def __init__(self, batch_size=None):
        """Initialize optional batching; no method parameters to read."""
        super().__init__(batch_size=batch_size)

    def _evaluate(self, obs):
        """Validate obs and compute M2 scores plus aggregate counts."""
        validated = validate_obs(obs)
        D, n = validated["D"], validated["n"]
        e_hat, keep = validated["e_hat"], validated["keep"]
        n_samples = D.shape[0]
        k_valid = keep.sum(axis=1).astype(np.int64)
        kept_n = np.where(keep, n, 0).astype(np.int64)
        n_obs = kept_n.sum(axis=1, dtype=np.int64)
        lam0 = np.where(keep, D.astype(np.float64) * e_hat, 0.0).sum(axis=1)
        score = np.zeros(n_samples, dtype=np.float64)
        active = (n_obs > 0) & (lam0 > 0.0)
        if np.any(active):
            count = n_obs[active].astype(np.float64)
            rate = lam0[active]
            log_pmf = poisson.logpmf(count, rate)
            log_sf = poisson.logsf(count - 1.0, rate)
            log_pmid = log_midp_from_logs(log_sf, log_pmf)
            score[active] = -log_pmid
        score = np.maximum(score, 0.0)
        score = validate_scores(score, n_samples, "{}.score".format(self.model_id))
        if not np.all(np.isfinite(lam0)):
            raise CallerError("M2 lambda0 contains non-finite values")
        return {
            "score": score,
            "N_obs": n_obs,
            "lambda0": lam0,
            "K_valid": k_valid,
        }

    def score(self, obs):
        """Return continuous M2 scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M2 score, total observed count, expected lambda and K_valid."""
        return self._evaluate(obs)
