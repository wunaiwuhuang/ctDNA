#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_exp2.py
# Stage    : 07.exp2_chip_filter
# Purpose  : Independent verification of Exp2 stable products: main CSV
#            schema/40 rows/counts/ratios/delta/status/notes, calibration CSV
#            thresholds/band/uncalibrated FPR, metadata panel/chip/strategies/
#            seeds/cohorts/diagnostics/artifacts, independent S1a recalibration
#            replay, cal-only + predict rule, probit_lod95 rerun from counts,
#            small WBC/CHIP smoke and figure md5/bytes checks; write
#            exp2_verification.json and exit non-zero on any failed check.
# Inputs   : Exp2 stable products under 05.results/07.exp2_chip_filter/,
#            project config, $PROJECT_ROOT/$RUN (via run_wrapper.sh).
# Outputs  : 05.results/07.exp2_chip_filter/exp2_verification.json and
#            $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter \
#            02.verify_exp2.py
# Notes    : Verification-only simulation seeds use project.seed + 12000 +
#            offset (disjoint from production seeds project.seed + 7000 + ...).
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from exp2_common import (
    CALIBRATION_COLUMNS,
    MAIN_COLUMNS,
    Exp2Error,
    require_project_and_run_dirs,
)
from exp2_config import load_exp2_config
from exp2_cohorts import load_json_file, write_json_atomic
from exp2_verify_calibration import check_calibration_and_links
from exp2_verify_cohorts import (
    check_artifacts_and_figures,
    check_metadata_diagnostics,
    check_metadata_seeds_cohorts,
)
from exp2_verify_design import check_metadata_schema_and_design
from exp2_verify_independent import (
    VERIFICATION_SEED_OFFSET,
    check_cal_only_and_predict_rule,
    check_independent_recalibration_s1a,
    check_independent_wbc_prevalence_smoke,
)
from exp2_verify_probit import check_independent_probit_rerun
from exp2_verify_tables import (
    check_main_counts_and_ratios,
    check_main_delta_and_groups,
    check_main_schema,
    check_notes_tokens,
    read_table,
)
from lib.callers import CallerError
from lib.evaluation import EvaluationError
from lib.simulator_common import (
    SimulatorError,
    iso_utc_now,
    md5_file,
    relative_posix,
    to_builtin,
    write_artifacts,
)


def _run_check(name, func):
    """Execute one verification check, capturing failures as records."""
    try:
        evidence = func()
        return {
            "name": name,
            "passed": True,
            "evidence": to_builtin(evidence),
        }
    except Exception as exc:
        return {
            "name": name,
            "passed": False,
            "error": "{}: {}".format(type(exc).__name__, exc),
        }


def _execute_checks(config, project_root, metadata, raw_main, raw_cal):
    """Run the full ordered Exp2 verification check suite."""
    specs = [
        ("main_table_schema_and_completeness",
         lambda: check_main_schema(config, raw_main)),
        ("main_table_counts_and_ratios",
         lambda: check_main_counts_and_ratios(raw_main)),
        ("main_table_delta_and_groups",
         lambda: check_main_delta_and_groups(config, raw_main)),
        ("notes_seed_fpr_boundary_tokens",
         lambda: check_notes_tokens(raw_main)),
        ("metadata_schema_config_model_panel_chip_strategy",
         lambda: check_metadata_schema_and_design(config, metadata)),
        ("metadata_seeds_cohorts_group_counts",
         lambda: check_metadata_seeds_cohorts(config, metadata, raw_main)),
        ("calibration_csv_threshold_evidence_and_links",
         lambda: check_calibration_and_links(
             config, metadata, raw_main, raw_cal)),
        ("metadata_chip_prevalence_wbc_diagnostics",
         lambda: check_metadata_diagnostics(config, metadata)),
        ("independent_recalibration_s1a",
         lambda: check_independent_recalibration_s1a(config, metadata)),
        ("calibration_only_threshold_and_predict_rule",
         lambda: check_cal_only_and_predict_rule(config, project_root)),
        ("independent_probit_lod95_rerun",
         lambda: check_independent_probit_rerun(
             config, metadata, raw_main)),
        ("independent_wbc_chip_prevalence_smoke",
         lambda: check_independent_wbc_prevalence_smoke(config, metadata)),
        ("artifacts_figures_md5_bytes",
         lambda: check_artifacts_and_figures(config, metadata)),
    ]
    results = []
    for name, func in specs:
        record = _run_check(name, func)
        level = "PASS" if record["passed"] else "FAIL"
        print("[{}] {}".format(level, name), flush=True)
        if not record["passed"]:
            print("  error: {}".format(record["error"]), flush=True)
        results.append(record)
    return results


def _load_inputs(config):
    """Load metadata dict plus raw main and calibration CSV rows."""
    stage = config["stage07_abs"]
    metadata_path = os.path.join(stage, "exp2_metadata.json")
    main_path = os.path.join(stage, "exp2_chip_benefit.csv")
    cal_path = os.path.join(stage, "exp2_calibration_fpr.csv")
    metadata = load_json_file(metadata_path)
    raw_main = read_table(main_path, MAIN_COLUMNS)
    raw_cal = read_table(cal_path, CALIBRATION_COLUMNS)
    return metadata, raw_main, raw_cal, metadata_path


