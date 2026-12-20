#!/usr/bin/env python3
# ============================================================================
# File     : callers_verify_smoke.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent small-scale verification for 03.callers: simulate
#            n=200 K=8 null cohorts with fixed derived seeds, recalibrate
#            thresholds, verify predict rule, invalid inputs and isolation.
# Inputs   : Loaded callers config (paths/pipeline/priors/params).
# Outputs  : Independent smoke metrics dict with passed flag.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_verify_smoke import run_independent_smoke
# Notes    : Does not import validation-suite helper code; threshold rule is
#            re-implemented independently here.
# ============================================================================

from __future__ import annotations

import math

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
from lib.callers_common import validate_obs
from lib.simulator import Simulator

SMOKE_N = 200
SMOKE_K = 8


def _require_mapping(value, label):
    """Require a mapping value or raise CallerError."""
    if not isinstance(value, dict):
        raise CallerError("{} must be a mapping".format(label))
    return value


def _smoke_settings(config):
    """Read smoke simulation settings from pipeline without validation imports."""
    pipeline = config["pipeline"]
    core = _require_mapping(
        pipeline.get("experiments", {}).get("exp1", {}).get("core"),
        "experiments.exp1.core",
    )
    depths = pipeline.get("wbc_filter", {}).get("mechanistic_depths")
    if not isinstance(depths, list) or not depths:
        raise CallerError("pipeline lacks wbc_filter.mechanistic_depths")
    return {
        "K": SMOKE_K,
        "n": SMOKE_N,
        "input_ng": float(core["input_ng"]),
        "umi_mode": str(core["umi_mode"]),
        "wbc_depth": int(depths[0]),
        "tracking_mode": "tumor_informed",
        "regime": "clean",
    }


def _independent_threshold(scores, target_fpr):
    """Independently reimplement the documented sorted-rank threshold rule."""
    values = np.asarray(scores, dtype=np.float64)
    total = int(values.shape[0])
    k = int(math.floor(float(target_fpr) * total))
    if k <= 0:
        return float(np.max(values))
    if k >= total:
        raise CallerError("smoke target_fpr yields k >= N")
    ordered = np.sort(values, kind="mergesort")
    return float(ordered[total - k - 1])


def _smoke_one_model(caller, cal_obs, test_obs, target_fpr):
    """Check calibration, threshold rule and predict for one smoke caller."""
    cal_scores = caller.score(cal_obs)
    test_scores = caller.score(test_obs)
    threshold_api = caller.fit_threshold(cal_obs, target_fpr)
    threshold_scores = caller.fit_threshold_from_scores(cal_scores, target_fpr)
    expected_threshold = _independent_threshold(cal_scores, target_fpr)
    predictions = caller.predict(test_obs, threshold_api)
    expected_pred = (test_scores > threshold_api).astype(np.int64)
    cal_exceed = int(np.count_nonzero(cal_scores > threshold_api))
    n_cal = int(cal_scores.shape[0])
    return {
        "threshold": float(threshold_api),
        "threshold_is_float": isinstance(threshold_api, float),
        "threshold_finite": bool(math.isfinite(threshold_api)),
        "threshold_api_equals_from_scores": bool(
            threshold_api == threshold_scores
        ),
        "threshold_equals_independent_rule": bool(
            threshold_api == expected_threshold
        ),
        "calibration_fpr": float(cal_exceed / float(n_cal)),
        "calibration_fpr_le_target": bool(
            cal_exceed / float(n_cal) <= target_fpr + 1e-12
        ),
        "score_shapes": [list(cal_scores.shape), list(test_scores.shape)],
        "scores_finite": bool(
            np.all(np.isfinite(cal_scores)) and np.all(np.isfinite(test_scores))
        ),
        "predict_shape": list(predictions.shape),
        "predict_matches_score_gt": bool(
            np.array_equal(predictions.astype(np.int64), expected_pred)
        ),
        "predict_values_01": bool(
            set(np.unique(predictions).astype(int).tolist()).issubset({0, 1})
        ),
    }


def _smoke_invalid_inputs(cal_obs):
    """Independently verify invalid inputs raise CallerError."""
    valid = {
        key: np.asarray(cal_obs[key])[:4].copy()
        for key in ("D", "n", "e_hat", "c", "keep")
    }

    def _raises(fn):
        try:
            fn()
        except CallerError:
            return True
        return False

    missing = dict(valid)
    del missing["keep"]
    neg = dict(valid)
    neg["D"] = valid["D"].copy()
    neg["D"][0, 0] = -1
    nan_e = dict(valid)
    nan_e["e_hat"] = valid["e_hat"].copy()
    nan_e["e_hat"][0, 0] = np.nan
    checks = {
        "missing_keep": _raises(lambda: M1aCaller().score(missing)),
        "negative_D": _raises(lambda: M3aCaller().score(neg)),
        "e_hat_nan": _raises(lambda: M3bCaller().score(nan_e)),
        "invalid_target_fpr_zero": _raises(
            lambda: M2Caller().fit_threshold(valid, 0.0)
        ),
        "invalid_threshold_nan": _raises(
            lambda: M1bCaller().predict(valid, float("nan"))
        ),
        "invalid_kappa_zero": _raises(lambda: M3bCaller(kappa=0.0)),
        "invalid_trim_top_n": _raises(lambda: M3cCaller(trim_top_n=0)),
    }
    return {"checks": checks, "all_rejected": all(checks.values())}


