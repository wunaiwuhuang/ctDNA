#!/usr/bin/env python3
# ============================================================================
# File     : exp3_io.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Stable Exp3 CSV schemas, exact atomic CSV writer, artifact digest
#            records, upstream artifact collection and environment versions.
# Inputs   : Row dictionaries, project-relative paths and temp directory.
# Outputs  : Strict CSV files and JSON-safe artifact/env/config records.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_io import write_csv_atomic, artifact_record
# Notes    : CSV floats use repr (round-trip exact), None is empty cell and
#            booleans are lowercase true/false; raises EvaluationError.
# ============================================================================

from __future__ import annotations

import csv
import os
import platform
import tempfile

import numpy as np

from lib.evaluation import EvaluationError
from lib.simulator_common import md5_file, relative_posix

MAIN_COLUMNS = (
    "tf_ppm", "K", "umi_mode", "model", "n_pos", "n_physical_zero",
    "n_molecule_present", "fn_phys", "fn_algo", "tp_true", "lucky_fp",
    "fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
    "theoretical_zero_prob", "empirical_zero_prob", "share_phys",
    "share_algo", "tf_star_flag", "notes",
)
TF_STAR_COLUMNS = (
    "K", "umi_mode", "model", "tf_star_ppm", "tf_star_status", "n_points",
    "n_valid_points", "n_dropped", "crossing_interval_low_ppm",
    "crossing_interval_high_ppm", "note",
)
INPUT_COLUMNS = (
    "tf_ppm", "K", "umi_mode", "input_ng", "model", "n_pos",
    "n_physical_zero", "n_molecule_present", "fn_phys", "fn_algo", "tp_true",
    "lucky_fp", "fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
    "theoretical_zero_prob", "empirical_zero_prob", "share_phys",
    "share_algo", "threshold", "notes",
)
THEORY_COLUMNS = (
    "tf_ppm", "K", "umi_mode", "input_ng", "model", "n_pos",
    "n_physical_zero", "n_molecule_present", "empirical_zero_prob",
    "theoretical_zero_prob", "theoretical_zero_prob_pre_filter",
    "abs_theory_minus_empirical", "tolerance", "passed",
    "truth_vs_recomputed_max_abs_diff", "check_theoretical_abs_diff",
    "check_theoretical_passed", "seed", "notes",
)
CALIBRATION_COLUMNS = (
    "scope", "K", "input_ng", "umi_mode", "model", "n_cal", "n_test",
    "target_fpr", "threshold", "cal_fp", "cal_fpr", "test_fp", "test_fpr",
    "validation_band_low", "validation_band_high", "test_in_band",
    "calibration_leq_target", "predict_equals_score_gt_threshold",
    "threshold_recomputed_from_cal_scores", "test_scores_used_for_threshold",
    "threshold_source", "cal_seed", "test_seed", "elapsed_s", "notes",
)
UPSTREAM_ARTIFACT_FILES = (
    ("stage03", "callers_validation.json"),
    ("stage03", "callers_verification.json"),
    ("stage04", "model_metadata.json"),
    ("stage04", "m4a_logreg.pkl"),
    ("stage04", "m4b_xgb.json"),
    ("stage04", "features_ml_validation.json"),
    ("stage05", "evaluation_validation.json"),
    ("stage05", "evaluation_verification.json"),
)


def _format_cell(value):
    """Format one CSV cell with exact float round-trip and explicit bool text."""
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return repr(float(value))
    if hasattr(value, "item") and callable(value.item):
        return _format_cell(value.item())
    return str(value)


def write_csv_atomic(target_path, columns, rows, temp_dir):
    """Atomically write a CSV with the given column order and row mappings."""
    target_dir = os.path.dirname(os.path.abspath(target_path))
    if not os.path.isdir(target_dir):
        raise EvaluationError("target directory missing: {}".format(target_dir))
    if not os.path.isdir(temp_dir):
        raise EvaluationError("temp directory missing: {}".format(temp_dir))
    required = set(columns)
    for index, row in enumerate(rows):
        missing = sorted(required - set(row.keys()))
        if missing:
            raise EvaluationError(
                "row {} missing columns {}: {}".format(index, missing)
            )
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".exp3_tmp_", suffix=".csv", dir=temp_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(list(columns))
            for row in rows:
                writer.writerow([_format_cell(row.get(col)) for col in columns])
        os.replace(tmp_path, target_path)
        tmp_path = None
    except (OSError, csv.Error, EvaluationError) as exc:
        if isinstance(exc, EvaluationError):
            raise
        raise EvaluationError(
            "failed to write CSV {}: {}".format(target_path, exc)
        ) from exc
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def artifact_record(path, project_root, rows=None):
    """Return a JSON-safe artifact record with md5, bytes and relative path."""
    if not os.path.isfile(path):
        raise EvaluationError("artifact file not found: {}".format(path))
    return {
        "file": os.path.basename(path),
        "rel_path": relative_posix(path, project_root),
        "md5": md5_file(path),
        "bytes": int(os.path.getsize(path)),
        "rows": None if rows is None else int(rows),
    }


def upstream_artifact_records(config):
    """Collect md5/bytes records for read-only stage03/04/05 upstream files."""
    records = []
    for stage_key, filename in UPSTREAM_ARTIFACT_FILES:
        stage_abs = config.get("{}_abs".format(stage_key))
        if not isinstance(stage_abs, str):
            raise EvaluationError("config lacks {}_abs directory".format(stage_key))
        path = os.path.join(stage_abs, filename)
        if not os.path.isfile(path):
            raise EvaluationError("upstream artifact missing: {}".format(filename))
        records.append({
            "stage": stage_key,
            "file": filename,
            "rel_path": relative_posix(path, config["project_root"]),
            "md5": md5_file(path),
            "bytes": int(os.path.getsize(path)),
        })
    return records


def environment_versions():
    """Return Python and scientific-library versions for metadata records."""
    import matplotlib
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
        "matplotlib": matplotlib.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _config_section(config):
    """Build metadata config section with md5s, relative paths and upstream info."""
    return {
        "paths_rel": config["paths_rel"],
        "pipeline_rel": config["pipeline_rel"],
        "priors_rel": config["priors_rel"],
        "workflow_file": config["workflow_file"],
        "paths_md5": config["paths_md5"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_md5": config["priors_md5"],
        "workflow_md5": config["workflow_md5"],
        "stage03_rel": config.get("stage03_rel"),
        "stage04_rel": config.get("stage04_rel"),
        "stage05_rel": config.get("stage05_rel"),
        "upstream_artifacts": upstream_artifact_records(config),
    }


