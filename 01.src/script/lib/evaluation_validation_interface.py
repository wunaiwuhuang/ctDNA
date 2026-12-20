#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_interface.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of FPR helper five-key isolation,
#            calibration-only thresholding, invalid-input rejection and a
#            500-iteration Probit bootstrap timed fit using a synthetic
#            recording caller.
# Inputs   : Loaded evaluation config and synthetic in-memory observations.
# Outputs  : Check record with isolation/invalid/perf metrics and passed flag.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_interface import (
#                check_interface_isolation_and_performance,
#            )
# Notes    : Extra truth-like keys include a bomb object that raises if any
#            array/sequence protocol is touched, proving they are never read.
# ============================================================================

from __future__ import annotations

import time

import numpy as np

from lib.callers import CallerError
from lib.callers_common import (
    fit_threshold_from_scores as canonical_fit_threshold,
)
from lib.evaluation import (
    EvaluationError,
    OBS_KEYS,
    evaluate_calibration_and_test,
    probit_lod95,
)


class _Bomb:
    """Object that raises if any array/sequence protocol is touched."""

    def __array__(self, *args, **kwargs):
        """Raise when NumPy conversion of an extra key is attempted."""
        raise RuntimeError("extra truth-like obs key was accessed")

    def __len__(self):
        """Raise when length of an extra key is accessed."""
        raise RuntimeError("extra truth-like obs key was accessed")


class _RecordingCaller:
    """Synthetic caller recording every obs key set it receives."""

    def __init__(self):
        """Initialize key-call logs and counters."""
        self.obs_keys_seen = []
        self.score_calls = 0
        self.predict_calls = 0

    @staticmethod
    def _score_obs(obs):
        """Return deterministic finite scores from obs n/keep only."""
        n = np.asarray(obs["n"], dtype=np.float64)
        keep = np.asarray(obs["keep"], dtype=bool)
        if n.ndim != 2 or n.shape[1] < 2:
            raise CallerError("synthetic caller needs K >= 2")
        return 0.1 * n[:, 0] + 0.2 * n[:, 1] + 0.0 * keep.sum(axis=1)

    def score(self, obs):
        """Record passed keys and return synthetic scores."""
        self.obs_keys_seen.append(sorted(obs.keys()))
        self.score_calls += 1
        return self._score_obs(obs)

    def fit_threshold_from_scores(self, scores, target_fpr):
        """Apply canonical strict > threshold rule to calibration scores."""
        return canonical_fit_threshold(scores, target_fpr)

    def predict(self, obs, threshold):
        """Record passed keys and return int8 predictions score > threshold."""
        self.obs_keys_seen.append(sorted(obs.keys()))
        self.predict_calls += 1
        return (self._score_obs(obs) > float(threshold)).astype(np.int8)


class _RaisingCaller:
    """Caller whose score raises CallerError to test error wrapping."""

    def score(self, obs):
        """Raise CallerError to verify evaluation wraps it."""
        raise CallerError("synthetic caller failure")

    def fit_threshold_from_scores(self, scores, target_fpr):
        """Delegate to canonical threshold helper."""
        return canonical_fit_threshold(scores, target_fpr)

    def predict(self, obs, threshold):
        """Return all-zero predictions."""
        return np.zeros(np.asarray(obs["D"]).shape[0], dtype=np.int8)


