#!/usr/bin/env python3
# ============================================================================
# File     : exp3_theory_tfstar.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Compute TF* phase-boundary table from main-table shares and run
#            independent 10k theoretical physical-zero validation cohorts.
# Inputs   : Exp3 spec/seed tables, thresholds, callers/simulator and main
#            attribution rows from the calibration/positive phases.
# Outputs  : In-memory TF* rows with filled main tf_star_flag and theory
#            validation rows plus phase elapsed timings.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_theory_tfstar import compute_tf_star_table
# Notes    : TF* uses lib.evaluation.compute_tf_star on ascending main TF
#            shares; theory validation uses lib.evaluation check and
#            attribution with n=10000 independent UMI cohorts.
# ============================================================================

from __future__ import annotations

import time

from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    check_theoretical_zero,
    compute_tf_star,
)

from exp3_phase_utils import calibration_key, simulate_condition


def format_tf_star_flag(result):
    """Render the main-table tf_star_flag for one compute_tf_star result."""
    status = result["tf_star_status"]
    if status == "ok":
        return "tf_star={}".format(repr(float(result["tf_star_ppm"])))
    return str(status)


def compute_tf_star_table(main_rows, spec):
    """Compute TF* per (K, UMI, model) from main shares and fill row flags."""
    tf_rows = []
    flag_map = {}
    start_all = time.perf_counter()
    for K in spec["K_grid"]:
        for umi_mode in spec["umi_modes"]:
            for model in spec["models"]:
                selected = [
                    row for row in main_rows
                    if int(row["K"]) == int(K)
                    and row["umi_mode"] == umi_mode
                    and row["model"] == model
                ]
                selected.sort(key=lambda item: float(item["tf_ppm"]))
                tf_values = [row["tf_ppm"] for row in selected]
                share_phys = [row["share_phys"] for row in selected]
                share_algo = [row["share_algo"] for row in selected]
                result = compute_tf_star(tf_values, share_phys, share_algo)
                interval = result.get("crossing_interval")
                low = None if interval is None else float(interval[0])
                high = None if interval is None else float(interval[1])
                tf_rows.append({
                    "K": int(K),
                    "umi_mode": umi_mode,
                    "model": model,
                    "tf_star_ppm": result["tf_star_ppm"],
                    "tf_star_status": result["tf_star_status"],
                    "n_points": len(selected),
                    "n_valid_points": int(result["n_valid"]),
                    "n_dropped": int(result["n_dropped"]),
                    "crossing_interval_low_ppm": low,
                    "crossing_interval_high_ppm": high,
                    "note": result["note"],
                })
                flag_map[(int(K), umi_mode, model)] = format_tf_star_flag(result)
    for row in main_rows:
        key = (int(row["K"]), row["umi_mode"], row["model"])
        if key not in flag_map:
            raise EvaluationError("missing tf_star flag for {}".format(key))
        row["tf_star_flag"] = flag_map[key]
    return tf_rows, time.perf_counter() - start_all


def _theory_row(record, model, attr, theory_check):
    """Build one 10k theory-validation table row dict."""
    tol = float(theory_check["tolerance"])
    passed = bool(
        theory_check["passed"]
        and attr["theory_within_tolerance"]
        and attr["identities_ok"]
    )
    notes = "ok" if passed else "failed_tolerance_or_truth_check"
    return {
        "tf_ppm": record["tf_ppm"],
        "K": int(record["K"]),
        "umi_mode": record["umi_mode"],
        "input_ng": float(record["input_ng"]),
        "model": model,
        "n_pos": int(attr["n_pos"]),
        "n_physical_zero": int(attr["n_physical_zero"]),
        "n_molecule_present": int(attr["n_molecule_present"]),
        "empirical_zero_prob": float(attr["empirical_zero_prob"]),
        "theoretical_zero_prob": float(attr["theoretical_zero_prob"]),
        "theoretical_zero_prob_pre_filter": float(
            attr["theoretical_zero_prob_pre_filter"]
        ),
        "abs_theory_minus_empirical": float(
            abs(attr["theoretical_zero_prob"] - attr["empirical_zero_prob"])
        ),
        "tolerance": tol,
        "passed": passed,
        "truth_vs_recomputed_max_abs_diff": attr[
            "max_truth_vs_recomputed_diff"
        ],
        "check_theoretical_abs_diff": float(theory_check["absolute_diff"]),
        "check_theoretical_passed": bool(theory_check["passed"]),
        "seed": int(record["seed"]),
        "notes": notes,
    }


def run_theory_validation_phase(simulator, callers, spec, seeds, thresholds):
    """Run independent 10k cohorts per UMI and attribute all models/check theory."""
    scenario = spec["scenario"]
    tol = spec["theory_tolerance"]
    rows = []
    start_all = time.perf_counter()
    for record in seeds["theory_validation"]:
        K = int(record["K"])
        umi_mode = record["umi_mode"]
        input_ng = float(record["input_ng"])
        batch = simulate_condition(
            simulator, scenario, spec["n_theory_validation"], K,
            spec["primary_tf"], input_ng, umi_mode, record["seed"],
        )
        theory_check = check_theoretical_zero(
            batch["obs"], batch["truth"], tolerance=tol
        )
        for model in spec["models"]:
            key = calibration_key("main", K, input_ng, umi_mode, model)
            if key not in thresholds:
                raise EvaluationError(
                    "missing theory-validation calibration key {}".format(key)
                )
            predictions = callers[model].predict(batch["obs"], thresholds[key])
            attr = attribute_false_negatives(
                batch["obs"], batch["truth"], predictions,
                theoretical_tolerance=tol,
            )
            rows.append(_theory_row(record, model, attr, theory_check))
    return rows, time.perf_counter() - start_all
