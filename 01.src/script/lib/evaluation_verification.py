#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate independent verification of 05.evaluation: validation
#            artifact schema/config/required checks, metric evidence and
#            03.callers replay, independent Probit/FN/TF*/helper recomputation,
#            API export availability; build verification payload.
# Inputs   : Loaded evaluation config, parsed validation JSON and its path.
# Outputs  : Verification checks list and JSON-safe payload dict.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification import run_verification
# Notes    : Independent checks do not reuse validation generator logic; any
#            failing check is recorded passed=false and triggers non-zero exit.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError
from lib.evaluation_validation_report import environment_info
from lib.evaluation_verification_checks import (
    check_validation_schema_config_and_required,
)
from lib.evaluation_verification_evidence import (
    check_validation_metric_evidence,
)
from lib.evaluation_verification_fn_tf import (
    check_independent_fn_mock_and_identities,
    check_independent_tf_star,
)
from lib.evaluation_verification_helper import (
    check_api_symbols_and_docstrings,
    check_independent_calibration_helper,
)
from lib.evaluation_verification_probit import (
    check_independent_probit_reference_and_boundaries,
)
from lib.simulator_common import (
    find_nonfinite,
    iso_utc_now,
    md5_file,
    relative_posix,
    to_builtin,
)

REQUIRED_VERIFICATION_CHECK_NAMES = (
    "validation_schema_config_and_required_checks",
    "validation_metric_evidence_consistency",
    "independent_probit_reference_and_boundaries",
    "independent_fn_mock_and_identities",
    "independent_tf_star",
    "independent_calibration_helper",
    "api_symbols_and_docstrings",
)


def safe_run_check(name, function):
    """Run one verification check, converting exceptions to passed=false."""
    try:
        record = function()
    except Exception as exc:
        return {
            "name": name,
            "passed": False,
            "metrics": {
                "error": "{}: {}".format(type(exc).__name__, exc)
            },
        }
    if not isinstance(record, dict) or record.get("name") != name:
        return {
            "name": name,
            "passed": False,
            "metrics": {"error": "check returned malformed record"},
        }
    return record


def run_verification(config, validation, validation_path):
    """Run all independent verification checks in canonical order."""
    checks = [
        safe_run_check(
            "validation_schema_config_and_required_checks",
            lambda: check_validation_schema_config_and_required(
                config, validation, validation_path
            ),
        ),
        safe_run_check(
            "validation_metric_evidence_consistency",
            lambda: check_validation_metric_evidence(config, validation),
        ),
        safe_run_check(
            "independent_probit_reference_and_boundaries",
            lambda: check_independent_probit_reference_and_boundaries(
                config, validation
            ),
        ),
        safe_run_check(
            "independent_fn_mock_and_identities",
            lambda: check_independent_fn_mock_and_identities(config),
        ),
        safe_run_check(
            "independent_tf_star",
            lambda: check_independent_tf_star(config),
        ),
        safe_run_check(
            "independent_calibration_helper",
            lambda: check_independent_calibration_helper(config),
        ),
        safe_run_check(
            "api_symbols_and_docstrings",
            lambda: check_api_symbols_and_docstrings(config),
        ),
    ]
    return list(checks)


def build_verification_payload(
    config, validation, validation_path, checks
):
    """Assemble evaluation_verification.json payload with validation digest."""
    converted = to_builtin(checks)
    bad = find_nonfinite(converted)
    if bad:
        raise EvaluationError(
            "non-finite values in verification checks: {}".format(
                ", ".join(bad[:5])
            )
        )
    names = [item.get("name") for item in converted]
    n_passed = sum(1 for item in converted if item.get("passed") is True)
    payload = {
        "schema_version": "1.0",
        "validated_at": iso_utc_now(),
        "validation_file": relative_posix(
            validation_path, config["project_root"]
        ),
        "validation_md5": md5_file(validation_path),
        "validation_bytes": int(os.path.getsize(validation_path)),
        "validation_generated_at": validation.get("generated_at"),
        "validation_seed": validation.get("seed"),
        "validator_environment": environment_info(),
        "checks": converted,
        "summary": {
            "n_checks": len(converted),
            "n_passed": int(n_passed),
            "n_failed": int(len(converted) - n_passed),
            "check_names": names,
        },
        "all_passed": bool(
            len(converted) > 0 and n_passed == len(converted)
        ),
    }
    return to_builtin(payload)
