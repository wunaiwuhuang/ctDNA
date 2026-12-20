#!/usr/bin/env python3
# File     : exp3_verify_input.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify 40-row input sensitivity coverage, identities, thresholds
#            against calibration records and metadata summary consistency.
# Inputs   : Persisted input/theory metadata, calibration CSV and input CSV.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_input import check_input_sensitivity
# Notes    : Required column subset; values checked against calibration CSV.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError

from exp3_verify_common import (
    CALIBRATION_REQUIRED,
    ID_TOLERANCE,
    INPUT_REQUIRED,
    close_enough,
    parse_float_cell,
    parse_int_cell,
    read_csv_table,
    record_check,
    require_columns,
    validate_attribution_row,
)

def _read_calibration_thresholds(stage08_abs):
    """Read calibration CSV and return threshold map and parsed row maps."""
    path = os.path.join(stage08_abs, "exp3_calibration_fpr.csv")
    fieldnames, rows = read_csv_table(path, "exp3_calibration_fpr.csv")
    missing = require_columns(fieldnames, CALIBRATION_REQUIRED, "exp3_calibration_fpr.csv")
    thresholds = {}
    for row in rows:
        key = (
            str(row.get("scope", "")).strip(),
            int(parse_int_cell(row.get("K"), "cal.K")),
            round(parse_float_cell(row.get("input_ng"), "cal.input_ng"), 6),
            str(row.get("umi_mode", "")).strip(),
            str(row.get("model", "")).strip(),
        )
        thresholds[key] = parse_float_cell(row.get("threshold"), "cal.threshold")
    return thresholds, missing


def _check_input_row(row, index, spec, thresholds):
    """Validate one input-sensitivity CSV row and return (parsed, errors)."""
    errors = []
    label = "input[{}]".format(index)
    try:
        tf_val = parse_float_cell(row.get("tf_ppm"), label + ".tf_ppm")
        k_val = parse_int_cell(row.get("K"), label + ".K")
        input_val = parse_float_cell(row.get("input_ng"), label + ".input_ng")
        umi = str(row.get("umi_mode", "")).strip()
        model = str(row.get("model", "")).strip()
        thr_val = parse_float_cell(row.get("threshold"), label + ".threshold")
    except EvaluationError as exc:
        return {}, [str(exc)]
    if abs(tf_val - float(spec["input_sensitivity_tf_ppm"])) > ID_TOLERANCE:
        errors.append("{} tf_ppm mismatch".format(label))
    if k_val != int(spec["input_sensitivity_K"]):
        errors.append("{} K mismatch".format(label))
    if input_val not in [float(v) for v in spec["input_ng_grid"]]:
        errors.append("{} input_ng not in grid".format(label))
    if umi not in spec["umi_modes"] or model not in spec["models"]:
        errors.append("{} umi/model invalid".format(label))
    validation = validate_attribution_row(row, label)
    errors.extend(validation["errors"])
    if not errors and validation["values"]["n_pos"] != int(spec["n_eval_per_grid"]):
        errors.append("{} n_pos mismatch".format(label))
    cal_key = ("input_sensitivity", k_val, round(input_val, 6), umi, model)
    if cal_key not in thresholds:
        errors.append("{} missing calibration threshold row".format(label))
    elif not close_enough(thr_val, thresholds[cal_key]):
        errors.append("{} threshold differs from calibration CSV".format(label))
    parsed = {
        "tf_ppm": tf_val, "K": k_val, "input_ng": input_val,
        "umi_mode": umi, "model": model, "threshold": thr_val,
        "values": validation["values"], "fn_total": validation["fn_total"],
        "max_identity_error": validation["max_identity_error"],
    }
    return parsed, errors


