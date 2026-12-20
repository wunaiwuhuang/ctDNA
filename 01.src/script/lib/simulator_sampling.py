#!/usr/bin/env python3
# ============================================================================
# File     : simulator_sampling.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Vectorized random sampling components for the 4-layer simulator:
#            channel assignment, clonality multipliers, CHIP loci/VAFs, WBC
#            mechanistic/parametric observations and Beta-Binomial error rates.
# Inputs   : numpy Generator, validated scalar/array parameters.
# Outputs  : numpy arrays with explicit dtypes; no truth/obs leakage.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_sampling import ...
# Notes    : Every draw uses the caller-supplied Generator in a fixed order.
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.simulator_common import SimulatorError


def _as_positive_int(value, name):
    """Validate a positive plain integer (bool rejected)."""
    if isinstance(value, bool):
        raise SimulatorError("{} must be a positive integer".format(name))
    if hasattr(value, "item") and not isinstance(value, (int, np.integer)):
        value = value.item()
    if not isinstance(value, (int, np.integer)):
        raise SimulatorError("{} must be a positive integer".format(name))
    value = int(value)
    if value <= 0:
        raise SimulatorError("{} must be a positive integer".format(name))
    return value


def validate_channel_indices(channel_indices, n_samples, K):
    """Validate explicit channel indices of shape (K,) or (S,K) in 0..5."""
    raw = np.asarray(channel_indices)
    if raw.dtype.kind not in ("i", "u"):
        if raw.dtype.kind == "f" and np.all(np.isfinite(raw)) and np.all(raw == np.floor(raw)):
            raw = raw.astype(np.int64)
        else:
            raise SimulatorError("channel_indices must contain integers 0..5")
    if raw.ndim == 1:
        if raw.shape[0] != K:
            raise SimulatorError(
                "1-D channel_indices length {} does not match K {}".format(
                    raw.shape[0], K
                )
            )
        out = np.broadcast_to(raw.astype(np.int64), (n_samples, K)).copy()
    elif raw.ndim == 2:
        if raw.shape != (n_samples, K):
            raise SimulatorError(
                "2-D channel_indices shape {} does not match ({},{})".format(
                    raw.shape, n_samples, K
                )
            )
        out = raw.astype(np.int64).copy()
    else:
        raise SimulatorError("channel_indices must be 1-D or 2-D")
    if np.any(out < 0) or np.any(out >= 6):
        raise SimulatorError("channel_indices values must lie in 0..5")
    return out


def draw_channel_indices(rng, n_samples, K, effective_mode, spectrum_probs,
                         channel_indices=None):
    """Draw or validate per-locus channel indices for the mutation spectrum."""
    if channel_indices is not None:
        return validate_channel_indices(channel_indices, n_samples, K)
    probs = np.asarray(spectrum_probs, dtype=np.float64)
    if probs.shape != (6,) or not np.all(np.isfinite(probs)) or np.any(probs < 0):
        raise SimulatorError("mutation spectrum probabilities must be 6 finite values")
    total = float(probs.sum())
    if total <= 0.0:
        raise SimulatorError("mutation spectrum probabilities must sum to > 0")
    probs = probs / total
    cumulative = np.cumsum(probs)
    cumulative[-1] = 1.0
    if effective_mode == "per_sample":
        draws = rng.random((n_samples, K))
        indices = np.searchsorted(cumulative, draws, side="right")
        return np.minimum(indices, 5).astype(np.int64)
    draws = rng.random(K)
    per_locus = np.searchsorted(cumulative, draws, side="right")
    per_locus = np.minimum(per_locus, 5).astype(np.int64)
    return np.broadcast_to(per_locus, (n_samples, K)).copy()


def sample_clonality(rng, n_samples, K, clonality_cfg, c_override=None):
    """Sample or broadcast clone multipliers c_i in [0,1] for each sample/locus."""
    if c_override is not None:
        return _coerce_c_override(c_override, n_samples, K)
    if not isinstance(clonality_cfg, dict):
        raise SimulatorError("pipeline simulator.clonality must be a mapping")
    try:
        prob = float(clonality_cfg["clonal_prob"])
        clonal_c = float(clonality_cfg["clonal_fraction"])
        sub_range = clonality_cfg["subclonal_range"]
    except (KeyError, TypeError, ValueError) as exc:
        raise SimulatorError("invalid simulator.clonality config: {}".format(exc))
    if not 0.0 <= prob <= 1.0 or not math.isfinite(prob):
        raise SimulatorError("clonality.clonal_prob must be finite in [0,1]")
    if not 0.0 <= clonal_c <= 1.0 or not math.isfinite(clonal_c):
        raise SimulatorError("clonality.clonal_fraction must be finite in [0,1]")
    if not isinstance(sub_range, (list, tuple)) or len(sub_range) != 2:
        raise SimulatorError("clonality.subclonal_range must have two values")
    lo, hi = float(sub_range[0]), float(sub_range[1])
    if not (math.isfinite(lo) and math.isfinite(hi) and 0.0 <= lo <= hi <= 1.0):
        raise SimulatorError("clonality.subclonal_range must satisfy 0 <= lo <= hi <= 1")
    is_clonal = rng.random((n_samples, K)) < prob
    subclonal = rng.uniform(lo, hi, size=(n_samples, K))
    values = np.where(is_clonal, clonal_c, subclonal)
    return np.ascontiguousarray(values, dtype=np.float64)


