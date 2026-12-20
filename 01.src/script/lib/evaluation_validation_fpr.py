#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_fpr.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of the independent calibration/test FPR
#            helper across all 8 benchmark models in the clean Exp1 scenario,
#            reusing 03.callers clean null seed offsets (base+3001/3002) so
#            the six statistical-model FPRs must reproduce 03 exactly.
# Inputs   : Loaded evaluation config, simulator, callers and ML callers.
# Outputs  : Check record with per-model thresholds/FPRs/band flags/timings.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_fpr import (
#                check_eight_models_calibration_and_test_fpr,
#            )
# Notes    : Thresholds are fitted only on calibration null obs. Any model
#            outside the FPR band yields passed=false and is reported as-is;
#            seeds are fixed before running and never tuned after results.
# ============================================================================

from __future__ import annotations

import time

import numpy as np

from lib.callers import MODEL_IDS, build_statistical_caller
from lib.evaluation import EvaluationError, evaluate_calibration_and_test
from lib.ml import load_trained_m4_callers

MODEL_IDS_ORDER = tuple(MODEL_IDS)


def _simulate_clean_null(simulator, scenario, n_samples, seed):
    """Simulate an independent clean-scenario null (tf=0) cohort."""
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


def _build_all_callers(config):
    """Instantiate six statistical callers and clean-kappa M4a/M4b callers."""
    callers = {
        model_id: build_statistical_caller(model_id)
        for model_id in MODEL_IDS_ORDER[:6]
    }
    ml_callers = load_trained_m4_callers(
        project_root=config["project_root"],
        pipeline=config["pipeline"],
        kappa=config["scenario_clean"]["kappa"],
        target_fpr=config["params"]["target_fpr"],
    )
    for model_id in ("M4a", "M4b"):
        if model_id not in ml_callers:
            raise EvaluationError(
                "load_trained_m4_callers missing {}".format(model_id)
            )
        callers[model_id] = ml_callers[model_id]
    if tuple(callers.keys()) != MODEL_IDS_ORDER:
        raise EvaluationError("caller registry does not match MODEL_IDS")
    return callers


def _model_record(result, elapsed_s):
    """Select per-model FPR/interface metrics and compute model pass flag."""
    checks = {
        "calibration_leq_target": bool(result["calibration_leq_target"]),
        "predict_equals_score_gt_threshold": bool(
            result["predict_equals_score_gt_threshold"]
        ),
        "test_scores_used_for_threshold_false": bool(
            result["test_scores_used_for_threshold"] is False
        ),
        "threshold_recomputed_from_cal_scores": bool(
            result["threshold_recomputed_from_cal_scores"]
        ),
        "threshold_source_calibration_null_only": bool(
            result["threshold_source"] == "calibration_null_only"
        ),
    }
    record = {
        "threshold": result["threshold"],
        "cal_fp": result["cal_fp"],
        "cal_fpr": result["cal_fpr"],
        "test_fp": result["test_fp"],
        "test_fpr": result["test_fpr"],
        "test_in_band": bool(result["test_in_band"]),
        "calibration_leq_target": bool(result["calibration_leq_target"]),
        "predict_equals_score_gt_threshold": bool(
            result["predict_equals_score_gt_threshold"]
        ),
        "test_scores_used_for_threshold": bool(
            result["test_scores_used_for_threshold"]
        ),
        "threshold_recomputed_from_cal_scores": bool(
            result["threshold_recomputed_from_cal_scores"]
        ),
        "threshold_source": result["threshold_source"],
        "threshold_rule": result["threshold_rule"],
        "elapsed_s": float(elapsed_s),
        "checks": checks,
    }
    return record, bool(all(checks.values()))


