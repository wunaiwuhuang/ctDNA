#!/usr/bin/env python3
# ============================================================================
# File     : callers_validation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate the 03.callers validation suite: derive seeds,
#            simulate calibration/test nulls, run all required checks and
#            aggregate pass/fail summary.
# Inputs   : Loaded callers config (paths/pipeline/priors/stage dirs/params).
# Outputs  : Suite dict with checks list, counts, seeds and all_passed flag.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_validation import run_validation_suite
# Notes    : A failing check is recorded with passed=false and never faked;
#            the validation script writes JSON then exits non-zero.
# ============================================================================

from __future__ import annotations

from lib.callers import STATISTICAL_MODEL_IDS, build_statistical_caller
from lib.callers_validation_cases import (
    check_m1a_m1b_behavior,
    check_m3c_extreme,
    check_mask_and_isolation,
    check_zero_and_boundary_cases,
)
from lib.callers_validation_invalid import check_invalid_inputs
from lib.callers_validation_ml import check_ml_caller_adapter
from lib.callers_validation_models import (
    check_obs_and_seeds,
    derive_scenario_seeds,
    evaluate_all_models,
    make_fpr_band_check,
    make_interface_check,
    make_protocol_check,
    simulate_null,
)
from lib.callers_validation_rules import (
    make_m3b_kappa_check,
    make_threshold_rule_check,
)
from lib.simulator import Simulator

REQUIRED_CHECK_NAMES = (
    "observation_layer_and_seeds",
    "six_models_calibration_and_fpr_band",
    "threshold_calibration_protocol",
    "threshold_rule_contract",
    "interface_and_predict_consistency",
    "m3b_kappa_and_binomial_mode",
    "m3c_single_locus_chip_outlier",
    "m1a_m1b_behavior",
    "zero_and_boundary_cases",
    "keep_mask_and_isolation",
    "invalid_input_errors",
    "ml_caller_adapter",
)


def _error_text(exc):
    """Return a compact type/message string for failed-check metrics."""
    return "{}: {}".format(type(exc).__name__, exc)


def _failed_check(name, exc):
    """Build a failed check record carrying the exception description."""
    return {
        "name": name,
        "passed": False,
        "metrics": {"error": _error_text(exc)},
    }


def safe_run_check(name, function):
    """Run a check function, converting any exception into passed=false."""
    try:
        record = function()
    except Exception as exc:
        return _failed_check(name, exc)
    if not isinstance(record, dict) or record.get("name") != name:
        return {
            "name": name,
            "passed": False,
            "metrics": {"error": "check returned malformed record"},
        }
    return record


def _prepare_context(config):
    """Simulate calibration/test null cohorts and instantiate six callers."""
    params = config["params"]
    pipeline = config["pipeline"]
    seeds = derive_scenario_seeds(params["seed"])
    simulator = Simulator(pipeline, config["priors"], seed=params["seed"])
    cal_result = simulate_null(
        simulator, pipeline, params["n_calibration_null"], seeds["calibration"]
    )
    test_result = simulate_null(
        simulator, pipeline, params["n_test_null"], seeds["test"]
    )
    models = {
        model_id: build_statistical_caller(model_id)
        for model_id in STATISTICAL_MODEL_IDS
    }
    return {
        "simulator": simulator,
        "seeds": seeds,
        "cal_result": cal_result,
        "test_result": test_result,
        "models": models,
    }


