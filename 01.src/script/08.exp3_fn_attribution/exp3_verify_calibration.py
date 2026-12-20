#!/usr/bin/env python3
# File     : exp3_verify_calibration.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify 90 calibration/test FPR records: coverage, calibration-
#            only threshold protocol flags, seed consistency with metadata,
#            in-band flag consistency and verbatim violation audit.
# Inputs   : Persisted exp3_calibration_fpr.csv and exp3_metadata.json.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_calibration import check_calibration_fpr
# Notes    : Sampling out-of-band test FPRs are audited explicitly and do not
#            by themselves fail the protocol check when properly recorded.
# ============================================================================

from __future__ import annotations

import math
import os

from lib.evaluation import EvaluationError

from exp3_verify_common import (
    CALIBRATION_REQUIRED,
    ID_TOLERANCE,
    close_enough,
    parse_bool_cell,
    parse_float_cell,
    parse_int_cell,
    read_csv_table,
    record_check,
    require_columns,
)


def _metadata_cal_seed_maps(metadata):
    """Build calibration/test seed maps keyed by scope/K/input/umi/model."""
    seeds = metadata.get("seeds") if isinstance(metadata.get("seeds"), dict) else {}
    maps = {}
    for section in ("calibration", "test"):
        out = {}
        for record in seeds.get(section, []) or []:
            try:
                key = (
                    str(record.get("scope")),
                    int(record.get("K")),
                    round(float(record.get("input_ng")), 6),
                    str(record.get("umi_mode")),
                    str(record.get("model")),
                )
                out[key] = int(record.get("seed"))
            except (TypeError, ValueError):
                continue
        maps[section] = out
    return maps


def _parse_calibration_row(row, label):
    """Parse all required calibration CSV cells into a typed dictionary."""
    try:
        return {
            "scope": str(row.get("scope", "")).strip(),
            "K": parse_int_cell(row.get("K"), label + ".K"),
            "input_ng": parse_float_cell(row.get("input_ng"), label + ".input_ng"),
            "umi_mode": str(row.get("umi_mode", "")).strip(),
            "model": str(row.get("model", "")).strip(),
            "n_cal": parse_int_cell(row.get("n_cal"), label + ".n_cal"),
            "n_test": parse_int_cell(row.get("n_test"), label + ".n_test"),
            "target_fpr": parse_float_cell(row.get("target_fpr"), label + ".target_fpr"),
            "threshold": parse_float_cell(row.get("threshold"), label + ".threshold"),
            "cal_fp": parse_int_cell(row.get("cal_fp"), label + ".cal_fp"),
            "cal_fpr": parse_float_cell(row.get("cal_fpr"), label + ".cal_fpr"),
            "test_fp": parse_int_cell(row.get("test_fp"), label + ".test_fp"),
            "test_fpr": parse_float_cell(row.get("test_fpr"), label + ".test_fpr"),
            "low": parse_float_cell(row.get("validation_band_low"), label + ".low"),
            "high": parse_float_cell(row.get("validation_band_high"), label + ".high"),
            "in_band": parse_bool_cell(row.get("test_in_band"), label + ".in_band"),
            "calibration_leq_target": parse_bool_cell(
                row.get("calibration_leq_target"), label + ".leq"
            ),
            "predict_equals_score_gt_threshold": parse_bool_cell(
                row.get("predict_equals_score_gt_threshold"), label + ".pred_eq"
            ),
            "threshold_recomputed_from_cal_scores": parse_bool_cell(
                row.get("threshold_recomputed_from_cal_scores"), label + ".thr_recomp"
            ),
            "test_scores_used_for_threshold": parse_bool_cell(
                row.get("test_scores_used_for_threshold"), label + ".test_used"
            ),
            "threshold_source": str(row.get("threshold_source", "")).strip(),
            "cal_seed": parse_int_cell(row.get("cal_seed"), label + ".cal_seed"),
            "test_seed": parse_int_cell(row.get("test_seed"), label + ".test_seed"),
            "notes": str(row.get("notes", "")).strip(),
        }
    except EvaluationError as exc:
        return {"_parse_error": str(exc)}