def _evaluate_fpr_models(config, cal_obs, test_obs, callers):
    """Run evaluate_calibration_and_test for all 8 models and collect records."""
    params = config["params"]
    models = {}
    thresholds = {}
    interface_ok = {}
    for model_id in MODEL_IDS_ORDER:
        start = time.perf_counter()
        result = evaluate_calibration_and_test(
            callers[model_id], cal_obs, test_obs,
            target_fpr=params["target_fpr"],
            validation_band=params["fpr_validation_band"],
            project_root=config["project_root"],
        )
        elapsed = time.perf_counter() - start
        record, ok = _model_record(result, elapsed)
        if result["n_cal"] != int(params["n_calibration_null"]):
            ok = False
            record["checks"]["n_cal_matches"] = False
        if result["n_test"] != int(params["n_test_null"]):
            ok = False
            record["checks"]["n_test_matches"] = False
        models[model_id] = record
        thresholds[model_id] = float(result["threshold"])
        interface_ok[model_id] = bool(ok)
        print(
            "{}: threshold={:.12g} cal_fpr={:.6f} ({}/{}) "
            "test_fpr={:.6f} ({}/{}) in_band={} elapsed_s={:.4f}".format(
                model_id, record["threshold"], record["cal_fpr"],
                record["cal_fp"], params["n_calibration_null"],
                record["test_fpr"], record["test_fp"],
                params["n_test_null"], record["test_in_band"],
                record["elapsed_s"],
            )
        )
    return models, thresholds, interface_ok


def check_eight_models_calibration_and_test_fpr(config, ctx):
    """Evaluate all 8 models on independent clean calibration/test nulls.

    Seeds reuse the pre-registered 03.callers clean null offsets
    (project.seed+3001 calibration, +3002 test) so the six statistical models
    replicate 03 exactly; M4a/M4b use clean kappa=None and the same cohorts.
    The check passes only if all models satisfy calibration<=target, strict
    rule consistency, calibration-only thresholding and test FPR within band.
    """
    params = config["params"]
    scenario = config["scenario_clean"]
    base = int(params["seed"])
    cal_seed = base + 3001
    test_seed = base + 3002
    simulator = ctx["simulator"]
    cal_result = _simulate_clean_null(
        simulator, scenario, params["n_calibration_null"], cal_seed
    )
    test_result = _simulate_clean_null(
        simulator, scenario, params["n_test_null"], test_seed
    )
    cal_obs, test_obs = cal_result["obs"], test_result["obs"]
    callers = _build_all_callers(config)
    models, thresholds, interface_ok = _evaluate_fpr_models(
        config, cal_obs, test_obs, callers
    )
    in_band = {
        model_id: bool(models[model_id]["test_in_band"])
        for model_id in MODEL_IDS_ORDER
    }
    n_in_band = int(sum(1 for value in in_band.values() if value))
    all_interface_ok = bool(all(interface_ok.values()))
    all_in_band = bool(n_in_band == len(MODEL_IDS_ORDER))
    ctx["fpr"] = {
        "cal_obs": cal_obs,
        "test_obs": test_obs,
        "thresholds": thresholds,
        "models": models,
        "cal_seed": cal_seed,
        "test_seed": test_seed,
    }
    truth_zero = bool(
        float(np.max(cal_result["truth"]["tf"])) == 0.0
        and float(np.max(test_result["truth"]["tf"])) == 0.0
    )
    checks = {
        "all_models_interface_and_calibration_rules": all_interface_ok,
        "all_eight_models_test_fpr_in_band": all_in_band,
        "seeds_distinct": bool(cal_seed != test_seed),
        "clean_scenario_tf_zero": truth_zero,
    }
    metrics = {
        "scenario": scenario,
        "target_fpr": params["target_fpr"],
        "validation_band": params["fpr_validation_band"],
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "seeds": {
            "calibration": cal_seed,
            "test": test_seed,
            "source": "reuse 03.callers clean null offsets base+3001/base+3002",
        },
        "models": models,
        "thresholds": thresholds,
        "models_in_band": in_band,
        "n_models_in_band": n_in_band,
        "n_models_total": len(MODEL_IDS_ORDER),
        "all_in_band": all_in_band,
        "obs_keys": sorted(cal_obs.keys()),
        "checks": checks,
    }
    return {
        "name": "eight_models_calibration_and_test_fpr",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
