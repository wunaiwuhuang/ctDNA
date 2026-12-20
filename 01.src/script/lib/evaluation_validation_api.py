#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_api.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of public API exports/docstrings,
#            finite strict-JSON check records and absence of large matrix
#            files in the stage05 results directory.
# Inputs   : Loaded evaluation config and prior check records.
# Outputs  : Check record with export/finite/artifact metrics and passed flag.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_api import (
#                check_api_exports_finite_outputs,
#            )
# Notes    : Runs last in the validation suite so it audits all prior checks.
# ============================================================================

from __future__ import annotations

import inspect
import json
import os

from lib.callers import MODEL_IDS
from lib.evaluation import (
    EvaluationError,
    LOD_STATUSES,
    TF_STAR_STATUSES,
    THRESHOLD_RULE_DESCRIPTION,
)
from lib.simulator_common import find_nonfinite, to_builtin

MATRIX_EXTENSIONS = (
    ".npy", ".npz", ".parquet", ".arrow", ".feather", ".h5", ".hdf5"
)
EXPECTED_API_SYMBOLS = (
    "EvaluationError",
    "OBS_KEYS",
    "LOD_STATUSES",
    "TF_STAR_STATUSES",
    "THRESHOLD_RULE_DESCRIPTION",
    "load_evaluation_config",
    "evaluate_calibration_and_test",
    "classify_lod_status",
    "probit_lod95",
    "attribute_false_negatives",
    "check_theoretical_zero",
    "compute_tf_star",
    "derive_evaluation_seeds",
)


def _export_checks():
    """Verify expected symbols, __all__ entries and public docstrings."""
    import lib.evaluation as evaluation

    missing_symbols = []
    missing_docs = []
    for name in EXPECTED_API_SYMBOLS:
        if not hasattr(evaluation, name):
            missing_symbols.append(name)
            continue
        obj = getattr(evaluation, name)
        if inspect.isfunction(obj) or inspect.isclass(obj):
            if not inspect.getdoc(obj):
                missing_docs.append(name)
    checks = {
        "all_expected_symbols_present": bool(not missing_symbols),
        "all_expected_in_all": bool(
            all(
                name in getattr(evaluation, "__all__", [])
                for name in EXPECTED_API_SYMBOLS
            )
        ),
        "all_public_callables_have_docstrings": bool(not missing_docs),
        "evaluation_error_subclasses_runtime_error": bool(
            issubclass(EvaluationError, RuntimeError)
        ),
        "lod_statuses_exact": bool(
            tuple(LOD_STATUSES)
            == ("ok", "boundary_gt_max", "boundary_lt_min", "not_estimable")
        ),
        "tf_star_statuses_exact": bool(
            tuple(TF_STAR_STATUSES)
            == ("ok", "crossing_out_of_range", "insufficient_points")
        ),
        "threshold_rule_nonempty": bool(
            isinstance(THRESHOLD_RULE_DESCRIPTION, str)
            and len(THRESHOLD_RULE_DESCRIPTION) > 0
        ),
        "model_ids_complete": bool(len(MODEL_IDS) == 8),
    }
    return checks, missing_symbols, missing_docs


def check_api_exports_finite_outputs(config, prior_checks):
    """Verify public API exports/docstrings, finite JSON and no large matrices."""
    export_checks, missing_symbols, missing_docs = _export_checks()
    converted = to_builtin(prior_checks)
    nonfinite = find_nonfinite(converted)
    try:
        json.dumps(converted, allow_nan=False)
        json_strict_ok = True
    except (TypeError, ValueError):
        json_strict_ok = False
    stage_files = sorted(os.listdir(config["stage05_abs"]))
    large_files = [
        name for name in stage_files
        if os.path.splitext(name)[1].lower() in MATRIX_EXTENSIONS
    ]
    temp_entries = sorted(os.listdir(config["temp_abs"]))
    data_checks = {
        "no_nonfinite_values_in_checks": bool(not nonfinite),
        "strict_json_serializable_checks": bool(json_strict_ok),
        "no_large_matrix_files_in_stage05": bool(not large_files),
    }
    checks = {**export_checks, **data_checks}
    metrics = {
        "expected_symbols": list(EXPECTED_API_SYMBOLS),
        "missing_symbols": missing_symbols,
        "missing_docstrings": missing_docs,
        "nonfinite_paths": nonfinite[:10],
        "stage05_top_level_files": stage_files,
        "stage05_large_matrix_files": large_files,
        "temp_entries": temp_entries,
        "checks": checks,
    }
    return {
        "name": "api_exports_finite_outputs_and_no_large_matrices",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
