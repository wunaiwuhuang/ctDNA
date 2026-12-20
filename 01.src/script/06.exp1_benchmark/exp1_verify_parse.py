#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_parse.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent CSV parsing and schema parsing helpers for Exp1
#            verification (workflow appendix B.2/B.3 and calibration CSV).
# Inputs   : CSV paths/rows, evaluation config context.
# Outputs  : Parsed typed row dictionaries and LoD/CI status rule errors.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_parse import read_csv_table, parse_exp1a_row
# Notes    : Blank cells encode null values; NaN/Inf literals are rejected.
# ============================================================================

from __future__ import annotations

import csv
import math
import os

from lib.callers import MODEL_IDS, THRESHOLD_RULE_DESCRIPTION
from lib.evaluation import LOD_STATUSES

EXPECTED_EXP1A_COLUMNS = (
    "experiment", "regime", "model", "K", "input_ng", "umi_mode",
    "n_calibration_null", "n_test_null", "n_eval_per_grid", "target_fpr",
    "empirical_fpr_calibration", "empirical_fpr_test", "lod95_ppm",
    "lod95_ci_low_ppm", "lod95_ci_high_ppm", "equivalent_vaf_pct",
    "lod95_status", "probit_beta0", "probit_beta1", "probit_converged",
    "threshold_rule", "notes",
)
EXPECTED_EXP1B_COLUMNS = (
    "experiment", "K", "input_ng", "umi_mode", "model",
    "n_eval_per_grid", "lod95_ppm", "lod95_ci_low_ppm",
    "lod95_ci_high_ppm", "lod95_status", "notes",
)
EXPECTED_CAL_COLUMNS = (
    "experiment", "regime", "K", "input_ng", "umi_mode", "model",
    "n_calibration_null", "n_test_null", "target_fpr", "calibration_fp",
    "empirical_fpr_calibration", "threshold", "threshold_rule",
    "calibration_seed", "test_seed", "validation_band_low",
    "validation_band_high", "empirical_fpr_test", "test_in_band",
    "fpr_band_status", "notes",
)
VAF_FACTOR = 1e-6 * 0.5 * 100.0
NONFINITE_TOKENS = ("nan", "inf", "-inf", "+inf", "infinity", "-infinity")


def read_csv_table(path, label):
    """Read CSV text strictly: rectangular rows, no NaN/Inf tokens."""
    if not os.path.isfile(path):
        raise ValueError("{} file missing: {}".format(label, path))
    with open(path, "r", encoding="utf-8", newline="") as handle:
        raw = list(csv.reader(handle))
    if not raw:
        raise ValueError("{} is empty".format(label))
    header = raw[0]
    rows = raw[1:]
    for row_index, row in enumerate(rows):
        if len(row) != len(header):
            raise ValueError(
                "{} row {} cell count {} != header {}".format(
                    label, row_index + 1, len(row), len(header)
                )
            )
        for cell in row:
            if cell.strip().lower() in NONFINITE_TOKENS:
                raise ValueError(
                    "{} row {} contains non-finite literal".format(
                        label, row_index + 1
                    )
                )
    return header, rows


def column_dicts(header, rows):
    """Zip rectangular CSV rows into dictionaries."""
    return [dict(zip(header, row)) for row in rows]


def parse_num(text, label, allow_none=True):
    """Parse numeric CSV cell, rejecting blank unless allowed."""
    if text == "" or text is None:
        if allow_none:
            return None
        raise ValueError("{} is blank".format(label))
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("{} non-finite".format(label))
    return value


def parse_int(text, label, allow_none=True):
    """Parse integer-valued CSV cell."""
    value = parse_num(text, label, allow_none=allow_none)
    if value is None:
        return None
    if value != math.floor(value):
        raise ValueError("{} not integer: {!r}".format(label, text))
    return int(value)


def parse_bool(text, label):
    """Parse lowercase true/false CSV cell."""
    if text == "true":
        return True
    if text == "false":
        return False
    raise ValueError("{} invalid bool {!r}".format(label, text))


