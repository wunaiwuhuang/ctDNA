#!/usr/bin/env python3
# ============================================================================
# File     : exp3_summaries.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Summaries for main table, TF*, 10k theory validation, input
#            sensitivity and calibration FPR; assemble metadata payload and
#            print production run summary.
# Inputs   : In-memory Exp3 rows/spec/seeds/artifacts/timings from the runner
#            and exp3_io helpers.
# Outputs  : JSON-safe summary/metadata dictionaries and run log lines.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_summaries import assemble_metadata
# Notes    : Strictly mirrors actual rows (no smoothing); out-of-band test
#            FPR records are listed verbatim for audit.
# ============================================================================

from __future__ import annotations

import os

import numpy as np

from lib.simulator_common import md5_file, relative_posix

from exp3_io import _config_section, environment_versions


def _row_identity_ok(row, tol=1e-12):
    """Check integer/rate count identities on a parsed production row."""
    n_pos = int(row["n_pos"])
    fn_total = int(row["fn_phys"]) + int(row["fn_algo"])
    counts_ok = (
        n_pos == fn_total + int(row["tp_true"]) + int(row["lucky_fp"])
        and int(row["n_physical_zero"]) == int(row["fn_phys"]) + int(row["lucky_fp"])
        and int(row["n_molecule_present"]) == int(row["fn_algo"]) + int(row["tp_true"])
    )
    rates_ok = (
        abs(float(row["fnr_total"]) - float(row["fnr_phys"]) - float(row["fnr_algo"])) <= tol
    )
    shares_ok = True
    if fn_total > 0:
        shares_ok = abs(float(row["share_phys"]) + float(row["share_algo"]) - 1.0) <= tol
    elif row["share_phys"] is not None or row["share_algo"] is not None:
        shares_ok = False
    return bool(counts_ok and rates_ok and shares_ok)


def summarize_main_rows(rows, tolerance):
    """Summarize main-table share-undefined and single-row theory deviations."""
    abs_diffs = [
        abs(float(row["empirical_zero_prob"]) - float(row["theoretical_zero_prob"]))
        for row in rows
    ]
    over = []
    for row, diff in zip(rows, abs_diffs):
        if diff > float(tolerance):
            over.append({
                "tf_ppm": row["tf_ppm"],
                "K": int(row["K"]),
                "umi_mode": row["umi_mode"],
                "model": row["model"],
                "abs_theory_minus_empirical": float(diff),
            })
    return {
        "n_rows": len(rows),
        "n_share_undefined_rows": sum(
            1 for row in rows if row["share_phys"] is None
        ),
        "n_theory_abs_diff_gt_tolerance_rows": len(over),
        "theory_tolerance": float(tolerance),
        "max_abs_theory_minus_empirical": float(max(abs_diffs)) if abs_diffs else None,
        "mean_abs_theory_minus_empirical": (
            float(np.mean(abs_diffs)) if abs_diffs else None
        ),
        "median_abs_theory_minus_empirical": (
            float(np.median(abs_diffs)) if abs_diffs else None
        ),
        "rows_theory_abs_diff_gt_tolerance": over,
        "identities_ok_all_rows": all(_row_identity_ok(row) for row in rows),
    }


def summarize_tf_star(tf_rows, spec):
    """Summarize TF* status counts, per-model counts and primary-model results."""
    statuses = ("ok", "crossing_out_of_range", "insufficient_points")
    counts = {status: 0 for status in statuses}
    by_model = {model: {status: 0 for status in statuses}
                for model in spec["models"]}
    primary_results = []
    for row in tf_rows:
        status = row["tf_star_status"]
        counts[status] = counts.get(status, 0) + 1
        model = row["model"]
        by_model.setdefault(model, {status: 0 for status in statuses})
        by_model[model][status] = by_model[model].get(status, 0) + 1
        if model == spec["primary_model"]:
            primary_results.append({
                "K": int(row["K"]),
                "umi_mode": row["umi_mode"],
                "tf_star_ppm": row["tf_star_ppm"],
                "tf_star_status": status,
            })
    return {
        "n_groups": len(tf_rows),
        "status_counts": counts,
        "status_counts_by_model": by_model,
        "primary_model": spec["primary_model"],
        "primary_model_results": primary_results,
    }


