#!/usr/bin/env python3
# ============================================================================
# File     : exp1_runner.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Orchestrate Exp1A + Exp1B production run, validate rows before
#            writing, write CSVs/counts/calibration/figures/metadata
#            atomically and register artifacts.txt entries.
# Inputs   : Evaluation config context, $RUN directory, project temp dir.
# Outputs  : Stable stage06 result files and run artifacts registration.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_runner import run_production
# Notes    : FPR test-band violations are recorded honestly, never used to
#            retune thresholds or reselect seeds; structural errors raise.
# ============================================================================

from __future__ import annotations

import os
import time

from lib.callers import MODEL_IDS
from lib.evaluation import LOD_STATUSES
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    iso_utc_now,
    relative_posix,
    write_artifacts,
)
from lib.simulator_config import load_simulator
from exp1_common import (
    StageError,
    assert_finite_payload,
    write_csv_atomic,
)
from exp1_exp1a import run_exp1a
from exp1_exp1b import run_exp1b
from exp1_figures import plot_exp1_lod95, plot_exp1b_sensitivity
from exp1_metadata import (
    build_counts_payload,
    build_exp1a_calibration_rows,
    build_metadata,
)
from exp1_schema import (
    CALIBRATION_COLUMNS,
    EXP1A_COLUMNS,
    EXP1B_COLUMNS,
    artifact_record,
    resolve_stage06_dirs,
    verify_governance_and_collect_upstream,
)

CAL_FPR_TOLERANCE = 1e-12


def validate_created_rows(rows, expected_columns, expected_count, label):
    """Validate schema, finiteness, statuses and calibration bounds."""
    if len(rows) != int(expected_count):
        raise StageError(
            "{} expected {} rows, got {}".format(label, expected_count, len(rows))
        )
    expected_keys = tuple(expected_columns)
    for index, row in enumerate(rows):
        if tuple(row.keys()) != expected_keys:
            raise StageError(
                "{} row {} columns mismatch schema order".format(label, index)
            )
        if row.get("lod95_status") not in LOD_STATUSES:
            raise StageError(
                "{} row {} invalid status {}".format(
                    label, index, row.get("lod95_status")
                )
            )
        if "empirical_fpr_calibration" in row:
            cal_fpr = float(row["empirical_fpr_calibration"])
            target = float(row["target_fpr"])
            if cal_fpr > target + CAL_FPR_TOLERANCE:
                raise StageError(
                    "{} row {} calibration FPR exceeds target".format(
                        label, index
                    )
                )
        if not isinstance(row.get("notes"), str) or not row["notes"]:
            raise StageError("{} row {} notes must be non-empty".format(label, index))
    assert_finite_payload(rows, label)
    return True


def _validate_counts_rows(rows, expected_count, grid_len, label):
    """Validate counts records shape and integer count bounds."""
    if len(rows) != int(expected_count):
        raise StageError("{} counts row count mismatch".format(label))
    for row in rows:
        if len(row["tf_ppm"]) != grid_len:
            raise StageError("{} counts tf grid length mismatch".format(label))
        if len(row["detected_counts"]) != grid_len:
            raise StageError("{} counts vector length mismatch".format(label))
        if len(row["n_per_grid"]) != grid_len:
            raise StageError("{} n_per_grid length mismatch".format(label))
        for count, total in zip(row["detected_counts"], row["n_per_grid"]):
            if total <= 0 or count < 0 or count > total:
                raise StageError("{} detected count out of bounds".format(label))
    assert_finite_payload(rows, label)
    return True


