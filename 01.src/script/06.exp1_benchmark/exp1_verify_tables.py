#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_tables.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent schema and value verification of exp1_lod95.csv,
#            exp1b_sensitivity.csv and exp1_calibration_fpr.csv against
#            workflow appendix B.2/B.3 and 05 evaluation rules.
# Inputs   : Evaluation config, stage06 results directory, CSV artifacts.
# Outputs  : Check result dicts {passed, summary, metrics} for 02 verifier.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_tables import check_exp1a_table
# Notes    : Verification re-parses CSV text independently; blanks encode
#            null values and NaN/Inf literals are rejected.
# ============================================================================

from __future__ import annotations

import os

from lib.callers import MODEL_IDS, THRESHOLD_RULE_DESCRIPTION
from exp1_verify_parse import (
    EXPECTED_CAL_COLUMNS,
    EXPECTED_EXP1A_COLUMNS,
    EXPECTED_EXP1B_COLUMNS,
    check_lod_status_fields,
    column_dicts,
    grid_limits,
    parse_bool,
    parse_exp1a_row,
    parse_exp1b_row,
    parse_int,
    parse_notes,
    parse_num,
    read_csv_table,
)


def exp1a_row_errors(parsed, config):
    """Return validation error strings for one parsed Exp1A row."""
    errors = []
    band = config["params"]["fpr_validation_band"]
    notes = parse_notes(parsed["notes"])
    if not parsed["notes"]:
        errors.append("notes empty")
    for required in ("fpr_test_in_band", "lod95_status_note", "probit_seed"):
        if required not in notes:
            errors.append("notes missing {}".format(required))
    if parsed["empirical_fpr_test"] is None or not (
        0.0 <= parsed["empirical_fpr_test"] <= 1.0
    ):
        errors.append("empirical_fpr_test out of range")
    if parsed["empirical_fpr_calibration"] is None or not (
        0.0 <= parsed["empirical_fpr_calibration"]
        <= float(config["params"]["target_fpr"]) + 1e-12
    ):
        errors.append("empirical_fpr_calibration exceeds target")
    in_band = float(band[0]) <= parsed["empirical_fpr_test"] <= float(band[1])
    if notes.get("fpr_test_in_band") != ("true" if in_band else "false"):
        errors.append("notes fpr_test_in_band mismatch")
    if notes.get("fpr_band_status") != (
        "in_band" if in_band else "out_of_band"
    ):
        errors.append("notes fpr_band_status mismatch")
    errors.extend(check_lod_status_fields(
        parsed, grid_limits(config), require_probit=True
    ))
    return errors


def check_exp1a_table(config, stage06_abs):
    """Verify exp1a CSV header, 16 rows, coverage, FPR and LoD rules."""
    path = os.path.join(stage06_abs, "exp1_lod95.csv")
    header, rows = read_csv_table(path, "exp1_lod95.csv")
    if tuple(header) != EXPECTED_EXP1A_COLUMNS:
        raise ValueError("exp1_lod95.csv header/order mismatch")
    if len(rows) != 16:
        raise ValueError("exp1_lod95.csv must have 16 rows, got {}".format(len(rows)))
    parsed_rows = []
    errors = []
    keys_seen = set()
    for index, raw in enumerate(column_dicts(header, rows)):
        label = "exp1a row {}".format(index + 1)
        parsed = parse_exp1a_row(raw, config, label)
        parsed_rows.append(parsed)
        key = (parsed["regime"], parsed["model"])
        if key in keys_seen:
            errors.append("duplicate row {}".format(key))
        keys_seen.add(key)
        errors.extend(
            "{}: {}".format(label, msg) for msg in exp1a_row_errors(parsed, config)
        )
    for regime in ("clean", "complex"):
        models = sorted(
            item["model"] for item in parsed_rows if item["regime"] == regime
        )
        if models != sorted(MODEL_IDS):
            errors.append("regime {} model coverage incomplete".format(regime))
    status_counts = {}
    for item in parsed_rows:
        status_counts[item["lod95_status"]] = (
            status_counts.get(item["lod95_status"], 0) + 1
        )
    band = config["params"]["fpr_validation_band"]
    in_band_count = sum(
        1 for item in parsed_rows
        if float(band[0]) <= item["empirical_fpr_test"] <= float(band[1])
    )
    metrics = {
        "n_rows": len(parsed_rows),
        "n_errors": len(errors),
        "errors": errors[:20],
        "status_counts": status_counts,
        "test_in_band_count": in_band_count,
    }
    summary = "exp1a schema/status rules: rows={} errors={}".format(
        len(parsed_rows), len(errors)
    )
    return {"passed": not errors, "summary": summary, "metrics": metrics}


