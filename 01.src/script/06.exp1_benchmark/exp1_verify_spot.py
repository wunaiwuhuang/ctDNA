#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_spot.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent spot re-simulation/scoring for Exp1A clean and
#            Exp1B condition 0 (direct callers, no production cache) plus
#            explicit cache-vs-direct equivalence check for M4a/M4b.
# Inputs   : Evaluation config, stage06 counts/calibration/CSV artifacts.
# Outputs  : Check result dict {passed, summary, metrics} for 02 verifier.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_spot import check_independent_spot_simulation
# Notes    : Uses pre-registered independent seed formulas (base + 6xxx)
#            and fresh direct callers from lib.callers / lib.ml.
# ============================================================================

from __future__ import annotations

import os
import time

import numpy as np

from lib.callers import MODEL_IDS, build_statistical_caller
from lib.evaluation import evaluate_calibration_and_test
from lib.ml import load_trained_m4_callers
from lib.simulator_common import SimulatorError, load_json_strict
from lib.simulator_config import load_simulator
from exp1_verify_parse import (
    column_dicts,
    parse_exp1a_row,
    read_csv_table,
)

TOL = 1e-9


def _close(a, b, tol=TOL):
    """Compare optional floats with absolute/relative tolerance."""
    if a is None or b is None:
        return a is None and b is None
    diff = abs(float(a) - float(b))
    scale = max(1.0, abs(float(a)), abs(float(b)))
    return diff <= tol * scale


def _load_counts(stage06_abs):
    """Load exp1_counts.json strictly."""
    try:
        return load_json_strict(
            os.path.join(stage06_abs, "exp1_counts.json"),
            "exp1_counts.json",
        )
    except SimulatorError as exc:
        raise ValueError(str(exc)) from exc