def _validate_calibration_flags(item, spec, label):
    """Validate counts, band, calibration-only flags and note rules."""
    errors = []
    if item["scope"] not in ("main", "input_sensitivity"):
        errors.append("{} scope invalid".format(label))
    if (item["n_cal"] != int(spec["n_calibration_null"])
            or item["n_test"] != int(spec["n_test_null"])):
        errors.append("{} cohort size mismatch".format(label))
    if not close_enough(item["target_fpr"], spec["target_fpr"]):
        errors.append("{} target_fpr mismatch".format(label))
    if not (close_enough(item["low"], spec["fpr_validation_band"][0])
            and close_enough(item["high"], spec["fpr_validation_band"][1])):
        errors.append("{} validation band mismatch".format(label))
    if (item["cal_fp"] < 0 or item["cal_fp"] > item["n_cal"]
            or item["test_fp"] < 0 or item["test_fp"] > item["n_test"]):
        errors.append("{} fp count invalid".format(label))
    if abs(item["cal_fpr"] - item["cal_fp"] / float(item["n_cal"])) > ID_TOLERANCE:
        errors.append("{} cal_fpr != cal_fp/n_cal".format(label))
    if abs(item["test_fpr"] - item["test_fp"] / float(item["n_test"])) > ID_TOLERANCE:
        errors.append("{} test_fpr != test_fp/n_test".format(label))
    if item["cal_fp"] > int(math.floor(item["target_fpr"] * item["n_cal"])):
        errors.append("{} cal_fp exceeds floor(target*n_cal)".format(label))
    if (not item["calibration_leq_target"]
            or item["cal_fpr"] > item["target_fpr"] + ID_TOLERANCE):
        errors.append("{} calibration_leq_target failed".format(label))
    if not item["predict_equals_score_gt_threshold"]:
        errors.append("{} predict rule flag false".format(label))
    if not item["threshold_recomputed_from_cal_scores"]:
        errors.append("{} threshold recompute flag false".format(label))
    if item["test_scores_used_for_threshold"] is not False:
        errors.append("{} test_scores_used_for_threshold not false".format(label))
    if item["threshold_source"] != "calibration_null_only":
        errors.append("{} threshold source invalid".format(label))
    if item["in_band"] != (item["low"] <= item["test_fpr"] <= item["high"]):
        errors.append("{} test_in_band inconsistent".format(label))
    if not item["notes"]:
        errors.append("{} notes empty".format(label))
    if not item["in_band"] and "out_of_band" not in item["notes"].lower():
        errors.append("{} out-of-band note missing".format(label))
    return errors


def _check_calibration_row(row, index, spec, seed_maps):
    """Validate one calibration CSV row including seed-match checks."""
    label = "calibration[{}]".format(index)
    parsed = _parse_calibration_row(row, label)
    if "_parse_error" in parsed:
        return {}, [parsed["_parse_error"]]
    errors = _validate_calibration_flags(parsed, spec, label)
    key = (
        parsed["scope"], parsed["K"], round(parsed["input_ng"], 6),
        parsed["umi_mode"], parsed["model"],
    )
    if seed_maps.get("calibration", {}).get(key) != parsed["cal_seed"]:
        errors.append("{} cal_seed mismatch vs metadata".format(label))
    if seed_maps.get("test", {}).get(key) != parsed["test_seed"]:
        errors.append("{} test_seed mismatch vs metadata".format(label))
    if parsed["cal_seed"] == parsed["test_seed"]:
        errors.append("{} cal_seed == test_seed".format(label))
    return parsed, errors


def _expected_calibration_keys(spec):
    """Build expected 90 calibration condition/model coverage keys."""
    keys = set()
    scopes = (
        ("main", spec["K_grid"], [spec["scenario"]["main_input_ng"]]),
        ("input_sensitivity", [spec["input_sensitivity_K"]],
         spec["input_ng_grid"]),
    )
    for scope, k_values, inputs in scopes:
        for K in k_values:
            for inp in inputs:
                for umi in spec["umi_modes"]:
                    for model in spec["models"]:
                        keys.add((scope, int(K), round(float(inp), 6),
                                  umi, model))
    return keys


