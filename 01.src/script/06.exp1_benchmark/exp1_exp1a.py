#!/usr/bin/env python3
# ============================================================================
# File     : exp1_exp1a.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Run Exp1A main experiment: 8 models x clean/complex regimes at
#            K=16, input_ng=30, SSCS, tumor_informed. Each regime has its own
#            independent calibration null (10,000), test null (5,000) and
#            positive TF grid (10 x 2,000); produce B.2 rows + counts records.
# Inputs   : evaluation config context and loaded Simulator instance.
# Outputs  : Rows/counts/calibration/timings/violations dict for Exp1A.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_exp1a import run_exp1a
# Notes    : Thresholds fitted only on calibration null obs via 05 helper;
#            test null only used to verify FPR; seeds are pre-fixed.
# ============================================================================

from __future__ import annotations

import time

import numpy as np

from lib.callers import MODEL_IDS
from lib.evaluation import probit_lod95
from exp1_common import StageError, notes_string
from exp1_schema import meta_summary
from exp1_models import build_model_suite
from exp1_seeds import derive_exp1a_seeds

EXP1A_REGIMES = ("clean", "complex")


def _simulate(simulator, scenario, n_samples, tf, seed):
    """Simulate one cohort with explicit scenario parameters and fixed seed."""
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(scenario["K"]),
        tf=float(tf),
        seed=int(seed),
        input_ng=float(scenario["input_ng"]),
        umi_mode=scenario["umi_mode"],
        tracking_mode=scenario["tracking_mode"],
        regime=scenario["regime"],
        wbc_depth=int(scenario["wbc_depth"]),
        overdispersion_kappa=scenario["kappa"],
    )


def _exp1a_notes(eval_result, probit_result, band):
    """Build semicolon-separated notes for one Exp1A row."""
    in_band = bool(eval_result["test_in_band"])
    return notes_string([
        ("fpr_test_in_band", in_band),
        ("fpr_band_status", "in_band" if in_band else "out_of_band"),
        ("fpr_band", "{}|{}".format(band[0], band[1])),
        ("threshold", float(eval_result["threshold"])),
        ("cal_fp", int(eval_result["cal_fp"])),
        ("test_fp", int(eval_result["test_fp"])),
        ("lod95_status_note", probit_result["lod95_status_note"]),
        ("bootstrap_success", int(probit_result["bootstrap_success"])),
        ("bootstrap_failed", int(probit_result["bootstrap_failed"])),
        ("probit_seed", int(probit_result["seed"])),
        ("threshold_rule_recomputed",
         bool(eval_result["threshold_recomputed_from_cal_scores"])),
    ])


def _exp1a_row(config, scenario, model_id, eval_result, probit_result,
                band):
    """Assemble one Exp1A B.2 row in exact column schema order."""
    params = config["params"]
    return {
        "experiment": "exp1a",
        "regime": scenario["regime"],
        "model": model_id,
        "K": int(scenario["K"]),
        "input_ng": float(scenario["input_ng"]),
        "umi_mode": scenario["umi_mode"],
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "target_fpr": float(params["target_fpr"]),
        "empirical_fpr_calibration": float(eval_result["cal_fpr"]),
        "empirical_fpr_test": float(eval_result["test_fpr"]),
        "lod95_ppm": probit_result["lod95_ppm"],
        "lod95_ci_low_ppm": probit_result["lod95_ci_low_ppm"],
        "lod95_ci_high_ppm": probit_result["lod95_ci_high_ppm"],
        "equivalent_vaf_pct": probit_result["equivalent_vaf_pct"],
        "lod95_status": probit_result["lod95_status"],
        "probit_beta0": probit_result["probit_beta0"],
        "probit_beta1": probit_result["probit_beta1"],
        "probit_converged": bool(probit_result["probit_converged"]),
        "threshold_rule": eval_result["threshold_rule"],
        "notes": _exp1a_notes(eval_result, probit_result, band),
    }


def _calibration_record(eval_result):
    """Extract compact calibration/test metadata record for one model."""
    keys = (
        "threshold", "target_fpr", "validation_band", "n_cal", "n_test",
        "cal_fp", "cal_fpr", "test_fp", "test_fpr", "calibration_leq_target",
        "test_in_band", "predict_equals_score_gt_threshold",
        "test_scores_used_for_threshold", "threshold_source",
        "threshold_recomputed_from_cal_scores", "threshold_rule",
        "obs_keys_forwarded",
    )
    return {key: eval_result[key] for key in keys}


def _prepare_regime(config, simulator, regime, seeds):
    """Simulate null cohorts, run calibration/test helper and build suite."""
    params = config["params"]
    root = config["project_root"]
    scenario = config["scenario_" + regime]
    grid = list(params["lod_grid_primary_ppm"])
    n_eval = int(params["n_eval_per_grid"])
    band = list(params["fpr_validation_band"])
    t0 = time.perf_counter()
    suite = build_model_suite(
        config["pipeline"], scenario["kappa"], project_root=root
    )
    cal_result = _simulate(
        simulator, scenario, params["n_calibration_null"], 0.0,
        seeds[regime]["cal"]
    )
    test_result = _simulate(
        simulator, scenario, params["n_test_null"], 0.0,
        seeds[regime]["test"]
    )
    sim_meta = meta_summary(cal_result["meta"])
    eval_results = suite.calibrate_and_test(
        cal_result["obs"], test_result["obs"],
        target_fpr=params["target_fpr"], band=band, project_root=root,
    )
    thresholds = {
        model_id: float(eval_results[model_id]["threshold"])
        for model_id in MODEL_IDS
    }
    return {
        "suite": suite, "scenario": scenario, "grid": grid,
        "n_eval": n_eval, "band": band, "sim_meta": sim_meta,
        "eval_results": eval_results, "thresholds": thresholds,
        "t0": t0,
    }


