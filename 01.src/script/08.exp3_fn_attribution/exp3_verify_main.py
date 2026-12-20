#!/usr/bin/env python3
# File     : exp3_verify_main.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify 21-column 450-row main attribution table schema/coverage
#            and all FN count/rate/share/sensitivity/theory identities.
# Inputs   : Persisted exp3_metadata.json and exp3_fn_attribution.csv.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_main import check_main_table
# Notes    : Verifies identities within 1e-12 and summary consistency.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError

from exp3_verify_common import (
    MAIN_COLUMNS,
    close_enough,
    parse_float_cell,
    parse_int_cell,
    parse_optional_float,
    read_csv_table,
    record_check,
    require_columns,
    validate_attribution_row,
)

def _check_main_coverage(parsed_rows, expected_spec):
    """Verify main-table row count and exact grid/model key coverage."""
    expected_keys = set()
    for tf in expected_spec["tf_ppm_grid"]:
        for K in expected_spec["K_grid"]:
            for umi in expected_spec["umi_modes"]:
                for model in expected_spec["models"]:
                    expected_keys.add((float(tf), int(K), umi, model))
    errors = []
    keys = set()
    for row in parsed_rows:
        key = (float(row["tf_ppm"]), int(row["K"]), row["umi_mode"], row["model"])
        if key in keys:
            errors.append("duplicate main key {}".format(key))
        keys.add(key)
        if int(row["n_pos"]) != int(expected_spec["n_eval_per_grid"]):
            errors.append("row n_pos mismatch {}".format(key))
        if not str(row.get("tf_star_flag", "")).strip():
            errors.append("row tf_star_flag empty {}".format(key))
    if keys != expected_keys:
        errors.append("main coverage mismatch: missing={} extra={}".format(
            len(expected_keys - keys), len(keys - expected_keys)
        ))
    return errors


def check_main_table(metadata, expected_spec, stage08_abs):
    """Validate exact 21-column schema, 450-row coverage, identities and summary."""
    path = os.path.join(stage08_abs, "exp3_fn_attribution.csv")
    fieldnames, raw_rows = read_csv_table(path, "exp3_fn_attribution.csv")
    require_columns(fieldnames, MAIN_COLUMNS, "exp3_fn_attribution.csv", exact=True)
    expected_n = (len(expected_spec["tf_ppm_grid"]) * len(expected_spec["K_grid"])
                  * len(expected_spec["umi_modes"]) * len(expected_spec["models"]))
    errors = []
    if len(raw_rows) != expected_n:
        errors.append("expected {} rows got {}".format(expected_n, len(raw_rows)))
    parsed = []
    max_identity_error = 0.0
    n_share_undefined = 0
    n_theory_over = 0
    max_theory_diff = 0.0
    for index, row in enumerate(raw_rows):
        label = "main[{}]".format(index)
        try:
            tf_val = parse_float_cell(row.get("tf_ppm"), label + ".tf_ppm")
            k_val = parse_int_cell(row.get("K"), label + ".K")
            model = str(row.get("model", "")).strip()
            umi = str(row.get("umi_mode", "")).strip()
        except EvaluationError as exc:
            errors.append(str(exc))
            continue
        validation = validate_attribution_row(row, label)
        errors.extend(validation["errors"])
        if validation["fn_total"] is None:
            continue
        if validation["max_identity_error"] is not None:
            max_identity_error = max(max_identity_error, validation["max_identity_error"])
        row_values = validation["values"]
        parsed.append({
            "tf_ppm": tf_val, "K": k_val, "umi_mode": umi,
            "model": model, "n_pos": row_values["n_pos"],
            "tf_star_flag": str(row.get("tf_star_flag", "")).strip(),
        })
        if row_values["share_phys"] is None:
            n_share_undefined += 1
        diff = abs(row_values["empirical_zero_prob"] - row_values["theoretical_zero_prob"])
        max_theory_diff = max(max_theory_diff, diff)
        if diff > float(expected_spec["theory_tolerance"]):
            n_theory_over += 1
    errors.extend(_check_main_coverage(parsed, expected_spec))
    summary = metadata.get("main_table_summary") if isinstance(metadata.get("main_table_summary"), dict) else {}
    summary_ok = bool(
        summary.get("n_rows") == len(raw_rows)
        and summary.get("n_share_undefined_rows") == n_share_undefined
        and summary.get("n_theory_abs_diff_gt_tolerance_rows") == n_theory_over
        and close_enough(summary.get("max_abs_theory_minus_empirical"), max_theory_diff)
        and summary.get("identities_ok_all_rows") is True
    )
    if not summary_ok:
        errors.append("main_table_summary mismatch")
    return record_check("main_table_schema_and_identities", not errors, {
        "n_rows": len(raw_rows), "expected_rows": expected_n,
        "max_identity_error": float(max_identity_error),
        "n_share_undefined_rows": n_share_undefined,
        "n_theory_abs_diff_gt_tolerance_rows": n_theory_over,
        "max_abs_theory_minus_empirical": float(max_theory_diff),
        "summary_ok": summary_ok,
        "n_errors": len(errors), "errors": errors[:20],
    })



def _build_main_group_shares(stage08_abs, expected_spec):
    """Read main CSV and build ascending TF/share lists per (K, UMI, model)."""
    path = os.path.join(stage08_abs, "exp3_fn_attribution.csv")
    fieldnames, rows = read_csv_table(path, "exp3_fn_attribution.csv")
    require_columns(fieldnames, MAIN_COLUMNS, "exp3_fn_attribution.csv", exact=True)
    groups = {}
    flags = {}
    for row in rows:
        key = (int(parse_int_cell(row["K"], "main.K")),
               str(row["umi_mode"]).strip(), str(row["model"]).strip())
        entry = (
            parse_float_cell(row["tf_ppm"], "main.tf_ppm"),
            parse_optional_float(row["share_phys"], "main.share_phys"),
            parse_optional_float(row["share_algo"], "main.share_algo"),
        )
        groups.setdefault(key, []).append(entry)
        flags[(key, round(entry[0], 9))] = row["tf_star_flag"].strip()
    for key in groups:
        groups[key].sort(key=lambda item: item[0])
    return groups, flags


