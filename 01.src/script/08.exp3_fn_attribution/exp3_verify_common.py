#!/usr/bin/env python3
# ============================================================================
# File     : exp3_verify_common.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Shared independent verification helpers: strict CSV parsing,
#            expected pipeline spec extraction, attribution row identity
#            validators and check-record helpers (no production generator use).
# Inputs   : Persisted CSV/JSON paths, pipeline/global params and row dicts.
# Outputs  : Parsed tables/values, error lists and check record dicts.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_common import read_csv_table, record_check
# Notes    : Raises EvaluationError on malformed files/inputs; tolerance is
#            1e-12 for FN identities and exact integer checks for counts.
# ============================================================================

from __future__ import annotations

import csv
import math
import os

from lib.evaluation import EvaluationError

ID_TOLERANCE = 1e-12
MAIN_COLUMNS = (
    "tf_ppm", "K", "umi_mode", "model", "n_pos", "n_physical_zero",
    "n_molecule_present", "fn_phys", "fn_algo", "tp_true", "lucky_fp",
    "fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
    "theoretical_zero_prob", "empirical_zero_prob", "share_phys",
    "share_algo", "tf_star_flag", "notes",
)
TF_STAR_REQUIRED = (
    "K", "umi_mode", "model", "tf_star_ppm", "tf_star_status", "n_points",
    "note",
)
INPUT_REQUIRED = (
    "tf_ppm", "K", "umi_mode", "input_ng", "model", "n_pos",
    "n_physical_zero", "n_molecule_present", "fn_phys", "fn_algo", "tp_true",
    "lucky_fp", "fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
    "theoretical_zero_prob", "empirical_zero_prob", "share_phys",
    "share_algo", "notes",
)
THEORY_REQUIRED = (
    "tf_ppm", "K", "umi_mode", "input_ng", "model", "n_pos",
    "n_physical_zero", "n_molecule_present", "empirical_zero_prob",
    "theoretical_zero_prob", "theoretical_zero_prob_pre_filter",
    "abs_theory_minus_empirical", "tolerance", "passed",
    "truth_vs_recomputed_max_abs_diff", "check_theoretical_abs_diff",
    "check_theoretical_passed", "seed", "notes",
)
CALIBRATION_REQUIRED = (
    "scope", "K", "input_ng", "umi_mode", "model", "n_cal", "n_test",
    "target_fpr", "threshold", "cal_fp", "cal_fpr", "test_fp", "test_fpr",
    "validation_band_low", "validation_band_high", "test_in_band",
    "calibration_leq_target", "predict_equals_score_gt_threshold",
    "threshold_recomputed_from_cal_scores", "test_scores_used_for_threshold",
    "threshold_source", "cal_seed", "test_seed", "notes",
)


def record_check(name, passed, metrics):
    """Return one verification check record with uniform schema."""
    return {"name": str(name), "passed": bool(passed), "metrics": metrics}


def require_columns(fieldnames, required, label, exact=False):
    """Return list of missing columns and raise if header empty/duplicated."""
    if fieldnames is None:
        raise EvaluationError("{} has no CSV header".format(label))
    if len(set(fieldnames)) != len(fieldnames):
        raise EvaluationError("{} CSV header has duplicate columns".format(label))
    missing = [col for col in required if col not in fieldnames]
    if exact and list(fieldnames) != list(required):
        raise EvaluationError(
            "{} column order mismatch: got {}".format(label, list(fieldnames))
        )
    return missing


def read_csv_table(path, label):
    """Read a CSV file into (fieldnames, rows) with non-empty row checks."""
    if not os.path.isfile(path):
        raise EvaluationError("{} file not found: {}".format(label, path))
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames
            rows = list(reader)
    except OSError as exc:
        raise EvaluationError("failed to read {}: {}".format(label, exc)) from exc
    if not fieldnames:
        raise EvaluationError("{} missing CSV header".format(label))
    if not rows:
        raise EvaluationError("{} has no data rows".format(label))
    return list(fieldnames), rows


def parse_int_cell(text, label):
    """Parse an integer CSV cell without accepting decimal strings."""
    raw = str(text).strip()
    if not raw:
        raise EvaluationError("{} is empty integer cell".format(label))
    try:
        value = int(raw)
    except ValueError as exc:
        raise EvaluationError("{} invalid integer: {!r}".format(label, raw)) from exc
    if str(value) != raw and not (raw.startswith("+") and str(value) == raw[1:]):
        if raw.lstrip("-").isdigit() is False:
            raise EvaluationError("{} invalid integer: {!r}".format(label, raw))
    return int(value)


