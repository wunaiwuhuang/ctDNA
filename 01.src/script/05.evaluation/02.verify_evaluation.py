#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_evaluation.py
# Stage    : 05.evaluation (01.src/script/05.evaluation/)
# Purpose  : Independently verify evaluation_validation.json against current
#            config/upstream digests, required checks and metric evidence;
#            independently recompute Probit statsmodels reference + fresh
#            synthetic case, boundaries, FN mock identities/theory, TF*
#            interpolation, calibration helper synthetic/M1a smoke and API
#            symbol/docstring exports; write evaluation_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, persisted evaluation_validation.json and
#            paths/pipeline/priors configs (read-only).
# Outputs  : 05.results/05.evaluation/evaluation_verification.json and
#            $RUN/artifacts.txt; exits non-zero if any verification fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 05.evaluation \
#            02.verify_evaluation.py
# Notes    : Verification logic is independent of validation generators;
#            failures after writing JSON trigger a non-zero exit.
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.evaluation import EvaluationError
from lib.evaluation_config import (
    load_evaluation_config,
    require_project_and_run_dirs,
)
from lib.evaluation_verification import (
    build_verification_payload,
    run_verification,
)
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    load_json_strict,
    md5_file,
    relative_posix,
    write_artifacts,
)


def _print_summary(payload, target_path, project_root):
    """Print verification check outcomes and artifact digests to run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    print(
        "validation_md5={} validation_bytes={} validation_generated_at={}".format(
            payload["validation_md5"],
            payload["validation_bytes"],
            payload["validation_generated_at"],
        )
    )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"],
            payload["summary"]["n_passed"],
            payload["summary"]["n_failed"],
            payload["all_passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path), os.path.getsize(target_path),
        )
    )


def main():
    """Verify validation artifact independently, write JSON and enforce."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    validation_path = os.path.join(
        config["stage05_abs"], "evaluation_validation.json"
    )
    validation = load_json_strict(
        validation_path, "evaluation_validation.json"
    )
    checks = run_verification(config, validation, validation_path)
    payload = build_verification_payload(
        config, validation, validation_path, checks
    )
    target = os.path.join(
        config["stage05_abs"], "evaluation_verification.json"
    )
    atomic_write_json(target, payload, config["temp_abs"])
    rel_target = relative_posix(target, project_root)
    write_artifacts(run_dir, [rel_target])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise EvaluationError(
            "evaluation verification failed checks: {}".format(
                ", ".join(failed)
            )
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EvaluationError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
