#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_fn.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Public FN dual-source attribution and theoretical-zero check
#            entry points using validated obs/truth arrays and exact count /
#            rate identities.
# Inputs   : obs (D, keep), truth (tf, physical_zero, f_tumor plus optional
#            theoretical_zero_prob[_pre_filter]), predictions and optional mask.
# Outputs  : JSON-safe attribution/check dicts or EvaluationError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation import attribute_false_negatives, check_theoretical_zero
# Notes    : Count/rate identity failure or truth-vs-recomputed theory mismatch
#            >1e-9 raises EvaluationError in attribution; check_theoretical_zero
#            reports the diff and sets passed=False instead of raising.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.evaluation_common import (
    TRUTH_THEORY_TOLERANCE,
    EvaluationError,
    validate_predictions,
)
from lib.evaluation_fn_core import (
    compare_truth_theory,
    compute_theory_probabilities,
    count_identities,
    diff_summary_fields,
    rate_payload,
    resolve_positive_mask,
    selected_counts,
    validate_obs_for_theory,
    validate_tolerance,
    validate_truth_for_theory,
    zero_sample_result,
)


def _build_selected_payload(counts, rate, tolerance, kept, pre, mask, diffs):
    """Assemble the n_pos>0 attribution result dict with all required fields."""
    n_pos = counts["n_pos"]
    kept_mean = float(np.mean(kept[mask]))
    pre_mean = float(np.mean(pre[mask]))
    empirical = counts["n_physical_zero"] / float(n_pos)
    theory_minus = kept_mean - empirical
    abs_diff = abs(theory_minus)
    payload = {
        "n_samples_total": int(kept.shape[0]),
        "n_pos": int(n_pos),
        "n_physical_zero": int(counts["n_physical_zero"]),
        "n_molecule_present": int(counts["n_molecule_present"]),
        "fn_phys": int(counts["fn_phys"]),
        "fn_algo": int(counts["fn_algo"]),
        "tp_true": int(counts["tp_true"]),
        "lucky_fp": int(counts["lucky_fp"]),
        "fn_total": int(counts["fn_total"]),
        "fnr_total": rate["fnr_total"],
        "fnr_phys": rate["fnr_phys"],
        "fnr_algo": rate["fnr_algo"],
        "sens_cond": rate["sens_cond"],
        "share_phys": rate["share_phys"],
        "share_algo": rate["share_algo"],
        "share_defined": rate["share_defined"],
        "theoretical_zero_prob": kept_mean,
        "theoretical_zero_prob_pre_filter": pre_mean,
        "empirical_zero_prob": float(empirical),
        "theory_minus_empirical": float(theory_minus),
        "abs_theory_minus_empirical": float(abs_diff),
        "theoretical_tolerance": float(tolerance),
        "theory_within_tolerance": bool(abs_diff <= tolerance),
        "identities_ok": True,
        "identity_checks": {
            "fn_total_equals_phys_plus_algo": True,
            "counts_sum_to_n_pos": True,
            "physical_zero_split": True,
            "molecule_present_split": True,
            "fnr_identity_abs_error": rate["fnr_identity_abs_error"],
            "share_identity_abs_error": rate["share_identity_abs_error"],
            "fnr_identity_tolerance": 1e-12,
        },
    }
    payload.update(diff_summary_fields(diffs))
    return payload


