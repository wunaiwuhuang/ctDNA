#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_tf_star.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Compute the TF* phase-transition crossing where physical and
#            algorithm attribution shares are equal (share_phys = 0.5) by
#            linear interpolation on x = log10(tf_ppm).
# Inputs   : Ascending TF grid (ppm), share_phys sequence and optional
#            share_algo complement sequence (may contain None/NaN entries).
# Outputs  : JSON-safe dict with tf_star_ppm, tf_star_status, crossing
#            interval/indices and note.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation import compute_tf_star
# Notes    : Missing/non-finite share/TF entries are dropped; fewer than two
#            valid points -> insufficient_points; no crossing across the valid
#            range -> crossing_out_of_range; ties/malformed inputs raise
#            EvaluationError.
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.evaluation_common import (
    EvaluationError,
    TF_STAR_STATUSES,
    is_real_scalar,
)

EXACT_HIT_TOLERANCE = 1e-12
COMPLEMENT_TOLERANCE = 1e-6


def _is_missing(value):
    """Return True for None or a NaN float value."""
    if value is None:
        return True
    if isinstance(value, bool):
        raise EvaluationError("tf/share entries must not be boolean")
    if isinstance(value, (float, np.floating)):
        return bool(math.isnan(float(value)))
    return False


def _parse_share_arrays(tf_ppm, share_phys, share_algo):
    """Parse and validate paired TF/share entries, dropping None/NaN rows."""
    try:
        tf_arr = np.asarray(tf_ppm, dtype=object).reshape(-1)
        sp_arr = np.asarray(share_phys, dtype=object).reshape(-1)
        sa_arr = None if share_algo is None else np.asarray(share_algo, dtype=object).reshape(-1)
    except Exception as exc:
        raise EvaluationError("tf/share inputs cannot be converted") from exc
    if np.asarray(tf_ppm).ndim != 1 or np.asarray(share_phys).ndim != 1:
        raise EvaluationError("tf_ppm and share_phys must be 1D sequences")
    if tf_arr.size != sp_arr.size:
        raise EvaluationError("tf_ppm and share_phys must have equal length")
    if sa_arr is not None:
        if np.asarray(share_algo).ndim != 1 or sa_arr.size != tf_arr.size:
            raise EvaluationError("share_algo must be 1D with equal length")
    if tf_arr.size == 0:
        raise EvaluationError("tf_ppm and share_phys must not be empty")
    valid = []
    dropped = 0
    for index in range(tf_arr.size):
        tf_value, sp_value = tf_arr[index], sp_arr[index]
        sa_value = None if sa_arr is None else sa_arr[index]
        if _is_missing(tf_value) or _is_missing(sp_value):
            dropped += 1
            continue
        if sa_arr is not None and _is_missing(sa_value):
            dropped += 1
            continue
        if not is_real_scalar(tf_value) or not is_real_scalar(sp_value):
            raise EvaluationError("TF/share entries must be numeric")
        tf_f, sp_f = float(tf_value), float(sp_value)
        if not math.isfinite(tf_f) or tf_f <= 0.0:
            raise EvaluationError("tf_ppm entries must be finite and > 0")
        if not math.isfinite(sp_f) or sp_f < -EXACT_HIT_TOLERANCE or sp_f > 1.0 + EXACT_HIT_TOLERANCE:
            raise EvaluationError("share_phys entries must lie in [0,1]")
        if sa_arr is not None:
            if not is_real_scalar(sa_value):
                raise EvaluationError("share_algo entries must be numeric")
            sa_f = float(sa_value)
            if not math.isfinite(sa_f):
                raise EvaluationError("share_algo entries must be finite")
            if abs((sp_f + sa_f) - 1.0) > COMPLEMENT_TOLERANCE:
                raise EvaluationError(
                    "share_phys and share_algo must sum to ~1 (index {})".format(index)
                )
        valid.append((int(index), tf_f, sp_f))
    return valid, dropped


