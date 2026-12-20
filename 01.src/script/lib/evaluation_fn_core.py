#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_fn_core.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Validation, theoretical-zero recomputation, positive-sample
#            selection, exact 2x2 count identities and rate identity helpers
#            shared by 05.evaluation FN attribution and theory checks.
# Inputs   : obs D/keep arrays, truth fields, predictions, masks and counts.
# Outputs  : Validated numpy arrays, theory probabilities, counts and dicts.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_fn_core import validate_obs_for_theory
# Notes    : Truth theoretical fields are compared against recomputed values
#            with tolerance 1e-9; strict callers raise EvaluationError.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from lib.evaluation_common import (
    TRUTH_THEORY_TOLERANCE,
    EvaluationError,
    is_real_scalar,
    validate_bool_mask,
)

FNR_IDENTITY_TOLERANCE = 1e-12


def validate_tolerance(tolerance, label="tolerance"):
    """Validate a finite nonnegative tolerance scalar."""
    if not is_real_scalar(tolerance):
        raise EvaluationError("{} must be a real number".format(label))
    value = float(tolerance)
    if not math.isfinite(value) or value < 0.0:
        raise EvaluationError("{} must be finite and >= 0".format(label))
    return value


def validate_obs_for_theory(obs):
    """Validate obs D/keep arrays used by the theoretical zero formula."""
    if not isinstance(obs, Mapping):
        raise EvaluationError("obs must be a mapping")
    missing = [key for key in ("D", "keep") if key not in obs]
    if missing:
        raise EvaluationError(
            "obs missing keys for theory recomputation: {}".format(
                ", ".join(missing)
            )
        )
    try:
        depth = np.asarray(obs["D"])
        keep = np.asarray(obs["keep"])
    except Exception as exc:
        raise EvaluationError("obs D/keep cannot be converted") from exc
    if depth.dtype == bool or not (
        np.issubdtype(depth.dtype, np.integer)
        or np.issubdtype(depth.dtype, np.floating)
    ):
        raise EvaluationError("obs[D] must be numeric")
    depth_f = depth.astype(np.float64, copy=False)
    if depth_f.ndim != 2 or depth_f.shape[0] < 1:
        raise EvaluationError("obs[D] must be 2D with at least one sample")
    if not np.all(np.isfinite(depth_f)) or np.any(depth_f < 0.0):
        raise EvaluationError("obs[D] must be finite and nonnegative")
    if keep.ndim != 2 or keep.shape != depth_f.shape:
        raise EvaluationError("obs[keep] shape must match obs[D]")
    if keep.dtype == bool:
        keep_b = keep.astype(bool, copy=False)
    else:
        flat = validate_bool_mask(
            keep.reshape(-1),
            depth_f.shape[0] * depth_f.shape[1],
            "obs[keep]",
        )
        keep_b = flat.reshape(keep.shape)
    return depth_f, keep_b