def attribute_false_negatives(
    obs,
    truth,
    predictions,
    sample_mask=None,
    theoretical_tolerance=0.008,
):
    """Attribute false negatives to physical zero vs algorithm misses.

    Default selection is ``truth["tf"] > 0``; a caller-supplied ``sample_mask``
    must only select positive (tf > 0) samples. Returns exact counts
    ``fn_phys, fn_algo, tp_true, lucky_fp, fn_total``, rates ``fnr_total,
    fnr_phys, fnr_algo``, conditional sensitivity ``sens_cond`` and shares
    (None when ``fn_total == 0``), theoretical zero probabilities recomputed
    from obs/truth for kept and pre-WBC loci, empirical-vs-theory check and
    identity flags. For ``n_pos == 0`` zero counts and None rates are returned
    with a note. Count/rate identity failure or truth-vs-recomputed theory
    difference > 1e-9 raises ``EvaluationError``.
    """
    tolerance = validate_tolerance(theoretical_tolerance, "theoretical_tolerance")
    depth, keep = validate_obs_for_theory(obs)
    truth_vals = validate_truth_for_theory(truth, depth.shape)
    pred = validate_predictions(predictions, depth.shape[0])
    kept, pre = compute_theory_probabilities(depth, keep, truth_vals["f_tumor"])
    diffs = compare_truth_theory(truth_vals, kept, pre, strict=True)
    mask = resolve_positive_mask(truth_vals["tf"], sample_mask)
    n_pos = int(mask.sum())
    if n_pos == 0:
        return zero_sample_result(depth.shape[0], tolerance, diffs)
    counts = selected_counts(truth_vals["physical_zero"], pred, mask)
    checks = count_identities(counts)
    if not all(checks.values()):
        raise EvaluationError("FN count identities failed: {}".format(checks))
    note_parts = ["ok"]
    rate = rate_payload(counts, n_pos, note_parts)
    payload = _build_selected_payload(
        counts, rate, tolerance, kept, pre, mask, diffs
    )
    payload["identity_checks"].update(checks)
    payload["note"] = ";".join(note_parts)
    return payload


def check_theoretical_zero(obs, truth, sample_mask=None, tolerance=0.008):
    """Independently check empirical physical-zero rate vs theoretical value.

    Recomputes ``exp(-sum_i D_i f_tumor_i keep_i)`` and pre-filter
    ``exp(-sum_i D_i f_tumor_i)`` on ``truth["tf"] > 0`` samples (or mask),
    compares the kept theory mean to empirical ``physical_zero`` mean within
    ``tolerance`` and reports truth-vs-recomputed max difference. ``passed``
    also requires any present truth theoretical field to agree within 1e-9.
    For ``n_pos == 0`` means/differences are None and ``passed`` is False.
    """
    tol = validate_tolerance(tolerance, "tolerance")
    depth, keep = validate_obs_for_theory(obs)
    truth_vals = validate_truth_for_theory(truth, depth.shape)
    kept, pre = compute_theory_probabilities(depth, keep, truth_vals["f_tumor"])
    diffs = compare_truth_theory(truth_vals, kept, pre, strict=False)
    diff_fields = diff_summary_fields(diffs)
    max_diff = diff_fields["max_truth_vs_recomputed_diff"]
    truth_ok = bool(max_diff is None or max_diff <= TRUTH_THEORY_TOLERANCE)
    mask = resolve_positive_mask(truth_vals["tf"], sample_mask)
    n_pos = int(mask.sum())
    n_pz = int(np.sum(truth_vals["physical_zero"][mask]))
    base = {
        "tolerance": float(tol),
        "n_pos": n_pos,
        "n_physical_zero": n_pz,
        "truth_theory_consistent": truth_ok,
        **diff_fields,
    }
    if n_pos == 0:
        base.update(
            {
                "empirical_mean": None,
                "theoretical_kept_mean": None,
                "theoretical_pre_mean": None,
                "absolute_diff": None,
                "theoretical_pre_minus_kept": None,
                "passed": False,
                "note": "n_pos_zero_no_selected_positive_samples",
            }
        )
        return base
    kept_mean = float(np.mean(kept[mask]))
    pre_mean = float(np.mean(pre[mask]))
    empirical = n_pz / float(n_pos)
    abs_diff = abs(kept_mean - empirical)
    base.update(
        {
            "empirical_mean": float(empirical),
            "theoretical_kept_mean": float(kept_mean),
            "theoretical_pre_mean": float(pre_mean),
            "absolute_diff": float(abs_diff),
            "theoretical_pre_minus_kept": float(pre_mean - kept_mean),
            "passed": bool(abs_diff <= tol and truth_ok),
            "note": "ok" if abs_diff <= tol and truth_ok else "check_failed",
        }
    )
    return base