def parse_notes(text):
    """Parse semicolon notes string into key -> value mapping."""
    out = {}
    if not text:
        return out
    for fragment in text.split(";"):
        if "=" in fragment:
            key, value = fragment.split("=", 1)
            out[key] = value
    return out


def _grid_limits(config):
    """Return sorted primary LoD grid endpoint values."""
    values = [float(v) for v in config["params"]["lod_grid_primary_ppm"]]
    return min(values), max(values)


def check_lod_status_fields(parsed, grid, require_probit):
    """Validate LoD/CI/beta/status rules for one parsed result row."""
    errors = []
    status = parsed["lod95_status"]
    lod = parsed["lod95_ppm"]
    low = parsed["lod95_ci_low_ppm"]
    high = parsed["lod95_ci_high_ppm"]
    has_equiv = "equivalent_vaf_pct" in parsed
    grid_min, grid_max = grid
    if status not in LOD_STATUSES:
        return ["invalid status {!r}".format(status)]
    if has_equiv:
        equiv = parsed.get("equivalent_vaf_pct")
        if lod is None:
            if equiv is not None:
                errors.append(
                    "equivalent_vaf_pct must be blank when lod95 is blank"
                )
        else:
            expected_equiv = lod * VAF_FACTOR
            if equiv is None or abs(equiv - expected_equiv) > 1e-12 * max(
                1.0, abs(expected_equiv)
            ):
                errors.append("equivalent_vaf_pct conversion mismatch")
    if status == "ok":
        if lod is None or lod <= 0.0:
            errors.append("ok status requires positive lod95")
        elif lod < grid_min - 1e-9 or lod > grid_max + 1e-9:
            errors.append("ok lod95 outside grid range")
        if (low is None) != (high is None):
            errors.append("CI bounds must both be null or both present")
        if low is not None and high is not None:
            tol = 1e-9 * max(1.0, lod)
            if low > high + tol:
                errors.append("CI low > high")
            if low > lod + tol or high < lod - tol:
                errors.append("CI does not contain point estimate")
        if require_probit:
            if parsed["probit_converged"] is not True:
                errors.append("ok status requires probit_converged=true")
            b0 = parsed["probit_beta0"]
            b1 = parsed["probit_beta1"]
            if b0 is None or b1 is None or not (b1 > 0.0):
                errors.append("ok status requires finite beta0 and beta1>0")
    elif status == "boundary_gt_max":
        if lod is None or abs(lod - grid_max) > 1e-9 * max(1.0, grid_max):
            errors.append("boundary_gt_max lod95 must equal max grid")
        if low is not None or high is not None:
            errors.append("boundary_gt_max CI must be null")
    elif status == "boundary_lt_min":
        if lod is None or abs(lod - grid_min) > 1e-9 * max(1.0, grid_min):
            errors.append("boundary_lt_min lod95 must equal min grid")
        if low is not None or high is not None:
            errors.append("boundary_lt_min CI must be null")
    elif status == "not_estimable":
        if lod is not None or low is not None or high is not None:
            errors.append("not_estimable requires null lod95 and CI")
    if require_probit:
        b0 = parsed["probit_beta0"]
        b1 = parsed["probit_beta1"]
        if (b0 is None) != (b1 is None):
            errors.append("probit betas must both be null or both finite")
    return errors


