#!/usr/bin/env python3
# ============================================================================
# File     : callers_m3.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Implement M3a (joint Poisson LLR), M3b (Binomial/Beta-Binomial
#            robust LLR) and M3c (trimmed joint LLR) caller classes.
# Inputs   : Observation dicts with D,n,e_hat,c,keep; pipeline theta grid and
#            M3c trimming settings (optional explicit overrides).
# Outputs  : Continuous finite scores and score_details diagnostics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers import M3aCaller, M3bCaller, M3cCaller
# Notes    : M3b kappa=None uses Binomial likelihood; finite positive kappa
#            uses Beta-Binomial with that prior concentration. M3c tie-break
#            is deterministic by (-n_i, locus_index) and never uses truth.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers_base import BaseMRDCaller
from lib.callers_common import (
    CallerError,
    validate_obs,
    validate_positive_int,
    validate_scores,
)
from lib.callers_config import (
    build_theta_grid,
    load_caller_params,
    validate_theta_grid_points,
    validate_theta_grid_range,
)
from lib.callers_m3_core import (
    STATUS_INSUFFICIENT,
    STATUS_OK,
    evaluate_m3a_batch,
    evaluate_m3b_batch,
    trim_for_m3c_batch,
    validate_kappa,
)

_M3_NUMERIC_KEYS = (
    "score",
    "theta_hat",
    "theta_hat_grid",
    "log_likelihood_0",
    "log_likelihood_hat",
    "ell_prime_0",
    "grid_index",
    "K_valid",
)
_M3_INT_KEYS = ("grid_index", "K_valid")


def _allocate_m3_result(n_samples, extra_int_keys=()):
    """Allocate numeric/status detail arrays for M3 callers."""
    out = {}
    int_keys = set(_M3_INT_KEYS) | set(extra_int_keys)
    for key in _M3_NUMERIC_KEYS + tuple(extra_int_keys):
        if key in out:
            continue
        dtype = np.int64 if key in int_keys else np.float64
        out[key] = np.zeros(n_samples, dtype=dtype)
    out["theta_status"] = [""] * n_samples
    return out


def _validate_m3_result(result, n_samples, label):
    """Validate finite scores/theta and matching lengths in M3 details."""
    result["score"] = validate_scores(result["score"], n_samples, label)
    for key in ("theta_hat", "theta_hat_grid", "log_likelihood_0",
                "log_likelihood_hat", "ell_prime_0"):
        if not np.all(np.isfinite(result[key])):
            raise CallerError("{} {} contains non-finite values".format(label, key))
    if len(result["theta_status"]) != n_samples:
        raise CallerError("{} theta_status length mismatch".format(label))
    return result


class M3aCaller(BaseMRDCaller):
    """Context-weighted joint Poisson LLR caller (M3a)."""

    model_id = "M3a"

    def __init__(
        self,
        theta_grid_log10_range=None,
        theta_grid_points=None,
        batch_size=None,
    ):
        """Initialize theta grid from arguments or pipeline callers section."""
        super().__init__(batch_size=batch_size)
        if theta_grid_log10_range is None or theta_grid_points is None:
            params = load_caller_params()
            if theta_grid_log10_range is None:
                theta_grid_log10_range = params["theta_grid_log10_range"]
            if theta_grid_points is None:
                theta_grid_points = params["theta_grid_points"]
        self.theta_grid_log10_range = validate_theta_grid_range(
            theta_grid_log10_range
        )
        self.theta_grid_points = validate_theta_grid_points(theta_grid_points)
        self.theta_grid = build_theta_grid(
            self.theta_grid_log10_range, self.theta_grid_points
        )
        self._theta_all = np.concatenate(([0.0], self.theta_grid))

    def _evaluate(self, obs):
        """Validate obs and evaluate M3a across batches."""
        validated = validate_obs(obs)
        D = validated["D"]
        n_samples = D.shape[0]
        out = _allocate_m3_result(n_samples)
        for start in range(0, n_samples, self.batch_size):
            end = min(start + self.batch_size, n_samples)
            sl = slice(start, end)
            stats = evaluate_m3a_batch(
                D[sl], validated["n"][sl], validated["e_hat"][sl],
                validated["c"][sl], validated["keep"][sl], self._theta_all,
            )
            for key in _M3_NUMERIC_KEYS:
                out[key][start:end] = stats[key]
            out["theta_status"][start:end] = stats["theta_status"]
        out["theta_grid_log10_range"] = list(self.theta_grid_log10_range)
        out["theta_grid_points"] = int(self.theta_grid_points)
        return _validate_m3_result(
            out, n_samples, "{}.score".format(self.model_id)
        )

    def score(self, obs):
        """Return continuous M3a scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M3a score, theta_hat, theta_status, log-likelihood diagnostics."""
        return self._evaluate(obs)


