#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification_helper.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of evaluate_calibration_and_test on a
#            synthetic score caller (canonical threshold re-derivation,
#            strict rule, calibration-only invariance) and a small simulated
#            clean M1a null smoke (verification seeds 5011/5013), plus public
#            API symbol/docstring export availability.
# Inputs   : Loaded evaluation config (paths/pipeline/priors/stage dirs).
# Outputs  : Verification check records with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification_helper import (
#                check_independent_calibration_helper,
#                check_api_symbols_and_docstrings,
#            )
# Notes    : Independent of validation generator modules and seeds 50xx
#            used for validation functional checks.
# ============================================================================

from __future__ import annotations

import inspect

import numpy as np

from lib.callers import build_statistical_caller
from lib.callers_common import (
    fit_threshold_from_scores as canonical_fit_threshold,
)
from lib.evaluation import (
    EvaluationError,
    OBS_KEYS,
    LOD_STATUSES,
    TF_STAR_STATUSES,
    evaluate_calibration_and_test,
)
from lib.simulator import Simulator

SMOKE_N = 200
SMOKE_TARGET_FPR = 0.05


class _SimpleCaller:
    """Independent synthetic caller using weighted counts as scores."""

    def score(self, obs):
        """Return 0.3*n0 + 0.7*n1 finite scores from obs n only."""
        n = np.asarray(obs["n"], dtype=np.float64)
        return 0.3 * n[:, 0] + 0.7 * n[:, 1]

    def fit_threshold_from_scores(self, scores, target_fpr):
        """Return canonical conservative threshold from null scores."""
        return canonical_fit_threshold(scores, target_fpr)

    def predict(self, obs, threshold):
        """Return int8 0/1 predictions using strict score > threshold."""
        return (self.score(obs) > float(threshold)).astype(np.int8)


def _obs_from_n(n0, n1):
    """Construct five-key obs from two count columns."""
    a = np.asarray(n0, dtype=np.int64)
    b = np.asarray(n1, dtype=np.int64)
    n_matrix = np.column_stack([a, b])
    depth = n_matrix + 10
    n_samples, n_loci = depth.shape
    return {
        "D": depth,
        "n": n_matrix,
        "e_hat": np.full((n_samples, n_loci), 1e-4),
        "c": np.full((n_samples, n_loci), 0.5),
        "keep": np.ones((n_samples, n_loci), dtype=bool),
    }


def _synthetic_caller_checks():
    """Verify threshold rule, predict rule and calibration-only invariance."""
    rng = np.random.default_rng(4242)
    cal_obs = _obs_from_n(
        rng.integers(0, 50, size=100), rng.integers(0, 20, size=100)
    )
    test_obs = _obs_from_n(
        rng.integers(0, 60, size=40), rng.integers(0, 25, size=40)
    )
    caller = _SimpleCaller()
    result = evaluate_calibration_and_test(
        caller, cal_obs, test_obs,
        target_fpr=SMOKE_TARGET_FPR, validation_band=[0.0, 1.0],
    )
    cal_scores = caller.score(cal_obs)
    test_scores = caller.score(test_obs)
    expected_threshold = canonical_fit_threshold(cal_scores, SMOKE_TARGET_FPR)
    expected_cal_fp = int(np.sum(cal_scores > expected_threshold))
    expected_test_fp = int(np.sum(test_scores > expected_threshold))
    mutated_test = _obs_from_n(
        np.asarray(test_obs["n"])[:, 0] * 5,
        np.asarray(test_obs["n"])[:, 1],
    )
    result_mt = evaluate_calibration_and_test(
        caller, cal_obs, mutated_test,
        target_fpr=SMOKE_TARGET_FPR, validation_band=[0.0, 1.0],
    )
    mutated_cal = _obs_from_n(
        np.asarray(cal_obs["n"])[:, 0] * 100 + 7,
        np.asarray(cal_obs["n"])[:, 1],
    )
    result_mc = evaluate_calibration_and_test(
        caller, mutated_cal, test_obs,
        target_fpr=SMOKE_TARGET_FPR, validation_band=[0.0, 1.0],
    )
    checks = {
        "threshold_matches_independent_rule": bool(
            result["threshold"] == expected_threshold
        ),
        "cal_fp_matches_independent": bool(result["cal_fp"] == expected_cal_fp),
        "test_fp_matches_independent": bool(
            result["test_fp"] == expected_test_fp
        ),
        "predict_rule_consistent": bool(
            result["predict_equals_score_gt_threshold"] is True
        ),
        "cal_fpr_leq_target": bool(result["calibration_leq_target"] is True),
        "test_scores_not_used_for_threshold": bool(
            result["test_scores_used_for_threshold"] is False
            and result["threshold_source"] == "calibration_null_only"
            and result["threshold_recomputed_from_cal_scores"] is True
        ),
        "mutated_test_keeps_threshold": bool(
            result_mt["threshold"] == result["threshold"]
            and result_mt["test_scores_used_for_threshold"] is False
        ),
        "mutated_cal_changes_threshold": bool(
            result_mc["threshold"] != result["threshold"]
        ),
    }
    metrics = {
        "threshold": result["threshold"],
        "expected_threshold": expected_threshold,
        "cal_fp": result["cal_fp"],
        "test_fp": result["test_fp"],
        "mutated_test_threshold": result_mt["threshold"],
        "mutated_test_fp": result_mt["test_fp"],
        "mutated_cal_threshold": result_mc["threshold"],
    }
    return checks, metrics


