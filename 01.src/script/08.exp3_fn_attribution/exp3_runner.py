#!/usr/bin/env python3
# ============================================================================
# File     : exp3_runner.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Execute Exp3 scientific phases: independent per-condition null
#            calibration/test FPR, shared-cohort positive dual-source FN
#            attribution, TF* crossing table, 10k theory validation and input
#            sensitivity using only lib.simulator/callers/ml/evaluation APIs.
# Inputs   : Validated Exp3 context (config/spec/seed tables) from
#            exp3_config.require_exp3_context.
# Outputs  : In-memory row dicts for main/tf_star/input/theory/calibration
#            tables plus compute timings; no direct file writes.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_runner import run_experiment
#            result = run_experiment(ctx)
# Notes    : Callers/features receive only obs five keys; truth is used only
#            by evaluation attribution/theory functions. Thresholds are fit
#            exclusively on calibration null cohorts and predictions use the
#            strict score > threshold rule via BaseMRDCaller.predict.
# ============================================================================

from __future__ import annotations

import time

from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    evaluate_calibration_and_test,
)
from lib.simulator import load_simulator

from exp3_phase_utils import build_callers, calibration_key, simulate_condition


def _calibration_row(record, result, cal_seed, test_seed, elapsed_s):
    """Convert one evaluate_calibration_and_test result to a CSV row dict."""
    band = result["validation_band"]
    in_band = bool(result["test_in_band"])
    notes = "ok" if in_band else "test_fpr_out_of_band_recorded_not_refit"
    return {
        "scope": record["scope"],
        "K": int(record["K"]),
        "input_ng": float(record["input_ng"]),
        "umi_mode": record["umi_mode"],
        "model": record["model"],
        "n_cal": int(result["n_cal"]),
        "n_test": int(result["n_test"]),
        "target_fpr": float(result["target_fpr"]),
        "threshold": float(result["threshold"]),
        "cal_fp": int(result["cal_fp"]),
        "cal_fpr": float(result["cal_fpr"]),
        "test_fp": int(result["test_fp"]),
        "test_fpr": float(result["test_fpr"]),
        "validation_band_low": float(band[0]),
        "validation_band_high": float(band[1]),
        "test_in_band": in_band,
        "calibration_leq_target": bool(result["calibration_leq_target"]),
        "predict_equals_score_gt_threshold": bool(
            result["predict_equals_score_gt_threshold"]
        ),
        "threshold_recomputed_from_cal_scores": bool(
            result["threshold_recomputed_from_cal_scores"]
        ),
        "test_scores_used_for_threshold": bool(
            result["test_scores_used_for_threshold"]
        ),
        "threshold_source": result["threshold_source"],
        "cal_seed": int(cal_seed),
        "test_seed": int(test_seed),
        "elapsed_s": float(elapsed_s),
        "notes": notes,
    }


def run_calibration_phase(simulator, callers, spec, seeds):
    """Calibrate each condition/model on 10k nulls and audit 5k test FPR."""
    scenario = spec["scenario"]
    params = {
        "target_fpr": spec["target_fpr"],
        "band": spec["fpr_validation_band"],
    }
    test_map = {}
    for record in seeds["test"]:
        key = calibration_key(
            record["scope"], record["K"], record["input_ng"],
            record["umi_mode"], record["model"],
        )
        test_map[key] = record
    rows = []
    thresholds = {}
    elapsed_total = 0.0
    for cal_record in seeds["calibration"]:
        key = calibration_key(
            cal_record["scope"], cal_record["K"], cal_record["input_ng"],
            cal_record["umi_mode"], cal_record["model"],
        )
        if key not in test_map:
            raise EvaluationError("missing test seed record for {}".format(key))
        test_record = test_map[key]
        start = time.perf_counter()
        cal_batch = simulate_condition(
            simulator, scenario, spec["n_calibration_null"],
            cal_record["K"], 0.0, cal_record["input_ng"],
            cal_record["umi_mode"], cal_record["seed"],
        )
        test_batch = simulate_condition(
            simulator, scenario, spec["n_test_null"],
            test_record["K"], 0.0, test_record["input_ng"],
            test_record["umi_mode"], test_record["seed"],
        )
        caller = callers[cal_record["model"]]
        result = evaluate_calibration_and_test(
            caller, cal_batch["obs"], test_batch["obs"],
            target_fpr=params["target_fpr"],
            validation_band=params["band"],
            project_root=None,
        )
        elapsed = time.perf_counter() - start
        rows.append(_calibration_row(
            cal_record, result, cal_record["seed"], test_record["seed"], elapsed
        ))
        thresholds[key] = float(result["threshold"])
        elapsed_total += elapsed
    return rows, thresholds, elapsed_total


def _attribution_fields(attr):
    """Extract the appendix B.5 attribution fields from an evaluation dict."""
    return {
        "n_pos": int(attr["n_pos"]),
        "n_physical_zero": int(attr["n_physical_zero"]),
        "n_molecule_present": int(attr["n_molecule_present"]),
        "fn_phys": int(attr["fn_phys"]),
        "fn_algo": int(attr["fn_algo"]),
        "tp_true": int(attr["tp_true"]),
        "lucky_fp": int(attr["lucky_fp"]),
        "fnr_total": attr["fnr_total"],
        "fnr_phys": attr["fnr_phys"],
        "fnr_algo": attr["fnr_algo"],
        "sens_cond": attr["sens_cond"],
        "theoretical_zero_prob": attr["theoretical_zero_prob"],
        "empirical_zero_prob": attr["empirical_zero_prob"],
        "share_phys": attr["share_phys"],
        "share_algo": attr["share_algo"],
        "notes": attr["note"],
    }