def summarize_theory(theory_rows, spec):
    """Summarize 10k theory-validation rows and primary-model acceptance."""
    compact = []
    for row in theory_rows:
        compact.append({
            "tf_ppm": row["tf_ppm"],
            "K": int(row["K"]),
            "umi_mode": row["umi_mode"],
            "input_ng": float(row["input_ng"]),
            "model": row["model"],
            "n_pos": int(row["n_pos"]),
            "n_physical_zero": int(row["n_physical_zero"]),
            "empirical_zero_prob": float(row["empirical_zero_prob"]),
            "theoretical_zero_prob": float(row["theoretical_zero_prob"]),
            "theoretical_zero_prob_pre_filter": float(
                row["theoretical_zero_prob_pre_filter"]
            ),
            "abs_theory_minus_empirical": float(row["abs_theory_minus_empirical"]),
            "passed": bool(row["passed"]),
            "seed": int(row["seed"]),
        })
    per_umi_primary = {}
    for umi in spec["umi_modes"]:
        selected = [
            row for row in theory_rows
            if row["umi_mode"] == umi and row["model"] == spec["primary_model"]
        ]
        if selected:
            row = selected[0]
            per_umi_primary[umi] = {
                "n_pos": int(row["n_pos"]),
                "n_physical_zero": int(row["n_physical_zero"]),
                "empirical_zero_prob": float(row["empirical_zero_prob"]),
                "theoretical_zero_prob": float(row["theoretical_zero_prob"]),
                "theoretical_zero_prob_pre_filter": float(
                    row["theoretical_zero_prob_pre_filter"]
                ),
                "abs_theory_minus_empirical": float(
                    row["abs_theory_minus_empirical"]
                ),
                "passed": bool(row["passed"]),
                "seed": int(row["seed"]),
            }
    abs_values = [float(row["abs_theory_minus_empirical"]) for row in theory_rows]
    all_passed = bool(theory_rows) and all(bool(row["passed"]) for row in theory_rows)
    m3a_ok = bool(
        len(per_umi_primary) == len(spec["umi_modes"])
        and all(info["passed"] for info in per_umi_primary.values())
        and all(bool(row["passed"]) for row in theory_rows
                if row["model"] == spec["primary_model"])
    )
    return {
        "n_rows": len(theory_rows),
        "n_theory_validation": int(spec["n_theory_validation"]),
        "tolerance": float(spec["theory_tolerance"]),
        "all_rows_passed": all_passed,
        "m3a_both_umi_passed": m3a_ok,
        "max_abs_theory_minus_empirical": max(abs_values) if abs_values else None,
        "per_umi_primary": per_umi_primary,
        "rows": compact,
    }


def summarize_input(input_rows, spec):
    """Summarize input-sensitivity coverage and primary-model key metrics."""
    primary_rows = []
    for row in input_rows:
        if row["model"] != spec["primary_model"]:
            continue
        primary_rows.append({
            "input_ng": float(row["input_ng"]),
            "umi_mode": row["umi_mode"],
            "threshold": float(row["threshold"]),
            "n_pos": int(row["n_pos"]),
            "n_physical_zero": int(row["n_physical_zero"]),
            "fn_phys": int(row["fn_phys"]),
            "fn_algo": int(row["fn_algo"]),
            "tp_true": int(row["tp_true"]),
            "lucky_fp": int(row["lucky_fp"]),
            "fnr_total": float(row["fnr_total"]),
            "fnr_phys": float(row["fnr_phys"]),
            "fnr_algo": float(row["fnr_algo"]),
            "sens_cond": float(row["sens_cond"]),
            "theoretical_zero_prob": float(row["theoretical_zero_prob"]),
            "empirical_zero_prob": float(row["empirical_zero_prob"]),
            "share_phys": row["share_phys"],
            "share_algo": row["share_algo"],
        })
    return {
        "n_rows": len(input_rows),
        "input_ng_grid": list(spec["input_ng_grid"]),
        "umi_modes": list(spec["umi_modes"]),
        "models": list(spec["models"]),
        "tf_ppm": spec["input_sensitivity_tf_ppm"],
        "K": int(spec["input_sensitivity_K"]),
        "primary_model": spec["primary_model"],
        "n_share_undefined_rows": sum(
            1 for row in input_rows if row["share_phys"] is None
        ),
        "primary_model_summary": primary_rows,
    }


def summarize_calibration(cal_rows):
    """Summarize calibration protocol flags, FPR band outcomes and violations."""
    flags = {
        "calibration_leq_target_all": all(
            bool(row["calibration_leq_target"]) for row in cal_rows
        ),
        "predict_equals_score_gt_threshold_all": all(
            bool(row["predict_equals_score_gt_threshold"]) for row in cal_rows
        ),
        "threshold_recomputed_from_cal_scores_all": all(
            bool(row["threshold_recomputed_from_cal_scores"]) for row in cal_rows
        ),
        "test_scores_used_for_threshold_none": all(
            not bool(row["test_scores_used_for_threshold"]) for row in cal_rows
        ),
        "threshold_source_calibration_null_only_all": all(
            row["threshold_source"] == "calibration_null_only"
            for row in cal_rows
        ),
    }
    violations = []
    for row in cal_rows:
        if not bool(row["test_in_band"]):
            violations.append({
                "scope": row["scope"],
                "K": int(row["K"]),
                "input_ng": float(row["input_ng"]),
                "umi_mode": row["umi_mode"],
                "model": row["model"],
                "test_fpr": float(row["test_fpr"]),
                "test_fp": int(row["test_fp"]),
                "validation_band_low": float(row["validation_band_low"]),
                "validation_band_high": float(row["validation_band_high"]),
                "cal_seed": int(row["cal_seed"]),
                "test_seed": int(row["test_seed"]),
            })
    n_main = sum(1 for row in cal_rows if row["scope"] == "main")
    n_input = sum(
        1 for row in cal_rows if row["scope"] == "input_sensitivity"
    )
    n_in = sum(1 for row in cal_rows if bool(row["test_in_band"]))
    return {
        "n_records": len(cal_rows),
        "n_main": n_main,
        "n_input_sensitivity": n_input,
        "n_test_in_band": n_in,
        "n_out_of_band": len(cal_rows) - n_in,
        "all_test_fpr_in_band": len(cal_rows) == n_in,
        "protocol_checks": flags,
        "protocol_all_ok": all(flags.values()),
        "violations": violations,
    }


