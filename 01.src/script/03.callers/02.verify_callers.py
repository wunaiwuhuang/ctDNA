#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_callers.py
# Stage    : 03.callers (01.src/script/03.callers/)
# Purpose  : Independently verify callers_validation.json against config and
#            run an independent n=200 K=8 smoke (recalibration, predict rule,
#            invalid inputs, observation isolation); write
#            05.results/03.callers/callers_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, callers_validation.json, paths/pipeline/
#            priors configs (read-only).
# Outputs  : 05.results/03.callers/callers_verification.json and
#            $RUN/artifacts.txt; exits non-zero if any verification fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHON=02.envs/ctdna_mrd_bench/bin/python bash \
#            01.src/script/lib/run_wrapper.sh 03.callers \
#            02.verify_callers.py
# Notes    : Verification logic is independent of validation generators.
# ============================================================================

from __future__ import annotations

import os
import platform
import sys

import numpy as np

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.callers_config import load_callers_config, require_project_and_run_dirs
from lib.callers_verification import run_artifact_verification
from lib.callers_verify_smoke import run_independent_smoke
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    iso_utc_now,
    load_json_strict,
    md5_file,
    relative_posix,
    to_builtin,
    write_artifacts,
)


def _validator_environment():
    """Return Python/numpy/scipy versions for the verification run record."""
    import scipy

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def _smoke_record(config):
    """Run independent smoke and wrap any exception as a failed check."""
    try:
        smoke = run_independent_smoke(config)
        return {
            "name": "independent_smoke",
            "passed": bool(smoke.get("passed")),
            "metrics": smoke,
        }
    except Exception as exc:
        return {
            "name": "independent_smoke",
            "passed": False,
            "metrics": {
                "error": "{}: {}".format(type(exc).__name__, exc)
            },
        }


def _build_payload(config, validation_path, validation, artifact_checks, smoke):
    """Build callers_verification.json payload and summary counts."""
    checks = list(artifact_checks) + [smoke]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    payload = {
        "schema_version": "1.0",
        "validated_at": iso_utc_now(),
        "validation_file": relative_posix(
            validation_path, config["project_root"]
        ),
        "validation_md5": md5_file(validation_path),
        "validation_bytes": os.path.getsize(validation_path),
        "validation_generated_at": validation.get("generated_at"),
        "validation_seed": validation.get("seed"),
        "validator_environment": _validator_environment(),
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": int(n_passed),
            "n_failed": int(len(checks) - n_passed),
            "check_names": [item.get("name") for item in checks],
        },
        "all_passed": bool(len(checks) > 0 and n_passed == len(checks)),
    }
    return to_builtin(payload)


def _print_summary(payload, target_path, project_root):
    """Print verification check outcomes and artifact digest to run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    smoke = payload["checks"][-1].get("metrics", {})
    model_summary = {
        key: {
            "threshold": value.get("threshold"),
            "predict_matches": value.get("predict_matches_score_gt"),
        }
        for key, value in smoke.get("models", {}).items()
    }
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"],
        )
    )
    print(
        "validation_md5={} validation_bytes={} smoke_passed={}".format(
            payload["validation_md5"], payload["validation_bytes"],
            smoke.get("passed"),
        )
    )
    print("smoke_models={}".format(model_summary))
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path), os.path.getsize(target_path),
        )
    )


def main():
    """Verify validation artifact plus independent smoke and write JSON."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_callers_config(project_root)
    validation_path = os.path.join(
        config["stage03_abs"], "callers_validation.json"
    )
    validation = load_json_strict(validation_path, "callers_validation.json")
    artifact_checks = run_artifact_verification(config, validation)
    smoke = _smoke_record(config)
    payload = _build_payload(
        config, validation_path, validation, artifact_checks, smoke
    )
    target = os.path.join(config["stage03_abs"], "callers_verification.json")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise CallerError(
            "callers verification failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CallerError, SimulatorError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
