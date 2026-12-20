#!/usr/bin/env python3
# ============================================================================
# File     : exp3_verify_independent.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Independent checks for plots/artifacts plus fresh re-simulation:
#            exact reproduction of one main condition from saved seed and
#            threshold, fresh-seed calibration/attribution/rule smoke, and
#            exact 10k theory cohort re-simulation.
# Inputs   : Current config/metadata/expected spec and stage08 stable outputs.
# Outputs  : check records {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_independent import check_plots_and_artifacts
# Notes    : Verification-local smoke seeds use project.seed+10001..10003,
#            disjoint from all production seeds (8000-8499) and prior stages.
# ============================================================================

from __future__ import annotations

import math
import os

import numpy as np

from lib.callers import build_statistical_caller
from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    check_theoretical_zero,
)
from lib.ml import load_trained_m4_callers
from lib.simulator import load_simulator
from lib.simulator_common import md5_file

from exp3_verify_common import (
    close_enough,
    parse_bool_cell,
    parse_float_cell,
    parse_int_cell,
    read_csv_table,
    record_check,
    validate_attribution_row,
)

SMOKE_OFFSETS = {"calibration": 10001, "test": 10002, "positive": 10003}

def _build_verify_callers(config):
    """Build independent Exp3 caller set including trained M4b (kappa=None)."""
    callers = {
        "M1b": build_statistical_caller("M1b"),
        "M3a": build_statistical_caller("M3a"),
        "M3b": build_statistical_caller("M3b", kappa=None),
        "M3c": build_statistical_caller("M3c"),
    }
    callers["M4b"] = load_trained_m4_callers(
        project_root=config["project_root"], kappa=None
    )["M4b"]
    return callers


def _read_threshold_map(stage08_abs):
    """Read calibration CSV thresholds keyed by scope/K/input/umi/model."""
    fieldnames, rows = read_csv_table(
        os.path.join(stage08_abs, "exp3_calibration_fpr.csv"),
        "exp3_calibration_fpr.csv",
    )
    del fieldnames
    out = {}
    for row in rows:
        key = (
            str(row["scope"]).strip(),
            parse_int_cell(row["K"], "cal.K"),
            round(parse_float_cell(row["input_ng"], "cal.input_ng"), 6),
            str(row["umi_mode"]).strip(),
            str(row["model"]).strip(),
        )
        out[key] = parse_float_cell(row["threshold"], "cal.threshold")
    return out


def _read_main_rows_map(stage08_abs):
    """Read main CSV into a keyed map of parsed metric dicts."""
    fieldnames, rows = read_csv_table(
        os.path.join(stage08_abs, "exp3_fn_attribution.csv"),
        "exp3_fn_attribution.csv",
    )
    del fieldnames
    out = {}
    for index, row in enumerate(rows):
        label = "main_verify[{}]".format(index)
        key = (
            round(parse_float_cell(row["tf_ppm"], label + ".tf_ppm"), 9),
            parse_int_cell(row["K"], label + ".K"),
            str(row["umi_mode"]).strip(),
            str(row["model"]).strip(),
        )
        validation = validate_attribution_row(row, label)
        if validation["errors"]:
            raise EvaluationError(
                "{} row invalid: {}".format(label, validation["errors"][0])
            )
        out[key] = {
            "values": validation["values"],
            "notes": str(row.get("notes", "")).strip(),
        }
    return out


def _simulate_verify_batch(simulator, spec, n_samples, K, tf_fraction,
                           input_ng, umi_mode, seed):
    """Simulate one verification cohort using config/expected scenario values."""
    scenario = spec["scenario"]
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(K),
        tf=float(tf_fraction),
        seed=int(seed),
        input_ng=float(input_ng),
        umi_mode=str(umi_mode),
        tracking_mode=scenario["tracking_mode"],
        regime=scenario["regime"],
        wbc_depth=int(scenario["wbc_depth"]),
        overdispersion_kappa=scenario["overdispersion_kappa"],
    )