def validate_calibration_rows(rows, expected_columns, expected_count, label):
    """Validate calibration CSV rows schema, calibration bound and notes."""
    if len(rows) != int(expected_count):
        raise StageError(
            "{} expected {} rows, got {}".format(label, expected_count, len(rows))
        )
    expected_keys = tuple(expected_columns)
    for index, row in enumerate(rows):
        if tuple(row.keys()) != expected_keys:
            raise StageError(
                "{} row {} columns mismatch schema order".format(label, index)
            )
        cal_fpr = float(row["empirical_fpr_calibration"])
        target = float(row["target_fpr"])
        if cal_fpr > target + CAL_FPR_TOLERANCE:
            raise StageError(
                "{} row {} calibration FPR exceeds target".format(label, index)
            )
        if not row.get("threshold_rule"):
            raise StageError("{} row {} threshold_rule empty".format(label, index))
        if not isinstance(row.get("notes"), str) or not row["notes"]:
            raise StageError("{} row {} notes must be non-empty".format(label, index))
    assert_finite_payload(rows, label)
    return True


def _validate_results(config, result_a, result_b, calib_rows):
    """Self-check all result rows/counts before writing stable artifacts."""
    grid_len = len(config["params"]["lod_grid_primary_ppm"])
    expected_b = result_b["scope"]["n_conditions"] * len(MODEL_IDS)
    validate_created_rows(result_a["rows"], EXP1A_COLUMNS, 16, "exp1a")
    validate_created_rows(result_b["rows"], EXP1B_COLUMNS, expected_b, "exp1b")
    _validate_counts_rows(result_a["counts_rows"], 16, grid_len, "exp1a")
    _validate_counts_rows(
        result_b["counts_rows"], expected_b, grid_len, "exp1b"
    )
    validate_calibration_rows(
        calib_rows, CALIBRATION_COLUMNS, 16 + expected_b, "calibration"
    )
    return True


def _write_json_strict(target_path, payload, temp_dir, label):
    """Write strict JSON atomically, converting upstream errors to StageError."""
    try:
        atomic_write_json(target_path, payload, temp_dir)
    except SimulatorError as exc:
        raise StageError("failed writing {}: {}".format(label, exc)) from exc


def _output_paths(stage06_abs):
    """Return absolute paths of all stage06 stable artifacts."""
    return {
        "exp1a_csv": os.path.join(stage06_abs, "exp1_lod95.csv"),
        "exp1b_csv": os.path.join(stage06_abs, "exp1b_sensitivity.csv"),
        "calibration_csv": os.path.join(stage06_abs, "exp1_calibration_fpr.csv"),
        "counts_json": os.path.join(stage06_abs, "exp1_counts.json"),
        "lod95_png": os.path.join(stage06_abs, "exp1_lod95.png"),
        "lod95_pdf": os.path.join(stage06_abs, "exp1_lod95.pdf"),
        "sensitivity_png": os.path.join(stage06_abs, "exp1b_sensitivity.png"),
        "sensitivity_pdf": os.path.join(stage06_abs, "exp1b_sensitivity.pdf"),
        "metadata_json": os.path.join(stage06_abs, "exp1_metadata.json"),
    }


def _write_tables_and_counts(config, result_a, result_b, calib_rows, paths,
                             generated_at):
    """Write three CSVs and exp1_counts.json atomically."""
    temp_abs = config["temp_abs"]
    write_csv_atomic(
        paths["exp1a_csv"], EXP1A_COLUMNS, result_a["rows"], temp_abs
    )
    write_csv_atomic(
        paths["exp1b_csv"], EXP1B_COLUMNS, result_b["rows"], temp_abs
    )
    write_csv_atomic(
        paths["calibration_csv"], CALIBRATION_COLUMNS, calib_rows, temp_abs
    )
    counts_payload = build_counts_payload(
        config, result_a, result_b, generated_at
    )
    _write_json_strict(
        paths["counts_json"], counts_payload, temp_abs, "counts"
    )