def _smoke_isolation(models, test_obs, truth):
    """Verify five-key obs isolation and extra-key invariance."""
    keys = sorted(test_obs.keys())
    overlap = sorted(set(test_obs.keys()) & set(truth.keys()))
    base = {
        key: np.asarray(test_obs[key]).copy()
        for key in ("D", "n", "e_hat", "c", "keep")
    }
    extra = {key: value.copy() for key, value in base.items()}
    extra["e_true"] = np.full_like(base["e_hat"], 0.03)
    extra["M_tumor"] = np.ones_like(base["n"])
    extra["truth_shadow"] = np.full(base["n"].shape, 7)
    scores_base = {mid: models[mid].score(base) for mid in STATISTICAL_MODEL_IDS}
    scores_extra = {mid: models[mid].score(extra) for mid in STATISTICAL_MODEL_IDS}
    diffs = {
        mid: float(np.max(np.abs(scores_base[mid] - scores_extra[mid])))
        for mid in STATISTICAL_MODEL_IDS
    }
    return {
        "obs_keys": keys,
        "obs_keys_exact_five": keys == ["D", "c", "e_hat", "keep", "n"],
        "truth_overlap": overlap,
        "truth_overlap_empty": len(overlap) == 0,
        "extra_key_max_abs_diff": diffs,
        "extra_key_scores_identical": bool(
            all(val == 0.0 for val in diffs.values())
        ),
    }


def _smoke_threshold_rule():
    """Independently spot-check cut, k=0 and conservative tie behavior."""
    scores = np.arange(10, dtype=np.float64)
    cut = _independent_threshold(scores, 0.2)
    k_zero = _independent_threshold(scores, 0.01)
    ties = np.array([0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.0])
    tie_cut = _independent_threshold(ties, 0.2)
    zero_equal = np.zeros(10, dtype=np.float64)
    equal_cut = _independent_threshold(zero_equal, 0.2)
    return {
        "cut_case": bool(
            cut == 7.0 and int(np.count_nonzero(scores > cut)) == 2
        ),
        "k_zero_case": bool(
            k_zero == 9.0 and int(np.count_nonzero(scores > k_zero)) == 0
        ),
        "tie_case": bool(
            tie_cut == 1.0 and int(np.count_nonzero(ties > tie_cut)) == 1
        ),
        "all_equal_case": bool(
            equal_cut == 0.0
            and int(np.count_nonzero(zero_equal > equal_cut)) == 0
        ),
    }


def run_independent_smoke(config):
    """Run independent n=200 K=8 recalibration, predict and parity checks."""
    params = config["params"]
    pipeline = config["pipeline"]
    setting = _smoke_settings(config)
    base_seed = int(params["seed"])
    seeds = {"calibration": base_seed + 3010, "test": base_seed + 3011}
    simulator = Simulator(pipeline, config["priors"], seed=base_seed)
    cal_result = simulator.simulate(
        n_samples=setting["n"], K=setting["K"], tf=0.0,
        seed=seeds["calibration"], input_ng=setting["input_ng"],
        umi_mode=setting["umi_mode"], tracking_mode=setting["tracking_mode"],
        regime=setting["regime"], wbc_depth=setting["wbc_depth"],
    )
    test_result = simulator.simulate(
        n_samples=setting["n"], K=setting["K"], tf=0.0,
        seed=seeds["test"], input_ng=setting["input_ng"],
        umi_mode=setting["umi_mode"], tracking_mode=setting["tracking_mode"],
        regime=setting["regime"], wbc_depth=setting["wbc_depth"],
    )
    cal_obs, test_obs = cal_result["obs"], test_result["obs"]
    truth = test_result["truth"]
    models = {
        mid: build_statistical_caller(mid) for mid in STATISTICAL_MODEL_IDS
    }
    target_fpr = float(params["target_fpr"])
    model_metrics = {
        mid: _smoke_one_model(models[mid], cal_obs, test_obs, target_fpr)
        for mid in STATISTICAL_MODEL_IDS
    }
    invalid = _smoke_invalid_inputs(cal_obs)
    isolation = _smoke_isolation(models, test_obs, truth)
    threshold_rule = _smoke_threshold_rule()
    obs_valid = True
    try:
        validate_obs(cal_obs)
        validate_obs(test_obs)
    except CallerError:
        obs_valid = False
    model_ok = all(
        item["threshold_is_float"]
        and item["threshold_finite"]
        and item["threshold_api_equals_from_scores"]
        and item["threshold_equals_independent_rule"]
        and item["calibration_fpr_le_target"]
        and item["scores_finite"]
        and item["score_shapes"] == [[SMOKE_N], [SMOKE_N]]
        and item["predict_shape"] == [SMOKE_N]
        and item["predict_matches_score_gt"]
        and item["predict_values_01"]
        for item in model_metrics.values()
    )
    passed = bool(
        model_ok
        and invalid["all_rejected"]
        and isolation["obs_keys_exact_five"]
        and isolation["truth_overlap_empty"]
        and isolation["extra_key_scores_identical"]
        and all(threshold_rule.values())
        and obs_valid
    )
    return {
        "passed": passed,
        "smoke_settings": {
            "n": SMOKE_N,
            "K": SMOKE_K,
            "seeds": seeds,
            "input_ng": setting["input_ng"],
            "umi_mode": setting["umi_mode"],
            "tracking_mode": setting["tracking_mode"],
            "regime": setting["regime"],
            "wbc_depth": setting["wbc_depth"],
        },
        "models": model_metrics,
        "invalid_inputs": invalid,
        "isolation": isolation,
        "threshold_rule_checks": threshold_rule,
        "obs_valid": obs_valid,
    }
