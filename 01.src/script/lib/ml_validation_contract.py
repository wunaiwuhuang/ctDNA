#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_contract.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: B8/A12 names, shapes, finiteness, independent
#            recomputation against statistical callers, boundary cases and
#            sensitivity-only role of A12.
# Inputs   : feature/ml config, simulator, metadata and derived seeds.
# Outputs  : Check record for features_ml_validation.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_contract import check_feature_contract
# Notes    : Independent recomputation calls lib.callers directly and uses
#            scipy binomial mid-P on raw (non-canonicalised) obs; tolerance
#            accounts only for floating-point summation-order noise.
# ============================================================================

from __future__ import annotations

import numpy as np
from scipy.stats import binom

from lib.callers import (
    CallerError,
    M1bCaller,
    M2Caller,
    M3aCaller,
    M3bCaller,
    M3cCaller,
)
from lib.callers_common import log_midp_from_logs
from lib.features import A12_NAMES, B8_NAMES, compute_a12, compute_b8
from lib.features_common import THETA_EPSILON, FeatureMLError
from lib.ml_data import simulate_clean_batch

CONTRACT_TOLERANCE = 1e-8


def _independent_callers(params):
    """Build direct lib.callers instances from validated pipeline params."""
    grid = params["theta_grid_log10_range"]
    points = params["theta_grid_points"]
    try:
        return {
            "M1b": M1bCaller(
                min_loci=params["m1b_min_loci"],
                min_support=params["m1a_min_support"],
            ),
            "M2": M2Caller(),
            "M3a": M3aCaller(
                theta_grid_log10_range=grid, theta_grid_points=points
            ),
            "M3b": M3bCaller(
                kappa=None, theta_grid_log10_range=grid, theta_grid_points=points
            ),
            "M3c": M3cCaller(
                min_k=params["m3c_min_k"],
                trim_top_n=params["m3c_trim_top_n"],
                theta_grid_log10_range=grid,
                theta_grid_points=points,
            ),
        }
    except CallerError as exc:
        raise FeatureMLError("independent callers failed: {}".format(exc)) from exc


def _independent_midp_fraction(obs, target_fpr):
    """Independent per-locus binomial mid-P significance fraction."""
    keep = obs["keep"]
    n_samples, _ = keep.shape
    k_valid = keep.sum(axis=1).astype(np.float64)
    if not np.any(keep):
        return np.zeros(n_samples, dtype=np.float64)
    rows, cols = np.nonzero(keep)
    D_sel = obs["D"][rows, cols].astype(np.float64)
    n_sel = obs["n"][rows, cols].astype(np.float64)
    e_sel = obs["e_hat"][rows, cols]
    log_pmf = binom.logpmf(n_sel, D_sel, e_sel)
    log_sf = binom.logsf(n_sel - 1.0, D_sel, e_sel)
    p_mid = np.exp(log_midp_from_logs(log_sf, log_pmf))
    sig = p_mid < target_fpr
    counts = np.bincount(rows[sig], minlength=n_samples).astype(np.float64)
    return np.where(k_valid > 0, counts / np.maximum(1.0, k_valid), 0.0)


def _independent_b8_expected(obs, params, target_fpr):
    """Recompute B8 independently from direct callers and raw obs arrays."""
    callers = _independent_callers(params)
    details = callers["M3a"].score_details(obs)
    s_m3a = np.asarray(details["score"], dtype=np.float64)
    theta = np.asarray(details["theta_hat"], dtype=np.float64)
    s_m3b = np.asarray(callers["M3b"].score(obs), dtype=np.float64)
    s_m1b = np.asarray(callers["M1b"].score(obs), dtype=np.float64)
    s_m2 = np.asarray(callers["M2"].score(obs), dtype=np.float64)
    D, n, keep = obs["D"], obs["n"], obs["keep"]
    n_samples, n_loci = D.shape
    k_valid = keep.sum(axis=1).astype(np.float64)
    safe_k = np.maximum(1.0, k_valid)
    n_keep = np.where(keep, n, 0).astype(np.int64)
    sum_n = n_keep.sum(axis=1, dtype=np.int64).astype(np.float64)
    if n_loci > 0:
        max_n = np.max(n_keep, axis=1).astype(np.float64)
    else:
        max_n = np.zeros(n_samples, dtype=np.float64)
    share = np.where(sum_n > 0.0, max_n / np.maximum(1.0, sum_n), 0.0)
    frac_pos = np.where(
        k_valid > 0,
        (keep & (n >= 1)).sum(axis=1).astype(np.float64) / safe_k,
        0.0,
    )
    frac_sig = _independent_midp_fraction(obs, target_fpr)
    return {
        "log1p_S_M3a": np.log1p(np.maximum(s_m3a, 0.0)),
        "log1p_S_M3b": np.log1p(np.maximum(s_m3b, 0.0)),
        "S_M1b": s_m1b,
        "S_M2": s_m2,
        "max_to_sum": share,
        "frac_loci_positive": frac_pos,
        "frac_loci_single_locus_significant": frac_sig,
        "log10_theta_mle": np.log10(theta + THETA_EPSILON),
    }


def _column_diffs(actual, expected_by_name):
    """Return per-B8-feature max abs diff and overall max abs diff."""
    per_feature = {}
    for idx, name in enumerate(B8_NAMES):
        diff = np.abs(actual[:, idx] - expected_by_name[name])
        per_feature[name] = float(np.max(diff)) if diff.size else 0.0
    return per_feature, float(max(per_feature.values()))