def exp1b_row_errors(parsed, config):
    """Return validation error strings for one parsed Exp1B row."""
    errors = []
    if not parsed["notes"]:
        errors.append("notes empty")
    notes = parse_notes(parsed["notes"])
    for required in ("lod95_status_note", "probit_seed"):
        if required not in notes:
            errors.append("notes missing {}".format(required))
    errors.extend(check_lod_status_fields(
        parsed, grid_limits(config), require_probit=False
    ))
    return errors


def check_exp1b_table(config, stage06_abs):
    """Verify exp1b CSV header, full grid coverage, LoD/CI/status rules."""
    path = os.path.join(stage06_abs, "exp1b_sensitivity.csv")
    header, rows = read_csv_table(path, "exp1b_sensitivity.csv")
    if tuple(header) != EXPECTED_EXP1B_COLUMNS:
        raise ValueError("exp1b_sensitivity.csv header/order mismatch")
    secondary = config["pipeline"]["experiments"]["exp1"]["expansion_secondary"]
    expected_keys = set()
    for k_value in secondary["K_grid"]:
        for ng_value in secondary["input_ng_grid"]:
            for umi_mode in secondary["umi_modes"]:
                for model_id in MODEL_IDS:
                    expected_keys.add(
                        (int(k_value), float(ng_value), str(umi_mode), model_id)
                    )
    if len(rows) != len(expected_keys):
        raise ValueError(
            "exp1b row count {} != expected {}".format(
                len(rows), len(expected_keys)
            )
        )
    parsed_rows = []
    errors = []
    keys_seen = set()
    for index, raw in enumerate(column_dicts(header, rows)):
        label = "exp1b row {}".format(index + 1)
        parsed = parse_exp1b_row(raw, config, label)
        parsed_rows.append(parsed)
        key = (
            parsed["K"], parsed["input_ng"], parsed["umi_mode"],
            parsed["model"]
        )
        if key in keys_seen:
            errors.append("duplicate row {}".format(key))
        keys_seen.add(key)
        errors.extend(
            "{}: {}".format(label, msg)
            for msg in exp1b_row_errors(parsed, config)
        )
    missing = sorted(expected_keys - keys_seen)
    if missing:
        errors.append("missing grid combinations: {}".format(missing[:5]))
    status_counts = {}
    for item in parsed_rows:
        status_counts[item["lod95_status"]] = (
            status_counts.get(item["lod95_status"], 0) + 1
        )
    metrics = {
        "n_rows": len(parsed_rows),
        "n_expected_rows": len(expected_keys),
        "n_errors": len(errors),
        "errors": errors[:20],
        "status_counts": status_counts,
        "grid_coverage_ok": not missing,
    }
    summary = "exp1b schema/status rules: rows={} expected={} errors={}".format(
        len(parsed_rows), len(expected_keys), len(errors)
    )
    return {"passed": not errors, "summary": summary, "metrics": metrics}


def _parse_calibration_row(raw, label):
    """Parse one calibration CSV row into typed fields."""
    return {
        "experiment": raw["experiment"],
        "regime": raw["regime"],
        "K": parse_int(raw["K"], label + ".K"),
        "input_ng": parse_num(raw["input_ng"], label + ".input_ng"),
        "umi_mode": raw["umi_mode"],
        "model": raw["model"],
        "n_calibration_null": parse_int(
            raw["n_calibration_null"], label + ".n_cal"
        ),
        "n_test_null": parse_int(
            raw["n_test_null"], label + ".n_test", allow_none=True
        ),
        "target_fpr": parse_num(raw["target_fpr"], label + ".target_fpr"),
        "calibration_fp": parse_int(
            raw["calibration_fp"], label + ".cal_fp"
        ),
        "empirical_fpr_calibration": parse_num(
            raw["empirical_fpr_calibration"], label + ".cal_fpr"
        ),
        "threshold": parse_num(raw["threshold"], label + ".threshold"),
        "threshold_rule": raw["threshold_rule"],
        "calibration_seed": parse_int(
            raw["calibration_seed"], label + ".cal_seed"
        ),
        "test_seed": parse_int(
            raw["test_seed"], label + ".test_seed", allow_none=True
        ),
        "validation_band_low": parse_num(
            raw["validation_band_low"], label + ".band_low"
        ),
        "validation_band_high": parse_num(
            raw["validation_band_high"], label + ".band_high"
        ),
        "empirical_fpr_test": parse_num(
            raw["empirical_fpr_test"], label + ".test_fpr"
        ),
        "test_in_band": (
            None if raw["test_in_band"] == ""
            else parse_bool(raw["test_in_band"], label + ".test_in_band")
        ),
        "fpr_band_status": raw["fpr_band_status"],
        "notes": raw["notes"],
    }