class M3bCaller(BaseMRDCaller):
    """Robust LLR caller using Binomial (kappa=None) or Beta-Binomial (M3b)."""

    model_id = "M3b"

    def __init__(
        self,
        kappa=None,
        theta_grid_log10_range=None,
        theta_grid_points=None,
        batch_size=None,
    ):
        """Initialize kappa (None=binomial) and theta grid from pipeline."""
        super().__init__(batch_size=batch_size)
        if theta_grid_log10_range is None or theta_grid_points is None:
            params = load_caller_params()
            if theta_grid_log10_range is None:
                theta_grid_log10_range = params["theta_grid_log10_range"]
            if theta_grid_points is None:
                theta_grid_points = params["theta_grid_points"]
        self.kappa = validate_kappa(kappa)
        self.kappa_effective = (
            "binomial" if self.kappa is None else float(self.kappa)
        )
        self.theta_grid_log10_range = validate_theta_grid_range(
            theta_grid_log10_range
        )
        self.theta_grid_points = validate_theta_grid_points(theta_grid_points)
        self.theta_grid = build_theta_grid(
            self.theta_grid_log10_range, self.theta_grid_points
        )
        self._theta_all = np.concatenate(([0.0], self.theta_grid))

    def _evaluate(self, obs):
        """Validate obs and evaluate M3b across batches."""
        validated = validate_obs(obs)
        D = validated["D"]
        n_samples = D.shape[0]
        out = _allocate_m3_result(n_samples)
        for start in range(0, n_samples, self.batch_size):
            end = min(start + self.batch_size, n_samples)
            sl = slice(start, end)
            stats = evaluate_m3b_batch(
                D[sl], validated["n"][sl], validated["e_hat"][sl],
                validated["c"][sl], validated["keep"][sl], self._theta_all,
                self.kappa,
            )
            for key in _M3_NUMERIC_KEYS:
                out[key][start:end] = stats[key]
            out["theta_status"][start:end] = stats["theta_status"]
        out["kappa_effective"] = self.kappa_effective
        out["theta_grid_log10_range"] = list(self.theta_grid_log10_range)
        out["theta_grid_points"] = int(self.theta_grid_points)
        return _validate_m3_result(
            out, n_samples, "{}.score".format(self.model_id)
        )

    def score(self, obs):
        """Return continuous M3b scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M3b score, theta_hat, theta_status and kappa_effective."""
        return self._evaluate(obs)


