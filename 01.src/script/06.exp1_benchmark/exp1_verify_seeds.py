#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_seeds.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent verification of Exp1A FPR-band reporting (including
#            honest enumeration of out-of-band test FPR rows) and full
#            pre-registered seed protocol across metadata, counts, notes and
#            calibration CSV.
# Inputs   : Evaluation config, stage06 stable artifacts, metadata.
# Outputs  : Check result dict {passed, summary, metrics} for 02 verifier.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_seeds import check_fpr_and_seed_protocol
# Notes    : Out-of-band test FPR rows are listed in fpr_band_violations and
#            checked for truthful recording; they do not fail integrity checks.
# ============================================================================

from __future__ import annotations

import os

from lib.callers import MODEL_IDS
from lib.simulator_common import SimulatorError, load_json_strict
from exp1_verify_meta import load_metadata
from exp1_verify_seed_impl import (
    expected_seed_offsets,
    seed_offsets_and_uniqueness,
    verify_meta_seed_tables,
)
from exp1_verify_parse import (
    column_dicts,
    parse_exp1a_row,
    parse_exp1b_row,
    parse_notes,
    read_csv_table,
)


def _parse_calibration_minimal(stage06_abs):
    """Parse calibration CSV rows required by FPR/seed consistency checks."""
    header, rows = read_csv_table(
        os.path.join(stage06_abs, "exp1_calibration_fpr.csv"),
        "exp1_calibration_fpr.csv",
    )
    out = []
    for raw in column_dicts(header, rows):
        out.append({
            "experiment": raw["experiment"],
            "regime": raw["regime"],
            "K": int(float(raw["K"])),
            "input_ng": float(raw["input_ng"]),
            "umi_mode": raw["umi_mode"],
            "model": raw["model"],
            "empirical_fpr_calibration": float(raw["empirical_fpr_calibration"]),
            "threshold": float(raw["threshold"]),
            "calibration_seed": int(float(raw["calibration_seed"])),
            "test_seed": (
                None if raw["test_seed"] == ""
                else int(float(raw["test_seed"]))
            ),
            "empirical_fpr_test": (
                None if raw["empirical_fpr_test"] == ""
                else float(raw["empirical_fpr_test"])
            ),
            "test_in_band": (
                None if raw["test_in_band"] == ""
                else raw["test_in_band"] == "true"
            ),
            "fpr_band_status": raw["fpr_band_status"],
        })
    return out


def _verify_fpr_recording(config, metadata, parsed_a, cal_min):
    """Check Exp1A test FPR band flags and list out-of-band rows honestly."""
    errors = []
    band = [float(v) for v in config["params"]["fpr_validation_band"]]
    violations = []
    for row in parsed_a:
        in_band = band[0] <= row["empirical_fpr_test"] <= band[1]
        notes = parse_notes(row["notes"])
        if notes.get("fpr_test_in_band") != (
            "true" if in_band else "false"
        ):
            errors.append("notes fpr flag mismatch {} {}".format(
                row["regime"], row["model"]
            ))
        if not in_band:
            violations.append({
                "regime": row["regime"],
                "model": row["model"],
                "empirical_fpr_test": row["empirical_fpr_test"],
                "test_fp": int(notes.get("test_fp", "-1")),
                "n_test": int(config["params"]["n_test_null"]),
                "band": band,
            })
    recorded = metadata.get("exp1a_fpr_band_violations", [])
    recorded_keys = sorted(
        (item.get("regime"), item.get("model")) for item in recorded
    )
    computed_keys = sorted((item["regime"], item["model"]) for item in violations)
    if recorded_keys != computed_keys:
        errors.append("metadata fpr_band_violations mismatch vs CSV")
    if bool(metadata.get("exp1a_fpr_test_all_in_band")) != (not violations):
        errors.append("metadata fpr all-in-band flag mismatch")
    errors.extend(_verify_calibration_rows(
        config, metadata, parsed_a, cal_min, band
    ))
    return errors, violations