def _collect_positive_counts(simulator, regime, seeds, prep):
    """Simulate positive TF grids and count detections for all 8 models."""
    counts = {model_id: [] for model_id in MODEL_IDS}
    for grid_index, tf_ppm in enumerate(prep["grid"]):
        grid_result = _simulate(
            simulator, prep["scenario"], prep["n_eval"],
            float(tf_ppm) * 1e-6,
            seeds[regime]["positive"][grid_index]
        )
        scores = prep["suite"].score_all(grid_result["obs"])
        for model_id in MODEL_IDS:
            detections = int(
                np.sum(
                    np.asarray(scores[model_id])
                    > prep["thresholds"][model_id]
                )
            )
            counts[model_id].append(detections)
    return counts


def _assemble_regime_result(config, regime, seeds, prep, counts):
    """Run probit_lod95 per model and assemble rows/calibration/violations."""
    params = config["params"]
    root = config["project_root"]
    grid = prep["grid"]
    n_eval = prep["n_eval"]
    band = prep["band"]
    scenario = prep["scenario"]
    rows = []
    counts_rows = []
    calibration = {}
    violations = []
    for model_id in MODEL_IDS:
        probit_result = probit_lod95(
            tf_ppm=list(grid),
            detected_counts=list(counts[model_id]),
            n_per_grid=[n_eval] * len(grid),
            bootstrap_iters=int(params["bootstrap_iters"]),
            seed=int(seeds[regime]["probit"][model_id]),
            project_root=root,
        )
        eval_result = prep["eval_results"][model_id]
        rows.append(_exp1a_row(
            config, scenario, model_id, eval_result, probit_result, band
        ))
        counts_rows.append({
            "regime": regime,
            "model": model_id,
            "tf_ppm": [float(value) for value in grid],
            "detected_counts": [int(value) for value in counts[model_id]],
            "n_per_grid": [n_eval] * len(grid),
            "probit_seed": int(seeds[regime]["probit"][model_id]),
        })
        calibration[model_id] = _calibration_record(eval_result)
        if not bool(eval_result["test_in_band"]):
            violations.append({
                "regime": regime,
                "model": model_id,
                "empirical_fpr_test": float(eval_result["test_fpr"]),
                "test_fp": int(eval_result["test_fp"]),
                "n_test": int(eval_result["n_test"]),
                "band": [float(band[0]), float(band[1])],
            })
    elapsed = float(time.perf_counter() - prep["t0"])
    return {
        "rows": rows,
        "counts_rows": counts_rows,
        "calibration": calibration,
        "violations": violations,
        "scenario": dict(scenario),
        "simulator_meta": prep["sim_meta"],
        "timings_seconds": elapsed,
        "cache": prep["suite"].score_stats(),
    }


def _validate_exp1a_result(result):
    """Structural self-check before writing Exp1A outputs."""
    if len(result["rows"]) != 16:
        raise StageError("Exp1A must produce exactly 16 rows")
    if len(result["counts_rows"]) != 16:
        raise StageError("Exp1A must produce 16 counts records")
    seen = set()
    for row in result["rows"]:
        key = (row["regime"], row["model"])
        if key in seen:
            raise StageError("duplicate Exp1A row {}".format(key))
        seen.add(key)
    for regime in EXP1A_REGIMES:
        models = sorted(
            row["model"] for row in result["rows"] if row["regime"] == regime
        )
        if models != sorted(MODEL_IDS):
            raise StageError("Exp1A {} models incomplete".format(regime))
    return True


def run_exp1a(config, simulator):
    """Run both Exp1A regimes and return structured outputs."""
    params = config["params"]
    grid = list(params["lod_grid_primary_ppm"])
    seeds = derive_exp1a_seeds(
        int(params["seed"]), len(grid), list(MODEL_IDS)
    )
    rows = []
    counts_rows = []
    calibration = {}
    violations = []
    scenarios = {}
    simulator_meta = {}
    timings = {}
    cache_stats = {}
    for regime in EXP1A_REGIMES:
        prep = _prepare_regime(config, simulator, regime, seeds)
        counts = _collect_positive_counts(simulator, regime, seeds, prep)
        regime_result = _assemble_regime_result(
            config, regime, seeds, prep, counts
        )
        rows.extend(regime_result["rows"])
        counts_rows.extend(regime_result["counts_rows"])
        calibration[regime] = regime_result["calibration"]
        violations.extend(regime_result["violations"])
        scenarios[regime] = regime_result["scenario"]
        simulator_meta[regime] = regime_result["simulator_meta"]
        timings[regime] = regime_result["timings_seconds"]
        cache_stats[regime] = regime_result["cache"]
    out = {
        "rows": rows,
        "counts_rows": counts_rows,
        "calibration": calibration,
        "violations": violations,
        "scenarios": scenarios,
        "simulator_meta": simulator_meta,
        "seeds": seeds,
        "timings_seconds": timings,
        "cache": cache_stats,
    }
    _validate_exp1a_result(out)
    return out
