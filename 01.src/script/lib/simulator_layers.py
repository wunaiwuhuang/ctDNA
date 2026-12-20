#!/usr/bin/env python3
# ============================================================================
# File     : simulator_layers.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Single implementation path for L1 pool/multinomial split, L2
#            conversion/effective depth, L3 residual errors + WBC filtering and
#            L4 strict observation/truth assembly for the 4-layer simulator.
# Inputs   : numpy Generator and validated parameter arrays from Simulator.
# Outputs  : Layer dicts and final {'obs', 'truth'} dictionaries.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_layers import simulate_l1, simulate_l2,
#            simulate_l3, build_obs_truth, OBS_FIELD_NAMES
# Notes    : Uses exact binomial decomposition of the trinomial split; truth
#            keys are never placed in obs.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.simulator_common import SimulatorError
from lib.simulator_sampling import sample_e_true, sample_wbc_fields

OBS_FIELD_NAMES = ("D", "n", "e_hat", "c", "keep")
TRUTH_REQUIRED_FIELDS = (
    "M_tumor",
    "M_prime_tumor",
    "f_tumor",
    "f_chip",
    "e_true",
    "M_prime_chip",
    "M_prime_wt",
    "m_chip_res",
    "m_err",
    "n_wbc",
    "physical_zero",
    "physical_zero_pre_filter",
    "chip_present",
    "chip_locus",
    "M_tumor_total",
    "M_prime_tumor_kept_total",
    "theoretical_zero_prob",
    "theoretical_zero_prob_pre_filter",
    "tf",
)
TRUTH_EXTRA_FIELDS = ("M_chip", "M_wt", "N_pool", "chip_clone_count")


def validate_frequency_sum(f_tumor, f_chip, tolerance=1e-12):
    """Reject f_tumor/f_chip pairs whose sum exceeds 1 (with tiny tolerance)."""
    if f_tumor.shape != f_chip.shape:
        raise SimulatorError("f_tumor and f_chip shapes must match")
    if not np.all(np.isfinite(f_tumor)) or not np.all(np.isfinite(f_chip)):
        raise SimulatorError("f_tumor/f_chip must be finite")
    if np.any(f_tumor < 0.0) or np.any(f_chip < 0.0):
        raise SimulatorError("f_tumor/f_chip must be nonnegative")
    total = f_tumor + f_chip
    if np.any(total > 1.0 + tolerance):
        worst = float(total.max())
        raise SimulatorError(
            "f_tumor + f_chip exceeds 1 (max={:.6g})".format(worst)
        )
    return total


def simulate_l1(rng, input_ng, tf, c, f_chip, hge_per_ng):
    """Sample L1 pool sizes and split into tumor, CHIP and wild-type molecules."""
    n_samples, K = c.shape
    f_tumor = tf[:, None] * c
    validate_frequency_sum(f_tumor, f_chip)
    base_rate = np.asarray(input_ng, dtype=np.float64)
    if base_rate.ndim != 1 or base_rate.shape[0] != n_samples:
        raise SimulatorError("input_ng shape mismatch in L1")
    lambda_pool = np.broadcast_to(
        (base_rate * float(hge_per_ng))[:, None], (n_samples, K)
    ).copy()
    n_pool = rng.poisson(lambda_pool).astype(np.int64)
    m_tumor = rng.binomial(n_pool, f_tumor).astype(np.int64)
    remaining = n_pool - m_tumor
    denominator = 1.0 - f_tumor
    p_chip_given_remaining = np.where(
        denominator > 0.0, f_chip / denominator, 0.0
    )
    p_chip_given_remaining = np.clip(p_chip_given_remaining, 0.0, 1.0)
    m_chip = rng.binomial(remaining, p_chip_given_remaining).astype(np.int64)
    m_wt = (remaining - m_chip).astype(np.int64)
    return {
        "N_pool": np.ascontiguousarray(n_pool, dtype=np.int64),
        "f_tumor": np.ascontiguousarray(f_tumor, dtype=np.float64),
        "M_tumor": np.ascontiguousarray(m_tumor, dtype=np.int64),
        "M_chip": np.ascontiguousarray(m_chip, dtype=np.int64),
        "M_wt": np.ascontiguousarray(m_wt, dtype=np.int64),
    }