def _model_checks(ctx, params):
    """Evaluate models and build the three dependent model checks."""
    cal_obs = ctx["cal_result"]["obs"]
    test_obs = ctx["test_result"]["obs"]
    checks = []
    try:
        model_metrics = evaluate_all_models(
            ctx["models"], cal_obs, test_obs, params
        )
    except Exception as exc:
        for name in (
            "six_models_calibration_and_fpr_band",
            "threshold_calibration_protocol",
            "interface_and_predict_consistency",
        ):
            checks.append(_failed_check(name, exc))
        return checks
    ctx["model_metrics"] = model_metrics
    checks.append(safe_run_check(
        "six_models_calibration_and_fpr_band",
        lambda: make_fpr_band_check(model_metrics, params),
    ))
    checks.append(safe_run_check(
        "threshold_calibration_protocol",
        lambda: make_protocol_check(model_metrics, params, ctx["seeds"]),
    ))
    checks.append(safe_run_check(
        "interface_and_predict_consistency",
        lambda: make_interface_check(
            ctx["models"], cal_obs, model_metrics, params["target_fpr"]
        ),
    ))
    return checks


def _assemble_checks(config, ctx):
    """Run all validation checks in canonical REQUIRED_CHECK_NAMES order."""
    params = config["params"]
    cal_obs = ctx["cal_result"]["obs"]
    models = ctx["models"]
    checks = [
        safe_run_check(
            "observation_layer_and_seeds",
            lambda: check_obs_and_seeds(
                ctx["cal_result"], ctx["test_result"], params, ctx["seeds"]
            ),
        )
    ]
    checks.extend(_model_checks(ctx, params))
    checks.append(safe_run_check(
        "threshold_rule_contract", lambda: make_threshold_rule_check()
    ))
    checks.append(safe_run_check(
        "m3b_kappa_and_binomial_mode",
        lambda: make_m3b_kappa_check(
            config, ctx["simulator"], ctx["seeds"], cal_obs
        ),
    ))
    checks.append(safe_run_check(
        "m3c_single_locus_chip_outlier",
        lambda: check_m3c_extreme(models),
    ))
    checks.append(safe_run_check(
        "m1a_m1b_behavior", lambda: check_m1a_m1b_behavior(models)
    ))
    checks.append(safe_run_check(
        "zero_and_boundary_cases",
        lambda: check_zero_and_boundary_cases(models),
    ))
    checks.append(safe_run_check(
        "keep_mask_and_isolation",
        lambda: check_mask_and_isolation(models, cal_obs),
    ))
    checks.append(safe_run_check(
        "invalid_input_errors", lambda: check_invalid_inputs(models)
    ))
    checks.append(safe_run_check(
        "ml_caller_adapter",
        lambda: check_ml_caller_adapter(config, cal_obs),
    ))
    return checks


def _finish_suite(checks, ctx, params):
    """Order checks canonically and aggregate counts and all_passed."""
    by_name = {item["name"]: item for item in checks if isinstance(item, dict)}
    ordered = []
    for name in REQUIRED_CHECK_NAMES:
        if name in by_name:
            ordered.append(by_name[name])
        else:
            ordered.append({
                "name": name,
                "passed": False,
                "metrics": {"error": "check did not run"},
            })
    passed = sum(
        1 for item in by_name.values()
        if item["name"] in REQUIRED_CHECK_NAMES and item.get("passed") is True
    )
    return {
        "checks": ordered,
        "n_checks": len(ordered),
        "n_passed": int(passed),
        "n_failed": int(len(ordered) - passed),
        "check_names": list(REQUIRED_CHECK_NAMES),
        "all_passed": bool(passed == len(ordered) and len(ordered) > 0),
        "seeds": dict(ctx.get("seeds", {})) if ctx else {},
        "model_metrics_present": bool(ctx and "model_metrics" in ctx),
    }


def run_validation_suite(config):
    """Run full validation suite and return checks summary and seed info."""
    params = config["params"]
    try:
        ctx = _prepare_context(config)
    except Exception as exc:
        failed = [
            _failed_check(name, exc) for name in REQUIRED_CHECK_NAMES
        ]
        summary = _finish_suite(failed, {"seeds": {}}, params)
        summary["setup_error"] = _error_text(exc)
        return summary
    checks = _assemble_checks(config, ctx)
    return _finish_suite(checks, ctx, params)
