#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation_cases.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Edge-case validation for 03.callers: M3c single-locus CHIP
#            outlier, M1a/M1b behavior, zero/keep-mask boundaries, observation
#            isolation and invalid-input CallerError checks.
# Inputs   : Statistical caller instances and a reference observation dict.
# Outputs  : Check records with JSON-safe metrics for validation JSON.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation_cases import check_m3c_extreme
# Notes    : Synthetic observations exercise the public five-key interface;
#            no truth field is ever supplied to callers.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import (
    M1aCaller,
    M1bCaller,
    M2Caller,
    M3aCaller,
    M3bCaller,
    M3cCaller,
    STATISTICAL_MODEL_IDS,
    CallerError,
    build_statistical_caller,
)


def make_obs(D, n, e_hat, c, keep):
    """Assemble a five-key observation dict with canonical dtypes."""
    return {
        "D": np.asarray(D, dtype=np.int64),
        "n": np.asarray(n, dtype=np.int64),
        "e_hat": np.asarray(e_hat, dtype=np.float64),
        "c": np.asarray(c, dtype=np.float64),
        "keep": np.asarray(keep, dtype=bool),
    }


def _raises_caller_error(function):
    """Return True when calling ``function`` raises CallerError."""
    try:
        function()
    except CallerError:
        return True
    return False


def _all_scores(models, obs):
    """Return dict model_id -> score array for all statistical callers."""
    return {model_id: models[model_id].score(obs) for model_id in STATISTICAL_MODEL_IDS}


def check_m3c_extreme(models):
    """Verify M3c removes a lone high-count CHIP outlier and tie-breaks."""
    K = 20
    D = np.full((1, K), 3000, dtype=np.int64)
    n = np.zeros((1, K), dtype=np.int64)
    n[0, 7] = 40
    obs = make_obs(
        D, n, np.full((1, K), 1e-5), np.full((1, K), 0.5), np.ones((1, K), dtype=bool)
    )
    det_a = models["M3a"].score_details(obs)
    det_c = models["M3c"].score_details(obs)
    K_tie = 5
    n_tie = np.array([[5, 5, 0, 0, 0]], dtype=np.int64)
    obs_tie = make_obs(
        np.full((1, K_tie), 3000, dtype=np.int64), n_tie,
        np.full((1, K_tie), 1e-5), np.full((1, K_tie), 0.5),
        np.ones((1, K_tie), dtype=bool),
    )
    det_tie = models["M3c"].score_details(obs_tie)
    metrics = {
        "K": K,
        "outlier_index": 7,
        "outlier_n": 40,
        "depth": 3000,
        "e_hat": 1e-5,
        "c": 0.5,
        "m3a_score": float(det_a["score"][0]),
        "m3a_theta_hat": float(det_a["theta_hat"][0]),
        "m3a_theta_status": det_a["theta_status"][0],
        "m3c_score": float(det_c["score"][0]),
        "m3c_theta_hat": float(det_c["theta_hat"][0]),
        "m3c_theta_status": det_c["theta_status"][0],
        "m3c_status": det_c["status"][0],
        "m3c_K_valid": int(det_c["K_valid"][0]),
        "m3c_K_kept": int(det_c["K_kept"][0]),
        "m3c_trimmed_indices": det_c["trimmed_indices"],
        "tie_break_n": n_tie[0].tolist(),
        "tie_break_trimmed_indices": det_tie["trimmed_indices"],
        "tie_break_K_kept": int(det_tie["K_kept"][0]),
    }
    passed = bool(
        # noqa: E501 documentation for maintainers
        det_a["score"][0] > 0.0
        and det_c["score"][0] == 0.0
        and det_c["trimmed_indices"][0] == [7]
        and int(det_c["K_valid"][0]) == K
        and int(det_c["K_kept"][0]) == K - 1
        and det_tie["trimmed_indices"][0] == [0]
        and int(det_tie["K_kept"][0]) == K_tie - 1
        and bool(np.all(np.isfinite(det_a["score"])))
        and bool(np.all(np.isfinite(det_c["score"])))
    )
    return {
        "name": "m3c_single_locus_chip_outlier",
        "passed": passed,
        "metrics": metrics,
    }