def simulate_l2(rng, l1, eta, depth_gamma_shape, n_samples, K):
    """Apply library conversion efficiency and optional Gamma depth weights.

    When depth_gamma_shape is None w_i=1; otherwise w_i ~ Gamma(a, 1/a) and
    the survival probability eta*w_i is clipped to [0,1].
    """
    if depth_gamma_shape is None:
        p_survive = float(eta)
    else:
        shape = float(depth_gamma_shape)
        if not np.isfinite(shape) or shape <= 0.0:
            raise SimulatorError("depth_gamma_shape must be finite and > 0")
        weights = rng.gamma(shape, 1.0 / shape, size=(n_samples, K))
        p_survive = np.clip(float(eta) * weights, 0.0, 1.0)
    m_prime_tumor = rng.binomial(l1["M_tumor"], p_survive).astype(np.int64)
    m_prime_chip = rng.binomial(l1["M_chip"], p_survive).astype(np.int64)
    m_prime_wt = rng.binomial(l1["M_wt"], p_survive).astype(np.int64)
    depth = (m_prime_tumor + m_prime_chip + m_prime_wt).astype(np.int64)
    return {
        "M_prime_tumor": np.ascontiguousarray(m_prime_tumor, dtype=np.int64),
        "M_prime_chip": np.ascontiguousarray(m_prime_chip, dtype=np.int64),
        "M_prime_wt": np.ascontiguousarray(m_prime_wt, dtype=np.int64),
        "D": np.ascontiguousarray(depth, dtype=np.int64),
    }


def simulate_l3(rng, l2, e_hat, kappa, f_chip, wbc_depth, wbc_mode,
                wbc_min_support, beta_escape, n_samples, K):
    """Sample local error rates, WBC support/keep and observed mutation count."""
    e_true = sample_e_true(rng, e_hat, kappa)
    n_wbc, keep, escape = sample_wbc_fields(
        rng, n_samples, K, f_chip, wbc_depth, wbc_mode, wbc_min_support, beta_escape
    )
    wild_type = l2["M_prime_wt"]
    if np.any(wild_type < 0):
        raise SimulatorError("negative wild-type molecule count before error draw")
    m_err = rng.binomial(wild_type, e_true).astype(np.int64)
    if wbc_mode == "mechanistic":
        m_chip_res = np.where(keep, l2["M_prime_chip"], 0).astype(np.int64)
    else:
        m_chip_res = (escape * l2["M_prime_chip"]).astype(np.int64)
    n_obs = (l2["M_prime_tumor"] + m_chip_res + m_err).astype(np.int64)
    return {
        "e_true": np.ascontiguousarray(e_true, dtype=np.float64),
        "n_wbc": np.ascontiguousarray(n_wbc, dtype=np.int64),
        "keep": np.ascontiguousarray(keep, dtype=bool),
        "m_err": np.ascontiguousarray(m_err, dtype=np.int64),
        "m_chip_res": np.ascontiguousarray(m_chip_res, dtype=np.int64),
        "n_obs": np.ascontiguousarray(n_obs, dtype=np.int64),
    }


def _verify_core_identities(l1, l2, l3):
    """Verify exact layer identities before assembling the public output."""
    if not np.array_equal(l2["D"], l2["M_prime_tumor"] + l2["M_prime_chip"] + l2["M_prime_wt"]):
        raise SimulatorError("L2 depth identity failed")
    if not np.array_equal(l3["n_obs"], l2["M_prime_tumor"] + l3["m_chip_res"] + l3["m_err"]):
        raise SimulatorError("L3 observed count identity failed")
    if not np.array_equal(l1["N_pool"], l1["M_tumor"] + l1["M_chip"] + l1["M_wt"]):
        raise SimulatorError("L1 pool split identity failed")
    for key in ("N_pool", "M_tumor", "M_chip", "M_wt"):
        if np.any(l1[key] < 0):
            raise SimulatorError("negative L1 count in {}".format(key))
    for key in ("M_prime_tumor", "M_prime_chip", "M_prime_wt", "D"):
        if np.any(l2[key] < 0):
            raise SimulatorError("negative L2 count in {}".format(key))
    for key in ("m_err", "m_chip_res", "n_wbc", "n_obs"):
        if np.any(l3[key] < 0):
            raise SimulatorError("negative L3 count in {}".format(key))


