#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_exp1.py
# Stage    : 06.exp1_benchmark (01.src/script/06.exp1_benchmark/)
# Purpose  : Independent verification of Exp1 stable outputs: B.2/B.3 schema
#            and value rules, full probit_lod95 recomputation from saved
#            counts, independent spot simulations/scoring, cache equivalence,
#            metadata/artifact digests/figures/hygiene, FPR-band reporting
#            and pre-registered seed protocol. Writes exp1_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, stage06 stable artifacts, configs.
# Outputs  : 05.results/06.exp1_benchmark/exp1_verification.json and
#            $RUN/artifacts.txt; exits non-zero if any check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 06.exp1_benchmark \
#            02.verify_exp1.py
# Notes    : Out-of-band test FPR rows are listed in fpr_band_violations and
#            do not by themselves fail core integrity checks; inconsistent
#            or unrecorded FPR flags do fail verification.
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.evaluation import EvaluationError, load_evaluation_config
from lib.evaluation_config import require_project_and_run_dirs
from lib.features import FeatureMLError
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    md5_file,
    relative_posix,
    write_artifacts,
)
from exp1_common import StageError


def _print_summary(payload, target_path, project_root):
    """Print check outcomes, violations, digests and artifact size to log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {} — {}".format(level, check["name"], check["summary"]))
    violations = payload.get("fpr_band_violations", [])
    if violations:
        for item in violations:
            print(
                "FPR_BAND_VIOLATION regime={} model={} empirical_fpr_test={} "
                "test_fp={} n_test={} band={}".format(
                    item.get("regime"), item.get("model"),
                    item.get("empirical_fpr_test"), item.get("test_fp"),
                    item.get("n_test"), item.get("band")
                )
            )
    else:
        print("fpr_band_violations: none")
    for name, record in payload["csv_digests"].items():
        print(
            "csv_digest: {} md5={} bytes={} rows={}".format(
                name, record["md5"], record["bytes"], record["rows"]
            )
        )
    print(
        "metadata_md5={} metadata_bytes={} counts_md5={} counts_bytes={}".format(
            payload["metadata_md5"], payload["metadata_bytes"],
            payload["counts_md5"], payload["counts_bytes"]
        )
    )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"]
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path), os.path.getsize(target_path)
        )
    )


def main():
    """Verify Exp1 artifacts independently, write JSON and enforce checks."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    from exp1_verify import run_verification

    payload, stage06_abs = run_verification(config)
    target = os.path.join(stage06_abs, "exp1_verification.json")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise EvaluationError(
            "exp1 verification failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EvaluationError, SimulatorError, CallerError, FeatureMLError,
            StageError, ValueError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
