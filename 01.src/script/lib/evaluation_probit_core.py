#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_probit_core.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Input validation, transition-region/boundary classification and
#            vectorized two-parameter binomial Probit Fisher-scoring kernel for
#            the 05.evaluation LoD95 implementation.
# Inputs   : Positive TF grid (ppm), detected counts k_g, n_g, target response.
# Outputs  : Validated arrays, boundary status bundles and fitted beta arrays.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_probit_core import classify_lod_status
# Notes    : z = beta0 + beta1*log10(tf_ppm), p=Phi(z); boundary rules use
#            target_response (workflow default 0.95) and transition window
#            0.01 < rate < 0.999 for core fit points.
# ============================================================================

from __future__ import annotations

import math

import numpy as np
from scipy.special import log_ndtr, ndtri
from scipy.stats import norm

from lib.evaluation_common import EvaluationError, is_real_scalar

TRANSITION_LOW = 0.01
TRANSITION_HIGH = 0.999
TARGET_Z_CLIP = 60.0
LOG_2PI = math.log(2.0 * math.pi)


def _coerce_float_vector(values, label):
    """Convert input to a finite 1D float64 array or raise EvaluationError."""
    try:
        arr = np.asarray(values)
    except Exception as exc:
        raise EvaluationError("{} cannot be converted to array".format(label)) from exc
    if arr.dtype == bool or not (
        np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)
    ):
        raise EvaluationError("{} must be a numeric 1D array".format(label))
    out = arr.astype(np.float64, copy=False)
    if out.ndim != 1 or out.size == 0:
        raise EvaluationError(
            "{} must be a non-empty 1D array, got shape {}".format(
                label, out.shape
            )
        )
    if not np.all(np.isfinite(out)):
        raise EvaluationError("{} contains non-finite values".format(label))
    return out


def _coerce_int_vector(values, label):
    """Convert input to a 1D nonnegative integer count array."""
    out = _coerce_float_vector(values, label)
    if np.any(out < 0.0):
        raise EvaluationError("{} must be nonnegative".format(label))
    if not np.all(out == np.floor(out)):
        raise EvaluationError("{} must contain integer counts".format(label))
    return np.rint(out).astype(np.int64)


def _coerce_tf_grid(tf_ppm):
    """Validate positive TF grid and return ascending float array and flag."""
    tf = _coerce_float_vector(tf_ppm, "tf_ppm")
    if np.any(tf <= 0.0):
        raise EvaluationError(
            "tf_ppm must contain strictly positive values (TF=0 excluded)"
        )
    order = np.argsort(tf, kind="mergesort")
    sorted_tf = tf[order]
    if np.any(np.diff(sorted_tf) <= 0.0):
        raise EvaluationError("tf_ppm must contain unique positive grid points")
    return sorted_tf, bool(not np.array_equal(order, np.arange(tf.size)))


def _select_transition_indices(rates, target):
    """Select transition core indices and adjacent boundary fit points."""
    grid_len = rates.size
    core = np.nonzero((rates > TRANSITION_LOW) & (rates < TRANSITION_HIGH))[0]
    if core.size > 0:
        lo, hi = int(core.min()), int(core.max())
        selected = set(int(index) for index in core.tolist())
        if lo > 0:
            selected.add(lo - 1)
        if hi + 1 < grid_len:
            selected.add(hi + 1)
        selected_list = sorted(selected)
        if len(selected_list) < 2 and grid_len >= 2:
            extra = lo - 1 if lo > 0 else hi + 1
            if 0 <= extra < grid_len:
                selected_list = sorted(set(selected_list) | {extra})
        note = "core_transition_plus_adjacent_boundary_points"
        return core.tolist(), selected_list, note
    crossings = []
    below = rates < target
    for index in range(grid_len - 1):
        if bool(below[index]) != bool(below[index + 1]):
            crossings.append(index)
    if crossings:
        pair = [int(crossings[0]), int(crossings[0]) + 1]
        note = "core_empty_crossing_adjacent_pair"
    else:
        below = np.nonzero(rates < target)[0]
        above = np.nonzero(rates >= target)[0]
        pair = sorted([int(below[-1]), int(above[0])]) if below.size and above.size else []
        note = "core_empty_crossing_pair"
    return [], pair, note


def classify_lod_status(
    tf_ppm, detected_counts, n_per_grid, target_response=0.95
):
    """Classify boundary status and select transition fit grid indices.

    Boundary pre-checks compare grid response rates against
    ``target_response``: max rate < target -> ``boundary_gt_max``; min rate
    >= target -> ``boundary_lt_min``; otherwise ``fit_required``. When a fit is
    required, core indices satisfy 0.01 < rate < 0.999 and their immediate
    grid neighbours are added; if core is empty the adjacent pair straddling
    the target response is selected. Returns lists for JSON safety.
    """
    if not is_real_scalar(target_response):
        raise EvaluationError("target_response must be a real number in (0,1)")
    target = float(target_response)
    if not math.isfinite(target) or target <= 0.0 or target >= 1.0:
        raise EvaluationError("target_response must lie strictly inside (0,1)")
    tf, reordered = _coerce_tf_grid(tf_ppm)
    detected = _coerce_int_vector(detected_counts, "detected_counts")
    totals = _coerce_int_vector(n_per_grid, "n_per_grid")
    if detected.shape != tf.shape or totals.shape != tf.shape:
        raise EvaluationError(
            "tf_ppm, detected_counts and n_per_grid must share one shape"
        )
    if np.any(totals <= 0):
        raise EvaluationError("n_per_grid must contain strictly positive counts")
    if np.any(detected > totals):
        raise EvaluationError("detected_counts must satisfy 0 <= k <= n")
    rates = detected.astype(np.float64) / totals.astype(np.float64)
    target_z = float(norm.ppf(target))
    if float(rates.max()) < target:
        status = "boundary_gt_max"
        core_list, selected_list = [], []
        note = "max_response_rate_below_target"
    elif float(rates.min()) >= target:
        status = "boundary_lt_min"
        core_list, selected_list = [], []
        note = "min_response_rate_at_or_above_target"
    else:
        status = "fit_required"
        core_list, selected_list, note = _select_transition_indices(rates, target)
    if reordered:
        note = note + ";tf_grid_sorted_ascending"
    return {
        "tf_grid_positive": [float(value) for value in tf.tolist()],
        "detected_counts": [int(value) for value in detected.tolist()],
        "n_per_grid": [int(value) for value in totals.tolist()],
        "response_rates": [float(value) for value in rates.tolist()],
        "boundary_status": status,
        "core_indices": core_list,
        "selected_indices": selected_list,
        "target_response": target,
        "target_z": target_z,
        "note": note,
    }


