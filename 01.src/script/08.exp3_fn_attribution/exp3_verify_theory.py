#!/usr/bin/env python3
# File     : exp3_verify_theory.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify independent 10k theory validation table coverage, seeds,
#            tolerance <=0.008 acceptance for M3a both UMI and summary.
# Inputs   : Persisted theory CSV and exp3_metadata.json payload.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_theory import check_theory_validation
# Notes    : Records any failed rows explicitly while requiring M3a both UMI.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError

from exp3_verify_common import (
    ID_TOLERANCE,
    THEORY_REQUIRED,
    close_enough,
    parse_bool_cell,
    parse_float_cell,
    parse_int_cell,
    parse_optional_float,
    read_csv_table,
    record_check,
    require_columns,
)

def _parse_theory_row(row, index, spec, seed_map):
    """Validate one theory validation CSV row; return parsed dict and errors."""
    errors = []
    label = "theory[{}]".format(index)
    try:
        tf_val = parse_float_cell(row.get("tf_ppm"), label + ".tf_ppm")
        k_val = parse_int_cell(row.get("K"), label + ".K")
        input_val = parse_float_cell(row.get("input_ng"), label + ".input_ng")
        umi = str(row.get("umi_mode", "")).strip()
        model = str(row.get("model", "")).strip()
        n_pos = parse_int_cell(row.get("n_pos"), label + ".n_pos")
        n_pz = parse_int_cell(row.get("n_physical_zero"), label + ".n_physical_zero")
        n_mp = parse_int_cell(row.get("n_molecule_present"), label + ".n_molecule_present")
        empirical = parse_float_cell(row.get("empirical_zero_prob"), label + ".empirical")
        theory = parse_float_cell(row.get("theoretical_zero_prob"), label + ".theory")
        pre = parse_float_cell(row.get("theoretical_zero_prob_pre_filter"), label + ".pre")
        abs_diff = parse_float_cell(row.get("abs_theory_minus_empirical"), label + ".abs_diff")
        tolerance = parse_float_cell(row.get("tolerance"), label + ".tolerance")
        passed = parse_bool_cell(row.get("passed"), label + ".passed")
        check_diff = parse_float_cell(row.get("check_theoretical_abs_diff"), label + ".check_diff")
        check_passed = parse_bool_cell(row.get("check_theoretical_passed"), label + ".check_passed")
        seed = parse_int_cell(row.get("seed"), label + ".seed")
        truth_diff = parse_optional_float(row.get("truth_vs_recomputed_max_abs_diff"),
                                          label + ".truth_diff")
    except EvaluationError as exc:
        return {}, [str(exc)]
    if abs(tf_val - float(spec["primary_tf_ppm"])) > ID_TOLERANCE:
        errors.append("{} tf_ppm mismatch".format(label))
    if k_val != int(spec["input_sensitivity_K"]):
        errors.append("{} K mismatch".format(label))
    if umi not in spec["umi_modes"] or model not in spec["models"]:
        errors.append("{} umi/model invalid".format(label))
    if n_pos != int(spec["n_theory_validation"]):
        errors.append("{} n_pos != n_theory_validation".format(label))
    if n_pz < 0 or n_mp < 0 or n_pz + n_mp != n_pos:
        errors.append("{} count split invalid".format(label))
    if abs(empirical - n_pz / float(n_pos)) > ID_TOLERANCE:
        errors.append("{} empirical != n_pz/n_pos".format(label))
    if theory < 0.0 or theory > 1.0 or pre < 0.0 or pre > 1.0:
        errors.append("{} theory out of [0,1]".format(label))
    if abs(abs_diff - abs(empirical - theory)) > ID_TOLERANCE:
        errors.append("{} abs_diff mismatch".format(label))
    if not close_enough(tolerance, spec["theory_tolerance"]):
        errors.append("{} tolerance mismatch".format(label))
    if not close_enough(check_diff, abs_diff):
        errors.append("{} check_theoretical_abs_diff mismatch".format(label))
    if truth_diff is None or truth_diff > 1e-9:
        errors.append("{} truth_vs_recomputed_max_abs_diff invalid".format(label))
    if passed != (abs_diff <= tolerance and check_passed):
        errors.append("{} passed flag inconsistent".format(label))
    expected_seed = seed_map.get(umi)
    if expected_seed is None or seed != expected_seed:
        errors.append("{} seed mismatch vs metadata".format(label))
    if not str(row.get("notes", "")).strip():
        errors.append("{} notes empty".format(label))
    parsed = {
        "tf_ppm": tf_val, "K": k_val, "input_ng": input_val, "umi_mode": umi,
        "model": model, "n_pos": n_pos, "n_physical_zero": n_pz,
        "n_molecule_present": n_mp, "empirical_zero_prob": empirical,
        "theoretical_zero_prob": theory,
        "theoretical_zero_prob_pre_filter": pre,
        "abs_theory_minus_empirical": abs_diff, "tolerance": tolerance,
        "passed": passed, "seed": seed,
        "check_theoretical_abs_diff": check_diff,
        "check_theoretical_passed": check_passed,
    }
    return parsed, errors