def _write_figures(config, result_a, result_b, paths, generated_at):
    """Render Exp1A and Exp1B figures with date/config snapshot footer."""
    params = config["params"]
    snapshot = {
        "generated_date": generated_at[:10],
        "seed": int(params["seed"]),
        "pipeline_md5": config["pipeline_md5"],
        "workflow_md5": config["workflow_md5"],
        "paths_md5": config["paths_md5"],
        "lod_grid_primary_ppm": list(params["lod_grid_primary_ppm"]),
        "target_fpr": float(params["target_fpr"]),
        "fpr_validation_band": list(params["fpr_validation_band"]),
        "bootstrap_iters": int(params["bootstrap_iters"]),
    }
    temp_abs = config["temp_abs"]
    plot_exp1_lod95(
        result_a["rows"], paths["lod95_png"], paths["lod95_pdf"],
        snapshot, temp_abs
    )
    plot_exp1b_sensitivity(
        result_b["rows"], result_b["scope"], paths["sensitivity_png"],
        paths["sensitivity_pdf"], snapshot, temp_abs
    )


def _artifact_records(paths, root, result_a, result_b, calib_rows):
    """Collect md5/bytes/rows records for all pre-metadata artifacts."""
    return {
        "exp1_lod95.csv": artifact_record(
            paths["exp1a_csv"], root, rows=len(result_a["rows"])
        ),
        "exp1b_sensitivity.csv": artifact_record(
            paths["exp1b_csv"], root, rows=len(result_b["rows"])
        ),
        "exp1_calibration_fpr.csv": artifact_record(
            paths["calibration_csv"], root, rows=len(calib_rows)
        ),
        "exp1_counts.json": artifact_record(paths["counts_json"], root),
        "exp1_lod95.png": artifact_record(paths["lod95_png"], root),
        "exp1_lod95.pdf": artifact_record(paths["lod95_pdf"], root),
        "exp1b_sensitivity.png": artifact_record(paths["sensitivity_png"], root),
        "exp1b_sensitivity.pdf": artifact_record(paths["sensitivity_pdf"], root),
    }


def run_production(config, run_dir):
    """Run Exp1A + Exp1B, write all stable artifacts, return summary dict."""
    root = config["project_root"]
    stage06_rel, stage06_abs = resolve_stage06_dirs(config)
    generated_at = iso_utc_now()
    governance = verify_governance_and_collect_upstream(config)
    simulator = load_simulator(project_root=root)
    t_start = time.perf_counter()
    result_a = run_exp1a(config, simulator)
    t_a = float(time.perf_counter() - t_start)
    t1 = time.perf_counter()
    result_b = run_exp1b(config, simulator)
    t_b = float(time.perf_counter() - t1)
    calib_rows = build_exp1a_calibration_rows(config, result_a)
    calib_rows.extend(result_b["calibration_rows"])
    _validate_results(config, result_a, result_b, calib_rows)
    paths = _output_paths(stage06_abs)
    _write_tables_and_counts(
        config, result_a, result_b, calib_rows, paths, generated_at
    )
    _write_figures(config, result_a, result_b, paths, generated_at)
    total_elapsed = float(time.perf_counter() - t_start)
    timings = {
        "exp1a_total": t_a,
        "exp1a_regimes": result_a["timings_seconds"],
        "exp1b_total": t_b,
        "exp1b_conditions": result_b["condition_timings"],
        "total_production": total_elapsed,
    }
    row_counts = {
        "exp1a": len(result_a["rows"]),
        "exp1b": len(result_b["rows"]),
        "exp1_calibration_fpr": len(calib_rows),
        "exp1_counts_exp1a": len(result_a["counts_rows"]),
        "exp1_counts_exp1b": len(result_b["counts_rows"]),
    }
    artifact_map = _artifact_records(
        paths, root, result_a, result_b, calib_rows
    )
    metadata = build_metadata(
        config, result_a, result_b, artifact_map, generated_at, timings,
        row_counts, governance
    )
    _write_json_strict(
        paths["metadata_json"], metadata, config["temp_abs"], "metadata"
    )
    artifacts = {
        key: value["rel_path"] for key, value in artifact_map.items()
    }
    artifacts["exp1_metadata.json"] = relative_posix(
        paths["metadata_json"], root
    )
    write_artifacts(run_dir, list(artifacts.values()))
    return {
        "metadata": metadata,
        "result_a": result_a,
        "result_b": result_b,
        "paths": paths,
        "artifact_paths": artifacts,
        "timings": timings,
    }