def _find_seed_record(records, fields):
    """Return first seed record matching all expected field values or raise."""
    for record in records or []:
        matched = True
        for key, expected in fields.items():
            value = record.get(key)
            if isinstance(expected, float):
                if not isinstance(value, (int, float)) or not close_enough(value, expected):
                    matched = False
                    break
            elif key == "K" and int(value) != int(expected):
                matched = False
                break
            elif key == "input_ng" and round(float(value), 6) != round(float(expected), 6):
                matched = False
                break
            elif key not in ("K", "input_ng") and value != expected:
                matched = False
                break
        if matched:
            return record
    raise EvaluationError("seed record not found for {}".format(fields))


def _compare_attr_to_main(model, attr, expected_row, errors):
    """Compare one fresh attribution result with a persisted main-table row."""
    values = expected_row["values"]
    int_keys = ("n_pos", "n_physical_zero", "n_molecule_present", "fn_phys",
                "fn_algo", "tp_true", "lucky_fp")
    max_diff = 0.0
    for key in int_keys:
        if int(attr[key]) != int(values[key]):
            errors.append("M{} {} int mismatch".format(model, key))
    float_keys = ("fnr_total", "fnr_phys", "fnr_algo", "sens_cond",
                  "theoretical_zero_prob", "empirical_zero_prob")
    for key in float_keys:
        diff = abs(float(attr[key]) - float(values[key]))
        max_diff = max(max_diff, diff)
        if diff > 1e-12:
            errors.append("M{} {} float mismatch {:.3g}".format(model, key, diff))
    for key in ("share_phys", "share_algo"):
        if not close_enough(attr[key], values[key]):
            errors.append("M{} {} share mismatch".format(model, key))
    if attr["note"] != expected_row["notes"]:
        errors.append("M{} notes mismatch".format(model))
    if not attr.get("identities_ok"):
        errors.append("M{} identities_ok false".format(model))
    return max_diff


def _resim_exact_main_condition(config, metadata, spec, stage08_abs):
    """Reproduce one main condition exactly from stored seed/threshold and compare."""
    errors = []
    tf_choice = float(spec["primary_tf_ppm"])
    k_choice = int(spec["input_sensitivity_K"])
    if k_choice not in [int(v) for v in spec["K_grid"]]:
        k_choice = int(spec["K_grid"][-1])
    umi_choice = spec["umi_modes"][0]
    main_input = float(spec["scenario"]["main_input_ng"])
    seeds = metadata.get("seeds", {})
    record = _find_seed_record(seeds.get("positive_main"), {
        "tf_ppm": tf_choice, "K": int(k_choice),
        "umi_mode": umi_choice, "input_ng": main_input,
    })
    simulator = load_simulator(project_root=config["project_root"])
    batch = _simulate_verify_batch(
        simulator, spec, spec["n_eval_per_grid"], k_choice,
        tf_choice * 1e-6, main_input, umi_choice, record["seed"],
    )
    thresholds = _read_threshold_map(stage08_abs)
    main_map = _read_main_rows_map(stage08_abs)
    callers = _build_verify_callers(config)
    max_diff_all = 0.0
    strict_rule_equal = False
    for model in spec["models"]:
        key = ("main", int(k_choice), round(main_input, 6), umi_choice, model)
        if key not in thresholds:
            errors.append("missing threshold for {}".format(key))
            continue
        pred = callers[model].predict(batch["obs"], thresholds[key])
        attr = attribute_false_negatives(
            batch["obs"], batch["truth"], pred,
            theoretical_tolerance=spec["theory_tolerance"],
        )
        row_key = (round(tf_choice, 9), int(k_choice), umi_choice, model)
        if row_key not in main_map:
            errors.append("main row missing for {}".format(row_key))
            continue
        diff = _compare_attr_to_main(model, attr, main_map[row_key], errors)
        max_diff_all = max(max_diff_all, diff)
        if model == spec["primary_model"]:
            scores = callers[model].score(batch["obs"])
            strict_rule_equal = bool(np.array_equal(pred, scores > thresholds[key]))
            if not strict_rule_equal:
                errors.append("strict score>threshold rule mismatch M3a")
    return {
        "tf_ppm": tf_choice, "K": int(k_choice), "umi_mode": umi_choice,
        "seed": int(record["seed"]), "n_models_compared": len(spec["models"]),
        "max_abs_float_diff": float(max_diff_all),
        "strict_rule_m3a_equal": strict_rule_equal,
        "errors": errors,
    }