def _evaluate_m3c_chunk(D, n, e_hat, c, keep, theta_all, min_k, trim_top_n):
    """Evaluate one M3c batch with trimming and insufficient-loci marking."""
    trimmed_keep, trimmed_lists, k_valid = trim_for_m3c_batch(
        n, keep, min_k, trim_top_n
    )
    stats = evaluate_m3a_batch(D, n, e_hat, c, trimmed_keep, theta_all)
    n_samples = D.shape[0]
    eligible = k_valid >= int(min_k)
    k_kept = np.zeros(n_samples, dtype=np.int64)
    statuses = [STATUS_INSUFFICIENT] * n_samples
    theta_status = [STATUS_INSUFFICIENT] * n_samples
    for idx in range(n_samples):
        if not bool(eligible[idx]):
            stats["score"][idx] = 0.0
            stats["theta_hat"][idx] = 0.0
            stats["theta_hat_grid"][idx] = 0.0
            stats["log_likelihood_0"][idx] = 0.0
            stats["log_likelihood_hat"][idx] = 0.0
            stats["ell_prime_0"][idx] = 0.0
            stats["grid_index"][idx] = 0
            continue
        statuses[idx] = STATUS_OK
        theta_status[idx] = stats["theta_status"][idx]
        k_kept[idx] = int(np.count_nonzero(trimmed_keep[idx]))
    stats["K_valid"] = k_valid
    stats["K_kept"] = k_kept
    stats["status"] = statuses
    stats["theta_status"] = theta_status
    stats["trimmed_indices"] = trimmed_lists
    return stats


class M3cCaller(BaseMRDCaller):
    """Trimmed joint Poisson LLR caller (pre-registered M3c extension)."""

    model_id = "M3c"

    def __init__(
        self,
        min_k=None,
        trim_top_n=None,
        theta_grid_log10_range=None,
        theta_grid_points=None,
        batch_size=None,
    ):
        """Initialize trimming and theta-grid settings from arguments/pipeline."""
        super().__init__(batch_size=batch_size)
        if (
            min_k is None
            or trim_top_n is None
            or theta_grid_log10_range is None
            or theta_grid_points is None
        ):
            params = load_caller_params()
            if min_k is None:
                min_k = params["m3c_min_k"]
            if trim_top_n is None:
                trim_top_n = params["m3c_trim_top_n"]
            if theta_grid_log10_range is None:
                theta_grid_log10_range = params["theta_grid_log10_range"]
            if theta_grid_points is None:
                theta_grid_points = params["theta_grid_points"]
        self.min_k = validate_positive_int(min_k, "m3c_min_k")
        self.trim_top_n = validate_positive_int(trim_top_n, "m3c_trim_top_n")
        self.theta_grid_log10_range = validate_theta_grid_range(
            theta_grid_log10_range
        )
        self.theta_grid_points = validate_theta_grid_points(theta_grid_points)
        self.theta_grid = build_theta_grid(
            self.theta_grid_log10_range, self.theta_grid_points
        )
        self._theta_all = np.concatenate(([0.0], self.theta_grid))

    def _evaluate(self, obs):
        """Validate obs and evaluate M3c across batches."""
        validated = validate_obs(obs)
        D = validated["D"]
        n_samples = D.shape[0]
        out = _allocate_m3_result(n_samples, extra_int_keys=("K_kept",))
        out["status"] = [STATUS_INSUFFICIENT] * n_samples
        out["trimmed_indices"] = [[] for _ in range(n_samples)]
        for start in range(0, n_samples, self.batch_size):
            end = min(start + self.batch_size, n_samples)
            sl = slice(start, end)
            stats = _evaluate_m3c_chunk(
                D[sl], validated["n"][sl], validated["e_hat"][sl],
                validated["c"][sl], validated["keep"][sl], self._theta_all,
                self.min_k, self.trim_top_n,
            )
            for key in _M3_NUMERIC_KEYS + ("K_kept",):
                out[key][start:end] = stats[key]
            out["theta_status"][start:end] = stats["theta_status"]
            out["status"][start:end] = stats["status"]
            out["trimmed_indices"][start:end] = stats["trimmed_indices"]
        out["min_k"] = int(self.min_k)
        out["trim_top_n"] = int(self.trim_top_n)
        out["theta_grid_log10_range"] = list(self.theta_grid_log10_range)
        out["theta_grid_points"] = int(self.theta_grid_points)
        return _validate_m3_result(
            out, n_samples, "{}.score".format(self.model_id)
        )

    def score(self, obs):
        """Return continuous M3c scores of shape ``(S,)``."""
        return self._evaluate(obs)["score"]

    def score_details(self, obs):
        """Return M3c score, trimmed_indices, K_valid/K_kept, theta and status."""
        return self._evaluate(obs)