def check_m1a_m1b_behavior(models):
    """Verify M1a max / M1b second-order behavior on synthetic patterns."""
    n_loci = 16
    D = np.full((3, n_loci), 3000, dtype=np.int64)
    n = np.zeros((3, n_loci), dtype=np.int64)
    n[0, 0] = 20
    n[1, 0] = 8
    n[1, 1] = 8
    n[2, 0] = 1
    obs = make_obs(
        D, n, np.full((3, n_loci), 1e-5), np.full((3, n_loci), 0.5),
        np.ones((3, n_loci), dtype=bool),
    )
    score_a = models["M1a"].score(obs)
    score_b = models["M1b"].score(obs)
    score_b3 = M1bCaller(min_loci=3).score(obs)
    metrics = {
        "single_high_n": n[0].tolist(),
        "two_medium_n": n[1].tolist(),
        "subthreshold_n": n[2].tolist(),
        "single_high_M1a": float(score_a[0]),
        "single_high_M1b": float(score_b[0]),
        "two_medium_M1a": float(score_a[1]),
        "two_medium_M1b": float(score_b[1]),
        "two_medium_M1b_min_loci_3": float(score_b3[1]),
        "subthreshold_M1a": float(score_a[2]),
        "subthreshold_M1b": float(score_b[2]),
    }
    passed = bool(
        score_a[0] > 0.0
        and score_b[0] == 0.0
        and score_a[1] > 0.0
        and score_b[1] > 0.0
        and abs(float(score_a[1] - score_b[1])) <= 1e-12
        and score_b3[1] == 0.0
        and score_a[2] == 0.0
        and score_b[2] == 0.0
        and bool(np.all(np.isfinite(score_a)))
        and bool(np.all(np.isfinite(score_b)))
    )
    return {
        "name": "m1a_m1b_behavior",
        "passed": passed,
        "metrics": metrics,
    }


def check_zero_and_boundary_cases(models):
    """Check zero-count, zero-depth, all-masked and M3c-low-K boundaries."""
    n_loci = 8
    obs_zero = make_obs(
        np.full((2, n_loci), 3000, dtype=np.int64), np.zeros((2, n_loci)),
        np.full((2, n_loci), 1e-5), np.full((2, n_loci), 0.5),
        np.ones((2, n_loci), dtype=bool),
    )
    obs_depth_zero = make_obs(
        np.zeros((2, n_loci), dtype=np.int64), np.zeros((2, n_loci)),
        np.full((2, n_loci), 0.01), np.full((2, n_loci), 0.5),
        np.ones((2, n_loci), dtype=bool),
    )
    obs_masked = make_obs(
        np.full((2, n_loci), 3000, dtype=np.int64), np.zeros((2, n_loci)),
        np.full((2, n_loci), 1e-5), np.full((2, n_loci), 0.5),
        np.zeros((2, n_loci), dtype=bool),
    )
    n_insuff = np.zeros((1, 16), dtype=np.int64)
    keep_insuff = np.zeros((1, 16), dtype=bool)
    keep_insuff[0, :4] = True
    obs_insuff = make_obs(
        np.full((1, 16), 3000, dtype=np.int64), n_insuff,
        np.full((1, 16), 1e-5), np.full((1, 16), 0.5), keep_insuff,
    )
    zero_scores = _all_scores(models, obs_zero)
    depth_zero_scores = _all_scores(models, obs_depth_zero)
    masked_scores = _all_scores(models, obs_masked)
    det_m2_zero = models["M2"].score_details(obs_zero)
    det_m1b_masked = models["M1b"].score_details(obs_masked)
    det_m3a_masked = models["M3a"].score_details(obs_masked)
    det_m3b_masked = models["M3b"].score_details(obs_masked)
    det_m3c_masked = models["M3c"].score_details(obs_masked)
    det_m3c_insuff = models["M3c"].score_details(obs_insuff)
    metrics = {
        "all_zero_scores": {key: float(val[0]) for key, val in zero_scores.items()},
        "depth_zero_scores": {
            key: float(val[0]) for key, val in depth_zero_scores.items()
        },
        "all_masked_scores": {
            key: float(val[0]) for key, val in masked_scores.items()
        },
        "m2_zero_N_obs": int(det_m2_zero["N_obs"][0]),
        "m2_zero_lambda0": float(det_m2_zero["lambda0"][0]),
        "masked_M1b_status": det_m1b_masked["status"],
        "masked_M3a_theta_status": det_m3a_masked["theta_status"],
        "masked_M3b_theta_status": det_m3b_masked["theta_status"],
        "masked_M3c_status": det_m3c_masked["status"],
        "masked_M3c_trimmed_indices": det_m3c_masked["trimmed_indices"],
        "insufficient_M3c_score": float(det_m3c_insuff["score"][0]),
        "insufficient_M3c_status": det_m3c_insuff["status"][0],
        "insufficient_M3c_K_valid": int(det_m3c_insuff["K_valid"][0]),
        "insufficient_M3c_K_kept": int(det_m3c_insuff["K_kept"][0]),
        "insufficient_M3c_trimmed_indices": det_m3c_insuff["trimmed_indices"][0],
    }
    passed = bool(
        all(bool(np.all(np.isfinite(val))) for val in zero_scores.values())
        and all(float(np.max(val)) == 0.0 for val in zero_scores.values())
        and all(float(np.max(val)) == 0.0 for val in depth_zero_scores.values())
        and all(float(np.max(val)) == 0.0 for val in masked_scores.values())
        and int(det_m2_zero["N_obs"][0]) == 0
        and det_m1b_masked["status"] == ["insufficient_loci", "insufficient_loci"]
        and det_m3a_masked["theta_status"] == ["no_valid_loci", "no_valid_loci"]
        and det_m3b_masked["theta_status"] == ["no_valid_loci", "no_valid_loci"]
        and det_m3c_masked["status"] == ["insufficient_loci", "insufficient_loci"]
        and det_m3c_masked["trimmed_indices"] == [[], []]
        and float(det_m3c_insuff["score"][0]) == 0.0
        and det_m3c_insuff["status"][0] == "insufficient_loci"
        and int(det_m3c_insuff["K_valid"][0]) == 4
        and int(det_m3c_insuff["K_kept"][0]) == 0
        and det_m3c_insuff["trimmed_indices"][0] == []
    )
    return {"name": "zero_and_boundary_cases", "passed": passed, "metrics": metrics}