def _verify_calibration_rows(config, metadata, parsed_a, cal_min, band):
    """Compare calibration CSV and metadata calibration cells to exp1a CSV."""
    errors = []
    cal_exp1a = {
        (r["regime"], r["model"]): r for r in cal_min
        if r["experiment"] == "exp1a"
    }
    metadata_cal = metadata.get("exp1a_calibration", {})
    for row in parsed_a:
        key = (row["regime"], row["model"])
        cal_row = cal_exp1a.get(key)
        if cal_row is None:
            errors.append("calibration CSV missing exp1a row {}".format(key))
            continue
        for field in ("empirical_fpr_calibration", "empirical_fpr_test"):
            if abs(cal_row[field] - row[field]) > 1e-12 * max(1.0, abs(row[field])):
                errors.append("{} {} calibration CSV mismatch".format(key, field))
        meta_row = metadata_cal.get(row["regime"], {}).get(row["model"], {})
        pairs = (
            ("threshold", cal_row["threshold"]),
            ("cal_fpr", row["empirical_fpr_calibration"]),
            ("test_fpr", row["empirical_fpr_test"]),
        )
        for field, expected in pairs:
            actual = meta_row.get(field)
            if actual is None or abs(float(actual) - float(expected)) > 1e-12 * max(
                1.0, abs(float(expected))
            ):
                errors.append("{} metadata calibration {} mismatch".format(
                    key, field
                ))
        in_band = band[0] <= row["empirical_fpr_test"] <= band[1]
        if not cal_row["test_in_band"] == in_band:
            errors.append("{} calibration CSV test_in_band mismatch".format(key))
    return errors


def _cross_check_exp1a_seeds(base, config, expected, parsed_a, cal_min):
    """Cross-check Exp1A seeds in CSV notes and calibration CSV."""
    errors = []
    cal_map = {
        (r["regime"], r["model"]): r for r in cal_min
        if r["experiment"] == "exp1a"
    }
    k_value = int(config["scenario_clean"]["K"])
    ng_value = float(config["scenario_clean"]["input_ng"])
    umi_mode = config["scenario_clean"]["umi_mode"]
    for row in parsed_a:
        exp = expected["exp1a"][row["regime"]]
        expected_probit = base + exp["probit"][row["model"]]
        notes = parse_notes(row["notes"])
        if notes.get("probit_seed") != str(expected_probit):
            errors.append("exp1a CSV notes probit seed mismatch {} {}".format(
                row["regime"], row["model"]
            ))
        cal_row = cal_map.get((row["regime"], row["model"]))
        if cal_row is None:
            errors.append("exp1a calibration row missing in seed check")
            continue
        if (cal_row["K"], cal_row["input_ng"], cal_row["umi_mode"]) != (
            k_value, ng_value, umi_mode
        ):
            errors.append("exp1a calibration row condition mismatch")
        if cal_row["calibration_seed"] != base + exp["cal"]:
            errors.append("exp1a calibration seed mismatch")
        if cal_row["test_seed"] != base + exp["test"]:
            errors.append("exp1a test seed mismatch")
    return errors


def _cross_check_exp1b_seeds(base, expected, parsed_b, cal_min):
    """Cross-check Exp1B seeds in CSV notes and calibration CSV."""
    errors = []
    exp1b_cal = {
        (r["K"], r["input_ng"], r["umi_mode"], r["model"]): r
        for r in cal_min if r["experiment"] == "exp1b"
    }
    exp_by_key = {
        (e["K"], e["input_ng"], e["umi_mode"]): e
        for e in expected["exp1b_conditions"]
    }
    for row in parsed_b:
        key = (row["K"], row["input_ng"], row["umi_mode"], row["model"])
        exp = exp_by_key.get(key[:3])
        if exp is None:
            errors.append("exp1b CSV row has unexpected condition")
            continue
        expected_probit = base + exp["probit_offsets"][row["model"]]
        notes = parse_notes(row["notes"])
        if notes.get("probit_seed") != str(expected_probit):
            errors.append("exp1b CSV notes probit seed mismatch {}".format(key))
        cal_row = exp1b_cal.get(key)
        if cal_row is None:
            errors.append("exp1b calibration row missing {}".format(key))
            continue
        if cal_row["calibration_seed"] != base + exp["cal_offset"]:
            errors.append("exp1b calibration seed mismatch {}".format(key))
    return errors