def _check_theory_summary(metadata, parsed_rows, spec):
    """Compare metadata.theory_validation against parsed primary rows."""
    summary = metadata.get("theory_validation")
    if not isinstance(summary, dict):
        return False, ["metadata theory_validation missing"]
    errors = []
    abs_values = [item["abs_theory_minus_empirical"] for item in parsed_rows]
    primary = {item["umi_mode"]: item for item in parsed_rows
               if item["model"] == spec["primary_model"]}
    m3a_ok = bool(
        len(primary) == len(spec["umi_modes"])
        and all(item["passed"] for item in primary.values())
        and all(item["passed"] for item in parsed_rows
                if item["model"] == spec["primary_model"])
    )
    all_passed = bool(parsed_rows) and all(item["passed"] for item in parsed_rows)
    if summary.get("n_rows") != len(parsed_rows):
        errors.append("theory n_rows mismatch")
    if summary.get("n_theory_validation") != int(spec["n_theory_validation"]):
        errors.append("theory n_theory_validation mismatch")
    if not close_enough(summary.get("tolerance"), spec["theory_tolerance"]):
        errors.append("theory tolerance mismatch")
    if summary.get("all_rows_passed") is not all_passed:
        errors.append("theory all_rows_passed mismatch")
    if summary.get("m3a_both_umi_passed") is not m3a_ok:
        errors.append("theory m3a_both_umi_passed mismatch")
    max_abs = max(abs_values) if abs_values else None
    if not close_enough(summary.get("max_abs_theory_minus_empirical"), max_abs):
        errors.append("theory max_abs mismatch")
    per_umi = summary.get("per_umi_primary", {})
    for umi, item in primary.items():
        got = per_umi.get(umi) if isinstance(per_umi, dict) else None
        if not isinstance(got, dict):
            errors.append("theory per_umi_primary missing {}".format(umi))
            continue
        fields = ("n_pos", "n_physical_zero", "empirical_zero_prob",
                  "theoretical_zero_prob", "theoretical_zero_prob_pre_filter",
                  "abs_theory_minus_empirical", "passed", "seed")
        for field in fields:
            if isinstance(item[field], float):
                if not close_enough(got.get(field), item[field]):
                    errors.append("theory per_umi {} {} mismatch".format(umi, field))
            elif got.get(field) != item[field]:
                errors.append("theory per_umi {} {} mismatch".format(umi, field))
    return (not errors), {"errors": errors, "m3a_ok": m3a_ok,
                          "all_passed": all_passed, "primary": primary}


def check_theory_validation(metadata, expected_spec, stage08_abs):
    """Verify 10k theory-validation schema, consistency, seeds and <=0.008 pass."""
    path = os.path.join(stage08_abs, "exp3_theory_validation.csv")
    fieldnames, raw_rows = read_csv_table(path, "exp3_theory_validation.csv")
    missing = require_columns(fieldnames, THEORY_REQUIRED, "exp3_theory_validation.csv")
    errors = []
    if missing:
        errors.append("theory missing required columns: {}".format(missing))
    seeds = metadata.get("seeds") if isinstance(metadata.get("seeds"), dict) else {}
    seed_map = {}
    for record in seeds.get("theory_validation", []) or []:
        try:
            seed_map[str(record.get("umi_mode"))] = int(record.get("seed"))
        except (TypeError, ValueError):
            continue
    expected_n = len(expected_spec["umi_modes"]) * len(expected_spec["models"])
    if len(raw_rows) != expected_n:
        errors.append("expected {} theory rows got {}".format(expected_n, len(raw_rows)))
    parsed_rows = []
    keys_seen = set()
    for index, row in enumerate(raw_rows):
        parsed, row_errors = _parse_theory_row(row, index, expected_spec, seed_map)
        errors.extend(row_errors)
        if parsed:
            key = (parsed["umi_mode"], parsed["model"])
            if key in keys_seen:
                errors.append("duplicate theory key {}".format(key))
            keys_seen.add(key)
            parsed_rows.append(parsed)
            if parsed["passed"]:
                if parsed["abs_theory_minus_empirical"] > expected_spec["theory_tolerance"] + ID_TOLERANCE:
                    errors.append("theory[{}] passed row exceeds tolerance".format(index))
    expected_keys = {
        (umi, model)
        for umi in expected_spec["umi_modes"]
        for model in expected_spec["models"]
    }
    if keys_seen != expected_keys:
        errors.append("theory coverage mismatch")
    primary_rows = {
        item["umi_mode"]: item for item in parsed_rows
        if item["model"] == expected_spec["primary_model"]
    }
    for umi in expected_spec["umi_modes"]:
        if umi not in primary_rows:
            errors.append("theory missing primary row for {}".format(umi))
        elif not primary_rows[umi]["passed"]:
            errors.append("theory primary row failed for {}".format(umi))
    summary_ok_raw = _check_theory_summary(metadata, parsed_rows, expected_spec)
    if isinstance(summary_ok_raw, tuple):
        summary_ok, summary_detail = summary_ok_raw
    else:
        summary_ok, summary_detail = bool(summary_ok_raw), {"errors": []}
    errors.extend(summary_detail.get("errors", []))
    failed_rows = [
        {"umi_mode": item["umi_mode"], "model": item["model"],
         "abs_diff": item["abs_theory_minus_empirical"], "passed": item["passed"]}
        for item in parsed_rows if not item["passed"]
    ]
    primary_metrics = {}
    for umi, item in primary_rows.items():
        primary_metrics[umi] = {
            "n_pos": item["n_pos"], "n_physical_zero": item["n_physical_zero"],
            "empirical_zero_prob": item["empirical_zero_prob"],
            "theoretical_zero_prob": item["theoretical_zero_prob"],
            "theoretical_zero_prob_pre_filter": item["theoretical_zero_prob_pre_filter"],
            "abs_theory_minus_empirical": item["abs_theory_minus_empirical"],
            "passed": item["passed"], "seed": item["seed"],
        }
    return record_check("theory_validation_10k", not errors, {
        "n_rows": len(raw_rows), "expected_rows": expected_n,
        "n_failed_rows": len(failed_rows), "failed_rows": failed_rows,
        "primary_metrics": primary_metrics,
        "summary_ok": summary_ok,
        "n_errors": len(errors), "errors": errors[:20],
    })


