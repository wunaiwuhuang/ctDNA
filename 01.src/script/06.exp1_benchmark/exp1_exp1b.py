#!/usr/bin/env python3
# ============================================================================
# File     : exp1_exp1b.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Run Exp1B secondary sensitivity expansion over the configured
#            K_grid x input_ng_grid x umi_modes in the clean tumor_informed
#            baseline (wbc_depth=0, kappa=None) for all 8 models. Each
#            condition gets an independent calibration null cohort (10,000)
#            and positive TF grid (10 x 2,000); outputs B.3 rows + counts.
# Inputs   : evaluation config context and loaded Simulator instance.
# Outputs  : Rows/counts/calibration/seed table/timings for Exp1B.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_exp1b import run_exp1b
# Notes    : No test-null FPR is required for Exp1B (calibration-only
#            thresholds recorded); full configured grid is executed.
# ============================================================================

from __future__ import annotations

import time

import numpy as np

from lib.callers import MODEL_IDS
from lib.evaluation import probit_lod95
from exp1_common import (
    StageError,
    notes_string,
)
from exp1_models import build_model_suite
from exp1_seeds import build_exp1b_grid, derive_exp1b_seeds

EXP1B_REGIME = "clean"
EXP1B_KAPPA = None
EXP1B_WBC_DEPTH = 0
EXP1B_TRACKING_MODE = "tumor_informed"


def _simulate_condition(simulator, condition, n_samples, tf, seed):
    """Simulate one Exp1B cohort in the clean tumor_informed baseline."""
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(condition["K"]),
        tf=float(tf),
        seed=int(seed),
        input_ng=float(condition["input_ng"]),
        umi_mode=condition["umi_mode"],
        tracking_mode=EXP1B_TRACKING_MODE,
        regime=EXP1B_REGIME,
        wbc_depth=EXP1B_WBC_DEPTH,
        overdispersion_kappa=EXP1B_KAPPA,
    )


def _exp1b_row(config, condition, model_id, probit_result, cal_info,
               cal_seed, probit_seed):
    """Assemble one Exp1B B.3 row in exact column schema order."""
    params = config["params"]
    notes = notes_string([
        ("lod95_status_note", probit_result["lod95_status_note"]),
        ("bootstrap_success", int(probit_result["bootstrap_success"])),
        ("bootstrap_failed", int(probit_result["bootstrap_failed"])),
        ("probit_seed", int(probit_seed)),
        ("threshold", float(cal_info["threshold"])),
        ("cal_fp", int(cal_info["cal_fp"])),
        ("empirical_fpr_calibration", float(cal_info["cal_fpr"])),
        ("calibration_seed", int(cal_seed)),
        ("condition_index", int(condition["condition_index"])),
        ("m3b_kappa", "null"),
    ])
    return {
        "experiment": "exp1b",
        "K": int(condition["K"]),
        "input_ng": float(condition["input_ng"]),
        "umi_mode": condition["umi_mode"],
        "model": model_id,
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "lod95_ppm": probit_result["lod95_ppm"],
        "lod95_ci_low_ppm": probit_result["lod95_ci_low_ppm"],
        "lod95_ci_high_ppm": probit_result["lod95_ci_high_ppm"],
        "lod95_status": probit_result["lod95_status"],
        "notes": notes,
    }


def _exp1b_calibration_row(config, condition, model_id, cal_info, cal_seed,
                           band):
    """Assemble one calibration CSV row for an Exp1B condition/model."""
    params = config["params"]
    notes = notes_string([
        ("calibration_only_exp1b", True),
        ("condition_index", int(condition["condition_index"])),
        ("threshold_rule_recomputed", True),
        ("m3b_kappa", "null"),
    ])
    return {
        "experiment": "exp1b",
        "regime": EXP1B_REGIME,
        "K": int(condition["K"]),
        "input_ng": float(condition["input_ng"]),
        "umi_mode": condition["umi_mode"],
        "model": model_id,
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": None,
        "target_fpr": float(params["target_fpr"]),
        "calibration_fp": int(cal_info["cal_fp"]),
        "empirical_fpr_calibration": float(cal_info["cal_fpr"]),
        "threshold": float(cal_info["threshold"]),
        "threshold_rule": cal_info["threshold_rule"],
        "calibration_seed": int(cal_seed),
        "test_seed": None,
        "validation_band_low": float(band[0]),
        "validation_band_high": float(band[1]),
        "empirical_fpr_test": None,
        "test_in_band": None,
        "fpr_band_status": "not_evaluated",
        "notes": notes,
    }