def assemble_metadata(config, spec, seeds, cal_rows, main_rows, tf_rows,
                      input_rows, theory_rows, timings, artifacts,
                      run_id, generated_at):
    """Assemble the strict JSON exp3_metadata.json payload."""
    return {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "stage": "08.exp3_fn_attribution",
        "experiment": "exp3_fn_attribution",
        "task_id": "T-EXP3-001",
        "environment": environment_versions(),
        "config": _config_section(config),
        "exp3_spec": spec,
        "seeds": seeds,
        "artifacts": artifacts,
        "runtime": {
            "run_id": run_id,
            "script": "01.run_exp3.py",
            "host": config.get("paths", {}).get("project", {}).get("host"),
            "timings": {key: float(value) for key, value in timings.items()},
        },
        "main_table_summary": summarize_main_rows(
            main_rows, spec["theory_tolerance"]
        ),
        "tf_star_summary": summarize_tf_star(tf_rows, spec),
        "theory_validation": summarize_theory(theory_rows, spec),
        "input_sensitivity": summarize_input(input_rows, spec),
        "calibration_fpr_summary": summarize_calibration(cal_rows),
    }



def print_production_summary(metadata, metadata_path, project_root):
    """Print concise production outcomes and artifact digest into the run log."""
    cal = metadata["calibration_fpr_summary"]
    theory = metadata["theory_validation"]
    tf_summary = metadata["tf_star_summary"]
    main = metadata["main_table_summary"]
    print(
        "main_rows={} share_undefined={} theory_abs_diff_gt_tol={} "
        "max_abs_diff={}".format(
            main["n_rows"], main["n_share_undefined_rows"],
            main["n_theory_abs_diff_gt_tolerance_rows"],
            main["max_abs_theory_minus_empirical"],
        )
    )
    print(
        "calibration_records={} in_band={} out_of_band={} protocol_all_ok={}".format(
            cal["n_records"], cal["n_test_in_band"],
            cal["n_out_of_band"], cal["protocol_all_ok"],
        )
    )
    if cal["violations"]:
        print(
            "calibration_out_of_band_records={}".format(
                ";".join(
                    "{scope}:K{K}:input{input_ng}:{umi_mode}:{model}:test={test_fpr:.4f}".format(**item)
                    for item in cal["violations"]
                )
            )
        )
    print(
        "theory_10k m3a_both_umi_passed={} all_rows_passed={} max_abs_diff={}".format(
            theory["m3a_both_umi_passed"], theory["all_rows_passed"],
            theory["max_abs_theory_minus_empirical"],
        )
    )
    for item in theory["per_umi_primary"].items():
        umi, info = item
        print(
            "theory_10k[{}]: n={} empirical={:.6f} theoretical={:.6f} "
            "pre={:.6f} abs_diff={:.6f} passed={}".format(
                umi, info["n_pos"], info["empirical_zero_prob"],
                info["theoretical_zero_prob"],
                info["theoretical_zero_prob_pre_filter"],
                info["abs_theory_minus_empirical"], info["passed"],
            )
        )
    print(
        "tf_star_groups={} status_counts={}".format(
            tf_summary["n_groups"], tf_summary["status_counts"]
        )
    )
    for item in tf_summary["primary_model_results"]:
        print(
            "tf_star[{} K={} {}]: status={} tf_star_ppm={}".format(
                tf_summary["primary_model"], item["K"], item["umi_mode"],
                item["tf_star_status"], item["tf_star_ppm"],
            )
        )
    print(
        "input_sensitivity_rows={} inputs={} umi={} models={}".format(
            metadata["input_sensitivity"]["n_rows"],
            metadata["input_sensitivity"]["input_ng_grid"],
            metadata["input_sensitivity"]["umi_modes"],
            metadata["input_sensitivity"]["models"],
        )
    )
    print(
        "metadata: {} md5={} bytes={} elapsed_total_s={:.3f}".format(
            relative_posix(metadata_path, project_root),
            md5_file(metadata_path), os.path.getsize(metadata_path),
            metadata["runtime"]["timings"].get("total_s", float("nan")),
        )
    )
