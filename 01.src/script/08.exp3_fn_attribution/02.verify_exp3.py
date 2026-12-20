#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_exp3.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Independent verification of Exp3 production outputs: metadata/
#            config/seeds/artifacts, 450-row 21-column main table identities,
#            TF* recomputation/flags, input sensitivity coverage, 10k theory
#            validation, calibration FPR protocol/audit, plots/artifacts and
#            fresh/exact re-simulation; writes exp3_verification.json.
# Inputs   : $PROJECT_ROOT, $RUN, current config, stage08 stable CSV/JSON/plots
#            and read-only upstream artifacts (no production helper imports).
# Outputs  : 05.results/08.exp3_fn_attribution/exp3_verification.json and
#            $RUN/artifacts.txt; exits non-zero if any verification check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp3" \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" bash \
#            01.src/script/lib/run_wrapper.sh 08.exp3_fn_attribution \
#            02.verify_exp3.py
# Notes    : Out-of-band sampling test FPRs are audited verbatim; checks fail
#            only on protocol/integrity/contract violations or theory/identity
#            failures, not on pre-registered sampling variation itself.
# ============================================================================

from __future__ import annotations

import csv
import os
import platform
import sys

sys.dont_write_bytecode = True

from lib.evaluation import EvaluationError, load_evaluation_config
from lib.evaluation_config import require_project_and_run_dirs
from lib.simulator_common import (
    atomic_write_json,
    iso_utc_now,
    load_json_strict,
    md5_file,
    project_path,
    relative_posix,
    write_artifacts,
)

from exp3_verify_calibration import check_calibration_fpr
from exp3_verify_common import build_expected_spec, record_check
from exp3_verify_independent import check_independent_resimulation
from exp3_verify_input import check_input_sensitivity
from exp3_verify_main import check_main_table
from exp3_verify_metadata import check_metadata_and_config
from exp3_verify_plots import check_plots_and_artifacts
from exp3_verify_theory import check_theory_validation
from exp3_verify_tfstar import check_tf_star

VERIFIED_BASENAMES = (
    "exp3_metadata.json", "exp3_fn_attribution.csv", "exp3_tf_star.csv",
    "exp3_input_sensitivity.csv", "exp3_theory_validation.csv",
    "exp3_calibration_fpr.csv", "exp3_fn_phase.png", "exp3_fn_phase.pdf",
    "exp3_tf_star.png", "exp3_tf_star.pdf",
)


def _resolve_stage08_abs(config):
    """Resolve project-relative stage08 results directory and verify it exists."""
    stage_name = config.get("paths", {}).get("stages", {}).get("08")
    results_rel = config.get("results_rel")
    if not isinstance(stage_name, str) or not isinstance(results_rel, str):
        raise EvaluationError("paths config lacks stages.08 or dirs.results")
    rel = os.path.join(results_rel, stage_name).replace(os.sep, "/")
    abs_path = project_path(config["project_root"], rel)
    if not os.path.isdir(abs_path):
        raise EvaluationError("stage08 results directory missing: {}".format(rel))
    return rel, abs_path


def _safe_check(name, func, *args):
    """Run one check function and convert unexpected errors into failed record."""
    try:
        return func(*args)
    except Exception as exc:  # verification must still write JSON evidence
        return record_check(name, False, {"error": str(exc)})


def _csv_rows(path):
    """Return CSV data row count (header excluded) or None for non-CSV."""
    if not path.endswith(".csv"):
        return None
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def _verified_artifact_records(stage08_abs, project_root):
    """Build md5/bytes/rows records for all stable Exp3 artifacts."""
    records = []
    for name in VERIFIED_BASENAMES:
        path = os.path.join(stage08_abs, name)
        if not os.path.isfile(path):
            continue
        records.append({
            "file": name,
            "rel_path": relative_posix(path, project_root),
            "md5": md5_file(path),
            "bytes": int(os.path.getsize(path)),
            "rows": _csv_rows(path),
        })
    return records


