#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation_integrity.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Layer identity, definition, strict obs/truth isolation, numerical
#            finiteness/non-negativity, shape and dtype checks for 02.simulator.
# Inputs   : obs/truth/meta dictionaries returned by Simulator.simulate.
# Outputs  : check records {name, passed, metrics} with max_abs_err details.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation_integrity import identity_check,
#            integrity_check
# Notes    : Every identity compares actual integer/float arrays elementwise.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.simulator_layers import OBS_FIELD_NAMES, TRUTH_EXTRA_FIELDS, TRUTH_REQUIRED_FIELDS
from lib.simulator_validation_core import check_record


def _identity_item(max_abs_err, checked_elements, passed):
    """Build a per-identity item with max_abs_err/checked_elements/passed."""
    return {
        "max_abs_err": max_abs_err,
        "checked_elements": int(checked_elements),
        "passed": bool(passed),
    }


def _integer_identity(left, right, label):
    """Compare two integer arrays and build one identity item."""
    diff = left.astype(np.int64) - right.astype(np.int64)
    return _identity_item(
        int(np.max(np.abs(diff))), int(diff.size), bool(np.all(diff == 0))
    )


def _bool_definition(actual, expected):
    """Compare boolean definition arrays and build one identity item."""
    mismatches = int(np.count_nonzero(actual != expected))
    return _identity_item(mismatches, int(actual.size), mismatches == 0)


def _formula_item(recomputed, stored, label):
    """Compare recomputed analytical zero probabilities against stored values."""
    max_err = float(np.max(np.abs(recomputed - stored)))
    return _identity_item(max_err, int(recomputed.size), max_err <= 1e-12)


def identity_metrics(obs, truth, meta):
    """Compute all layer identities and definition checks for one result."""
    items = {}
    n_el = int(obs["n"].size)
    items["n_identity"] = _integer_identity(
        obs["n"], truth["M_prime_tumor"] + truth["m_chip_res"] + truth["m_err"], "n"
    )
    items["D_identity"] = _integer_identity(
        obs["D"], truth["M_prime_tumor"] + truth["M_prime_chip"] + truth["M_prime_wt"], "D"
    )
    items["N_pool_identity"] = _integer_identity(
        truth["N_pool"], truth["M_tumor"] + truth["M_chip"] + truth["M_wt"], "N_pool"
    )
    keep = obs["keep"]
    keep_int = keep.astype(np.int64)
    kept_sum = (truth["M_prime_tumor"] * keep_int).sum(axis=1)
    expected_zero = (truth["tf"] > 0.0) & (kept_sum == 0)
    items["physical_zero_definition"] = _bool_definition(
        truth["physical_zero"], expected_zero
    )
    expected_pre = (truth["tf"] > 0.0) & (truth["M_prime_tumor"].sum(axis=1) == 0)
    items["physical_zero_pre_filter_definition"] = _bool_definition(
        truth["physical_zero_pre_filter"], expected_pre
    )
    items["M_prime_tumor_kept_total_definition"] = _integer_identity(
        truth["M_prime_tumor_kept_total"], kept_sum, "kept"
    )
    items["M_tumor_total_definition"] = _integer_identity(
        truth["M_tumor_total"], truth["M_tumor"].sum(axis=1), "total"
    )
    items["chip_present_definition"] = _bool_definition(
        truth["chip_present"], np.any(truth["chip_locus"], axis=1)
    )
    if meta["wbc"]["wbc_mode"] == "mechanistic":
        expected_res = np.where(keep, truth["M_prime_chip"], 0).astype(np.int64)
        items["mechanistic_m_chip_res_definition"] = _integer_identity(
            truth["m_chip_res"], expected_res, "m_chip_res"
        )
    f_tumor = truth["f_tumor"]
    depth = obs["D"].astype(np.float64)
    recomputed = np.exp(-(depth * f_tumor * keep).sum(axis=1))
    items["theoretical_zero_prob_formula"] = _formula_item(
        recomputed, truth["theoretical_zero_prob"], "kept"
    )
    recomputed_pre = np.exp(-(depth * f_tumor).sum(axis=1))
    items["theoretical_zero_prob_pre_filter_formula"] = _formula_item(
        recomputed_pre, truth["theoretical_zero_prob_pre_filter"], "pre"
    )
    passed = all(item["passed"] for item in items.values())
    return {"items": items, "passed": bool(passed)}


def identity_check(label, res, context):
    """Build an identity check record for one simulation condition."""
    metrics = identity_metrics(res["obs"], res["truth"], res["meta"])
    metrics.update(context)
    passed = bool(metrics["passed"])
    return check_record("identity_" + label, passed, metrics)