def _cross_check_counts_seeds(base, expected, stage06_abs):
    """Cross-check probit seeds and condition mapping in exp1_counts.json."""
    errors = []
    try:
        counts = load_json_strict(
            os.path.join(stage06_abs, "exp1_counts.json"),
            "exp1_counts.json",
        )
    except SimulatorError as exc:
        raise ValueError(str(exc)) from exc
    for record in counts.get("exp1a", {}).get("rows", []):
        exp = expected["exp1a"].get(record.get("regime"))
        if exp is None or record.get("model") not in exp["probit"]:
            errors.append("exp1a counts record unexpected key")
            continue
        if record.get("probit_seed") != base + exp["probit"][record["model"]]:
            errors.append("exp1a counts probit seed mismatch")
    for record in counts.get("exp1b", {}).get("rows", []):
        ci = record.get("condition_index")
        if not isinstance(ci, int) or not 0 <= ci < len(
            expected["exp1b_conditions"]
        ):
            errors.append("exp1b counts condition_index invalid")
            continue
        exp = expected["exp1b_conditions"][ci]
        if (record.get("K"), record.get("input_ng"), record.get("umi_mode")) != (
            exp["K"], exp["input_ng"], exp["umi_mode"]
        ):
            errors.append("exp1b counts condition mapping mismatch")
        if record.get("model") not in exp["probit_offsets"]:
            errors.append("exp1b counts model unknown")
        elif record.get("probit_seed") != base + exp["probit_offsets"][
            record["model"]
        ]:
            errors.append("exp1b counts probit seed mismatch")
    return errors


def check_fpr_and_seed_protocol(config, stage06_abs):
    """Check FPR band recording and full pre-registered seed protocol."""
    metadata = load_metadata(stage06_abs)
    header_a, rows_a = read_csv_table(
        os.path.join(stage06_abs, "exp1_lod95.csv"), "exp1_lod95.csv"
    )
    parsed_a = [
        parse_exp1a_row(row, config, "exp1a row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_a, rows_a))
    ]
    header_b, rows_b = read_csv_table(
        os.path.join(stage06_abs, "exp1b_sensitivity.csv"),
        "exp1b_sensitivity.csv"
    )
    parsed_b = [
        parse_exp1b_row(row, config, "exp1b row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_b, rows_b))
    ]
    cal_min = _parse_calibration_minimal(stage06_abs)
    base = int(config["params"]["seed"])
    expected, _ = expected_seed_offsets(config)
    errors = []
    fpr_errors, violations = _verify_fpr_recording(
        config, metadata, parsed_a, cal_min
    )
    errors.extend(fpr_errors)
    verify_meta_seed_tables(base, metadata, expected, errors)
    seed_errors, seed_metrics = seed_offsets_and_uniqueness(expected)
    errors.extend(seed_errors)
    errors.extend(_cross_check_exp1a_seeds(
        base, config, expected, parsed_a, cal_min
    ))
    errors.extend(_cross_check_exp1b_seeds(
        base, expected, parsed_b, cal_min
    ))
    errors.extend(_cross_check_counts_seeds(base, expected, stage06_abs))
    metrics = {
        "fpr_validation_band": [
            float(v) for v in config["params"]["fpr_validation_band"]
        ],
        "fpr_test_all_in_band": len(violations) == 0,
        "n_fpr_band_violations": len(violations),
        "fpr_band_violations": violations,
        "seed_protocol": seed_metrics,
        "n_errors": len(errors),
        "errors": errors[:20],
    }
    summary = "FPR reporting + seed protocol: violations={} seed_errors={}".format(
        len(violations), len(errors)
    )
    return {"passed": not errors, "summary": summary, "metrics": metrics}