def parse_float_cell(text, label):
    """Parse a finite float CSV cell."""
    raw = str(text).strip()
    if not raw:
        raise EvaluationError("{} is empty float cell".format(label))
    try:
        value = float(raw)
    except ValueError as exc:
        raise EvaluationError("{} invalid float: {!r}".format(label, raw)) from exc
    if not math.isfinite(value):
        raise EvaluationError("{} must be finite".format(label))
    return float(value)


def parse_optional_float(text, label):
    """Parse an optional float CSV cell; empty string maps to None."""
    raw = str(text).strip()
    if not raw:
        return None
    return parse_float_cell(raw, label)


def parse_bool_cell(text, label):
    """Parse lowercase/uppercase true/false/1/0 boolean CSV cell."""
    raw = str(text).strip().lower()
    if raw in ("true", "1"):
        return True
    if raw in ("false", "0"):
        return False
    raise EvaluationError("{} invalid boolean: {!r}".format(label, raw))


def _parse_attribution_values(row, label):
    """Parse required attribution count/rate/share/theory cells into a dict."""
    int_keys = (
        "n_pos", "n_physical_zero", "n_molecule_present", "fn_phys",
        "fn_algo", "tp_true", "lucky_fp",
    )
    float_keys = (
        "fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
        "theoretical_zero_prob", "empirical_zero_prob",
    )
    out = {}
    for key in int_keys:
        out[key] = parse_int_cell(row.get(key), "{}.{}".format(label, key))
    for key in float_keys:
        out[key] = parse_float_cell(row.get(key), "{}.{}".format(label, key))
    for key in ("share_phys", "share_algo"):
        out[key] = parse_optional_float(row.get(key), "{}.{}".format(label, key))
    return out


def validate_attribution_row(row, label, tol=ID_TOLERANCE):
    """Validate counts, FNR identities, conditional sensitivity and shares."""
    try:
        vals = _parse_attribution_values(row, label)
    except EvaluationError as exc:
        return {"errors": [str(exc)], "values": {}, "fn_total": None,
                "max_identity_error": None}
    errors = []
    for key in ("n_pos", "n_physical_zero", "n_molecule_present", "fn_phys",
                "fn_algo", "tp_true", "lucky_fp"):
        if vals[key] < 0:
            errors.append("{}: {} negative".format(label, key))
    if vals["n_pos"] <= 0:
        errors.append("{}: n_pos must be > 0".format(label))
    n_pos = vals["n_pos"]
    fn_total = vals["fn_phys"] + vals["fn_algo"]
    if n_pos != fn_total + vals["tp_true"] + vals["lucky_fp"]:
        errors.append("{}: count sum != n_pos".format(label))
    if vals["n_physical_zero"] != vals["fn_phys"] + vals["lucky_fp"]:
        errors.append("{}: physical_zero split failed".format(label))
    if vals["n_molecule_present"] != vals["fn_algo"] + vals["tp_true"]:
        errors.append("{}: molecule_present split failed".format(label))
    if vals["n_physical_zero"] + vals["n_molecule_present"] != n_pos:
        errors.append("{}: n_physical_zero + n_molecule_present != n_pos".format(label))
    denom = float(n_pos)
    rate_checks = {
        "fnr_total": fn_total / denom,
        "fnr_phys": vals["fn_phys"] / denom,
        "fnr_algo": vals["fn_algo"] / denom,
    }
    max_err = 0.0
    for key, expected in rate_checks.items():
        err = abs(vals[key] - expected)
        max_err = max(max_err, err)
        if err > tol:
            errors.append("{}: {} mismatch {:.3g}".format(label, key, err))
    sum_err = abs(vals["fnr_total"] - vals["fnr_phys"] - vals["fnr_algo"])
    max_err = max(max_err, sum_err)
    if sum_err > tol:
        errors.append("{}: FNR identity error {:.3g}".format(label, sum_err))
    expected_sens = (
        vals["tp_true"] / float(vals["n_molecule_present"])
        if vals["n_molecule_present"] > 0 else 0.0
    )
    if abs(vals["sens_cond"] - expected_sens) > tol:
        errors.append("{}: sens_cond mismatch".format(label))
    if abs(vals["empirical_zero_prob"] - vals["n_physical_zero"] / denom) > tol:
        errors.append("{}: empirical_zero_prob != n_physical_zero/n_pos".format(label))
    for key in ("theoretical_zero_prob", "empirical_zero_prob", "fnr_total",
                "fnr_phys", "fnr_algo", "sens_cond"):
        if vals[key] < -tol or vals[key] > 1.0 + tol:
            errors.append("{}: {} outside [0,1]".format(label, key))
    notes = str(row.get("notes", "")).strip()
    if not notes:
        errors.append("{}: notes empty".format(label))
    if fn_total == 0:
        if vals["share_phys"] is not None or vals["share_algo"] is not None:
            errors.append("{}: share must be empty when fn_total == 0".format(label))
        if "undefined" not in notes.lower() and "share" not in notes.lower():
            errors.append("{}: fn_total=0 note lacks share undefined".format(label))
    else:
        if vals["share_phys"] is None or vals["share_algo"] is None:
            errors.append("{}: share missing when fn_total > 0".format(label))
        else:
            exp_sp = rate_checks["fnr_phys"] / (fn_total / denom)
            exp_sa = rate_checks["fnr_algo"] / (fn_total / denom)
            err_sp = abs(vals["share_phys"] - exp_sp)
            err_sa = abs(vals["share_algo"] - exp_sa)
            sum_share = abs(vals["share_phys"] + vals["share_algo"] - 1.0)
            max_err = max(max_err, err_sp, err_sa, sum_share)
            if max(err_sp, err_sa, sum_share) > tol:
                errors.append("{}: share identity error".format(label))
    return {
        "errors": errors,
        "values": vals,
        "fn_total": int(fn_total),
        "max_identity_error": float(max_err),
    }