def _expected_specs(n_samples, K):
    """Return expected shape/dtype specs for obs and truth arrays."""
    int64 = np.dtype(np.int64)
    float64 = np.dtype(np.float64)
    bool_d = np.dtype(np.bool_)
    obs_spec = {
        "D": ((n_samples, K), int64), "n": ((n_samples, K), int64),
        "e_hat": ((n_samples, K), float64), "c": ((n_samples, K), float64),
        "keep": ((n_samples, K), bool_d),
    }
    truth_spec = {
        "M_tumor": ((n_samples, K), int64),
        "M_prime_tumor": ((n_samples, K), int64),
        "f_tumor": ((n_samples, K), float64),
        "f_chip": ((n_samples, K), float64),
        "e_true": ((n_samples, K), float64),
        "M_prime_chip": ((n_samples, K), int64),
        "M_prime_wt": ((n_samples, K), int64),
        "m_chip_res": ((n_samples, K), int64),
        "m_err": ((n_samples, K), int64),
        "n_wbc": ((n_samples, K), int64),
        "physical_zero": ((n_samples,), bool_d),
        "physical_zero_pre_filter": ((n_samples,), bool_d),
        "chip_present": ((n_samples,), bool_d),
        "chip_locus": ((n_samples, K), bool_d),
        "M_tumor_total": ((n_samples,), int64),
        "M_prime_tumor_kept_total": ((n_samples,), int64),
        "theoretical_zero_prob": ((n_samples,), float64),
        "theoretical_zero_prob_pre_filter": ((n_samples,), float64),
        "tf": ((n_samples,), float64),
        "M_chip": ((n_samples, K), int64),
        "M_wt": ((n_samples, K), int64),
        "N_pool": ((n_samples, K), int64),
        "chip_clone_count": ((n_samples,), int64),
    }
    return obs_spec, truth_spec


def _shape_dtype_mismatches(container, spec, prefix):
    """List shape/dtype mismatches for a mapping against an expected spec."""
    bad = []
    for key, (shape, dtype) in spec.items():
        if key not in container:
            bad.append("{} missing".format(key))
            continue
        arr = container[key]
        if tuple(arr.shape) != tuple(shape):
            bad.append("{}.{} shape {} != {}".format(prefix, key, arr.shape, shape))
        if arr.dtype != dtype:
            bad.append("{}.{} dtype {} != {}".format(prefix, key, arr.dtype, dtype))
    return bad


def _numeric_sanity(obs, truth):
    """Count finite-invalid and negative numeric elements across obs/truth."""
    checked = 0
    nonfinite = 0
    negative = 0
    for container in (obs, truth):
        for arr in container.values():
            if arr.dtype.kind == "b":
                continue
            checked += int(arr.size)
            if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
                nonfinite += int(arr.size - np.count_nonzero(np.isfinite(arr)))
            if arr.dtype.kind in ("i", "u", "f"):
                negative += int(np.count_nonzero(arr < 0))
    return checked, nonfinite, negative


def _boolean_field_checks(obs, truth, n_samples, K):
    """Validate boolean dtype and shape for the five contract boolean fields."""
    checks = {}
    mapping = (
        ("obs.keep", obs["keep"]), ("truth.physical_zero", truth["physical_zero"]),
        ("truth.physical_zero_pre_filter", truth["physical_zero_pre_filter"]),
        ("truth.chip_present", truth["chip_present"]),
        ("truth.chip_locus", truth["chip_locus"]),
    )
    for name, arr in mapping:
        expected_shape = (n_samples,) if arr.ndim == 1 else (n_samples, K)
        ok = bool(arr.dtype == np.bool_ and tuple(arr.shape) == tuple(expected_shape))
        checks[name] = {
            "dtype": str(arr.dtype), "shape": list(arr.shape),
            "passed": ok,
        }
    return checks


def integrity_metrics(obs, truth):
    """Compute isolation, finiteness, non-negativity, shape and dtype checks."""
    n_samples, K = obs["D"].shape
    obs_keys = sorted(obs.keys())
    truth_keys = sorted(truth.keys())
    obs_keys_exact = (
        set(obs_keys) == set(OBS_FIELD_NAMES)
        and len(obs_keys) == len(OBS_FIELD_NAMES)
    )
    missing_required = [key for key in TRUTH_REQUIRED_FIELDS if key not in truth]
    missing_extra = [key for key in TRUTH_EXTRA_FIELDS if key not in truth]
    overlap = sorted(set(obs_keys) & set(truth_keys))
    obs_spec, truth_spec = _expected_specs(int(n_samples), int(K))
    mismatches = _shape_dtype_mismatches(obs, obs_spec, "obs")
    mismatches.extend(_shape_dtype_mismatches(truth, truth_spec, "truth"))
    checked, nonfinite, negative = _numeric_sanity(obs, truth)
    bool_checks = _boolean_field_checks(obs, truth, int(n_samples), int(K))
    items = {
        "obs_keys_exact": bool(obs_keys_exact),
        "truth_required_fields_present": not missing_required and not missing_extra,
        "obs_truth_separation": len(overlap) == 0,
        "shapes_dtypes_correct": len(mismatches) == 0,
        "no_nonfinite": nonfinite == 0,
        "no_negative": negative == 0,
        "booleans_correct": all(v["passed"] for v in bool_checks.values()),
    }
    return {
        "n_samples": int(n_samples), "K": int(K),
        "obs_keys": obs_keys, "truth_keys": truth_keys,
        "truth_required_fields": list(TRUTH_REQUIRED_FIELDS),
        "truth_extra_fields": list(TRUTH_EXTRA_FIELDS),
        "truth_missing_fields": missing_required + missing_extra,
        "obs_truth_key_overlap": overlap,
        "shape_dtype_mismatches": mismatches,
        "arrays_checked": len(obs_spec) + len(truth_spec),
        "numeric_elements_checked": checked,
        "nonfinite_count": nonfinite,
        "negative_count": negative,
        "boolean_field_checks": bool_checks,
        "items": {key: bool(value) for key, value in items.items()},
        "passed": bool(all(items.values())),
    }


def integrity_check(label, res, context):
    """Build a numerical/contract integrity check record for one condition."""
    metrics = integrity_metrics(res["obs"], res["truth"])
    metrics.update(context)
    passed = bool(metrics["passed"])
    return check_record("integrity_" + label, passed, metrics)