def parse_exp1a_row(raw, config, label):
    """Parse one exp1a CSV row into typed fields and validate constants."""
    params = config["params"]
    parsed = {
        "experiment": raw["experiment"],
        "regime": raw["regime"],
        "model": raw["model"],
        "K": parse_int(raw["K"], label + ".K"),
        "input_ng": parse_num(raw["input_ng"], label + ".input_ng"),
        "umi_mode": raw["umi_mode"],
        "n_calibration_null": parse_int(
            raw["n_calibration_null"], label + ".n_calibration_null"
        ),
        "n_test_null": parse_int(raw["n_test_null"], label + ".n_test_null"),
        "n_eval_per_grid": parse_int(
            raw["n_eval_per_grid"], label + ".n_eval_per_grid"
        ),
        "target_fpr": parse_num(raw["target_fpr"], label + ".target_fpr"),
        "empirical_fpr_calibration": parse_num(
            raw["empirical_fpr_calibration"], label + ".cal_fpr"
        ),
        "empirical_fpr_test": parse_num(
            raw["empirical_fpr_test"], label + ".test_fpr"
        ),
        "lod95_ppm": parse_num(raw["lod95_ppm"], label + ".lod95_ppm"),
        "lod95_ci_low_ppm": parse_num(
            raw["lod95_ci_low_ppm"], label + ".ci_low"
        ),
        "lod95_ci_high_ppm": parse_num(
            raw["lod95_ci_high_ppm"], label + ".ci_high"
        ),
        "equivalent_vaf_pct": parse_num(
            raw["equivalent_vaf_pct"], label + ".equiv_vaf"
        ),
        "lod95_status": raw["lod95_status"],
        "probit_beta0": parse_num(raw["probit_beta0"], label + ".beta0"),
        "probit_beta1": parse_num(raw["probit_beta1"], label + ".beta1"),
        "probit_converged": parse_bool(
            raw["probit_converged"], label + ".probit_converged"
        ),
        "threshold_rule": raw["threshold_rule"],
        "notes": raw["notes"],
    }
    if parsed["experiment"] != "exp1a":
        raise ValueError(label + " experiment must be exp1a")
    if parsed["regime"] not in ("clean", "complex"):
        raise ValueError(label + " invalid regime")
    if parsed["model"] not in MODEL_IDS:
        raise ValueError(label + " invalid model")
    if parsed["threshold_rule"] != THRESHOLD_RULE_DESCRIPTION:
        raise ValueError(label + " threshold_rule mismatch")
    expected = {
        "K": int(config["scenario_clean"]["K"]),
        "input_ng": float(config["scenario_clean"]["input_ng"]),
        "umi_mode": config["scenario_clean"]["umi_mode"],
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "target_fpr": float(params["target_fpr"]),
    }
    for key, value in expected.items():
        actual = parsed[key]
        if isinstance(value, float):
            if actual is None or abs(actual - value) > 1e-12:
                raise ValueError(label + " {} mismatch".format(key))
        elif actual != value:
            raise ValueError(label + " {} mismatch".format(key))
    return parsed


def parse_exp1b_row(raw, config, label):
    """Parse one exp1b CSV row into typed fields and validate constants."""
    parsed = {
        "experiment": raw["experiment"],
        "K": parse_int(raw["K"], label + ".K"),
        "input_ng": parse_num(raw["input_ng"], label + ".input_ng"),
        "umi_mode": raw["umi_mode"],
        "model": raw["model"],
        "n_eval_per_grid": parse_int(
            raw["n_eval_per_grid"], label + ".n_eval_per_grid"
        ),
        "lod95_ppm": parse_num(raw["lod95_ppm"], label + ".lod95_ppm"),
        "lod95_ci_low_ppm": parse_num(
            raw["lod95_ci_low_ppm"], label + ".ci_low"
        ),
        "lod95_ci_high_ppm": parse_num(
            raw["lod95_ci_high_ppm"], label + ".ci_high"
        ),
        "lod95_status": raw["lod95_status"],
        "notes": raw["notes"],
    }
    if parsed["experiment"] != "exp1b":
        raise ValueError(label + " experiment must be exp1b")
    if parsed["model"] not in MODEL_IDS:
        raise ValueError(label + " invalid model")
    if parsed["n_eval_per_grid"] != int(config["params"]["n_eval_per_grid"]):
        raise ValueError(label + " n_eval_per_grid mismatch")
    return parsed


def grid_limits(config):
    """Public wrapper returning primary LoD grid min/max limits."""
    return _grid_limits(config)