def _coerce_c_override(c_override, n_samples, K):
    """Validate and broadcast an explicit c_override array/scalar."""
    raw = np.asarray(c_override, dtype=np.float64)
    if raw.ndim == 0:
        out = np.full((n_samples, K), float(raw), dtype=np.float64)
    elif raw.ndim == 1:
        if raw.shape[0] != K:
            raise SimulatorError("c_override 1-D length must equal K")
        out = np.broadcast_to(raw, (n_samples, K)).copy()
    elif raw.ndim == 2 and raw.shape == (n_samples, K):
        out = raw.copy()
    elif raw.ndim == 2 and raw.shape == (n_samples, 1):
        out = np.broadcast_to(raw, (n_samples, K)).copy()
    else:
        raise SimulatorError("c_override shape must be scalar, (K,), (S,K) or (S,1)")
    if not np.all(np.isfinite(out)):
        raise SimulatorError("c_override must be finite")
    if np.any(out < 0.0) or np.any(out > 1.0):
        raise SimulatorError("c_override values must lie in [0,1]")
    return np.ascontiguousarray(out, dtype=np.float64)


def sample_chip_fields(rng, n_samples, K, prevalence, max_clones, vaf_range,
                       locus_weights, distribution):
    """Sample sample-level CHIP presence, clone loci and log-uniform VAFs.

    For an affected sample the clone count is uniform on 1..max_clones and loci
    are drawn without replacement (weighted when locus_weights is supplied).
    Returns a dict with f_chip, chip_present, chip_locus and chip_clone_count.
    """
    f_chip = np.zeros((n_samples, K), dtype=np.float64)
    clone_count = np.zeros(n_samples, dtype=np.int64)
    if distribution != "log_uniform":
        raise SimulatorError("unsupported chip.vaf_distribution: {}".format(distribution))
    lo, hi = float(vaf_range[0]), float(vaf_range[1])
    if not (math.isfinite(lo) and math.isfinite(hi) and 0.0 < lo <= hi < 1.0):
        raise SimulatorError("chip_vaf_range must satisfy 0 < lo <= hi < 1")
    if prevalence <= 0.0:
        return _chip_result(f_chip, clone_count)
    affected = rng.random(n_samples) < prevalence
    rows = np.flatnonzero(affected)
    if rows.size == 0:
        return _chip_result(f_chip, clone_count)
    if max_clones == 1:
        counts = np.ones(rows.size, dtype=np.int64)
    else:
        counts = rng.integers(1, max_clones + 1, size=rows.size, dtype=np.int64)
    clone_count[rows] = counts
    total = int(counts.sum())
    chosen_rows = np.empty(total, dtype=np.int64)
    chosen_cols = np.empty(total, dtype=np.int64)
    cursor = 0
    for pos, sample_idx in enumerate(rows):
        k = int(counts[pos])
        chosen = rng.choice(K, size=k, replace=False, p=locus_weights)
        chosen_rows[cursor:cursor + k] = int(sample_idx)
        chosen_cols[cursor:cursor + k] = chosen
        cursor += k
    log_vaf = rng.uniform(math.log10(lo), math.log10(hi), size=total)
    f_chip[chosen_rows, chosen_cols] = np.power(10.0, log_vaf)
    return _chip_result(f_chip, clone_count)


def _chip_result(f_chip, clone_count):
    """Build CHIP truth fields from the sampled f_chip matrix."""
    chip_locus = f_chip > 0.0
    chip_present = np.any(chip_locus, axis=1)
    return {
        "f_chip": np.ascontiguousarray(f_chip, dtype=np.float64),
        "chip_locus": np.ascontiguousarray(chip_locus, dtype=bool),
        "chip_present": np.ascontiguousarray(chip_present, dtype=bool),
        "chip_clone_count": np.ascontiguousarray(clone_count, dtype=np.int64),
    }


def sample_wbc_fields(rng, n_samples, K, f_chip, wbc_depth, wbc_mode,
                      wbc_min_support, beta_escape):
    """Draw WBC support and keep masks for mechanistic or parametric mode.

    Mechanistic mode: n_wbc ~ Binomial(wbc_depth, f_chip); keep is False when
    wbc_depth > 0 and n_wbc >= wbc_min_support. Parametric mode disables the
    mechanistic removal (keep all True) and returns Z ~ Bernoulli(beta_escape).
    """
    if wbc_mode == "mechanistic":
        if wbc_depth == 0:
            n_wbc = np.zeros((n_samples, K), dtype=np.int64)
            keep = np.ones((n_samples, K), dtype=bool)
            return n_wbc, keep, None
        n_wbc = rng.binomial(wbc_depth, f_chip).astype(np.int64)
        keep = ~(n_wbc >= wbc_min_support)
        return n_wbc, np.ascontiguousarray(keep, dtype=bool), None
    if wbc_mode == "parametric":
        n_wbc = np.zeros((n_samples, K), dtype=np.int64)
        keep = np.ones((n_samples, K), dtype=bool)
        escape = rng.random((n_samples, K)) < beta_escape
        return n_wbc, keep, escape.astype(np.int64)
    raise SimulatorError("unsupported wbc_mode: {}".format(wbc_mode))


def sample_e_true(rng, e_hat, kappa):
    """Draw Beta-Binomial local error rates or copy e_hat when kappa is None."""
    if kappa is None:
        return np.ascontiguousarray(e_hat, dtype=np.float64).copy()
    if not isinstance(kappa, (int, float)) or isinstance(kappa, bool):
        raise SimulatorError("overdispersion kappa must be numeric or None")
    kappa = float(kappa)
    if not math.isfinite(kappa) or kappa <= 0.0:
        raise SimulatorError("overdispersion kappa must be finite and > 0")
    if np.any(e_hat <= 0.0) or np.any(e_hat >= 1.0):
        raise SimulatorError("channel error rates must lie strictly inside (0,1)")
    draws = rng.beta(kappa * e_hat, kappa * (1.0 - e_hat))
    return np.ascontiguousarray(np.clip(draws, 1e-12, 1.0 - 1e-12), dtype=np.float64)
