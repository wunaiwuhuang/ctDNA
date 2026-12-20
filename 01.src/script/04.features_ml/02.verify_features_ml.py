#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_features_ml.py
# Stage    : 04.features_ml (01.src/script/04.features_ml/)
# Purpose  : Independently verify features_ml_validation.json, metadata and
#            saved M4a/M4b models, reload consistency, n=128 independent
#            feature/permutation/isolation smoke and threshold-rule check;
#            write 05.results/04.features_ml/features_ml_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, persisted validation/metadata/models and
#            paths/pipeline/priors configs (read-only).
# Outputs  : features_ml_verification.json and $RUN/artifacts.txt; exits
#            non-zero if any verification check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 04.features_ml \
#            02.verify_features_ml.py
# Notes    : Verification logic is independent of validation generators.
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.callers_config import require_project_and_run_dirs
from lib.features_common import FeatureMLError
from lib.features_config import MODEL_FILES, load_feature_ml_config
from lib.ml_models import load_model_metadata
from lib.ml_verification import build_verification_payload, run_verification
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    load_json_strict,
    md5_file,
    relative_posix,
    write_artifacts,
)


def _print_summary(payload, target_path, project_root):
    """Print verification check outcomes, digests and smoke key numbers."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    checks = {item["name"]: item for item in payload["checks"]}
    smoke = checks.get(
        "independent_features_permutation_and_isolation", {}
    ).get("metrics", {})
    reload_info = checks.get(
        "model_loading_and_reload_consistency", {}
    ).get("metrics", {})
    print(
        "smoke_permutation_max_abs_diff={} smoke_isolation={}".format(
            smoke.get("max_abs_diff"),
            smoke.get("observation_isolation", {}).get("M4a_max_abs_diff"),
        )
    )
    print(
        "reload_models={} validation_md5={} validation_bytes={}".format(
            {
                key: {
                    "reload_diff": value.get("reload_max_abs_diff"),
                    "manual_diff": value.get("manual_model_max_abs_diff"),
                }
                for key, value in reload_info.get("models", {}).items()
            },
            payload["validation_md5"],
            payload["validation_bytes"],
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
            md5_file(target_path),
            os.path.getsize(target_path),
        )
    )


def main():
    """Verify artifacts and independent smoke checks, write JSON, enforce."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_feature_ml_config(project_root)
    validation_path = os.path.join(
        config["stage04_abs"], MODEL_FILES["validation"]
    )
    validation = load_json_strict(
        validation_path, "features_ml_validation.json"
    )
    metadata = load_model_metadata(project_root)
    suite = run_verification(config, validation, metadata)
    payload = build_verification_payload(
        config, validation_path, validation, suite
    )
    target = os.path.join(
        config["stage04_abs"], MODEL_FILES["verification"]
    )
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [config["model_paths"]["verification"]])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise FeatureMLError(
            "features_ml verification failed checks: {}".format(
                ", ".join(failed)
            )
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FeatureMLError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
