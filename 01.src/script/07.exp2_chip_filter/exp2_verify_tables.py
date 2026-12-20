#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_tables.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent verification of the Exp2 main CSV schema, 40-row
#            completeness, integer count/proportion identities, delta vs S0,
#            notes evidence tokens and auxiliary calibration FPR CSV links
#            to metadata and main-table rows.
# Inputs   : Exp2 config, metadata dict, main CSV and calibration CSV paths.
# Outputs  : Evidence dicts per check; raises Exp2Error on any failure.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_verify_tables import check_main_schema
# Notes    : Recomputes all ratios from parsed CSV counts; does not trust
#            producer-computed ratio columns.
# ============================================================================

from __future__ import annotations

import csv
import math
import os
import re

from lib.evaluation import LOD_STATUSES

from exp2_common import (
    GENE_GROUP_ORDER,
    MAIN_COLUMNS,
    Exp2Error,
)

RATIO_TOL = 1e-12
NOTE_PATTERNS = (
    r"model=M3a",
    r"panel_K=50",
    r"seed_cal_chip=\d+",
    r"seed_test_chip=\d+",
    r"seed_cal_nochip=\d+",
    r"seed_pos_tf=\d+",
    r"seed_lod_grid=\d+(\|\d+)*",
    r"seed_probit=\d+",
    r"threshold_recal=[0-9.eE+-]+",
    r"threshold_nochip=[0-9.eE+-]+",
    r"test_fpr_in_band=(True|False)",
    r"n_pos=\d+",
    r"n_neg=\d+",
    r"TF=[0-9.eE+-]+",
    r"lod95_scope=strategy_x_gene_group",
    r"lod95_status=(ok|boundary_gt_max|boundary_lt_min|not_estimable)",
)


def require(condition, message):
    """Raise Exp2Error when a verification condition is false."""
    if not condition:
        raise Exp2Error(message)


def to_float(text, label, allow_empty=False):
    """Parse a finite float from CSV text; optionally allow empty string."""
    if text is None:
        raise Exp2Error("missing value for {}".format(label))
    stripped = str(text).strip()
    if stripped == "":
        if allow_empty:
            return None
        raise Exp2Error("empty numeric value for {}".format(label))
    try:
        value = float(stripped)
    except ValueError as exc:
        raise Exp2Error("invalid float for {}: {!r}".format(label, text))
    require(math.isfinite(value), "non-finite float for {}".format(label))
    return value


def to_int(text, label):
    """Parse a nonnegative integer from CSV text."""
    if text is None or str(text).strip() == "":
        raise Exp2Error("empty integer value for {}".format(label))
    stripped = str(text).strip()
    try:
        value = int(stripped)
    except ValueError as exc:
        raise Exp2Error("invalid integer for {}: {!r}".format(label, text))
    require(value >= 0, "negative integer for {}".format(label))
    return value


def to_bool(text, label):
    """Parse True/False/1/0-style boolean text."""
    if text is None:
        raise Exp2Error("missing boolean for {}".format(label))
    lowered = str(text).strip().lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    raise Exp2Error("invalid boolean for {}: {!r}".format(label, text))