def _check_input_summary(metadata, parsed_rows, spec):
    """Compare metadata.input_sensitivity summary with parsed CSV metrics."""
    summary = metadata.get("input_sensitivity")
    if not isinstance(summary, dict):
        return False, ["metadata input_sensitivity missing"]
    errors = []
    n_share_undefined = sum(1 for item in parsed_rows
                            if item["values"].get("share_phys") is None)
    if summary.get("n_rows") != len(parsed_rows):
        errors.append("input n_rows mismatch")
    if summary.get("input_ng_grid") != list(spec["input_ng_grid"]):
        errors.append("input grid mismatch")
    if summary.get("umi_modes") != list(spec["umi_modes"]):
        errors.append("input umi_modes mismatch")
    if summary.get("models") != list(spec["models"]):
        errors.append("input models mismatch")
    if summary.get("K") != int(spec["input_sensitivity_K"]):
        errors.append("input K mismatch")
    if summary.get("n_share_undefined_rows") != n_share_undefined:
        errors.append("input share undefined count mismatch")
    primary_rows = [item for item in parsed_rows
                    if item["model"] == spec["primary_model"]]
    if len(summary.get("primary_model_summary", [])) != len(primary_rows):
        errors.append("input primary summary length mismatch")
        return False, errors
    keys = ("input_ng", "umi_mode", "threshold", "n_pos", "n_physical_zero",
            "fn_phys", "fn_algo", "tp_true", "lucky_fp", "fnr_total",
            "fnr_phys", "fnr_algo", "sens_cond", "theoretical_zero_prob",
            "empirical_zero_prob")
    for got, item in zip(summary.get("primary_model_summary", []), primary_rows):
        vals = item["values"]
        expected = {
            "input_ng": item["input_ng"], "umi_mode": item["umi_mode"],
            "threshold": item["threshold"], "n_pos": vals["n_pos"],
            "n_physical_zero": vals["n_physical_zero"],
            "fn_phys": vals["fn_phys"], "fn_algo": vals["fn_algo"],
            "tp_true": vals["tp_true"], "lucky_fp": vals["lucky_fp"],
            "fnr_total": vals["fnr_total"], "fnr_phys": vals["fnr_phys"],
            "fnr_algo": vals["fnr_algo"], "sens_cond": vals["sens_cond"],
            "theoretical_zero_prob": vals["theoretical_zero_prob"],
            "empirical_zero_prob": vals["empirical_zero_prob"],
        }
        for key in keys:
            if isinstance(expected[key], float):
                if not close_enough(got.get(key), expected[key]):
                    errors.append("input primary summary {} mismatch".format(key))
            elif got.get(key) != expected[key]:
                errors.append("input primary summary {} mismatch".format(key))
        if not close_enough(got.get("share_phys"), vals["share_phys"]):
            errors.append("input primary summary share_phys mismatch")
        if not close_enough(got.get("share_algo"), vals["share_algo"]):
            errors.append("input primary summary share_algo mismatch")
    return not errors, errors


def check_input_sensitivity(metadata, expected_spec, stage08_abs):
    """Verify 40-row input sensitivity coverage, identities, thresholds, summary."""
    path = os.path.join(stage08_abs, "exp3_input_sensitivity.csv")
    fieldnames, raw_rows = read_csv_table(path, "exp3_input_sensitivity.csv")
    missing = require_columns(fieldnames, INPUT_REQUIRED, "exp3_input_sensitivity.csv")
    errors = []
    if missing:
        errors.append("input missing required columns: {}".format(missing))
    if "threshold" not in fieldnames:
        errors.append("input missing threshold column")
    thresholds, cal_missing = _read_calibration_thresholds(stage08_abs)
    if cal_missing:
        errors.append("calibration CSV missing columns: {}".format(cal_missing))
    expected_n = (len(expected_spec["input_ng_grid"]) * len(expected_spec["umi_modes"])
                  * len(expected_spec["models"]))
    if len(raw_rows) != expected_n:
        errors.append("expected {} input rows got {}".format(expected_n, len(raw_rows)))
    parsed_rows = []
    keys_seen = set()
    max_identity_error = 0.0
    for index, row in enumerate(raw_rows):
        parsed, row_errors = _check_input_row(
            row, index, expected_spec, thresholds
        )
        errors.extend(row_errors)
        if parsed:
            key = (round(parsed["input_ng"], 6), parsed["umi_mode"], parsed["model"])
            if key in keys_seen:
                errors.append("duplicate input key {}".format(key))
            keys_seen.add(key)
            parsed_rows.append(parsed)
            if parsed["max_identity_error"] is not None:
                max_identity_error = max(max_identity_error,
                                         parsed["max_identity_error"])
    expected_keys = {
        (round(float(inp), 6), umi, model)
        for inp in expected_spec["input_ng_grid"]
        for umi in expected_spec["umi_modes"]
        for model in expected_spec["models"]
    }
    if keys_seen != expected_keys:
        errors.append("input coverage mismatch")
    summary_ok, summary_errors = _check_input_summary(
        metadata, parsed_rows, expected_spec
    )
    errors.extend(summary_errors)
    return record_check("input_sensitivity_coverage", not errors, {
        "n_rows": len(raw_rows), "expected_rows": expected_n,
        "coverage_ok": keys_seen == expected_keys,
        "max_identity_error": float(max_identity_error),
        "summary_ok": summary_ok,
        "n_errors": len(errors), "errors": errors[:20],
    })