def check_mask_and_isolation(models, reference_obs):
    """Verify keep=False loci are ignored and extra truth-like keys ignored."""
    n_samples, n_loci = 3, 8
    keep = np.zeros((n_samples, n_loci), dtype=bool)
    keep[:, :5] = True
    n_base = np.zeros((n_samples, n_loci), dtype=np.int64)
    n_base[:, 0] = 2
    n_base[:, 1] = 5
    obs_a = make_obs(
        np.full((n_samples, n_loci), 3000, dtype=np.int64), n_base,
        np.full((n_samples, n_loci), 1e-5), np.full((n_samples, n_loci), 0.5), keep,
    )
    D_b = np.full((n_samples, n_loci), 1000, dtype=np.int64)
    D_b[:, :5] = 3000
    n_b = n_base.copy()
    n_b[:, 5:] = 500
    e_b = np.full((n_samples, n_loci), 0.05)
    e_b[:, :5] = 1e-5
    c_b = np.full((n_samples, n_loci), 0.2)
    c_b[:, :5] = 0.5
    obs_b = make_obs(D_b, n_b, e_b, c_b, keep)
    scores_a = _all_scores(models, obs_a)
    scores_b = _all_scores(models, obs_b)
    max_diff = {
        mid: float(np.max(np.abs(scores_a[mid] - scores_b[mid])))
        for mid in STATISTICAL_MODEL_IDS
    }
    k_valid_ok = all(
        int(np.min(models[mid].score_details(obs_a)["K_valid"])) == 5
        for mid in STATISTICAL_MODEL_IDS
    )
    extra = {
        key: reference_obs[key][:64].copy()
        for key in ("D", "n", "e_hat", "c", "keep")
    }
    extra["e_true"] = np.full_like(extra["e_hat"], 0.02)
    extra["M_tumor"] = np.ones_like(extra["n"])
    extra["truth_shadow"] = np.full(extra["n"].shape, 99.0)
    base = {key: reference_obs[key][:64].copy()
            for key in ("D", "n", "e_hat", "c", "keep")}
    base_scores = _all_scores(models, base)
    extra_scores = _all_scores(models, extra)
    iso_diff = {
        mid: float(np.max(np.abs(base_scores[mid] - extra_scores[mid])))
        for mid in STATISTICAL_MODEL_IDS
    }
    metrics = {
        "partial_keep_max_abs_score_diff": max_diff,
        "partial_keep_K_valid_all_5": bool(k_valid_ok),
        "parametric_obs_keys": sorted(reference_obs.keys()),
        "extra_keys_added": ["e_true", "M_tumor", "truth_shadow"],
        "extra_key_max_abs_score_diff": iso_diff,
        "isolation_rows": 64,
    }
    passed = bool(
        all(val == 0.0 for val in max_diff.values())
        and k_valid_ok
        and all(val == 0.0 for val in iso_diff.values())
        and sorted(reference_obs.keys()) == ["D", "c", "e_hat", "keep", "n"]
    )
    return {"name": "keep_mask_and_isolation", "passed": passed, "metrics": metrics}