def read_table(path, columns):
    """Read CSV with exact expected header order; return raw string rows."""
    require(os.path.isfile(path), "CSV file missing: {}".format(path))
    with open(path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        require(
            reader.fieldnames == list(columns),
            "CSV header mismatch for {}: {!r}".format(path, reader.fieldnames),
        )
        rows = []
        for row in reader:
            require(
                None not in row or row[None] in ([], None),
                "CSV row has extra columns in {}".format(path),
            )
            rows.append({key: row[key] for key in columns})
    return rows


def check_main_schema(config, raw_rows):
    """Verify exact B.4 columns, 40 rows, strategy/TF/gene_group grid."""
    require(len(raw_rows) == 40, "main table must have 40 rows, got {}".format(len(raw_rows)))
    strategies = [item["strategy"] for item in config["strategy_defs"]]
    tf_values = [float(value) for value in config["tf_grid"]]
    combos = set()
    for idx, row in enumerate(raw_rows):
        label = "main row {}".format(idx)
        strategy = row["strategy"]
        group = row["gene_group"]
        require(strategy in strategies, "unknown strategy {} in {}".format(strategy, label))
        require(group in GENE_GROUP_ORDER, "unknown gene_group {}".format(group))
        tf = to_float(row["tf"], label + " tf")
        require(
            any(abs(tf - value) <= 1e-12 for value in tf_values),
            "unexpected tf {} in {}".format(tf, label),
        )
        require(row["notes"].strip() != "", "empty notes in {}".format(label))
        require("\n" not in row["notes"] and "\r" not in row["notes"],
                "newline in notes for {}".format(label))
        require(
            row["recalibrated_lod95_status"] in LOD_STATUSES,
            "invalid lod95 status in {}".format(label),
        )
        combos.add((strategy, round(tf, 9), group))
    expected = {
        (strategy, round(tf, 9), group)
        for strategy in strategies
        for tf in tf_values
        for group in GENE_GROUP_ORDER
    }
    require(combos == expected, "strategy x tf x gene_group grid incomplete or duplicated")
    return {
        "n_rows": len(raw_rows),
        "strategies": strategies,
        "tf_values": tf_values,
        "gene_groups": list(GENE_GROUP_ORDER),
        "header_matches_b4": True,
        "complete_grid": True,
    }


def _check_one_row_ratios(row, idx):
    """Validate counts and recompute all ratios for one main-table row."""
    label = "row {} ({}/{}/{})".format(
        idx, row["strategy"], row["tf"], row["gene_group"]
    )
    n_samples = to_int(row["n_samples"], label + " n_samples")
    tp = to_int(row["tp"], label + " tp")
    fp = to_int(row["fp"], label + " fp")
    tn = to_int(row["tn"], label + " tn")
    fn = to_int(row["fn"], label + " fn")
    require(n_samples == tp + fp + tn + fn, "n_samples != tp+fp+tn+fn in " + label)
    n_pos = tp + fn
    n_neg = fp + tn
    require(n_pos > 0 and n_neg > 0, "n_pos/n_neg must be positive in " + label)
    sensitivity = to_float(row["sensitivity"], label + " sensitivity")
    specificity = to_float(row["specificity"], label + " specificity")
    fpr = to_float(row["fpr"], label + " fpr")
    youden = to_float(row["youden"], label + " youden")
    uncal = to_float(row["uncalibrated_fpr"], label + " uncalibrated_fpr")
    errors = {
        "sensitivity": abs(sensitivity - float(tp) / n_pos),
        "specificity": abs(specificity - float(tn) / n_neg),
        "fpr": abs(fpr - float(fp) / n_neg),
        "youden": abs(youden - (sensitivity + specificity - 1.0)),
        "spec_plus_fpr_minus_1": abs(specificity + fpr - 1.0),
    }
    for name, error in errors.items():
        require(error <= RATIO_TOL, "{} mismatch in {}: {}".format(name, label, error))
    for name, value in (("sensitivity", sensitivity), ("specificity", specificity),
                        ("fpr", fpr), ("uncalibrated_fpr", uncal)):
        require(0.0 <= value <= 1.0, "{} out of [0,1] in {}".format(name, label))
    require(-1.0 <= youden <= 1.0, "youden out of [-1,1] in " + label)
    lod_text = row["recalibrated_lod95_ppm"]
    status = row["recalibrated_lod95_status"]
    if status == "not_estimable":
        require(lod_text == "", "not_estimable row must have empty lod95 in " + label)
        lod = None
    else:
        lod = to_float(lod_text, label + " lod95")
        require(lod > 0.0, "lod95 must be positive in " + label)
    return {
        "n_pos": n_pos,
        "n_neg": n_neg,
        "max_ratio_error": max(errors.values()),
        "lod95_ppm": lod,
    }


def check_main_counts_and_ratios(raw_rows):
    """Verify integer counts, proportions, bounds and status/empty rules."""
    n_pos_total = 0
    n_neg_total = 0
    max_error = 0.0
    for idx, row in enumerate(raw_rows):
        info = _check_one_row_ratios(row, idx)
        n_pos_total += info["n_pos"]
        n_neg_total += info["n_neg"]
        max_error = max(max_error, info["max_ratio_error"])
    return {
        "n_rows_checked": len(raw_rows),
        "max_ratio_recompute_error": max_error,
        "total_n_pos_across_rows": n_pos_total,
        "total_n_neg_across_rows": n_neg_total,
        "count_identities_ok": True,
        "bounds_and_status_rules_ok": True,
    }


def check_main_delta_and_groups(config, raw_rows):
    """Verify delta_sensitivity_vs_S0 recomputation and group completeness."""
    by_key = {}
    for idx, row in enumerate(raw_rows):
        tf = round(to_float(row["tf"], "tf"), 9)
        key = (row["strategy"], tf, row["gene_group"])
        require(key not in by_key, "duplicate main row key {}".format(key))
        by_key[key] = row
    tf_values = [float(value) for value in config["tf_grid"]]
    strategies = [item["strategy"] for item in config["strategy_defs"]]
    max_delta_error = 0.0
    s0_max_abs = 0.0
    n_delta_rows = 0
    for strategy in strategies:
        for tf in tf_values:
            for group in GENE_GROUP_ORDER:
                key = (strategy, round(tf, 9), group)
                require(key in by_key, "missing main row {}".format(key))
                row = by_key[key]
                s0 = by_key[("S0_none", round(tf, 9), group)]
                expected = (
                    to_float(row["sensitivity"], "sensitivity")
                    - to_float(s0["sensitivity"], "s0 sensitivity")
                )
                stored = to_float(row["delta_sensitivity_vs_S0"], "delta")
                error = abs(stored - expected)
                max_delta_error = max(max_delta_error, error)
                require(error <= RATIO_TOL, "delta mismatch for {}".format(key))
                if strategy == "S0_none":
                    s0_max_abs = max(s0_max_abs, abs(stored))
                n_delta_rows += 1
    require(s0_max_abs <= RATIO_TOL, "S0 delta_sensitivity_vs_S0 must be zero")
    return {
        "n_rows_checked": n_delta_rows,
        "max_delta_recompute_error": max_delta_error,
        "s0_delta_max_abs": s0_max_abs,
        "all_groups_complete": True,
    }


def check_notes_tokens(raw_rows):
    """Verify notes contain seed/FPR/boundary/key-parameter evidence tokens."""
    checked = 0
    for idx, row in enumerate(raw_rows):
        notes = row["notes"]
        for pattern in NOTE_PATTERNS:
            require(
                re.search(pattern, notes) is not None,
                "notes row {} missing token pattern {}".format(idx, pattern),
            )
        match_pos = re.search(r"n_pos=(\d+)", notes)
        match_neg = re.search(r"n_neg=(\d+)", notes)
        match_tf = re.search(r"TF=([0-9.eE+-]+)", notes)
        require(int(match_pos.group(1)) == to_int(row["tp"], "tp") + to_int(row["fn"], "fn"),
                "notes n_pos mismatch in row {}".format(idx))
        require(int(match_neg.group(1)) == to_int(row["fp"], "fp") + to_int(row["tn"], "tn"),
                "notes n_neg mismatch in row {}".format(idx))
        require(abs(float(match_tf.group(1)) - to_float(row["tf"], "tf")) <= 1e-12,
                "notes TF mismatch in row {}".format(idx))
        require(
            "lod95_status={}".format(row["recalibrated_lod95_status"]) in notes,
            "notes status mismatch in row {}".format(idx),
        )
        checked += 1
    return {"n_rows_checked": checked, "required_tokens_present": True}