def _run_condition(config, simulator, suite, condition, seeds_for_condition):
    """Run calibration, positive grids, probit and rows for one condition."""
    params = config["params"]
    root = config["project_root"]
    grid = list(params["lod_grid_primary_ppm"])
    n_eval = int(params["n_eval_per_grid"])
    band = list(params["fpr_validation_band"])
    cal_seed = int(seeds_for_condition["cal_seed"])
    cal_result = _simulate_condition(
        simulator, condition, params["n_calibration_null"], 0.0, cal_seed
    )
    cal_info = suite.calibrate_only(cal_result["obs"], params["target_fpr"])
    thresholds = {
        model_id: float(cal_info[model_id]["threshold"])
        for model_id in MODEL_IDS
    }
    counts = {model_id: [] for model_id in MODEL_IDS}
    for grid_index, tf_ppm in enumerate(grid):
        grid_result = _simulate_condition(
            simulator, condition, n_eval, float(tf_ppm) * 1e-6,
            seeds_for_condition["positive_seeds"][grid_index]
        )
        scores = suite.score_all(grid_result["obs"])
        for model_id in MODEL_IDS:
            detections = int(
                np.sum(np.asarray(scores[model_id]) > thresholds[model_id])
            )
            counts[model_id].append(detections)
    rows = []
    cal_rows = []
    count_rows = []
    for model_id in MODEL_IDS:
        probit_seed = int(seeds_for_condition["probit_seeds"][model_id])
        probit_result = probit_lod95(
            tf_ppm=list(grid),
            detected_counts=list(counts[model_id]),
            n_per_grid=[n_eval] * len(grid),
            bootstrap_iters=int(params["bootstrap_iters"]),
            seed=probit_seed,
            project_root=root,
        )
        rows.append(_exp1b_row(
            config, condition, model_id, probit_result, cal_info[model_id],
            cal_seed, probit_seed
        ))
        cal_rows.append(_exp1b_calibration_row(
            config, condition, model_id, cal_info[model_id], cal_seed, band
        ))
        count_rows.append({
            "condition_index": int(condition["condition_index"]),
            "K": int(condition["K"]),
            "input_ng": float(condition["input_ng"]),
            "umi_mode": condition["umi_mode"],
            "model": model_id,
            "tf_ppm": [float(value) for value in grid],
            "detected_counts": [int(value) for value in counts[model_id]],
            "n_per_grid": [n_eval] * len(grid),
            "probit_seed": probit_seed,
        })
    return rows, cal_rows, count_rows


def _merge_seed_rows(conditions, derived):
    """Merge condition descriptors with derived seed values."""
    out = []
    for condition, seed_row in zip(conditions, derived):
        record = dict(condition)
        record.update({
            "cal_seed": int(seed_row["cal_seed"]),
            "positive_seeds": [int(v) for v in seed_row["positive_seeds"]],
            "probit_seeds": {
                key: int(value)
                for key, value in seed_row["probit_seeds"].items()
            },
        })
        out.append(record)
    return out


def run_exp1b(config, simulator):
    """Run all configured Exp1B conditions and return structured outputs."""
    params = config["params"]
    conditions, scope = build_exp1b_grid(config["pipeline"])
    grid = list(params["lod_grid_primary_ppm"])
    derived_seeds = derive_exp1b_seeds(
        int(params["seed"]), len(conditions), len(grid), list(MODEL_IDS)
    )
    seed_rows = _merge_seed_rows(conditions, derived_seeds)
    suite = build_model_suite(
        config["pipeline"], EXP1B_KAPPA, project_root=config["project_root"]
    )
    rows = []
    cal_rows = []
    count_rows = []
    condition_timings = []
    t_total = time.perf_counter()
    for condition, seed_row in zip(conditions, derived_seeds):
        t0 = time.perf_counter()
        cond_rows, cond_cal, cond_counts = _run_condition(
            config, simulator, suite, condition, seed_row
        )
        elapsed = float(time.perf_counter() - t0)
        rows.extend(cond_rows)
        cal_rows.extend(cond_cal)
        count_rows.extend(cond_counts)
        condition_timings.append({
            "condition_index": int(condition["condition_index"]),
            "K": int(condition["K"]),
            "input_ng": float(condition["input_ng"]),
            "umi_mode": condition["umi_mode"],
            "elapsed_seconds": elapsed,
            "statuses": [row["lod95_status"] for row in cond_rows],
        })
        print(
            "exp1b condition {}/{} K={} input_ng={} umi={} elapsed_s={:.2f}"
            .format(
                condition["condition_index"] + 1, len(conditions),
                condition["K"], condition["input_ng"],
                condition["umi_mode"], elapsed
            ),
            flush=True,
        )
    total_elapsed = float(time.perf_counter() - t_total)
    expected_rows = len(conditions) * len(MODEL_IDS)
    if len(rows) != expected_rows or len(cal_rows) != expected_rows:
        raise StageError("Exp1B row count mismatch vs conditions x models")
    scope = dict(scope)
    scope.update({
        "regime": EXP1B_REGIME,
        "tracking_mode": EXP1B_TRACKING_MODE,
        "wbc_depth": EXP1B_WBC_DEPTH,
        "kappa": EXP1B_KAPPA,
        "m3b_kappa": EXP1B_KAPPA,
        "baseline_note": (
            "clean tumor_informed scenario with wbc_depth=0 and kappa=None "
            "used as the Exp1B sensitivity baseline"
        ),
        "reduction_applied": False,
        "reduction_note": (
            "full configured expansion_secondary grid and all 8 models "
            "executed without reduction"
        ),
        "n_models": len(MODEL_IDS),
        "n_rows": expected_rows,
        "calibration_null_per_condition": int(params["n_calibration_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "test_null_used": False,
    })
    return {
        "rows": rows,
        "calibration_rows": cal_rows,
        "counts_rows": count_rows,
        "scope": scope,
        "conditions": conditions,
        "seed_rows": seed_rows,
        "timings_seconds": total_elapsed,
        "condition_timings": condition_timings,
        "cache": suite.score_stats(),
    }