def _calibration_row_errors(parsed, config, label):
    """Return validation errors for one parsed calibration CSV row."""
    errors = []
    if parsed["threshold_rule"] != THRESHOLD_RULE_DESCRIPTION:
        errors.append(label + " threshold_rule mismatch")
    if parsed["threshold"] is None:
        errors.append(label + " threshold blank")
    if parsed["empirical_fpr_calibration"] is None or parsed[
        "empirical_fpr_calibration"
    ] > float(config["params"]["target_fpr"]) + 1e-12:
        errors.append(label + " calibration FPR exceeds target")
    if parsed["experiment"] == "exp1a":
        expected_in = (
            float(parsed["validation_band_low"])
            <= parsed["empirical_fpr_test"]
            <= float(parsed["validation_band_high"])
        )
        if parsed["test_in_band"] != expected_in:
            errors.append(label + " test_in_band mismatch")
        if parsed["fpr_band_status"] != (
            "in_band" if expected_in else "out_of_band"
        ):
            errors.append(label + " fpr_band_status mismatch")
    elif parsed["experiment"] == "exp1b":
        if parsed["n_test_null"] is not None or parsed["test_seed"] is not None:
            errors.append(label + " exp1b must not have test null fields")
        if parsed["empirical_fpr_test"] is not None:
            errors.append(label + " exp1b empirical_fpr_test must be blank")
        if parsed["test_in_band"] is not None:
            errors.append(label + " exp1b test_in_band must be blank")
        if parsed["fpr_band_status"] != "not_evaluated":
            errors.append(label + " exp1b fpr_band_status must be not_evaluated")
    else:
        errors.append(label + " unknown experiment")
    return errors


def check_calibration_table(config, stage06_abs):
    """Verify optional calibration CSV schema, thresholds, FPR flags/seeds."""
    path = os.path.join(stage06_abs, "exp1_calibration_fpr.csv")
    header, rows = read_csv_table(path, "exp1_calibration_fpr.csv")
    if tuple(header) != EXPECTED_CAL_COLUMNS:
        raise ValueError("exp1_calibration_fpr.csv header/order mismatch")
    parsed_rows = []
    errors = []
    for index, raw in enumerate(column_dicts(header, rows)):
        label = "calib row {}".format(index + 1)
        parsed = _parse_calibration_row(raw, label)
        parsed_rows.append(parsed)
        errors.extend(_calibration_row_errors(parsed, config, label))
    exp1a_cal = [row for row in parsed_rows if row["experiment"] == "exp1a"]
    exp1b_cal = [row for row in parsed_rows if row["experiment"] == "exp1b"]
    secondary = config["pipeline"]["experiments"]["exp1"]["expansion_secondary"]
    expected_b = (
        len(secondary["K_grid"]) * len(secondary["input_ng_grid"])
        * len(secondary["umi_modes"]) * len(MODEL_IDS)
    )
    if len(exp1a_cal) != 16 or len(exp1b_cal) != expected_b:
        errors.append("calibration CSV row counts mismatch")
    metrics = {
        "n_rows": len(parsed_rows),
        "n_exp1a_rows": len(exp1a_cal),
        "n_exp1b_rows": len(exp1b_cal),
        "n_errors": len(errors),
        "errors": errors[:20],
    }
    summary = "calibration csv: rows={} exp1a={} exp1b={} errors={}".format(
        len(parsed_rows), len(exp1a_cal), len(exp1b_cal), len(errors)
    )
    return {"passed": not errors, "summary": summary, "metrics": metrics}