def _synth_obs(n_values):
    """Build a valid five-key synthetic obs from 1D n values."""
    n0 = np.asarray(n_values, dtype=np.int64)
    n_matrix = np.column_stack([n0, n0 // 2])
    depth = n_matrix + 10
    n_samples, n_loci = depth.shape
    return {
        "D": depth,
        "n": n_matrix,
        "e_hat": np.full((n_samples, n_loci), 1e-4),
        "c": np.full((n_samples, n_loci), 0.5),
        "keep": np.ones((n_samples, n_loci), dtype=bool),
    }


def _expect_evaluation_error(function):
    """Return True iff calling function raises EvaluationError."""
    try:
        function()
    except EvaluationError:
        return True
    except Exception:
        return False
    return False


def _isolation_basic_checks(cal_obs, test_obs):
    """Run baseline synthetic evaluate call and check isolation/timing."""
    recorder = _RecordingCaller()
    result = evaluate_calibration_and_test(
        recorder, cal_obs, test_obs, target_fpr=0.1, validation_band=[0.0, 1.0]
    )
    expected_keys = sorted(OBS_KEYS)
    cal_scores = _RecordingCaller._score_obs(cal_obs)
    test_scores = _RecordingCaller._score_obs(test_obs)
    expected_threshold = canonical_fit_threshold(cal_scores, 0.1)
    expected_cal_fp = int(np.sum(cal_scores > expected_threshold))
    expected_test_fp = int(np.sum(test_scores > expected_threshold))
    checks = {
        "keywords_only_five_obs_keys": bool(
            recorder.obs_keys_seen
            and all(keys == expected_keys for keys in recorder.obs_keys_seen)
        ),
        "obs_calls_count_exact": bool(
            recorder.score_calls == 2 and recorder.predict_calls == 1
        ),
        "threshold_matches_canonical": bool(
            result["threshold"] == expected_threshold
        ),
        "cal_fp_matches_independent": bool(result["cal_fp"] == expected_cal_fp),
        "test_fp_matches_independent": bool(
            result["test_fp"] == expected_test_fp
        ),
        "predict_rule_consistent": bool(
            result["predict_equals_score_gt_threshold"]
        ),
        "threshold_source_calibration_only": bool(
            result["test_scores_used_for_threshold"] is False
            and result["threshold_source"] == "calibration_null_only"
        ),
        "calibration_leq_target": bool(result["calibration_leq_target"]),
    }
    return recorder, result, checks


def _isolation_extra_and_mutation_checks(cal_obs, test_obs, baseline):
    """Check extra-key isolation and test-mutation invariance of threshold."""
    expected_keys = sorted(OBS_KEYS)
    cal_extra = dict(cal_obs)
    test_extra = dict(test_obs)
    cal_extra["truth_bomb"] = _Bomb()
    test_extra["truth_bomb"] = _Bomb()
    recorder_extra = _RecordingCaller()
    result_extra = evaluate_calibration_and_test(
        recorder_extra, cal_extra, test_extra,
        target_fpr=0.1, validation_band=[0.0, 1.0],
    )
    mutated_test = _synth_obs(np.asarray(test_obs["n"])[:, 0] * 3)
    recorder_mt = _RecordingCaller()
    result_mt = evaluate_calibration_and_test(
        recorder_mt, cal_obs, mutated_test,
        target_fpr=0.1, validation_band=[0.0, 1.0],
    )
    mutated_cal = _synth_obs(np.asarray(cal_obs["n"])[:, 0] * 10 + 1)
    recorder_mc = _RecordingCaller()
    result_mc = evaluate_calibration_and_test(
        recorder_mc, mutated_cal, test_obs,
        target_fpr=0.1, validation_band=[0.0, 1.0],
    )
    checks = {
        "extra_truth_keys_ignored": bool(
            result_extra["threshold"] == baseline["threshold"]
            and result_extra["cal_fp"] == baseline["cal_fp"]
            and result_extra["test_fp"] == baseline["test_fp"]
            and all(k == expected_keys for k in recorder_extra.obs_keys_seen)
        ),
        "test_obs_does_not_change_threshold": bool(
            result_mt["threshold"] == baseline["threshold"]
            and result_mt["test_scores_used_for_threshold"] is False
        ),
        "cal_obs_changes_threshold": bool(
            result_mc["threshold"] != baseline["threshold"]
        ),
    }
    details = {
        "mutated_test_threshold_same": result_mt["threshold"],
        "mutated_test_test_fp": result_mt["test_fp"],
        "mutated_cal_threshold": result_mc["threshold"],
    }
    return checks, details


def _isolation_metrics():
    """Test five-key forwarding, extra-key isolation and calibration-only fit."""
    rng = np.random.default_rng(202604)
    cal_obs = _synth_obs(rng.integers(0, 30, size=120))
    test_obs = _synth_obs(rng.integers(0, 40, size=60))
    recorder, result, checks = _isolation_basic_checks(cal_obs, test_obs)
    extra_checks, details = _isolation_extra_and_mutation_checks(
        cal_obs, test_obs, result
    )
    checks.update(extra_checks)
    metrics = {
        "baseline_result": result,
        "recording_keys_seen": recorder.obs_keys_seen,
        **details,
        "checks": checks,
    }
    return metrics, bool(all(checks.values())), cal_obs, test_obs


def _evaluate_invalid_cases(cal_obs, test_obs):
    """Count EvaluationError rejections for invalid evaluate helper inputs."""
    recorder = _RecordingCaller()
    cases = {
        "cal_non_mapping": lambda: evaluate_calibration_and_test(
            recorder, [1, 2], test_obs, target_fpr=0.1, validation_band=[0.0, 1.0]
        ),
        "cal_missing_keep": lambda: evaluate_calibration_and_test(
            recorder, {k: v for k, v in cal_obs.items() if k != "keep"},
            test_obs, target_fpr=0.1, validation_band=[0.0, 1.0],
        ),
        "test_shape_mismatch": lambda: evaluate_calibration_and_test(
            recorder, cal_obs,
            {**test_obs, "n": np.asarray(test_obs["n"])[:, :1]},
            target_fpr=0.1, validation_band=[0.0, 1.0],
        ),
    }
    for label, value in (
        ("target_fpr_zero", 0.0), ("target_fpr_one", 1.0),
        ("target_fpr_bool", True), ("target_fpr_string", "0.01"),
    ):
        cases[label] = (
            lambda value=value: evaluate_calibration_and_test(
                recorder, cal_obs, test_obs,
                target_fpr=value, validation_band=[0.0, 1.0],
            )
        )
    for label, band in (
        ("band_reversed", [0.5, 0.1]), ("band_high_gt_one", [0.0, 1.2]),
        ("band_wrong_length", [0.1]),
    ):
        cases[label] = (
            lambda band=band: evaluate_calibration_and_test(
                recorder, cal_obs, test_obs, target_fpr=0.1, validation_band=band
            )
        )
    cases["caller_missing_predict"] = lambda: evaluate_calibration_and_test(
        type("NoPredict", (), {
            "score": lambda self, obs: np.zeros(120),
            "fit_threshold_from_scores": lambda self, s, f: 0.0,
        })(),
        cal_obs, test_obs, target_fpr=0.1, validation_band=[0.0, 1.0],
    )
    cases["caller_raises_caller_error"] = lambda: evaluate_calibration_and_test(
        _RaisingCaller(), cal_obs, test_obs,
        target_fpr=0.1, validation_band=[0.0, 1.0],
    )
    return {name: _expect_evaluation_error(fn) for name, fn in cases.items()}


def _probit_perf_metric(config):
    """Time one 500-iteration Probit bootstrap fit on smooth synthetic counts."""
    params = config["params"]
    tf = [10.0, 20.0, 40.0, 80.0, 160.0]
    counts = [40, 400, 1200, 1700, 1940]
    totals = [2000, 2000, 2000, 2000, 2000]
    iters = int(params["bootstrap_iters"])
    seed = int(params["seeds"]["probit_bootstrap"])
    start = time.perf_counter()
    result = probit_lod95(
        tf, counts, totals, bootstrap_iters=iters, seed=seed,
        project_root=config["project_root"],
    )
    elapsed = time.perf_counter() - start
    checks = {
        "status_ok": bool(result["lod95_status"] == "ok"),
        "bootstrap_total_matches": bool(
            result["bootstrap_success"] + result["bootstrap_failed"] == iters
        ),
        "bootstrap_has_success": bool(result["bootstrap_success"] > 0),
        "ci_finite_ordered": bool(
            result["lod95_ci_low_ppm"] is not None
            and result["lod95_ci_high_ppm"] is not None
            and result["lod95_ci_low_ppm"] <= result["lod95_ci_high_ppm"]
        ),
        "elapsed_finite_under_5s": bool(np.isfinite(elapsed) and elapsed < 5.0),
    }
    metrics = {
        "bootstrap_iters": iters,
        "elapsed_s": float(elapsed),
        "lod95_ppm": result["lod95_ppm"],
        "ci": [result["lod95_ci_low_ppm"], result["lod95_ci_high_ppm"]],
        "bootstrap_success": result["bootstrap_success"],
        "bootstrap_failed": result["bootstrap_failed"],
        "checks": checks,
    }
    return metrics, bool(all(checks.values()))


def check_interface_isolation_and_performance(config):
    """Run helper isolation, invalid-input and 500-bootstrap timing checks."""
    isolation, isolation_ok, cal_obs, test_obs = _isolation_metrics()
    invalid = _evaluate_invalid_cases(cal_obs, test_obs)
    perf, perf_ok = _probit_perf_metric(config)
    passed = bool(isolation_ok and all(invalid.values()) and perf_ok)
    metrics = {
        "isolation": isolation,
        "evaluate_invalid_rejections": invalid,
        "n_invalid_rejected": int(sum(1 for value in invalid.values() if value)),
        "n_invalid_total": int(len(invalid)),
        "probit_bootstrap_500": perf,
    }
    return {
        "name": "interface_isolation_invalid_inputs_and_performance",
        "passed": passed,
        "metrics": metrics,
    }