def _fresh_smoke(config, metadata, spec):
    """Run fresh-seed null calibration/test and attribution smoke for M3a."""
    errors = []
    base = int(spec["seed"])
    seeds = {key: base + offset for key, offset in SMOKE_OFFSETS.items()}
    production_seeds = set()
    for section in ("calibration", "test", "positive_main",
                    "positive_input_sensitivity", "theory_validation"):
        for record in metadata.get("seeds", {}).get(section, []) or []:
            production_seeds.add(int(record.get("seed")))
    if set(seeds.values()) & production_seeds:
        errors.append("smoke seeds overlap production seeds")
    simulator = load_simulator(project_root=config["project_root"])
    k_smoke = 8
    umi = spec["umi_modes"][0]
    main_input = float(spec["scenario"]["main_input_ng"])
    cal = _simulate_verify_batch(
        simulator, spec, 500, k_smoke, 0.0, main_input, umi,
        seeds["calibration"],
    )
    test = _simulate_verify_batch(
        simulator, spec, 300, k_smoke, 0.0, main_input, umi, seeds["test"]
    )
    positive = _simulate_verify_batch(
        simulator, spec, 300, k_smoke, float(spec["primary_tf"]),
        main_input, umi, seeds["positive"],
    )
    caller = build_statistical_caller("M3a")
    cal_scores = caller.score(cal["obs"])
    threshold = caller.fit_threshold(cal["obs"], spec["target_fpr"])
    threshold_scores = caller.fit_threshold_from_scores(
        cal_scores, spec["target_fpr"]
    )
    if not close_enough(threshold, threshold_scores):
        errors.append("smoke threshold differs from fit_threshold_from_scores")
    cal_fp = int(np.sum(cal_scores > threshold))
    cal_fpr = cal_fp / float(len(cal_scores))
    if cal_fpr > spec["target_fpr"] + 1e-12:
        errors.append("smoke calibration FPR exceeds target")
    if cal_fp > int(math.floor(spec["target_fpr"] * len(cal_scores))):
        errors.append("smoke cal_fp exceeds floor(target*N)")
    test_scores = caller.score(test["obs"])
    predicted = caller.predict(test["obs"], threshold)
    rule_equal = bool(np.array_equal(predicted, test_scores > threshold))
    if not rule_equal:
        errors.append("smoke predict != score>threshold")
    pos_pred = caller.predict(positive["obs"], threshold)
    attr = attribute_false_negatives(
        positive["obs"], positive["truth"], pos_pred,
        theoretical_tolerance=spec["theory_tolerance"],
    )
    check = check_theoretical_zero(
        positive["obs"], positive["truth"], tolerance=spec["theory_tolerance"]
    )
    if not attr.get("identities_ok"):
        errors.append("smoke attribution identities_ok false")
    truth_diff = attr.get("max_truth_vs_recomputed_diff")
    if truth_diff is None or truth_diff > 1e-9:
        errors.append("smoke truth vs recomputed diff exceeds 1e-9")
    if check.get("absolute_diff") is None:
        errors.append("smoke theory check returned null diff")
    return {
        "seeds": seeds,
        "threshold": float(threshold),
        "threshold_from_scores_diff": float(abs(threshold - threshold_scores)),
        "cal_fp": cal_fp,
        "cal_fpr": float(cal_fpr),
        "predict_equals_score_gt_threshold": rule_equal,
        "identities_ok": bool(attr.get("identities_ok")),
        "truth_vs_recomputed_max_abs_diff": truth_diff,
        "theory_empirical": attr.get("empirical_zero_prob"),
        "theory_expected": attr.get("theoretical_zero_prob"),
        "errors": errors,
    }