def build_expected_spec(pipeline, params):
    """Derive expected Exp3 spec from pipeline/global params independently.

    Mirrors the scientific contract fixed by workflow v1 and the task
    pre-registration: clean tumor-informed, wbc_depth=0, kappa=None, models
    M3a + M1b/M3b/M3c/M4b, grids from experiments.exp3, 10k/0.008 theory check.
    """
    exp3 = pipeline.get("experiments", {}).get("exp3", {})
    exp1_core = pipeline.get("experiments", {}).get("exp1", {}).get("core", {})
    depths = pipeline.get("wbc_filter", {}).get("mechanistic_depths", [])
    wbc_depth = min(int(value) for value in depths)
    clean_prev = pipeline.get("chip", {}).get("tumor_informed_clean_prevalence")
    main_input = float(pipeline.get("simulator", {}).get("default_input_ng"))
    primary_tf = float(exp3.get("primary_tf"))
    tf_grid = list(exp3.get("tf_phase_diagram_ppm", []))
    norm_tf = [int(v) if float(v).is_integer() else float(v) for v in tf_grid]
    return {
        "experiment": "exp3_fn_attribution",
        "scenario": {
            "tracking_mode": "tumor_informed",
            "regime": "clean",
            "wbc_depth": int(wbc_depth),
            "kappa": pipeline.get("overdispersion", {}).get("clean"),
            "overdispersion_kappa": None,
            "clean_chip_prevalence": float(clean_prev),
            "main_input_ng": main_input,
            "umi_modes": list(exp3.get("umi_modes", [])),
        },
        "primary_model": "M3a",
        "reference_models": ["M1b", "M3b", "M3c", "M4b"],
        "models": ["M3a", "M1b", "M3b", "M3c", "M4b"],
        "primary_tf": primary_tf,
        "primary_tf_ppm": primary_tf * 1e6,
        "tf_ppm_grid": norm_tf,
        "K_grid": [int(v) for v in exp3.get("K_grid", [])],
        "umi_modes": list(exp3.get("umi_modes", [])),
        "input_ng_grid": [float(v) for v in exp3.get("input_ng_grid", [])],
        "input_sensitivity_K": int(exp1_core.get("K")),
        "input_sensitivity_tf_ppm": primary_tf * 1e6,
        "target_fpr": float(params["target_fpr"]),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "n_theory_validation": 10000,
        "theory_tolerance": 0.008,
        "fpr_validation_band": [float(params["fpr_validation_band"][0]),
                                float(params["fpr_validation_band"][1])],
        "seed": int(params["seed"]),
    }


def close_enough(left, right, tol=1e-12):
    """Compare two optional numerics with None-aware absolute tolerance."""
    if left is None or right is None:
        return left is None and right is None
    return abs(float(left) - float(right)) <= tol


def check_expected_spec(actual, expected):
    """Return list of mismatched spec paths between metadata and expected."""
    mismatches = []
    if not isinstance(actual, dict):
        return ["exp3_spec not a mapping"]
    for key, value in expected.items():
        if key == "scenario":
            got = actual.get("scenario")
            if not isinstance(got, dict):
                mismatches.append("exp3_spec.scenario")
                continue
            for subkey, subvalue in value.items():
                if got.get(subkey) != subvalue:
                    mismatches.append("exp3_spec.scenario.{}".format(subkey))
        else:
            got = actual.get(key)
            if isinstance(value, list):
                if got != value:
                    mismatches.append("exp3_spec.{}".format(key))
            elif key == "theory_tolerance":
                if not close_enough(got, value):
                    mismatches.append("exp3_spec.{}".format(key))
            elif got != value:
                mismatches.append("exp3_spec.{}".format(key))
    return mismatches
