#!/usr/bin/env python3
# ============================================================================
# File     : ml_verification_threshold.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of the strict-> threshold rule on
#            synthetic cases and small n=200 complex recalibration/predict
#            consistency with fresh verification-local seeds.
# Inputs   : feature/ml config, metadata and loaded M4a/M4b callers.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_verification_threshold import check_independent_threshold_rule_and_small_recalibration
# Notes    : Local seeds (project.seed+4020/4021) are disjoint from all
#            training/calibration/test/sanity/permutation/verification seeds.
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.callers import fit_threshold_from_scores
from lib.features_common import FeatureMLError
from lib.ml_data import (
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
    simulate_complex_batch,
)
from lib.ml_models import load_trained_m4_callers
from lib.simulator import Simulator

LOCAL_SEED_OFFSETS = {"calibration": 4020, "test": 4021}
SMALL_COHORT_N = 200


def _independent_threshold_rule(null_scores, target_fpr):
    """Independent sort-based implementation of the strict-> threshold rule."""
    scores = sorted(float(x) for x in null_scores)
    total = len(scores)
    if total == 0:
        raise FeatureMLError("null_scores must be non-empty")
    k = int(math.floor(float(target_fpr) * total))
    if k <= 0:
        return scores[-1]
    if k >= total:
        raise FeatureMLError("target_fpr yields k >= N")
    return scores[total - k - 1]


def _synthetic_threshold_checks(callers):
    """Check independent threshold rule against lib.callers on small cases."""
    cases = [
        ("cut_k1", np.arange(100, dtype=np.float64), 0.01),
        ("tie_all_equal", np.full(10, 3.5, dtype=np.float64), 0.5),
        ("k_zero", np.arange(10, dtype=np.float64), 0.001),
    ]
    out = {}
    passed = True
    caller = callers["M4a"]
    for name, scores, fpr in cases:
        expected = _independent_threshold_rule(scores, fpr)
        lib_thr = fit_threshold_from_scores(scores, fpr)
        caller_thr = caller.fit_threshold_from_scores(scores, fpr)
        exceed = int(np.count_nonzero(scores > expected))
        k = int(math.floor(fpr * scores.shape[0]))
        cal_ok = bool(exceed <= k and exceed <= fpr * scores.shape[0] + 1e-12)
        ok = bool(expected == lib_thr == caller_thr and cal_ok)
        passed = passed and ok
        out[name] = {
            "threshold_independent": float(expected),
            "threshold_lib": float(lib_thr),
            "threshold_caller": float(caller_thr),
            "exceed_count": exceed,
            "k_floor": k,
            "strict_gt_fpr_le_target": cal_ok,
            "passed": ok,
        }
    return out, bool(passed)


def _model_recalibration_metric(caller, cal_obs, test_obs, target_fpr):
    """Recalibrate one caller on small cal null and verify predict consistency."""
    cal_scores = caller.score(cal_obs)
    threshold = caller.fit_threshold(cal_obs, target_fpr)
    independent_thr = _independent_threshold_rule(cal_scores, target_fpr)
    recomputed = caller.fit_threshold_from_scores(cal_scores, target_fpr)
    test_scores = caller.score(test_obs)
    predictions = caller.predict(test_obs, threshold)
    expected_pred = (test_scores > threshold).astype(np.int64)
    cal_fpr = float(
        np.count_nonzero(cal_scores > threshold) / cal_scores.shape[0]
    )
    ok = bool(
        threshold == independent_thr == recomputed
        and np.array_equal(predictions.astype(np.int64), expected_pred)
        and cal_fpr <= target_fpr + 1e-12
        and np.all(np.isfinite(cal_scores))
        and np.all(np.isfinite(test_scores))
    )
    return ok, {
        "threshold_fit": float(threshold),
        "threshold_independent_rule": float(independent_thr),
        "threshold_recomputed": float(recomputed),
        "calibration_fpr": cal_fpr,
        "test_predict_matches_score_gt": bool(
            np.array_equal(predictions.astype(np.int64), expected_pred)
        ),
        "thresholds_equal": bool(threshold == independent_thr == recomputed),
        "passed": ok,
    }


def check_independent_threshold_rule_and_small_recalibration(config, metadata):
    """Check threshold rule independently and recalibrate on n=200 null batch."""
    pipeline = config["pipeline"]
    params = config["caller_params"]
    target_fpr = config["target_fpr"]
    seeds = derive_feature_ml_seeds(params["seed"])
    local_seeds = {
        key: int(params["seed"]) + offset
        for key, offset in LOCAL_SEED_OFFSETS.items()
    }
    all_seed_values = set(int(v) for v in seeds.values())
    local_disjoint = bool(
        len(set(local_seeds.values())) == len(local_seeds)
        and set(local_seeds.values()).isdisjoint(all_seed_values)
    )
    scenario = evaluation_ood_scenario(pipeline)
    callers = load_trained_m4_callers(
        project_root=config["project_root"],
        pipeline=pipeline,
        kappa=scenario["kappa"],
        target_fpr=target_fpr,
    )
    synthetic, synthetic_passed = _synthetic_threshold_checks(callers)
    simulator = Simulator(pipeline, config["priors"], seed=params["seed"])
    cal_obs = simulate_complex_batch(
        simulator, pipeline, SMALL_COHORT_N, local_seeds["calibration"], tf=0.0
    )["obs"]
    test_obs = simulate_complex_batch(
        simulator, pipeline, SMALL_COHORT_N, local_seeds["test"], tf=0.0
    )["obs"]
    model_results = {}
    models_passed = True
    for model_id in ("M4a", "M4b"):
        ok, metrics = _model_recalibration_metric(
            callers[model_id], cal_obs, test_obs, target_fpr
        )
        models_passed = models_passed and ok
        model_results[model_id] = metrics
    metrics = {
        "synthetic_rule_cases": synthetic,
        "synthetic_rule_passed": synthetic_passed,
        "verification_local_seeds": local_seeds,
        "verification_local_seeds_disjoint": local_disjoint,
        "small_cohort_n": SMALL_COHORT_N,
        "target_fpr": float(target_fpr),
        "models": model_results,
        "threshold_rule_description": (
            "k=floor(target_fpr*N); k<=0 -> max; else sorted[N-k-1]; "
            "predict iff score > threshold"
        ),
    }
    passed = bool(synthetic_passed and local_disjoint and models_passed)
    return {
        "name": "independent_threshold_rule_and_small_recalibration",
        "passed": passed,
        "metrics": metrics,
    }
