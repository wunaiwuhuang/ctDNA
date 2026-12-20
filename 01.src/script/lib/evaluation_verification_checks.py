#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_verification_checks.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Verification checks on evaluation_validation.json schema, config
#            and upstream artifact digests, validation spec/params/seeds and
#            required-check completion/passed flags.
# Inputs   : Loaded evaluation config, parsed validation JSON and its path.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_verification_checks import (
#                check_validation_schema_config_and_required,
#            )
# Notes    : Metric evidence consistency lives in
#            evaluation_verification_evidence.py.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import THRESHOLD_RULE_DESCRIPTION
from lib.evaluation_validation import REQUIRED_CHECK_NAMES
from lib.simulator_common import (
    find_nonfinite,
    md5_file,
    relative_posix,
    to_builtin,
)


def _config_checks(config, validation):
    """Compare validation config/params/seeds/spec against current config."""
    record = validation.get("config", {})
    spec = validation.get("validation_spec", {})
    params = config["params"]
    checks = {
        "schema_version_1": bool(validation.get("schema_version") == "1.0"),
        "generated_at_present": bool(validation.get("generated_at")),
        "seed_matches": bool(validation.get("seed") == int(params["seed"])),
        "paths_md5_matches": bool(record.get("paths_md5") == config["paths_md5"]),
        "pipeline_md5_matches": bool(
            record.get("pipeline_md5") == config["pipeline_md5"]
        ),
        "priors_md5_matches": bool(
            record.get("priors_md5") == config["priors_md5"]
        ),
        "workflow_md5_matches": bool(
            record.get("workflow_md5") == config["workflow_md5"]
        ),
        "target_fpr_spec_matches": bool(
            spec.get("target_fpr") == params["target_fpr"]
        ),
        "n_calibration_spec_matches": bool(
            spec.get("n_calibration_null") == params["n_calibration_null"]
        ),
        "n_test_spec_matches": bool(
            spec.get("n_test_null") == params["n_test_null"]
        ),
        "n_eval_spec_matches": bool(
            spec.get("n_eval_per_grid") == params["n_eval_per_grid"]
        ),
        "bootstrap_spec_matches": bool(
            spec.get("bootstrap_iters") == params["bootstrap_iters"]
        ),
        "band_spec_matches": bool(
            [float(x) for x in spec.get("fpr_validation_band", [])]
            == [float(x) for x in params["fpr_validation_band"]]
        ),
        "seeds_spec_matches": bool(
            spec.get("seeds")
            == {key: int(value) for key, value in params["seeds"].items()}
        ),
        "threshold_rule_matches": bool(
            spec.get("threshold_rule") == THRESHOLD_RULE_DESCRIPTION
        ),
        "no_nonfinite_values": bool(
            not find_nonfinite(to_builtin(validation))
        ),
    }
    artifacts = record.get("upstream_artifacts", {})
    for filename, item in artifacts.items():
        rel = item.get("rel_path", "")
        abs_path = os.path.join(config["project_root"], rel)
        exists = os.path.isfile(abs_path)
        key = filename.replace(".", "_")
        checks["artifact_exists_" + key] = bool(exists)
        if exists:
            checks["artifact_md5_" + key] = bool(
                md5_file(abs_path) == item.get("md5")
                and os.path.getsize(abs_path) == int(item.get("bytes", -1))
            )
        else:
            checks["artifact_md5_" + key] = False
    return checks


def _required_check_checks(validation):
    """Verify required check names/order/counts and all passed true."""
    checks = validation.get("checks", [])
    names = [item.get("name") for item in checks]
    summary = validation.get("summary", {})
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    required = {
        "required_check_names_in_order": bool(
            names == list(REQUIRED_CHECK_NAMES)
        ),
        "all_checks_passed_true": bool(
            len(checks) == len(REQUIRED_CHECK_NAMES)
            and n_passed == len(checks)
        ),
        "summary_counts_consistent": bool(
            summary.get("n_checks") == len(checks)
            and summary.get("n_passed") == n_passed
            and summary.get("n_failed") == len(checks) - n_passed
            and summary.get("check_names") == list(REQUIRED_CHECK_NAMES)
        ),
        "all_passed_true": bool(validation.get("all_passed") is True),
    }
    return required, {
        "n_checks": len(checks),
        "n_passed": n_passed,
        "check_names": names,
    }


def check_validation_schema_config_and_required(config, validation, validation_path):
    """Verify validation artifact schema, config digests and required checks."""
    config_checks = _config_checks(config, validation)
    required_checks, required_metrics = _required_check_checks(validation)
    checks = {
        "validation_file_exists": bool(os.path.isfile(validation_path)),
        **config_checks,
        **required_checks,
    }
    metrics = {
        "validation_file": relative_posix(
            validation_path, config["project_root"]
        ),
        "checks": checks,
        "required_summary": required_metrics,
    }
    return {
        "name": "validation_schema_config_and_required_checks",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