def _artifact_snapshot(config):
    """Compute disk md5/bytes for verification outputs and metadata."""
    root = config["project_root"]
    stage = config["stage07_abs"]
    files = {
        "exp2_chip_benefit_csv": "exp2_chip_benefit.csv",
        "exp2_calibration_fpr_csv": "exp2_calibration_fpr.csv",
        "exp2_lod_counts_json": "exp2_lod_counts.json",
        "exp2_chip_benefit_png": "exp2_chip_benefit.png",
        "exp2_chip_benefit_pdf": "exp2_chip_benefit.pdf",
        "exp2_metadata_json": "exp2_metadata.json",
    }
    out = {}
    for name, filename in files.items():
        path = os.path.join(stage, filename)
        if os.path.isfile(path):
            out[name] = {
                "path": relative_posix(path, root),
                "md5": md5_file(path),
                "bytes": int(os.path.getsize(path)),
            }
    return out


def _build_verification_payload(config, checks, metadata_path, metadata):
    """Assemble the Exp2 verification JSON payload."""
    n_checks = len(checks)
    n_passed = sum(1 for item in checks if item["passed"])
    artifacts = _artifact_snapshot(config)
    payload = {
        "schema_version": "1.0",
        "stage": "07.exp2_chip_filter",
        "generated_at": iso_utc_now(),
        "metadata_file": {
            "path": relative_posix(metadata_path, config["project_root"]),
            "md5": md5_file(metadata_path) if os.path.isfile(metadata_path) else None,
            "bytes": int(os.path.getsize(metadata_path))
            if os.path.isfile(metadata_path) else None,
        },
        "validated_artifacts": artifacts,
        "verification_seeds": {
            "protocol": "project.seed + 12000 + offset; disjoint from production seeds",
            "base_offset": VERIFICATION_SEED_OFFSET,
            "project_seed": int(config["params"]["seed"]),
            "cal_only_seeds": [
                int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET + 1,
                int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET + 2,
            ],
            "wbc_smoke_seeds": [
                int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET + 20,
                int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET + 21,
            ],
        },
        "metadata_summary": {
            "model": metadata.get("model", {}).get("id") if metadata else None,
            "n_main_rows": (metadata.get("results_summary", {}) or {}).get(
                "n_main_rows"
            ) if metadata else None,
            "test_fpr_in_band_by_strategy": (
                metadata.get("results_summary", {}) or {}
            ).get("test_fpr_in_band_by_strategy") if metadata else None,
        },
        "checks": checks,
        "summary": {
            "n_checks": n_checks,
            "n_passed": n_passed,
            "n_failed": n_checks - n_passed,
        },
        "all_passed": n_passed == n_checks and n_checks > 0,
        "notes": [
            "All checks are computed independently from stable CSV/JSON/figure files, current config and raw simulator/M3a/probit APIs.",
            "Verification reruns all 20 probit_lod95 strategy x gene_group count vectors with stored seeds and replays S1a calibration/test/no-CHIP thresholds from raw simulation seeds.",
            "Test FPR band membership is recorded honestly; out-of-band results are not hidden or corrected by seed tuning.",
        ],
    }
    return payload


def run_verification():
    """Run all checks, write exp2_verification.json and return payload."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_exp2_config(project_root)
    stage = config["stage07_abs"]
    metadata_path = os.path.join(stage, "exp2_metadata.json")
    metadata = None
    try:
        metadata, raw_main, raw_cal, metadata_path = _load_inputs(config)
        checks = _execute_checks(
            config, project_root, metadata, raw_main, raw_cal
        )
    except Exception as exc:
        checks = [
            {
                "name": "input_files_load",
                "passed": False,
                "error": "{}: {}".format(type(exc).__name__, exc),
            }
        ]
    payload = _build_verification_payload(
        config, checks, metadata_path, metadata
    )
    target = os.path.join(stage, "exp2_verification.json")
    write_json_atomic(target, payload, config["temp_abs"])
    rel = relative_posix(target, project_root)
    try:
        write_artifacts(run_dir, [rel])
    except SimulatorError as exc:
        raise Exp2Error(str(exc)) from exc
    print(
        "[exp2-verify] checks passed={}/{} all_passed={} artifact={} md5={} bytes={}".format(
            payload["summary"]["n_passed"], payload["summary"]["n_checks"],
            payload["all_passed"], rel, md5_file(target),
            os.path.getsize(target),
        ),
        flush=True,
    )
    return payload


def main():
    """Run verification; return 0 on all passed else raise Exp2Error."""
    payload = run_verification()
    if not payload["all_passed"]:
        failed = [item["name"] for item in payload["checks"] if not item["passed"]]
        raise Exp2Error(
            "exp2 verification failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exp2Error, EvaluationError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
