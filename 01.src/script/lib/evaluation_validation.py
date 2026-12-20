#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate the 05.evaluation validation suite in canonical
#            check order, converting exceptions into passed=false records and
#            aggregating counts/all_passed.
# Inputs   : Loaded evaluation config from lib.evaluation_config.
# Outputs  : Suite dict with checks, counts, seeds and all_passed flag.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation import run_validation_suite
# Notes    : A failing check is recorded truthfully and never masked; the
#            stage script writes JSON then exits non-zero when any fail.
# ============================================================================

from __future__ import annotations

from lib.evaluation_validation_fn_mock import check_fn_mock_attribution
from lib.evaluation_validation_fn_sim import (
    check_fn_simulated_and_theoretical_zero,
)
from lib.evaluation_validation_fpr import (
    check_eight_models_calibration_and_test_fpr,
)
from lib.evaluation_validation_api import (
    check_api_exports_finite_outputs,
)
from lib.evaluation_validation_env import check_environment_config_and_seeds
from lib.evaluation_validation_interface import (
    check_interface_isolation_and_performance,
)
from lib.evaluation_validation_probit import (
    check_probit_boundaries_and_invalid_inputs,
)
from lib.evaluation_validation_probit_numeric import (
    check_probit_numeric_reference_and_bootstrap,
)
from lib.evaluation_validation_tf_star import check_tf_star_scenarios
from lib.simulator import Simulator

REQUIRED_CHECK_NAMES = (
    "environment_config_and_seed_protocol",
    "probit_numeric_reference_and_bootstrap",
    "probit_boundaries_and_invalid_inputs",
    "eight_models_calibration_and_test_fpr",
    "fn_attribution_mock_and_identities",
    "fn_attribution_simulated_and_theoretical_zero",
    "tf_star_scenarios",
    "interface_isolation_invalid_inputs_and_performance",
    "api_exports_finite_outputs_and_no_large_matrices",
)


def _error_text(exc):
    """Return compact type/message text for a failed check metrics field."""
    return "{}: {}".format(type(exc).__name__, exc)


def safe_run_check(name, function):
    """Run one check function, converting any exception into passed=false."""
    try:
        record = function()
    except Exception as exc:
        return {
            "name": name,
            "passed": False,
            "metrics": {"error": _error_text(exc)},
        }
    if not isinstance(record, dict) or record.get("name") != name:
        return {
            "name": name,
            "passed": False,
            "metrics": {"error": "check returned malformed record"},
        }
    return record


def _prepare_context(config):
    """Create simulator and mutable context shared across dependent checks."""
    simulator = Simulator(
        config["pipeline"],
        config["priors"],
        seed=config["params"]["seed"],
    )
    return {"config": config, "simulator": simulator, "fpr": None}


def _run_ordered_checks(config, ctx):
    """Run checks in canonical order, passing prior checks to final check."""
    checks = []
    checks.append(safe_run_check(
        "environment_config_and_seed_protocol",
        lambda: check_environment_config_and_seeds(config),
    ))
    checks.append(safe_run_check(
        "probit_numeric_reference_and_bootstrap",
        lambda: check_probit_numeric_reference_and_bootstrap(config),
    ))
    checks.append(safe_run_check(
        "probit_boundaries_and_invalid_inputs",
        lambda: check_probit_boundaries_and_invalid_inputs(config),
    ))
    checks.append(safe_run_check(
        "eight_models_calibration_and_test_fpr",
        lambda: check_eight_models_calibration_and_test_fpr(config, ctx),
    ))
    checks.append(safe_run_check(
        "fn_attribution_mock_and_identities",
        check_fn_mock_attribution,
    ))
    checks.append(safe_run_check(
        "fn_attribution_simulated_and_theoretical_zero",
        lambda: check_fn_simulated_and_theoretical_zero(config, ctx),
    ))
    checks.append(safe_run_check(
        "tf_star_scenarios",
        lambda: check_tf_star_scenarios(config),
    ))
    checks.append(safe_run_check(
        "interface_isolation_invalid_inputs_and_performance",
        lambda: check_interface_isolation_and_performance(config),
    ))
    checks.append(safe_run_check(
        "api_exports_finite_outputs_and_no_large_matrices",
        lambda: check_api_exports_finite_outputs(config, checks),
    ))
    return checks


def _finish_suite(checks, ctx):
    """Order checks canonically and aggregate summary counts and all_passed."""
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
        1 for item in ordered if item.get("passed") is True
    )
    return {
        "checks": ordered,
        "n_checks": len(ordered),
        "n_passed": int(passed),
        "n_failed": int(len(ordered) - passed),
        "check_names": list(REQUIRED_CHECK_NAMES),
        "all_passed": bool(passed == len(ordered) and len(ordered) > 0),
        "seeds": {
            key: int(value)
            for key, value in ctx["config"]["params"]["seeds"].items()
        } if ctx else {},
    }


def run_validation_suite(config):
    """Run all required 05.evaluation validation checks and return suite."""
    ctx = _prepare_context(config)
    checks = _run_ordered_checks(config, ctx)
    return _finish_suite(checks, ctx)
