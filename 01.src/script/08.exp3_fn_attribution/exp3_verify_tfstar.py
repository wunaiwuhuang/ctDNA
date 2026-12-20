#!/usr/bin/env python3
# File     : exp3_verify_tfstar.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Recompute all 50 TF* groups from main-table shares via
#            lib.evaluation.compute_tf_star, verify TF* CSV fields, main-row
#            tf_star_flag strings and metadata summary consistency.
# Inputs   : Persisted exp3_metadata.json, main CSV and TF* CSV.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_tfstar import check_tf_star
# Notes    : Non-ok statuses require empty tf_star_ppm; flags must match
#            status or tf_star=<repr(float)> exactly.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError, compute_tf_star

from exp3_verify_common import (
    TF_STAR_REQUIRED,
    close_enough,
    parse_float_cell,
    parse_int_cell,
    parse_optional_float,
    read_csv_table,
    record_check,
    require_columns,
)
from exp3_verify_main import _build_main_group_shares

TF_STATUSES = ("ok", "crossing_out_of_range", "insufficient_points")


def _parse_tf_star_rows(raw_rows, expected_spec):
    """Parse TF* CSV rows into keyed map with status/duplicate checks."""
    errors = []
    expected_n = (len(expected_spec["K_grid"]) * len(expected_spec["umi_modes"])
                  * len(expected_spec["models"]))
    if len(raw_rows) != expected_n:
        errors.append("expected {} TF* rows got {}".format(expected_n, len(raw_rows)))
    rows_by_key = {}
    for index, row in enumerate(raw_rows):
        label = "tf_star[{}]".format(index)
        try:
            key = (
                parse_int_cell(row.get("K"), label + ".K"),
                str(row.get("umi_mode", "")).strip(),
                str(row.get("model", "")).strip(),
            )
            status = str(row.get("tf_star_status", "")).strip()
            if status not in TF_STATUSES:
                errors.append("{} invalid status {}".format(label, status))
            if key in rows_by_key:
                errors.append("{} duplicate key".format(label))
            rows_by_key[key] = row
        except EvaluationError as exc:
            errors.append(str(exc))
    return rows_by_key, errors


def _compare_tf_star_group(key, row, entries, main_flags, errors):
    """Recompute one TF* group and compare CSV fields plus all main flags."""
    label = "tf_star[{}]".format(key)
    tfs = [item[0] for item in entries]
    shares_p = [item[1] for item in entries]
    shares_a = [item[2] for item in entries]
    try:
        result = compute_tf_star(tfs, shares_p, shares_a)
    except EvaluationError as exc:
        errors.append("{} compute_tf_star failed: {}".format(label, exc))
        return None, 0
    try:
        status = str(row.get("tf_star_status", "")).strip()
        value = parse_optional_float(row.get("tf_star_ppm"), label + ".tf_star_ppm")
        n_points = parse_int_cell(row.get("n_points"), label + ".n_points")
        n_valid = parse_int_cell(row.get("n_valid_points"), label + ".n_valid_points")
        n_dropped = parse_int_cell(row.get("n_dropped"), label + ".n_dropped")
        low = parse_optional_float(
            row.get("crossing_interval_low_ppm"), label + ".low"
        )
        high = parse_optional_float(
            row.get("crossing_interval_high_ppm"), label + ".high"
        )
    except EvaluationError as exc:
        errors.append(str(exc))
        return result, 0
    interval = result.get("crossing_interval")
    exp_low = None if interval is None else float(interval[0])
    exp_high = None if interval is None else float(interval[1])
    checks = [
        status == result["tf_star_status"],
        n_points == len(entries),
        n_valid == int(result["n_valid"]),
        n_dropped == int(result["n_dropped"]),
        close_enough(value, result["tf_star_ppm"]),
        close_enough(low, exp_low),
        close_enough(high, exp_high),
        (status == "ok") == (value is not None),
        status != "ok" or (value is not None and value > 0.0),
        bool(str(row.get("note", "")).strip()),
    ]
    if not all(checks):
        errors.append("{} TF* recompute mismatch checks={}".format(label, checks))
    if value is not None and status == "ok":
        expected_flag = "tf_star={}".format(repr(float(result["tf_star_ppm"])))
    else:
        expected_flag = result["tf_star_status"]
    flag_checked = 0
    for entry in entries:
        main_key = (key, round(entry[0], 9))
        if main_flags.get(main_key) != expected_flag:
            errors.append("{} main flag mismatch at tf={}".format(label, entry[0]))
        flag_checked += 1
    return result, flag_checked