def _main_row(tf_ppm, K, umi_mode, model, attr):
    """Build one main exp3_fn_attribution row dict."""
    row = {
        "tf_ppm": tf_ppm,
        "K": int(K),
        "umi_mode": umi_mode,
        "model": model,
    }
    row.update(_attribution_fields(attr))
    row["tf_star_flag"] = ""
    return row


def run_main_positive_phase(simulator, callers, spec, seeds, thresholds):
    """Score shared 2k positive cohorts per TF/K/UMI for all five models."""
    scenario = spec["scenario"]
    tol = spec["theory_tolerance"]
    rows = []
    start_all = time.perf_counter()
    for record in seeds["positive_main"]:
        tf_ppm = record["tf_ppm"]
        K = int(record["K"])
        umi_mode = record["umi_mode"]
        input_ng = float(record["input_ng"])
        batch = simulate_condition(
            simulator, scenario, spec["n_eval_per_grid"], K,
            float(tf_ppm) * 1e-6, input_ng, umi_mode, record["seed"],
        )
        for model in spec["models"]:
            key = calibration_key(
                "main", K, input_ng, umi_mode, model
            )
            if key not in thresholds:
                raise EvaluationError("missing main calibration key {}".format(key))
            predictions = callers[model].predict(batch["obs"], thresholds[key])
            attr = attribute_false_negatives(
                batch["obs"], batch["truth"], predictions,
                theoretical_tolerance=tol,
            )
            rows.append(_main_row(tf_ppm, K, umi_mode, model, attr))
    return rows, time.perf_counter() - start_all


def _input_row(record, model, threshold, attr):
    """Build one input-sensitivity table row dict."""
    return {
        "tf_ppm": record["tf_ppm"],
        "K": int(record["K"]),
        "umi_mode": record["umi_mode"],
        "input_ng": float(record["input_ng"]),
        "model": model,
        "n_pos": int(attr["n_pos"]),
        "n_physical_zero": int(attr["n_physical_zero"]),
        "n_molecule_present": int(attr["n_molecule_present"]),
        "fn_phys": int(attr["fn_phys"]),
        "fn_algo": int(attr["fn_algo"]),
        "tp_true": int(attr["tp_true"]),
        "lucky_fp": int(attr["lucky_fp"]),
        "fnr_total": attr["fnr_total"],
        "fnr_phys": attr["fnr_phys"],
        "fnr_algo": attr["fnr_algo"],
        "sens_cond": attr["sens_cond"],
        "theoretical_zero_prob": attr["theoretical_zero_prob"],
        "empirical_zero_prob": attr["empirical_zero_prob"],
        "share_phys": attr["share_phys"],
        "share_algo": attr["share_algo"],
        "threshold": float(threshold),
        "notes": attr["note"],
    }


def run_input_sensitivity_phase(simulator, callers, spec, seeds, thresholds):
    """Run independent input sensitivity cohorts and calibrations-driven calls."""
    scenario = spec["scenario"]
    tol = spec["theory_tolerance"]
    rows = []
    start_all = time.perf_counter()
    for record in seeds["positive_input_sensitivity"]:
        K = int(record["K"])
        umi_mode = record["umi_mode"]
        input_ng = float(record["input_ng"])
        batch = simulate_condition(
            simulator, scenario, spec["n_eval_per_grid"], K,
            float(record["tf_ppm"]) * 1e-6, input_ng, umi_mode,
            record["seed"],
        )
        for model in spec["models"]:
            key = calibration_key(
                "input_sensitivity", K, input_ng, umi_mode, model
            )
            if key not in thresholds:
                raise EvaluationError(
                    "missing input-sensitivity calibration key {}".format(key)
                )
            predictions = callers[model].predict(batch["obs"], thresholds[key])
            attr = attribute_false_negatives(
                batch["obs"], batch["truth"], predictions,
                theoretical_tolerance=tol,
            )
            rows.append(_input_row(record, model, thresholds[key], attr))
    return rows, time.perf_counter() - start_all


def run_experiment(ctx):
    """Run all Exp3 compute phases and return rows plus phase timings."""
    from exp3_theory_tfstar import (
        compute_tf_star_table,
        run_theory_validation_phase,
    )

    spec = ctx["spec"]
    seeds = ctx["seeds"]
    timings = {}
    start_total = time.perf_counter()
    simulator = load_simulator(project_root=ctx["project_root"])
    callers = build_callers()
    cal_rows, thresholds, cal_s = run_calibration_phase(
        simulator, callers, spec, seeds
    )
    timings["calibration_s"] = float(cal_s)
    main_rows, main_s = run_main_positive_phase(
        simulator, callers, spec, seeds, thresholds
    )
    timings["main_positive_s"] = float(main_s)
    input_rows, input_s = run_input_sensitivity_phase(
        simulator, callers, spec, seeds, thresholds
    )
    timings["input_sensitivity_s"] = float(input_s)
    tf_rows, tf_s = compute_tf_star_table(main_rows, spec)
    timings["tf_star_s"] = float(tf_s)
    theory_rows, theory_s = run_theory_validation_phase(
        simulator, callers, spec, seeds, thresholds
    )
    timings["theory_validation_s"] = float(theory_s)
    timings["compute_total_s"] = float(time.perf_counter() - start_total)
    return {
        "calibration_rows": cal_rows,
        "main_rows": main_rows,
        "input_rows": input_rows,
        "tf_star_rows": tf_rows,
        "theory_rows": theory_rows,
        "thresholds": thresholds,
        "timings": timings,
    }