def _result(tf_star, status, interval, indices, note, n_input, n_valid, dropped):
    """Build the JSON-safe TF* result dict."""
    if status not in TF_STAR_STATUSES:
        raise EvaluationError("invalid tf_star status: {}".format(status))
    return {
        "tf_star_ppm": None if tf_star is None else float(tf_star),
        "tf_star_status": status,
        "crossing_interval": interval,
        "crossing_indices": indices,
        "interpolation_space": "log10_tf",
        "share_threshold": 0.5,
        "exact_hit_tolerance": EXACT_HIT_TOLERANCE,
        "n_input": int(n_input),
        "n_valid": int(n_valid),
        "n_dropped": int(dropped),
        "note": note,
    }


def compute_tf_star(tf_ppm, share_phys, share_algo=None):
    """Find TF* where ``share_phys == 0.5`` using log10-TF interpolation.

    Inputs are 1D equal-length sequences. ``None``/NaN entries are dropped
    (pairwise; ``n_dropped`` records them); finite non-positive TF, share
    outside [0,1], non-ascending duplicate TFs, or paired ``share_algo`` not
    summing to ~1 raise ``EvaluationError``. Valid pairs are sorted by TF.
    Status is ``ok`` (exact hit or first adjacent crossing), ``insufficient_points``
    (fewer than two valid points), or ``crossing_out_of_range`` (no sign
    change of share_phys-0.5 over the valid range).
    """
    n_input = len(tf_ppm) if hasattr(tf_ppm, "__len__") else 0
    valid, dropped = _parse_share_arrays(tf_ppm, share_phys, share_algo)
    if len(valid) < 2:
        return _result(
            None,
            "insufficient_points",
            None,
            None,
            "fewer_than_two_valid_pairs",
            n_input,
            len(valid),
            dropped,
        )
    valid_sorted = sorted(valid, key=lambda item: item[1])
    tfs = [item[1] for item in valid_sorted]
    if any(tfs[i] == tfs[i + 1] for i in range(len(tfs) - 1)):
        raise EvaluationError("duplicate tf_ppm values cannot be interpolated")
    for index, (orig, tf_f, sp_f) in enumerate(valid_sorted):
        if abs(sp_f - 0.5) <= EXACT_HIT_TOLERANCE:
            return _result(
                tf_f,
                "ok",
                [tf_f, tf_f],
                [orig, orig],
                "exact_hit_share_phys_0.5",
                n_input,
                len(valid),
                dropped,
            )
    crossings = []
    for pos in range(len(valid_sorted) - 1):
        orig0, tf0, sp0 = valid_sorted[pos]
        orig1, tf1, sp1 = valid_sorted[pos + 1]
        d0, d1 = sp0 - 0.5, sp1 - 0.5
        if d0 * d1 < 0.0:
            crossings.append((orig0, orig1, tf0, tf1, sp0, sp1))
    if not crossings:
        return _result(
            None,
            "crossing_out_of_range",
            None,
            None,
            "no_share_phys_crossing_in_valid_tf_range",
            n_input,
            len(valid),
            dropped,
        )
    orig0, orig1, tf0, tf1, sp0, sp1 = crossings[0]
    x0, x1 = math.log10(tf0), math.log10(tf1)
    x_star = x0 + (0.5 - sp0) * (x1 - x0) / (sp1 - sp0)
    tf_star = 10.0 ** x_star
    if not math.isfinite(tf_star) or tf_star <= 0.0:
        raise EvaluationError("interpolated tf_star is not finite positive")
    note = "log10_linear_interpolation"
    if len(crossings) > 1:
        note = note + ";multiple_crossings_first_used"
    return _result(
        tf_star,
        "ok",
        [float(min(tf0, tf1)), float(max(tf0, tf1))],
        [int(orig0), int(orig1)],
        note,
        n_input,
        len(valid),
        dropped,
    )