def _edge_obs(kind):
    """Construct all-masked / zero-reading / zero-depth boundary obs."""
    n_samples, n_loci = 2, 16
    D = np.full((n_samples, n_loci), 300, dtype=np.int64)
    n = np.zeros((n_samples, n_loci), dtype=np.int64)
    keep = np.ones((n_samples, n_loci), dtype=bool)
    if kind == "all_masked":
        n[:] = 1
        keep[:] = False
    elif kind == "zero_readings":
        pass
    elif kind == "zero_depth":
        D[:] = 0
    else:
        raise FeatureMLError("unknown edge obs kind: {}".format(kind))
    return {
        "D": D,
        "n": n,
        "e_hat": np.full((n_samples, n_loci), 1e-3, dtype=np.float64),
        "c": np.full((n_samples, n_loci), 0.5, dtype=np.float64),
        "keep": keep,
    }


def _edge_case_metrics(pipeline, target_fpr):
    """Exercise all-masked, zero-reading and zero-depth feature boundaries."""
    results = {}
    passed = True
    for kind in ("all_masked", "zero_readings", "zero_depth"):
        obs = _edge_obs(kind)
        b8 = compute_b8(obs, pipeline=pipeline, kappa=None, target_fpr=target_fpr)
        a12 = compute_a12(obs, pipeline=pipeline, kappa=None, target_fpr=target_fpr)
        finite = bool(np.all(np.isfinite(b8)) and np.all(np.isfinite(a12)))
        b8_zero = bool(np.allclose(b8[:, :7], 0.0, atol=1e-15))
        theta_col = bool(np.allclose(b8[:, 7], -12.0, atol=1e-12))
        a12_finite = bool(np.all(np.isfinite(a12)) and a12.shape == (2, 12))
        if kind == "all_masked":
            extra = bool(np.allclose(a12, 0.0, atol=1e-15))
        else:
            extra = bool(
                np.allclose(a12[:, 0], 0.0)
                and np.allclose(a12[:, 8], 0.0)
                and np.allclose(a12[:, 9], 0.0)
            )
        ok = finite and b8_zero and theta_col and a12_finite and extra
        passed = passed and ok
        results[kind] = {
            "b8_shape": list(b8.shape),
            "a12_shape": list(a12.shape),
            "finite": finite,
            "b8_cols_0_to_6_zero": b8_zero,
            "log10_theta_mle_equals_minus12": theta_col,
            "a12_boundary_checks": extra,
            "b8_row0": b8[0].tolist(),
            "a12_row0": a12[0].tolist(),
            "passed": bool(ok),
        }
    return results, bool(passed)


def check_feature_contract(config, simulator, metadata, seeds):
    """Run feature contract check and return validation check record."""
    pipeline = config["pipeline"]
    target_fpr = config["target_fpr"]
    sample = simulate_clean_batch(
        simulator, pipeline, 256, seeds["contract_sample"], tf=100e-6
    )
    obs = sample["obs"]
    b8 = compute_b8(obs, pipeline=pipeline, kappa=None, target_fpr=target_fpr)
    a12 = compute_a12(obs, pipeline=pipeline, kappa=None, target_fpr=target_fpr)
    expected = _independent_b8_expected(obs, config["caller_params"], target_fpr)
    per_feature, max_diff = _column_diffs(b8, expected)
    edge_results, edge_passed = _edge_case_metrics(pipeline, target_fpr)
    contract = metadata.get("feature_contract", {})
    model_specs = metadata.get("model_specs", {})
    names_ok = bool(
        list(pipeline["features"]["b8_names"]) == list(B8_NAMES)
        and list(contract.get("b8_names", [])) == list(B8_NAMES)
        and list(contract.get("a12_names", A12_NAMES)) == list(A12_NAMES)
        and int(contract.get("feature_dim", -1)) == 8
        and contract.get("primary_set") == "b8"
        and contract.get("sensitivity_set") == "a12"
        and contract.get("a12_role") == "sensitivity_only_not_used_in_training"
    )
    train_names_ok = bool(
        model_specs.get("M4a", {}).get("feature_names") == list(B8_NAMES)
        and model_specs.get("M4b", {}).get("feature_names") == list(B8_NAMES)
    )
    metrics = {
        "b8_names": list(B8_NAMES),
        "a12_names": list(A12_NAMES),
        "pipeline_b8_names_match": bool(
            list(pipeline["features"]["b8_names"]) == list(B8_NAMES)
        ),
        "metadata_names_match": names_ok,
        "training_feature_names_are_b8_only": train_names_ok,
        "a12_role": "sensitivity_only_not_used_in_training",
        "sample_count": int(obs["D"].shape[0]),
        "sample_scenario": sample["meta_summary"],
        "b8_shape": list(b8.shape),
        "a12_shape": list(a12.shape),
        "b8_finite": bool(np.all(np.isfinite(b8))),
        "a12_finite": bool(np.all(np.isfinite(a12))),
        "b8_dtype": str(b8.dtype),
        "a12_dtype": str(a12.dtype),
        "independent_recompute_tolerance": CONTRACT_TOLERANCE,
        "per_feature_max_abs_diff": per_feature,
        "max_abs_diff": max_diff,
        "independent_recompute_passed": bool(max_diff <= CONTRACT_TOLERANCE),
        "edge_cases": edge_results,
        "edge_cases_passed": edge_passed,
    }
    passed = bool(
        names_ok
        and train_names_ok
        and b8.shape == (256, 8)
        and a12.shape == (256, 12)
        and metrics["b8_finite"]
        and metrics["a12_finite"]
        and metrics["independent_recompute_passed"]
        and edge_passed
    )
    return {"name": "feature_contract", "passed": passed, "metrics": metrics}