def _calibration_protocol_and_violations(parsed_rows):
    """Compute protocol flags and verbatim out-of-band violation records."""
    flags = {
        "calibration_leq_target_all": all(
            item["calibration_leq_target"] for item in parsed_rows
        ),
        "predict_equals_score_gt_threshold_all": all(
            item["predict_equals_score_gt_threshold"] for item in parsed_rows
        ),
        "threshold_recomputed_from_cal_scores_all": all(
            item["threshold_recomputed_from_cal_scores"] for item in parsed_rows
        ),
        "test_scores_used_for_threshold_none": all(
            not item["test_scores_used_for_threshold"] for item in parsed_rows
        ),
        "threshold_source_calibration_null_only_all": all(
            item["threshold_source"] == "calibration_null_only"
            for item in parsed_rows
        ),
    }
    violations = []
    for item in parsed_rows:
        if not item["in_band"]:
            violations.append({
                "scope": item["scope"], "K": item["K"],
                "input_ng": item["input_ng"], "umi_mode": item["umi_mode"],
                "model": item["model"], "test_fpr": item["test_fpr"],
                "test_fp": item["test_fp"],
                "validation_band_low": item["low"],
                "validation_band_high": item["high"],
                "cal_seed": item["cal_seed"], "test_seed": item["test_seed"],
            })
    return flags, violations


def _compare_calibration_summary(metadata, parsed_rows, flags, violations):
    """Compare metadata.calibration_fpr_summary with recomputed audit values."""
    errors = []
    n_in = sum(1 for item in parsed_rows if item["in_band"])
    summary = metadata.get("calibration_fpr_summary")
    if not isinstance(summary, dict):
        return ["metadata calibration_fpr_summary missing"], n_in
    expected = {
        "n_records": len(parsed_rows),
        "n_main": sum(1 for item in parsed_rows if item["scope"] == "main"),
        "n_input_sensitivity": sum(
            1 for item in parsed_rows if item["scope"] == "input_sensitivity"
        ),
        "n_test_in_band": n_in,
        "n_out_of_band": len(parsed_rows) - n_in,
        "all_test_fpr_in_band": n_in == len(parsed_rows),
        "protocol_checks": flags,
        "protocol_all_ok": all(flags.values()),
    }
    for key, value in expected.items():
        if summary.get(key) != value:
            errors.append("calibration summary {} mismatch".format(key))
    if summary.get("violations") != violations:
        errors.append("calibration summary violations mismatch")
    return errors, n_in


def check_calibration_fpr(metadata, expected_spec, stage08_abs):
    """Verify 90 calibration records, protocol flags, seeds and FPR band audit."""
    path = os.path.join(stage08_abs, "exp3_calibration_fpr.csv")
    fieldnames, raw_rows = read_csv_table(path, "exp3_calibration_fpr.csv")
    missing = require_columns(
        fieldnames, CALIBRATION_REQUIRED, "exp3_calibration_fpr.csv"
    )
    errors = []
    if missing:
        errors.append("calibration missing required columns: {}".format(missing))
    if "elapsed_s" not in fieldnames:
        errors.append("calibration missing elapsed_s column")
    seed_maps = _metadata_cal_seed_maps(metadata)
    expected_keys = _expected_calibration_keys(expected_spec)
    if len(raw_rows) != len(expected_keys):
        errors.append("expected {} calibration rows got {}".format(
            len(expected_keys), len(raw_rows)
        ))
    parsed_rows = []
    keys_seen = set()
    for index, row in enumerate(raw_rows):
        parsed, row_errors = _check_calibration_row(
            row, index, expected_spec, seed_maps
        )
        errors.extend(row_errors)
        if parsed:
            key = (
                parsed["scope"], parsed["K"], round(parsed["input_ng"], 6),
                parsed["umi_mode"], parsed["model"],
            )
            if key in keys_seen:
                errors.append("duplicate calibration key {}".format(key))
            keys_seen.add(key)
            parsed_rows.append(parsed)
    if keys_seen != expected_keys:
        errors.append("calibration coverage mismatch: missing={} extra={}".format(
            len(expected_keys - keys_seen), len(keys_seen - expected_keys)
        ))
    flags, violations = _calibration_protocol_and_violations(parsed_rows)
    summary_errors, n_in = _compare_calibration_summary(
        metadata, parsed_rows, flags, violations
    )
    errors.extend(summary_errors)
    if not all(flags.values()):
        errors.append("calibration protocol flags failed")
    return record_check("calibration_fpr_protocol_and_audit", not errors, {
        "n_rows": len(raw_rows), "expected_rows": len(expected_keys),
        "coverage_ok": keys_seen == expected_keys,
        "n_test_in_band": n_in,
        "n_out_of_band": len(parsed_rows) - n_in,
        "all_test_fpr_in_band": n_in == len(parsed_rows),
        "protocol_checks": flags,
        "violations": violations,
        "n_errors": len(errors), "errors": errors[:20],
    })
