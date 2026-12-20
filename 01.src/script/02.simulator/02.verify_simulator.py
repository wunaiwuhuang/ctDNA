#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_simulator.py
# Stage    : 02.simulator (01.src/script/02.simulator/)
# Purpose  : Independently verify simulator_validation.json against current
#            configs/priors and run an independent n=200 K=8 library smoke,
#            then write 05.results/02.simulator/simulator_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, simulator_validation.json, paths/pipeline/
#            priors configs (read-only).
# Outputs  : 05.results/02.simulator/simulator_verification.json and
#            $RUN/artifacts.txt; exits non-zero if any verification fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHON=02.envs/ctdna_mrd_bench/bin/python bash \
#            01.src/script/lib/run_wrapper.sh 02.simulator \
#            02.verify_simulator.py
# Notes    : Verification logic is independent of the validation generator.
# ============================================================================

from __future__ import annotations

import os
import platform
import sys

import numpy as np

sys.dont_write_bytecode = True

from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    iso_utc_now,
    load_json_strict,
    md5_file,
    relative_posix,
    require_env_dir,
    to_builtin,
    write_artifacts,
)
from lib.simulator_config import load_simulator_config
from lib.simulator_verification import run_artifact_verification
from lib.simulator_verify_smoke import run_independent_smoke


def _build_payload(config, validation_path, validation, artifact_checks, smoke):
    """Build simulator_verification.json payload and summary counts."""
    smoke_record = {
        "name": "independent_smoke",
        "passed": bool(smoke["passed"]),
        "metrics": smoke,
    }
    checks = list(artifact_checks) + [smoke_record]
    n_passed = sum(1 for item in checks if item["passed"])
    all_passed = bool(len(checks) > 0 and n_passed == len(checks))
    payload = {
        "schema_version": "1.0",
        "validated_at": iso_utc_now(),
        "validation_file": relative_posix(validation_path, config["project_root"]),
        "validation_md5": md5_file(validation_path),
        "validation_bytes": os.path.getsize(validation_path),
        "validation_generated_at": validation.get("generated_at"),
        "validation_seed": validation.get("seed"),
        "validator_environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": int(n_passed),
            "n_failed": int(len(checks) - n_passed),
            "check_names": [item["name"] for item in checks],
        },
        "all_passed": all_passed,
    }
    return to_builtin(payload)


def _print_summary(payload, target_path, project_root):
    """Print verification check outcomes and artifact digest to the run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    smoke = payload["checks"][-1]["metrics"]
    core = smoke["core_smoke"]
    fixed = smoke["weighted_fixed_panel_smoke"]
    print(
        "verification: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"],
        )
    )
    print(
        "validation_md5={} validation_bytes={}".format(
            payload["validation_md5"], payload["validation_bytes"]
        )
    )
    print(
        "smoke core: same_seed_equal={} different_seed_differs={} "
        "identity_n_err={} identity_D_err={} isolation={}".format(
            core["same_seed_all_arrays_equal"],
            core["different_seed_differs"],
            core["contract"]["identities"]["n_max_abs_err"],
            core["contract"]["identities"]["D_max_abs_err"],
            core["contract"]["conditions"]["obs_truth_separation"],
        )
    )
    print(
        "smoke fixed weighted locus0 forced={} keep_rule={} passed={}".format(
            fixed["chip_locus_forced_index0"], fixed["wbc_keep_rule_holds"],
            fixed["passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root), md5_file(target_path),
            os.path.getsize(target_path),
        )
    )


def main():
    """Verify validation artifact + independent smoke and write result JSON."""
    project_root = require_env_dir("PROJECT_ROOT")
    run_dir = require_env_dir("RUN")
    config = load_simulator_config(project_root)
    validation_path = os.path.join(config["stage02_abs"], "simulator_validation.json")
    validation = load_json_strict(validation_path, "simulator_validation.json")
    artifact_checks = run_artifact_verification(config, validation)
    smoke = run_independent_smoke(config)
    payload = _build_payload(
        config, validation_path, validation, artifact_checks, smoke
    )
    target = os.path.join(config["stage02_abs"], "simulator_verification.json")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [item["name"] for item in payload["checks"] if not item["passed"]]
        raise SimulatorError(
            "simulator verification failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SimulatorError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