def _simulate_clean_null(config, simulator, n_samples, seed):
    """Simulate small clean null cohort for verification smoke."""
    scenario = config["scenario_clean"]
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(scenario["K"]),
        tf=0.0,
        seed=int(seed),
        input_ng=float(scenario["input_ng"]),
        umi_mode=scenario["umi_mode"],
        tracking_mode=scenario["tracking_mode"],
        regime="clean",
        wbc_depth=int(scenario["wbc_depth"]),
    )


def _simulated_m1a_checks(config):
    """Verify helper integration with M1a on small simulated null cohorts."""
    seeds = config["params"]["seeds"]
    simulator = Simulator(
        config["pipeline"], config["priors"], seed=config["params"]["seed"]
    )
    cal_batch = _simulate_clean_null(
        config, simulator, SMOKE_N, seeds["verify_null_smoke_cal"]
    )
    test_batch = _simulate_clean_null(
        config, simulator, SMOKE_N, seeds["verify_null_smoke_test"]
    )
    caller = build_statistical_caller("M1a")
    cal_obs, test_obs = cal_batch["obs"], test_batch["obs"]
    result = evaluate_calibration_and_test(
        caller, cal_obs, test_obs,
        target_fpr=SMOKE_TARGET_FPR, validation_band=[0.0, 1.0],
        project_root=config["project_root"],
    )
    cal_scores = caller.score(cal_obs)
    test_scores = caller.score(test_obs)
    expected_threshold = canonical_fit_threshold(cal_scores, SMOKE_TARGET_FPR)
    expected_cal_fp = int(np.sum(cal_scores > expected_threshold))
    expected_test_fp = int(np.sum(test_scores > expected_threshold))
    sliced_test = {
        key: np.asarray(test_obs[key])[:100].copy() for key in OBS_KEYS
    }
    result_sliced = evaluate_calibration_and_test(
        caller, cal_obs, sliced_test,
        target_fpr=SMOKE_TARGET_FPR, validation_band=[0.0, 1.0],
        project_root=config["project_root"],
    )
    checks = {
        "m1a_threshold_matches_cal_only": bool(
            result["threshold"] == expected_threshold
        ),
        "m1a_cal_fp_and_fpr_match": bool(
            result["cal_fp"] == expected_cal_fp
            and abs(result["cal_fpr"] - expected_cal_fp / float(SMOKE_N)) <= 1e-12
            and result["calibration_leq_target"] is True
        ),
        "m1a_test_fp_and_fpr_match": bool(
            result["test_fp"] == expected_test_fp
            and abs(result["test_fpr"] - expected_test_fp / float(SMOKE_N)) <= 1e-12
        ),
        "m1a_predict_rule_consistent": bool(
            result["predict_equals_score_gt_threshold"] is True
        ),
        "m1a_threshold_invariant_to_test_cohort": bool(
            result_sliced["threshold"] == result["threshold"]
            and result_sliced["test_scores_used_for_threshold"] is False
        ),
        "m1a_obs_exact_five_keys": bool(
            sorted(cal_obs.keys()) == sorted(OBS_KEYS)
            and sorted(test_obs.keys()) == sorted(OBS_KEYS)
        ),
    }
    metrics = {
        "seeds": {
            "calibration": int(seeds["verify_null_smoke_cal"]),
            "test": int(seeds["verify_null_smoke_test"]),
        },
        "n_cal": result["n_cal"],
        "n_test": result["n_test"],
        "threshold": result["threshold"],
        "expected_threshold": expected_threshold,
        "cal_fp": result["cal_fp"],
        "test_fp": result["test_fp"],
        "cal_fpr": result["cal_fpr"],
        "test_fpr": result["test_fpr"],
    }
    return checks, metrics


