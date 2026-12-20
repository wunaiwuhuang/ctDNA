#!/usr/bin/env python3
# ============================================================================
# File     : ml_verification.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate independent 04 features_ml verification checks and
#            build the verification JSON payload.
# Inputs   : feature/ml config, parsed validation JSON and loaded metadata.
# Outputs  : Verification suite dict and strict-JSON verification payload.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_verification import run_verification
# Notes    : Verification logic is independent of training/validation
#            generators and never modifies validation outputs.
# ============================================================================

from __future__ import annotations

import os

from lib.ml_models import environment_versions, load_model_metadata
from lib.ml_verification_checks import (
    check_seed_and_training_record_consistency,
    check_validation_schema_and_config,
)
from lib.ml_verification_model import check_model_loading_and_reload
from lib.ml_verification_smoke import (
    check_independent_features_permutation_and_isolation,
)
from lib.ml_verification_threshold import (
    check_independent_threshold_rule_and_small_recalibration,
)
from lib.simulator_common import (
    iso_utc_now,
    md5_file,
    relative_posix,
    to_builtin,
)

REQUIRED_VERIFICATION_CHECKS = (
    "validation_schema_and_config",
    "seed_and_training_record_consistency",
    "model_loading_and_reload_consistency",
    "independent_features_permutation_and_isolation",
    "independent_threshold_rule_and_small_recalibration",
)


def _safe_check(name, function):
    """Run one verification check and convert exceptions to failed records."""
    try:
        return function()
    except Exception as exc:
        return {
            "name": name,
            "passed": False,
            "metrics": {
                "error": "{}: {}".format(type(exc).__name__, exc)
            },
        }


def run_verification(config, validation, metadata):
    """Run all independent verification checks and return suite dict."""
    checks = [
        _safe_check(
            "validation_schema_and_config",
            lambda: check_validation_schema_and_config(
                config, validation, metadata
            ),
        ),
        _safe_check(
            "seed_and_training_record_consistency",
            lambda: check_seed_and_training_record_consistency(
                config, validation, metadata
            ),
        ),
        _safe_check(
            "model_loading_and_reload_consistency",
            lambda: check_model_loading_and_reload(config, metadata),
        ),
        _safe_check(
            "independent_features_permutation_and_isolation",
            lambda: check_independent_features_permutation_and_isolation(
                config, metadata
            ),
        ),
        _safe_check(
            "independent_threshold_rule_and_small_recalibration",
            lambda: check_independent_threshold_rule_and_small_recalibration(
                config, metadata
            ),
        ),
    ]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    return {
        "checks": checks,
        "n_checks": len(checks),
        "n_passed": int(n_passed),
        "n_failed": int(len(checks) - n_passed),
        "all_passed": bool(
            len(checks) == len(REQUIRED_VERIFICATION_CHECKS)
            and n_passed == len(checks)
        ),
    }


def build_verification_payload(config, validation_path, validation, suite):
    """Build features_ml_verification.json payload with md5/bytes and checks."""
    validated_at = iso_utc_now()
    project_root = config["project_root"]
    checks = suite["checks"]
    check_names = [item["name"] for item in checks]
    metadata = load_model_metadata(project_root)
    metadata_path = os.path.join(
        config["stage04_abs"], "model_metadata.json"
    )
    payload = {
        "schema_version": "1.0",
        "validated_at": validated_at,
        "validation_file": relative_posix(validation_path, project_root),
        "validation_md5": md5_file(validation_path),
        "validation_bytes": int(os.path.getsize(validation_path)),
        "validation_generated_at": validation.get("generated_at"),
        "validation_seed": validation.get("seed"),
        "validator_environment": environment_versions(),
        "validation_artifacts": validation.get("artifacts", {}),
        "model_metadata": {
            "file": os.path.basename(metadata_path),
            "rel_path": relative_posix(metadata_path, project_root),
            "md5": md5_file(metadata_path),
            "bytes": int(os.path.getsize(metadata_path)),
        },
        "metadata_schema_version": metadata.get("schema_version"),
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": sum(1 for item in checks if item.get("passed") is True),
            "n_failed": len(checks)
            - sum(1 for item in checks if item.get("passed") is True),
            "check_names": check_names,
            "required_check_names": list(REQUIRED_VERIFICATION_CHECKS),
        },
        "all_passed": bool(suite["all_passed"]),
    }
    return to_builtin(payload)
