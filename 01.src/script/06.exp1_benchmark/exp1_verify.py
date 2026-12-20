#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Orchestrate independent verification of Exp1 stable artifacts,
#            aggregate checks, FPR band violations, digests and acceptance
#            fields into the exp1_verification.json payload.
# Inputs   : Evaluation config context and stage06 stable artifacts.
# Outputs  : Verification payload dict and stage06 directory resolution.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify import run_verification, stage06_dirs
# Notes    : Verification checks are independent of 01 result builders;
#            out-of-band test FPR rows are reported honestly, not hidden.
# ============================================================================

from __future__ import annotations

import hashlib
import os
import platform

import numpy as np

from lib.simulator_common import (
    find_nonfinite,
    iso_utc_now,
    relative_posix,
    to_builtin,
)
from exp1_verify_meta import check_metadata_and_artifacts
from exp1_verify_probit import check_counts_and_probit_recompute
from exp1_verify_seeds import check_fpr_and_seed_protocol
from exp1_verify_spot import check_independent_spot_simulation
from exp1_verify_tables import (
    check_calibration_table,
    check_exp1a_table,
    check_exp1b_table,
)


def stage06_dirs(config):
    """Resolve stage06 results dir relative/absolute paths from config."""
    stages = config.get("paths", {}).get("stages")
    name = stages.get("06") if isinstance(stages, dict) else None
    if not isinstance(name, str) or not name:
        raise ValueError("paths config lacks stages.06")
    rel = config["results_rel"] + "/" + name
    abs_path = os.path.join(config["project_root"], rel)
    if not os.path.isdir(abs_path):
        raise ValueError("stage06 results directory missing: {}".format(rel))
    return rel, os.path.abspath(abs_path)


def _file_digest(path):
    """Return (md5, bytes) via independent hashlib read."""
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1048576)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest(), int(os.path.getsize(path))


def _environment_versions():
    """Return Python and scientific library versions for verification record."""
    import scipy
    import sklearn
    import xgboost
    import yaml

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _artifact_summary(config, stage06_abs):
    """Compute verification artifact digests and CSV row counts."""
    root = config["project_root"]
    names = (
        "exp1_lod95.csv", "exp1b_sensitivity.csv",
        "exp1_calibration_fpr.csv", "exp1_counts.json",
        "exp1_metadata.json", "exp1_lod95.png", "exp1_lod95.pdf",
        "exp1b_sensitivity.png", "exp1b_sensitivity.pdf",
    )
    csv_rows = {
        "exp1_lod95.csv": 16,
        "exp1b_sensitivity.csv": 320,
        "exp1_calibration_fpr.csv": 336,
    }
    artifacts = {}
    for name in names:
        path = os.path.join(stage06_abs, name)
        if not os.path.isfile(path):
            raise ValueError("stable artifact missing: {}".format(name))
        md5, size = _file_digest(path)
        record = {
            "file": name,
            "rel_path": relative_posix(path, root),
            "md5": md5,
            "bytes": size,
        }
        if name in csv_rows:
            record["expected_rows"] = csv_rows[name]
        artifacts[name] = record
    csv_digests = {}
    for name in ("exp1_lod95.csv", "exp1b_sensitivity.csv"):
        csv_digests[name] = {
            "md5": artifacts[name]["md5"],
            "bytes": artifacts[name]["bytes"],
            "rows": csv_rows[name],
        }
    return artifacts, csv_digests


def _run_checks(config, stage06_abs):
    """Run all verification checks, capturing failures as failed records."""
    specs = (
        ("exp1a_schema_and_status_rules", check_exp1a_table),
        ("exp1b_schema_and_status_rules", check_exp1b_table),
        ("calibration_csv_consistency", check_calibration_table),
        ("counts_and_probit_recompute",
         check_counts_and_probit_recompute),
        ("independent_simulation_scoring_and_cache_equivalence",
         check_independent_spot_simulation),
        ("metadata_artifacts_digests_and_hygiene",
         check_metadata_and_artifacts),
        ("fpr_band_reporting_and_seed_protocol",
         check_fpr_and_seed_protocol),
    )
    checks = []
    for name, function in specs:
        try:
            result = function(config, stage06_abs)
            entry = {
                "name": name,
                "passed": bool(result.get("passed", False)),
                "summary": str(result.get("summary", "")),
                "metrics": to_builtin(result.get("metrics", {})),
            }
        except Exception as exc:  # verification records any check failure
            entry = {
                "name": name,
                "passed": False,
                "summary": "ERROR: {}: {}".format(type(exc).__name__, exc),
                "metrics": {
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
            }
        checks.append(entry)
    return checks


def _config_record(config):
    """Build compact config/provenance block for verification payload."""
    return {
        "paths_file": config["paths_rel"],
        "paths_md5": config["paths_md5"],
        "pipeline_file": config["pipeline_rel"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_file": config["priors_rel"],
        "priors_md5": config["priors_md5"],
        "workflow_file": config["workflow_file"],
        "workflow_md5": config["workflow_md5"],
    }


def _build_payload(config, stage06_abs, checks, generated_at):
    """Assemble strict exp1_verification.json payload."""
    artifacts, csv_digests = _artifact_summary(config, stage06_abs)
    fpr_check = next(
        (item for item in checks
         if item["name"] == "fpr_band_reporting_and_seed_protocol"),
        None,
    )
    violations = []
    all_in_band = None
    if fpr_check is not None:
        violations = fpr_check.get("metrics", {}).get("fpr_band_violations", [])
        all_in_band = fpr_check.get("metrics", {}).get("fpr_test_all_in_band")
    n_passed = sum(1 for item in checks if item["passed"])
    all_passed = n_passed == len(checks) and len(checks) > 0
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "stage": "06.exp1_benchmark",
        "verifier": "02.verify_exp1.py",
        "environment": _environment_versions(),
        "config": _config_record(config),
        "artifacts": artifacts,
        "csv_digests": csv_digests,
        "metadata_md5": artifacts["exp1_metadata.json"]["md5"],
        "metadata_bytes": artifacts["exp1_metadata.json"]["bytes"],
        "counts_md5": artifacts["exp1_counts.json"]["md5"],
        "counts_bytes": artifacts["exp1_counts.json"]["bytes"],
        "fpr_validation_band": [
            float(v) for v in config["params"]["fpr_validation_band"]
        ],
        "fpr_band_violations": violations,
        "acceptance": {
            "fpr_test_all_in_band": (
                None if all_in_band is None else bool(all_in_band)
            ),
            "n_fpr_band_violations": len(violations),
            "fpr_band_violations_reported": True,
            "core_integrity_all_passed": bool(all_passed),
        },
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": n_passed,
            "n_failed": len(checks) - n_passed,
            "all_passed": bool(all_passed),
        },
        "all_passed": bool(all_passed),
    }
    checked = to_builtin(payload)
    bad = find_nonfinite(checked)
    if bad:
        raise ValueError(
            "non-finite values in verification payload: {}".format(
                ", ".join(bad[:5])
            )
        )
    return checked


def run_verification(config):
    """Run all checks and return (payload, stage06_abs)."""
    _, stage06_abs = stage06_dirs(config)
    generated_at = iso_utc_now()
    checks = _run_checks(config, stage06_abs)
    payload = _build_payload(config, stage06_abs, checks, generated_at)
    return payload, stage06_abs