def validate_truth_for_theory(truth, shape):
    """Validate required truth fields and optional truth theoretical fields."""
    if not isinstance(truth, Mapping):
        raise EvaluationError("truth must be a mapping")
    missing = [key for key in ("tf", "physical_zero", "f_tumor") if key not in truth]
    if missing:
        raise EvaluationError(
            "truth missing required keys: {}".format(", ".join(missing))
        )
    n_samples, n_loci = shape
    try:
        tf = np.asarray(truth["tf"])
    except Exception as exc:
        raise EvaluationError("truth[tf] cannot be converted") from exc
    if tf.ndim != 1 or tf.shape[0] != n_samples:
        raise EvaluationError("truth[tf] must have shape (S,)")
    if tf.dtype == bool or not (
        np.issubdtype(tf.dtype, np.integer)
        or np.issubdtype(tf.dtype, np.floating)
    ):
        raise EvaluationError("truth[tf] must be numeric")
    tf_f = tf.astype(np.float64, copy=False)
    if not np.all(np.isfinite(tf_f)) or np.any(tf_f < 0.0):
        raise EvaluationError("truth[tf] must be finite and nonnegative")
    physical_zero = validate_bool_mask(
        truth["physical_zero"], n_samples, "truth[physical_zero]"
    )
    try:
        f_tumor = np.asarray(truth["f_tumor"])
    except Exception as exc:
        raise EvaluationError("truth[f_tumor] cannot be converted") from exc
    if f_tumor.dtype == bool or not (
        np.issubdtype(f_tumor.dtype, np.integer)
        or np.issubdtype(f_tumor.dtype, np.floating)
    ):
        raise EvaluationError("truth[f_tumor] must be numeric")
    f_tumor_f = f_tumor.astype(np.float64, copy=False)
    if f_tumor_f.shape != shape:
        raise EvaluationError("truth[f_tumor] shape must match obs[D]")
    if not np.all(np.isfinite(f_tumor_f)) or np.any(f_tumor_f < 0.0):
        raise EvaluationError("truth[f_tumor] must be finite and nonnegative")
    out = {
        "tf": tf_f,
        "physical_zero": physical_zero,
        "f_tumor": f_tumor_f,
        "n_samples": int(n_samples),
        "n_loci": int(n_loci),
    }
    for key in ("theoretical_zero_prob", "theoretical_zero_prob_pre_filter"):
        if key in truth and truth[key] is not None:
            try:
                arr = np.asarray(truth[key], dtype=np.float64)
            except Exception as exc:
                raise EvaluationError(
                    "truth[{}] cannot be converted".format(key)
                ) from exc
            if arr.ndim != 1 or arr.shape[0] != n_samples:
                raise EvaluationError(
                    "truth[{}] must have shape (S,)".format(key)
                )
            if not np.all(np.isfinite(arr)):
                raise EvaluationError("truth[{}] contains non-finite".format(key))
            out[key] = arr
    return out


def compute_theory_probabilities(depth, keep, f_tumor):
    """Recompute exp(-sum_i D_i f_tumor_i keep_i) and pre-filter probability."""
    kept_exponent = np.sum(depth * f_tumor * keep.astype(np.float64), axis=1)
    pre_exponent = np.sum(depth * f_tumor, axis=1)
    kept = np.exp(-kept_exponent)
    pre = np.exp(-pre_exponent)
    if not (np.all(np.isfinite(kept)) and np.all(np.isfinite(pre))):
        raise EvaluationError("theoretical zero probabilities are non-finite")
    return kept, pre


def compare_truth_theory(truth_vals, kept, pre, strict):
    """Compare recomputed theory probabilities with truth fields if present."""
    diffs = {}
    for field, recomputed in (
        ("theoretical_zero_prob", kept),
        ("theoretical_zero_prob_pre_filter", pre),
    ):
        if field in truth_vals:
            diff = float(np.max(np.abs(truth_vals[field] - recomputed)))
            if not math.isfinite(diff):
                raise EvaluationError("{} comparison non-finite".format(field))
            diffs[field] = diff
            if strict and diff > TRUTH_THEORY_TOLERANCE:
                raise EvaluationError(
                    "recomputed {} differs from truth by {:.3g} > {:.1e}".format(
                        field, diff, TRUTH_THEORY_TOLERANCE
                    )
                )
        else:
            diffs[field] = None
    return diffs


def resolve_positive_mask(tf, sample_mask):
    """Return mask over positive samples; reject mask selecting tf<=0."""
    n_samples = tf.shape[0]
    if sample_mask is None:
        return tf > 0.0
    mask = validate_bool_mask(sample_mask, n_samples, "sample_mask")
    if np.any(mask & (tf <= 0.0)):
        raise EvaluationError(
            "sample_mask selects samples with tf <= 0 (negative samples)"
        )
    return mask


def max_present_diff(diffs):
    """Return max of present theory diffs or None when truth fields absent."""
    present = [value for value in diffs.values() if value is not None]
    return float(max(present)) if present else None


def diff_summary_fields(diffs):
    """Build common truth-vs-recomputed theory diagnostic fields."""
    return {
        "max_truth_vs_recomputed_diff": max_present_diff(diffs),
        "truth_theory_kept_max_abs_diff": diffs["theoretical_zero_prob"],
        "truth_theory_pre_max_abs_diff": diffs[
            "theoretical_zero_prob_pre_filter"
        ],
        "truth_theory_fields_present": {
            "kept": diffs["theoretical_zero_prob"] is not None,
            "pre": diffs["theoretical_zero_prob_pre_filter"] is not None,
        },
    }