def check_independent_calibration_helper(config=None):
    """Independently verify calibration helper on synthetic and M1a smoke."""
    if config is None:
        raise EvaluationError("config is required for calibration verification")
    synth_checks, synth_metrics = _synthetic_caller_checks()
    m1a_checks, m1a_metrics = _simulated_m1a_checks(config)
    checks = {
        **{"synthetic_" + k: v for k, v in synth_checks.items()},
        **{"smoke_" + k: v for k, v in m1a_checks.items()},
    }
    return {
        "name": "independent_calibration_helper",
        "passed": bool(all(checks.values())),
        "metrics": {
            "synthetic_caller": synth_metrics,
            "simulated_m1a_smoke": m1a_metrics,
            "checks": checks,
        },
    }


def check_api_symbols_and_docstrings(config=None):
    """Verify public API symbols exist and public callables carry docstrings."""
    import lib.evaluation as evaluation

    expected = (
        "EvaluationError", "OBS_KEYS", "LOD_STATUSES", "TF_STAR_STATUSES",
        "load_evaluation_config", "evaluate_calibration_and_test",
        "classify_lod_status", "probit_lod95",
        "attribute_false_negatives", "check_theoretical_zero",
        "compute_tf_star", "derive_evaluation_seeds",
    )
    missing = [name for name in expected if not hasattr(evaluation, name)]
    missing_docs = []
    callable_ok = True
    for name in expected:
        if not hasattr(evaluation, name):
            continue
        obj = getattr(evaluation, name)
        if inspect.isfunction(obj) or inspect.isclass(obj):
            if not callable(obj):
                callable_ok = False
            if not inspect.getdoc(obj):
                missing_docs.append(name)
        elif name.endswith("STATUSES") or name == "OBS_KEYS":
            if not isinstance(obj, (tuple, list)):
                callable_ok = False
    in_all = all(name in getattr(evaluation, "__all__", []) for name in expected)
    checks = {
        "all_symbols_present": bool(not missing),
        "all_in_all": bool(in_all),
        "public_callables_documented": bool(not missing_docs),
        "public_callables_available": bool(callable_ok),
        "evaluation_error_is_runtime_error": bool(
            issubclass(EvaluationError, RuntimeError)
        ),
        "status_sets_exact": bool(
            tuple(LOD_STATUSES)
            == ("ok", "boundary_gt_max", "boundary_lt_min", "not_estimable")
            and tuple(TF_STAR_STATUSES)
            == ("ok", "crossing_out_of_range", "insufficient_points")
        ),
    }
    metrics = {
        "expected_symbols": list(expected),
        "missing_symbols": missing,
        "missing_docstrings": missing_docs,
    }
    return {
        "name": "api_symbols_and_docstrings",
        "passed": bool(all(checks.values())),
        "metrics": {**metrics, "checks": checks},
    }