def build_obs_truth(l1, l2, l3, tf, c, f_chip, chip_fields, e_hat):
    """Assemble strictly separated observation and truth dictionaries."""
    _verify_core_identities(l1, l2, l3)
    keep = l3["keep"]
    keep_int = keep.astype(np.int64)
    m_prime_tumor = l2["M_prime_tumor"]
    depth = l2["D"]
    f_tumor = l1["f_tumor"]
    kept_tumor = (m_prime_tumor * keep_int).sum(axis=1).astype(np.int64)
    total_tumor = l1["M_tumor"].sum(axis=1).astype(np.int64)
    tf_vec = np.asarray(tf, dtype=np.float64)
    physical_zero = (tf_vec > 0.0) & (kept_tumor == 0)
    physical_zero_pre = (tf_vec > 0.0) & (m_prime_tumor.sum(axis=1) == 0)
    theoretical = np.exp(-(depth * f_tumor * keep).sum(axis=1))
    theoretical_pre = np.exp(-(depth * f_tumor).sum(axis=1))
    obs = {
        "D": np.ascontiguousarray(depth, dtype=np.int64),
        "n": np.ascontiguousarray(l3["n_obs"], dtype=np.int64),
        "e_hat": np.ascontiguousarray(e_hat, dtype=np.float64),
        "c": np.ascontiguousarray(c, dtype=np.float64),
        "keep": np.ascontiguousarray(keep, dtype=bool),
    }
    truth = {
        "M_tumor": np.ascontiguousarray(l1["M_tumor"], dtype=np.int64),
        "M_prime_tumor": np.ascontiguousarray(m_prime_tumor, dtype=np.int64),
        "f_tumor": np.ascontiguousarray(f_tumor, dtype=np.float64),
        "f_chip": np.ascontiguousarray(f_chip, dtype=np.float64),
        "e_true": np.ascontiguousarray(l3["e_true"], dtype=np.float64),
        "M_prime_chip": np.ascontiguousarray(l2["M_prime_chip"], dtype=np.int64),
        "M_prime_wt": np.ascontiguousarray(l2["M_prime_wt"], dtype=np.int64),
        "m_chip_res": np.ascontiguousarray(l3["m_chip_res"], dtype=np.int64),
        "m_err": np.ascontiguousarray(l3["m_err"], dtype=np.int64),
        "n_wbc": np.ascontiguousarray(l3["n_wbc"], dtype=np.int64),
        "physical_zero": np.ascontiguousarray(physical_zero, dtype=bool),
        "physical_zero_pre_filter": np.ascontiguousarray(physical_zero_pre, dtype=bool),
        "chip_present": np.ascontiguousarray(chip_fields["chip_present"], dtype=bool),
        "chip_locus": np.ascontiguousarray(chip_fields["chip_locus"], dtype=bool),
        "M_tumor_total": np.ascontiguousarray(total_tumor, dtype=np.int64),
        "M_prime_tumor_kept_total": np.ascontiguousarray(kept_tumor, dtype=np.int64),
        "theoretical_zero_prob": np.ascontiguousarray(theoretical, dtype=np.float64),
        "theoretical_zero_prob_pre_filter": np.ascontiguousarray(theoretical_pre, dtype=np.float64),
        "tf": np.ascontiguousarray(tf_vec, dtype=np.float64),
        "M_chip": np.ascontiguousarray(l1["M_chip"], dtype=np.int64),
        "M_wt": np.ascontiguousarray(l1["M_wt"], dtype=np.int64),
        "N_pool": np.ascontiguousarray(l1["N_pool"], dtype=np.int64),
        "chip_clone_count": np.ascontiguousarray(
            chip_fields["chip_clone_count"], dtype=np.int64
        ),
    }
    return obs, truth