def _score_and_information(beta0, beta1, x, counts, totals):
    """Compute Probit score and Fisher information for a batch slice."""
    z = beta0[:, None] + beta1[:, None] * x[None, :]
    z = np.clip(z, -TARGET_Z_CLIP, TARGET_Z_CLIP)
    log_p = log_ndtr(z)
    log_q = log_ndtr(-z)
    logphi = -0.5 * z * z - 0.5 * LOG_2PI
    ratio_p = np.exp(logphi - log_p)
    ratio_q = np.exp(logphi - log_q)
    resid = counts * ratio_p - (totals - counts) * ratio_q
    weights = totals * ratio_p * ratio_q
    xrow = x[None, :]
    g0 = resid.sum(axis=1)
    g1 = (resid * xrow).sum(axis=1)
    h00 = weights.sum(axis=1)
    h01 = (weights * xrow).sum(axis=1)
    h11 = (weights * xrow * xrow).sum(axis=1)
    return g0, g1, h00, h01, h11


def _fisher_steps(g0, g1, h00, h01, h11):
    """Solve 2x2 Fisher systems; return steps and per-row validity mask."""
    det = h00 * h11 - h01 * h01
    scale = np.maximum(h00 * h11, 1e-300)
    good = (
        np.isfinite(det)
        & (np.abs(det) > 1e-12 * scale)
        & (h00 > 0.0)
        & np.isfinite(g0)
        & np.isfinite(g1)
    )
    safe_det = np.where(good, det, 1.0)
    step0 = np.where(good, (h11 * g0 - h01 * g1) / safe_det, 0.0)
    step1 = np.where(good, (-h01 * g0 + h00 * g1) / safe_det, 0.0)
    bad = (~good) | (~np.isfinite(step0)) | (~np.isfinite(step1))
    step0 = np.clip(np.where(bad, 0.0, step0), -50.0, 50.0)
    step1 = np.clip(np.where(bad, 0.0, step1), -50.0, 50.0)
    return step0, step1, bad


def fit_probit_batch(x, counts, n_per_grid, max_iter=120, tol=1e-10):
    """Fit binomial Probit GLM for one or many count vectors in batch.

    ``x`` is log10(TF/ppm) of shape ``(m,)``; ``counts``/``n_per_grid`` have
    shape ``(m,)`` or ``(B,m)``. Returns beta0/beta1/converged arrays of shape
    ``(B,)``. Rows with all-zero/all-full counts or any deterministic 0/n
    outcome pattern (complete separation) are marked not converged; rows that
    become singular or fail a step are dropped from further iterations.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    counts_arr = np.asarray(counts, dtype=np.float64)
    totals_arr = np.asarray(n_per_grid, dtype=np.float64)
    if x_arr.ndim != 1 or x_arr.size == 0:
        raise EvaluationError("x must be a non-empty 1D log10 TF array")
    if counts_arr.ndim == 1:
        counts_arr = counts_arr[None, :]
    if totals_arr.ndim == 1:
        totals_arr = totals_arr[None, :]
    if (
        counts_arr.ndim != 2
        or totals_arr.shape != counts_arr.shape
        or counts_arr.shape[1] != x_arr.size
    ):
        raise EvaluationError("counts/n_per_grid shapes must match x")
    batch = counts_arr.shape[0]
    rate_bar = (counts_arr.sum(axis=1) + 0.5) / (totals_arr.sum(axis=1) + 1.0)
    rate_bar = np.clip(rate_bar, 1e-12, 1.0 - 1e-12)
    beta0 = ndtri(rate_bar)
    beta1 = np.zeros(batch, dtype=np.float64)
    converged = np.zeros(batch, dtype=bool)
    deterministic = np.all(
        (counts_arr <= 0.0) | (counts_arr >= totals_arr), axis=1
    )
    active = ~deterministic
    for _ in range(int(max_iter)):
        if not np.any(active):
            break
        idx = np.nonzero(active)[0]
        g0, g1, h00, h01, h11 = _score_and_information(
            beta0[idx], beta1[idx], x_arr, counts_arr[idx], totals_arr[idx]
        )
        step0, step1, bad = _fisher_steps(g0, g1, h00, h01, h11)
        beta0[idx] = np.where(bad, beta0[idx], beta0[idx] + step0)
        beta1[idx] = np.where(bad, beta1[idx], beta1[idx] + step1)
        finite_beta = np.isfinite(beta0[idx]) & np.isfinite(beta1[idx])
        bad = bad | (~finite_beta)
        small = (~bad) & (np.maximum(np.abs(step0), np.abs(step1)) <= tol)
        converged[idx[small]] = True
        active[idx[small | bad]] = False
    return {"beta0": beta0, "beta1": beta1, "converged": converged}