def selected_counts(physical_zero, pred, mask):
    """Compute the 2x2 attribution counts over selected positive samples."""
    pz = physical_zero[mask]
    pr = pred[mask]
    counts = {
        "n_pos": int(mask.sum()),
        "n_physical_zero": int(np.sum(pz)),
        "n_molecule_present": int(np.sum(~pz)),
        "fn_phys": int(np.sum(pz & ~pr)),
        "fn_algo": int(np.sum(~pz & ~pr)),
        "tp_true": int(np.sum(~pz & pr)),
        "lucky_fp": int(np.sum(pz & pr)),
    }
    counts["fn_total"] = counts["fn_phys"] + counts["fn_algo"]
    return counts


def count_identities(counts):
    """Check exact integer identities of the FN 2x2 contingency table."""
    return {
        "fn_total_equals_phys_plus_algo": bool(
            counts["fn_total"] == counts["fn_phys"] + counts["fn_algo"]
        ),
        "counts_sum_to_n_pos": bool(
            counts["n_pos"]
            == counts["fn_phys"]
            + counts["fn_algo"]
            + counts["tp_true"]
            + counts["lucky_fp"]
        ),
        "physical_zero_split": bool(
            counts["n_physical_zero"] == counts["fn_phys"] + counts["lucky_fp"]
        ),
        "molecule_present_split": bool(
            counts["n_molecule_present"] == counts["fn_algo"] + counts["tp_true"]
        ),
    }


def rate_payload(counts, n_pos, note_parts):
    """Compute FNR/sens_cond/share fields and enforce rate identities."""
    fnr_total = counts["fn_total"] / float(n_pos)
    fnr_phys = counts["fn_phys"] / float(n_pos)
    fnr_algo = counts["fn_algo"] / float(n_pos)
    fnr_sum_error = abs(fnr_total - (fnr_phys + fnr_algo))
    if fnr_sum_error > FNR_IDENTITY_TOLERANCE:
        raise EvaluationError(
            "FNR identity failed: abs err {:.3g}".format(fnr_sum_error)
        )
    if counts["n_molecule_present"] > 0:
        sens_cond = counts["tp_true"] / float(counts["n_molecule_present"])
    else:
        sens_cond = 0.0
        note_parts.append("n_molecule_present_zero_sens_cond_zero")
    if counts["fn_total"] > 0:
        share_phys = fnr_phys / fnr_total
        share_algo = fnr_algo / fnr_total
        share_defined = True
        share_sum_error = abs(share_phys + share_algo - 1.0)
        if share_sum_error > FNR_IDENTITY_TOLERANCE:
            raise EvaluationError(
                "share identity failed: abs err {:.3g}".format(share_sum_error)
            )
    else:
        share_phys, share_algo = None, None
        share_defined = False
        share_sum_error = None
        note_parts.append("no_false_negatives_share_undefined")
    return {
        "fnr_total": float(fnr_total),
        "fnr_phys": float(fnr_phys),
        "fnr_algo": float(fnr_algo),
        "sens_cond": float(sens_cond),
        "share_phys": None if share_phys is None else float(share_phys),
        "share_algo": None if share_algo is None else float(share_algo),
        "share_defined": bool(share_defined),
        "fnr_identity_abs_error": float(fnr_sum_error),
        "share_identity_abs_error": share_sum_error,
    }


def zero_sample_result(n_total, tolerance, diffs):
    """Build the n_pos=0 attribution payload with zero counts and None rates."""
    payload = {
        "n_samples_total": int(n_total),
        "n_pos": 0,
        "n_physical_zero": 0,
        "n_molecule_present": 0,
        "fn_phys": 0,
        "fn_algo": 0,
        "tp_true": 0,
        "lucky_fp": 0,
        "fn_total": 0,
        "fnr_total": None,
        "fnr_phys": None,
        "fnr_algo": None,
        "sens_cond": None,
        "share_phys": None,
        "share_algo": None,
        "share_defined": False,
        "theoretical_zero_prob": None,
        "theoretical_zero_prob_pre_filter": None,
        "empirical_zero_prob": None,
        "theory_minus_empirical": None,
        "abs_theory_minus_empirical": None,
        "theoretical_tolerance": float(tolerance),
        "theory_within_tolerance": None,
        "identities_ok": True,
        "identity_checks": {"n_pos_zero": True, "counts_zero": True},
        "note": "n_pos_zero_no_selected_positive_samples;ratios_undefined",
    }
    payload.update(diff_summary_fields(diffs))
    return payload