def _check_tf_star_summary(metadata, rows_by_key, expected_spec):
    """Compare metadata.tf_star_summary counts and primary rows with CSV."""
    errors = []
    summary = (
        metadata.get("tf_star_summary")
        if isinstance(metadata.get("tf_star_summary"), dict) else {}
    )
    status_counts = {status: 0 for status in TF_STATUSES}
    for row in rows_by_key.values():
        status = str(row.get("tf_star_status", "")).strip()
        if status in status_counts:
            status_counts[status] += 1
    primary_rows = []
    for key in sorted(rows_by_key):
        if key[2] != expected_spec["primary_model"]:
            continue
        row = rows_by_key[key]
        primary_rows.append({
            "K": int(key[0]),
            "umi_mode": key[1],
            "tf_star_ppm": parse_optional_float(row.get("tf_star_ppm"), "primary.tf"),
            "tf_star_status": str(row.get("tf_star_status", "")).strip(),
        })
    umi_order = list(expected_spec["umi_modes"])
    primary_rows.sort(key=lambda item: (
        item["K"],
        umi_order.index(item["umi_mode"]) if item["umi_mode"] in umi_order else 99,
    ))
    summary_ok = bool(
        summary.get("n_groups") == len(rows_by_key)
        and summary.get("status_counts") == status_counts
        and summary.get("primary_model") == expected_spec["primary_model"]
        and len(summary.get("primary_model_results", [])) == len(primary_rows)
    )
    if summary_ok:
        for got, exp in zip(summary.get("primary_model_results", []), primary_rows):
            if not (
                int(got.get("K")) == exp["K"]
                and got.get("umi_mode") == exp["umi_mode"]
                and got.get("tf_star_status") == exp["tf_star_status"]
                and close_enough(got.get("tf_star_ppm"), exp["tf_star_ppm"])
            ):
                summary_ok = False
    if not summary_ok:
        errors.append("tf_star_summary mismatch")
    return errors, status_counts


def check_tf_star(metadata, expected_spec, stage08_abs):
    """Verify all TF* rows recomputed, main flags synchronized and summary."""
    path = os.path.join(stage08_abs, "exp3_tf_star.csv")
    fieldnames, raw_rows = read_csv_table(path, "exp3_tf_star.csv")
    missing = require_columns(fieldnames, TF_STAR_REQUIRED, "exp3_tf_star.csv")
    for extra in ("n_valid_points", "n_dropped",
                  "crossing_interval_low_ppm", "crossing_interval_high_ppm"):
        if extra not in fieldnames:
            missing.append(extra)
    errors = []
    if missing:
        errors.append("tf_star missing columns: {}".format(missing))
    rows_by_key, parse_errors = _parse_tf_star_rows(raw_rows, expected_spec)
    errors.extend(parse_errors)
    groups, main_flags = _build_main_group_shares(stage08_abs, expected_spec)
    recomputed = 0
    flag_checked = 0
    for key in sorted(rows_by_key):
        if key not in groups:
            errors.append("tf_star[{}] no main share group".format(key))
            continue
        result, n_flags = _compare_tf_star_group(
            key, rows_by_key[key], groups[key], main_flags, errors
        )
        flag_checked += n_flags
        if result is not None:
            recomputed += 1
    summary_errors, status_counts = _check_tf_star_summary(
        metadata, rows_by_key, expected_spec
    )
    errors.extend(summary_errors)
    expected_n = (len(expected_spec["K_grid"]) * len(expected_spec["umi_modes"])
                  * len(expected_spec["models"]))
    return record_check("tf_star_table_and_flags", not errors, {
        "n_rows": len(raw_rows), "expected_rows": expected_n,
        "n_groups_recomputed": recomputed,
        "status_counts": status_counts,
        "main_flags_checked": flag_checked,
        "summary_ok": not summary_errors,
        "n_errors": len(errors), "errors": errors[:20],
    })