def _load_parsed_exp1a(config, stage06_abs):
    """Load and parse exp1a CSV rows for spot comparison."""
    header, rows = read_csv_table(
        os.path.join(stage06_abs, "exp1_lod95.csv"), "exp1_lod95.csv"
    )
    return [
        parse_exp1a_row(row, config, "exp1a row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header, rows))
    ]


def _parse_calibration_rows(header, rows):
    """Parse calibration CSV rows minimally for independent spot checks."""
    parsed = []
    for raw in column_dicts(header, rows):
        parsed.append({
            "experiment": raw["experiment"],
            "regime": raw["regime"],
            "K": int(float(raw["K"])),
            "input_ng": float(raw["input_ng"]),
            "umi_mode": raw["umi_mode"],
            "model": raw["model"],
            "threshold": float(raw["threshold"]),
            "empirical_fpr_calibration": float(raw["empirical_fpr_calibration"]),
            "calibration_seed": int(float(raw["calibration_seed"])),
        })
    return parsed


def _build_direct_callers(root, pipeline, kappa):
    """Build direct callers without any production feature cache wrapper."""
    callers = {}
    for model_id in ("M1a", "M1b", "M2", "M3a", "M3b", "M3c"):
        if model_id == "M3b":
            callers[model_id] = build_statistical_caller("M3b", kappa=kappa)
        else:
            callers[model_id] = build_statistical_caller(model_id)
    m4 = load_trained_m4_callers(
        project_root=root, pipeline=pipeline, kappa=kappa
    )
    callers["M4a"] = m4["M4a"]
    callers["M4b"] = m4["M4b"]
    return callers


def _spot_exp1a_clean(config, simulator, counts_payload, parsed_a):
    """Re-simulate Exp1A clean nulls and one positive grid; compare results."""
    params = config["params"]
    root = config["project_root"]
    scenario = config["scenario_clean"]
    base = int(params["seed"])
    grid = [float(v) for v in params["lod_grid_primary_ppm"]]
    callers = _build_direct_callers(root, config["pipeline"], scenario["kappa"])
    common = {
        "K": int(scenario["K"]), "input_ng": float(scenario["input_ng"]),
        "umi_mode": scenario["umi_mode"],
        "tracking_mode": scenario["tracking_mode"], "regime": "clean",
        "wbc_depth": int(scenario["wbc_depth"]),
        "overdispersion_kappa": scenario["kappa"],
    }
    cal_res = simulator.simulate(
        n_samples=int(params["n_calibration_null"]), tf=0.0, seed=base + 6001,
        **common
    )
    test_res = simulator.simulate(
        n_samples=int(params["n_test_null"]), tf=0.0, seed=base + 6002,
        **common
    )
    errors = []
    thresholds = {}
    map_a = {(r["regime"], r["model"]): r for r in parsed_a}
    for model_id in MODEL_IDS:
        result = evaluate_calibration_and_test(
            callers[model_id], cal_res["obs"], test_res["obs"],
            target_fpr=params["target_fpr"],
            validation_band=params["fpr_validation_band"],
            project_root=root,
        )
        thresholds[model_id] = float(result["threshold"])
        csv_row = map_a[("clean", model_id)]
        if not _close(result["cal_fpr"], csv_row["empirical_fpr_calibration"]):
            errors.append("clean {} cal_fpr mismatch".format(model_id))
        if not _close(result["test_fpr"], csv_row["empirical_fpr_test"]):
            errors.append("clean {} test_fpr mismatch".format(model_id))
    grid_index = len(grid) // 2
    grid_res = simulator.simulate(
        n_samples=int(params["n_eval_per_grid"]),
        tf=grid[grid_index] * 1e-6, seed=base + 6100 + grid_index, **common
    )
    count_records = {
        (r["regime"], r["model"]): r for r in counts_payload["exp1a"]["rows"]
    }
    for model_id in MODEL_IDS:
        scores = callers[model_id].score(grid_res["obs"])
        detected = int(np.sum(np.asarray(scores) > thresholds[model_id]))
        expected = int(
            count_records[("clean", model_id)]["detected_counts"][grid_index]
        )
        if detected != expected:
            errors.append(
                "clean {} grid {} counts {} != {}".format(
                    model_id, grid_index, detected, expected
                )
            )
    return errors, {
        "grid_index_checked": grid_index,
        "tf_ppm_checked": grid[grid_index],
        "models_checked": len(MODEL_IDS),
        "n_test_fpr_checked": len(MODEL_IDS),
    }


def _spot_exp1b_calibration(config, simulator, callers, calib_parsed,
                            k0, ng0, umi0, base):
    """Reproduce Exp1B condition 0 thresholds and calibration FPR."""
    params = config["params"]
    cal_res = simulator.simulate(
        n_samples=int(params["n_calibration_null"]), K=k0, tf=0.0,
        seed=base + 6300, input_ng=ng0, umi_mode=umi0,
        tracking_mode="tumor_informed", regime="clean", wbc_depth=0,
        overdispersion_kappa=None,
    )
    cal_map = {
        (r["K"], r["input_ng"], r["umi_mode"], r["model"]): r
        for r in calib_parsed if r["experiment"] == "exp1b"
    }
    errors = []
    thresholds = {}
    for model_id in MODEL_IDS:
        scores = callers[model_id].score(cal_res["obs"])
        threshold = float(
            callers[model_id].fit_threshold_from_scores(
                scores, params["target_fpr"]
            )
        )
        thresholds[model_id] = threshold
        cal_fp = int(np.sum(np.asarray(scores) > threshold))
        cal_fpr = float(cal_fp) / float(np.asarray(scores).shape[0])
        csv_cal = cal_map.get((k0, ng0, umi0, model_id))
        if csv_cal is None:
            errors.append("missing exp1b calibration row cond0 {}".format(model_id))
            continue
        if not _close(threshold, csv_cal["threshold"]):
            errors.append("cond0 {} threshold mismatch".format(model_id))
        if not _close(cal_fpr, csv_cal["empirical_fpr_calibration"]):
            errors.append("cond0 {} cal_fpr mismatch".format(model_id))
    return errors, thresholds, cal_res


def _spot_exp1b_condition0(config, simulator, counts_payload, calib_parsed):
    """Re-simulate Exp1B condition 0 calibration + all grids; compare."""
    params = config["params"]
    base = int(params["seed"])
    grid = [float(v) for v in params["lod_grid_primary_ppm"]]
    secondary = config["pipeline"]["experiments"]["exp1"]["expansion_secondary"]
    k0 = int(secondary["K_grid"][0])
    ng0 = float(secondary["input_ng_grid"][0])
    umi0 = str(secondary["umi_modes"][0])
    callers = _build_direct_callers(config["project_root"], config["pipeline"], None)
    errors, thresholds, _ = _spot_exp1b_calibration(
        config, simulator, callers, calib_parsed, k0, ng0, umi0, base
    )
    count_map = {
        (int(r["condition_index"]), r["model"]): r
        for r in counts_payload["exp1b"]["rows"] if int(r["condition_index"]) == 0
    }
    for grid_index, tf_ppm in enumerate(grid):
        grid_res = simulator.simulate(
            n_samples=int(params["n_eval_per_grid"]), K=k0,
            tf=tf_ppm * 1e-6, seed=base + 6400 + grid_index,
            input_ng=ng0, umi_mode=umi0, tracking_mode="tumor_informed",
            regime="clean", wbc_depth=0, overdispersion_kappa=None,
        )
        for model_id in MODEL_IDS:
            scores = callers[model_id].score(grid_res["obs"])
            detected = int(np.sum(np.asarray(scores) > thresholds[model_id]))
            expected = int(
                count_map[(0, model_id)]["detected_counts"][grid_index]
            )
            if detected != expected:
                errors.append(
                    "exp1b cond0 {} grid {} counts {} != {}".format(
                        model_id, grid_index, detected, expected
                    )
                )
    return errors, {
        "condition": {"K": k0, "input_ng": ng0, "umi_mode": umi0},
        "models_checked": len(MODEL_IDS),
        "grids_checked": len(grid),
    }


def _spot_cache_equivalence(config, simulator):
    """Verify cached production suite scores equal direct caller scores."""
    from exp1_models import build_model_suite

    root = config["project_root"]
    base = int(config["params"]["seed"])
    errors = []
    metrics = {}
    for tag, kappa, seed, regime, wbc in (
        ("complex", 4.0, base + 7901, "complex", 300),
        ("clean", None, base + 7902, "clean", 0),
    ):
        obs = simulator.simulate(
            n_samples=128, K=16, tf=100e-6, seed=seed, input_ng=30.0,
            umi_mode="sscs", tracking_mode="tumor_informed", regime=regime,
            wbc_depth=wbc, overdispersion_kappa=kappa,
        )["obs"]
        suite = build_model_suite(config["pipeline"], kappa, project_root=root)
        cached_scores = suite.score_all(obs)
        direct = _build_direct_callers(root, config["pipeline"], kappa)
        max_diffs = {}
        for model_id in MODEL_IDS:
            diff = float(np.max(np.abs(
                np.asarray(cached_scores[model_id], dtype=np.float64)
                - np.asarray(direct[model_id].score(obs), dtype=np.float64)
            )))
            max_diffs[model_id] = diff
            if diff != 0.0:
                errors.append(
                    "{} {} cache score diff {}".format(tag, model_id, diff)
                )
        stats = suite.score_stats()
        if stats["hits"] < 1 or stats["calls"] != 2:
            errors.append("{} cache stats unexpected {}".format(tag, stats))
        if suite.callers["M3b"].kappa != kappa:
            errors.append("{} M3b kappa mismatch".format(tag))
        metrics[tag] = {
            "max_abs_score_diff": max_diffs,
            "cache_stats": stats,
            "m3b_kappa": suite.callers["M3b"].kappa,
        }
    return errors, metrics


def check_independent_spot_simulation(config, stage06_abs):
    """Run independent spot simulations/scoring and cache equivalence check."""
    t0 = time.perf_counter()
    simulator = load_simulator(project_root=config["project_root"])
    counts = _load_counts(stage06_abs)
    parsed_a = _load_parsed_exp1a(config, stage06_abs)
    header_c, rows_c = read_csv_table(
        os.path.join(stage06_abs, "exp1_calibration_fpr.csv"),
        "exp1_calibration_fpr.csv",
    )
    calib_parsed = _parse_calibration_rows(header_c, rows_c)
    errors = []
    errors_a, metrics_a = _spot_exp1a_clean(config, simulator, counts, parsed_a)
    errors.extend(errors_a)
    errors_b, metrics_b = _spot_exp1b_condition0(
        config, simulator, counts, calib_parsed
    )
    errors.extend(errors_b)
    errors_c, metrics_c = _spot_cache_equivalence(config, simulator)
    errors.extend(errors_c)
    elapsed = float(time.perf_counter() - t0)
    metrics = {
        "exp1a_clean_spot": metrics_a,
        "exp1b_condition0_spot": metrics_b,
        "cache_equivalence": metrics_c,
        "n_errors": len(errors),
        "errors": errors[:20],
        "elapsed_seconds": elapsed,
    }
    summary = (
        "spot simulation/cache: exp1a_clean + exp1b_cond0 + cache errors={}"
        .format(len(errors))
    )
    return {"passed": not errors, "summary": summary, "metrics": metrics}