def _build_payload(config, metadata_path, metadata_md5, metadata_bytes,
                   checks, verified_records, generated_at):
    """Assemble strict JSON verification payload with digests and summary."""
    metadata = {
        "rel_path": relative_posix(metadata_path, config["project_root"]),
        "md5": metadata_md5,
        "bytes": metadata_bytes,
    }
    main_rows = None
    for record in verified_records:
        if record.get("file") == "exp3_fn_attribution.csv":
            main_rows = record.get("rows")
    n_passed = sum(1 for check in checks if check["passed"])
    return {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "stage": "08.exp3_fn_attribution",
        "verifier": "02.verify_exp3.py",
        "task_id": "T-EXP3-001",
        "environment": {
            "python": platform.python_version(),
            "host": config.get("paths", {}).get("project", {}).get("host"),
        },
        "config": {
            "paths_md5": config["paths_md5"],
            "pipeline_md5": config["pipeline_md5"],
            "priors_md5": config["priors_md5"],
            "workflow_md5": config["workflow_md5"],
        },
        "metadata": metadata,
        "metadata_md5": metadata_md5,
        "metadata_bytes": metadata_bytes,
        "md5": metadata_md5,
        "bytes": metadata_bytes,
        "main_table_rows": main_rows,
        "verified_artifacts": verified_records,
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": n_passed,
            "n_failed": len(checks) - n_passed,
            "check_names": [check["name"] for check in checks],
        },
        "all_passed": bool(checks and n_passed == len(checks)),
        "notes": [
            "Verification logic is independent of production generation helpers.",
            "Test FPR sampling out-of-band records are listed verbatim; thresholds are calibration-only.",
        ],
    }


def _print_summary(payload, target_path, project_root):
    """Print verification check outcomes and artifact digests to run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    cal_metrics = {}
    for check in payload["checks"]:
        if check["name"] == "calibration_fpr_protocol_and_audit":
            cal_metrics = check.get("metrics", {})
    print(
        "metadata_md5={} metadata_bytes={} main_rows={}".format(
            payload["metadata_md5"], payload["metadata_bytes"],
            payload["main_table_rows"],
        )
    )
    print(
        "calibration: n_test_in_band={} n_out_of_band={} all_test_fpr_in_band={}".format(
            cal_metrics.get("n_test_in_band"),
            cal_metrics.get("n_out_of_band"),
            cal_metrics.get("all_test_fpr_in_band"),
        )
    )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root), md5_file(target_path),
            os.path.getsize(target_path),
        )
    )


def main():
    """Load stable Exp3 artifacts, run independent checks, write JSON evidence."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    _stage08_rel, stage08_abs = _resolve_stage08_abs(config)
    metadata_path = os.path.join(stage08_abs, "exp3_metadata.json")
    metadata = load_json_strict(metadata_path, "exp3_metadata.json")
    expected_spec = build_expected_spec(config["pipeline"], config["params"])
    checks = [
        _safe_check("metadata_and_config", check_metadata_and_config,
                    config, metadata, expected_spec),
        _safe_check("main_table_schema_and_identities", check_main_table,
                    metadata, expected_spec, stage08_abs),
        _safe_check("tf_star_table_and_flags", check_tf_star,
                    metadata, expected_spec, stage08_abs),
        _safe_check("input_sensitivity_coverage", check_input_sensitivity,
                    metadata, expected_spec, stage08_abs),
        _safe_check("theory_validation_10k", check_theory_validation,
                    metadata, expected_spec, stage08_abs),
        _safe_check("calibration_fpr_protocol_and_audit", check_calibration_fpr,
                    metadata, expected_spec, stage08_abs),
        _safe_check("plots_and_artifacts", check_plots_and_artifacts,
                    config, metadata, stage08_abs),
        _safe_check("independent_resimulation_and_codes",
                    check_independent_resimulation,
                    config, metadata, expected_spec, stage08_abs),
    ]
    metadata_md5 = md5_file(metadata_path)
    metadata_bytes = int(os.path.getsize(metadata_path))
    generated_at = iso_utc_now()
    verified = _verified_artifact_records(stage08_abs, project_root)
    payload = _build_payload(
        config, metadata_path, metadata_md5, metadata_bytes, checks,
        verified, generated_at,
    )
    target = os.path.join(stage08_abs, "exp3_verification.json")
    atomic_write_json(target, payload, config["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target, project_root)])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [check["name"] for check in checks if not check["passed"]]
        raise EvaluationError(
            "exp3 verification failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except EvaluationError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