def _resim_theory_cohort(config, metadata, spec, stage08_abs):
    """Re-simulate one 10k theory cohort from stored seed and compare check."""
    errors = []
    umi = spec["umi_modes"][0]
    record = _find_seed_record(metadata.get("seeds", {}).get("theory_validation"), {
        "tf_ppm": float(spec["primary_tf_ppm"]),
        "K": int(spec["input_sensitivity_K"]),
        "umi_mode": umi,
        "input_ng": float(spec["scenario"]["main_input_ng"]),
    })
    simulator = load_simulator(project_root=config["project_root"])
    batch = _simulate_verify_batch(
        simulator, spec, spec["n_theory_validation"],
        spec["input_sensitivity_K"], float(spec["primary_tf"]),
        spec["scenario"]["main_input_ng"], umi, record["seed"],
    )
    check = check_theoretical_zero(
        batch["obs"], batch["truth"], tolerance=spec["theory_tolerance"]
    )
    fieldnames, rows = read_csv_table(
        os.path.join(stage08_abs, "exp3_theory_validation.csv"),
        "exp3_theory_validation.csv",
    )
    del fieldnames
    selected = [
        row for row in rows
        if str(row["umi_mode"]).strip() == umi
        and str(row["model"]).strip() == spec["primary_model"]
    ]
    if not selected:
        errors.append("theory CSV missing row for {}".format(umi))
        return {"umi_mode": umi, "seed": int(record["seed"]), "errors": errors}
    row = selected[0]
    empirical = parse_float_cell(row["empirical_zero_prob"], "theory.empirical")
    theory = parse_float_cell(row["theoretical_zero_prob"], "theory.theory")
    pre = parse_float_cell(row["theoretical_zero_prob_pre_filter"], "theory.pre")
    passed = parse_bool_cell(row["passed"], "theory.passed")
    check_passed = parse_bool_cell(row["check_theoretical_passed"], "theory.check_passed")
    checks = {
        "empirical_equal": close_enough(empirical, check["empirical_mean"]),
        "theoretical_equal": close_enough(theory, check["theoretical_kept_mean"]),
        "pre_equal": close_enough(pre, check["theoretical_pre_mean"]),
        "check_passed_equal": check_passed is bool(check["passed"]),
        "passed_equal": passed is bool(check["passed"]),
        "n_pos_equal": int(row["n_pos"]) == int(check["n_pos"]),
        "abs_diff": check["absolute_diff"],
    }
    if not all(checks[key] for key in (
        "empirical_equal", "theoretical_equal", "pre_equal",
        "check_passed_equal", "passed_equal", "n_pos_equal",
    )):
        errors.append("theory re-simulation comparison failed: {}".format(checks))
    return {
        "umi_mode": umi, "seed": int(record["seed"]),
        "check_empirical": check["empirical_mean"],
        "check_theoretical": check["theoretical_kept_mean"],
        "check_pre": check["theoretical_pre_mean"],
        "check_abs_diff": check["absolute_diff"],
        "checks": checks, "errors": errors,
    }


def check_independent_resimulation(config, metadata, expected_spec, stage08_abs):
    """Run exact main re-sim, fresh-seed smoke and 10k theory re-simulation."""
    exact = _resim_exact_main_condition(
        config, metadata, expected_spec, stage08_abs
    )
    smoke = _fresh_smoke(config, metadata, expected_spec)
    theory = _resim_theory_cohort(
        config, metadata, expected_spec, stage08_abs
    )
    errors = []
    for name, section in (("exact", exact), ("smoke", smoke),
                          ("theory", theory)):
        for error in section.get("errors", []):
            errors.append("{}: {}".format(name, error))
    return record_check("independent_resimulation_and_codes", not errors, {
        "exact_main": exact,
        "fresh_smoke": smoke,
        "theory_resimulation": theory,
        "n_errors": len(errors), "errors": errors[:20],
    })
