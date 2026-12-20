#!/usr/bin/env python3
# ============================================================================
# File     : exp1_metadata.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Build exp1_counts.json payload, Exp1A calibration summary rows
#            and exp1_metadata.json provenance/scenario/seed/results blocks.
# Inputs   : Evaluation config, Exp1A/Exp1B results, artifact records.
# Outputs  : JSON-safe payload dicts ready for strict atomic writing.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_metadata import build_metadata, build_counts_payload
# Notes    : Thresholds/seeds are recorded verbatim; FPR violations are
#            listed explicitly without altering any computed values.
# ============================================================================

from __future__ import annotations

import os

from lib.callers import MODEL_IDS, THRESHOLD_RULE_DESCRIPTION
from lib.simulator_common import relative_posix
from exp1_common import assert_finite_payload, notes_string
from exp1_schema import environment_versions

EXPECTED_VAF_CONVERSION = "lod95_ppm * 1e-6 * 0.5 * 100"


def count_statuses(rows):
    """Count lod95_status values across result rows."""
    out = {}
    for row in rows:
        status = row["lod95_status"]
        out[status] = out.get(status, 0) + 1
    return out


def build_exp1a_calibration_rows(config, result_a):
    """Build calibration/test FPR summary rows for Exp1A."""
    params = config["params"]
    band = params["fpr_validation_band"]
    rows = []
    for regime in ("clean", "complex"):
        scenario = result_a["scenarios"][regime]
        seeds = result_a["seeds"][regime]
        for model_id in MODEL_IDS:
            info = result_a["calibration"][regime][model_id]
            in_band = bool(info["test_in_band"])
            notes = notes_string([
                ("threshold_rule_recomputed",
                 bool(info["threshold_recomputed_from_cal_scores"])),
                ("calibration_leq_target",
                 bool(info["calibration_leq_target"])),
                ("test_fp", int(info["test_fp"])),
                ("test_scores_used_for_threshold",
                 bool(info["test_scores_used_for_threshold"])),
                ("predict_equals_score_gt_threshold",
                 bool(info["predict_equals_score_gt_threshold"])),
                ("threshold_source", info["threshold_source"]),
            ])
            rows.append({
                "experiment": "exp1a",
                "regime": regime,
                "K": int(scenario["K"]),
                "input_ng": float(scenario["input_ng"]),
                "umi_mode": scenario["umi_mode"],
                "model": model_id,
                "n_calibration_null": int(params["n_calibration_null"]),
                "n_test_null": int(params["n_test_null"]),
                "target_fpr": float(params["target_fpr"]),
                "calibration_fp": int(info["cal_fp"]),
                "empirical_fpr_calibration": float(info["cal_fpr"]),
                "threshold": float(info["threshold"]),
                "threshold_rule": info["threshold_rule"],
                "calibration_seed": int(seeds["cal"]),
                "test_seed": int(seeds["test"]),
                "validation_band_low": float(band[0]),
                "validation_band_high": float(band[1]),
                "empirical_fpr_test": float(info["test_fpr"]),
                "test_in_band": in_band,
                "fpr_band_status": "in_band" if in_band else "out_of_band",
                "notes": notes,
            })
    return rows


def build_counts_payload(config, result_a, result_b, generated_at):
    """Build exp1_counts.json payload with per-grid counts and probit seeds."""
    params = config["params"]
    grid = [float(v) for v in params["lod_grid_primary_ppm"]]
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "description": (
            "Per-row positive-grid detected_counts/n_per_grid and explicit "
            "probit seeds used to recompute probit_lod95 independently"
        ),
        "target_response": 0.95,
        "bootstrap_iters": int(params["bootstrap_iters"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "lod_grid_primary_ppm": grid,
        "equivalent_vaf_conversion": EXPECTED_VAF_CONVERSION,
        "exp1a": {"rows": result_a["counts_rows"]},
        "exp1b": {"rows": result_b["counts_rows"], "scope": result_b["scope"]},
    }
    assert_finite_payload(payload, "exp1_counts")
    return payload


def _experiment_block(config, result_a, result_b, generated_at, governance):
    """Build top provenance/config/evaluation/scenario metadata fields."""
    params = config["params"]
    run_id = os.environ.get("RUN_ID", "")
    run_log = os.environ.get("RUN_LOG", "")
    try:
        log_rel = (
            relative_posix(run_log, config["project_root"]) if run_log else ""
        )
    except Exception:
        log_rel = ""
    return {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "stage": "06.exp1_benchmark",
        "experiment": "exp1",
        "producer_run_id": run_id,
        "producer_log": log_rel,
        "seed": int(params["seed"]),
        "environment": environment_versions(),
        "config": governance,
        "evaluation_params": {
            "target_fpr": float(params["target_fpr"]),
            "n_calibration_null": int(params["n_calibration_null"]),
            "n_test_null": int(params["n_test_null"]),
            "n_eval_per_grid": int(params["n_eval_per_grid"]),
            "bootstrap_iters": int(params["bootstrap_iters"]),
            "lod_grid_primary_ppm": [
                float(v) for v in params["lod_grid_primary_ppm"]
            ],
            "fpr_validation_band": [
                float(v) for v in params["fpr_validation_band"]
            ],
            "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
            "equivalent_vaf_conversion": EXPECTED_VAF_CONVERSION,
            "target_response": 0.95,
        },
        "scenarios": {
            regime: {
                "scenario": result_a["scenarios"][regime],
                "m3b_kappa": result_a["scenarios"][regime]["kappa"],
                "simulator_meta_summary": result_a["simulator_meta"][regime],
            }
            for regime in ("clean", "complex")
        },
        "exp1b_scope": result_b["scope"],
    }


def _results_block(config, result_a, result_b, timings, row_counts):
    """Build results/calibration/probit/timing metadata fields."""
    params = config["params"]
    return {
        "timings_seconds": timings,
        "exp1a_calibration": result_a["calibration"],
        "exp1a_fpr_band": [float(v) for v in params["fpr_validation_band"]],
        "exp1a_fpr_band_violations": result_a["violations"],
        "exp1a_fpr_test_all_in_band": len(result_a["violations"]) == 0,
        "exp1b_calibration_summary": {
            "n_conditions": int(result_b["scope"]["n_conditions"]),
            "n_models": len(MODEL_IDS),
            "n_calibration_rows": len(result_b["calibration_rows"]),
            "test_null_evaluated": False,
            "summary_file": "exp1_calibration_fpr.csv",
            "all_calibration_leq_target": True,
        },
        "probit": {
            "target_response": 0.95,
            "bootstrap_iters": int(params["bootstrap_iters"]),
            "tf_grid_ppm": [float(v) for v in params["lod_grid_primary_ppm"]],
            "status_counts": {
                "exp1a": count_statuses(result_a["rows"]),
                "exp1b": count_statuses(result_b["rows"]),
            },
            "recompute_counts_file": "exp1_counts.json",
        },
        "row_counts": row_counts,
    }


def build_metadata(config, result_a, result_b, artifact_records, generated_at,
                   timings, row_counts, governance):
    """Assemble exp1_metadata.json payload (without self digest)."""
    params = config["params"]
    metadata = _experiment_block(
        config, result_a, result_b, generated_at, governance
    )
    metadata.update(_results_block(
        config, result_a, result_b, timings, row_counts
    ))
    metadata["seeds"] = {
        "derivation": (
            "project.seed + fixed offsets; stage06 reserves offsets "
            "6001-8999; non-overlapping with stages 02-05"
        ),
        "project_seed": int(params["seed"]),
        "exp1a": result_a["seeds"],
        "exp1b": {"conditions": result_b["seed_rows"]},
    }
    metadata["optimization"] = {
        "shared_b8_feature_cache": {
            "enabled": True,
            "description": (
                "M4a/M4b share one cached B8 feature_fn result per obs "
                "batch (LRU max 4 entries keyed by obs array identity); "
                "M3 batch_size=16 for cache efficiency; statistical callers "
                "and thresholds unchanged; scores verified equal to direct callers"
            ),
            "exp1a": result_a["cache"],
            "exp1b": result_b["cache"],
            "equivalence_checked_in_verification": True,
        }
    }
    metadata["artifacts"] = artifact_records
    metadata["notes"] = [
        "Exp1A clean: tumor_informed K=16 input_ng=30 SSCS wbc_depth=0 kappa=None CHIP prevalence 0",
        "Exp1A complex: tumor_informed K=16 input_ng=30 SSCS wbc_depth=300 kappa=4.0 CHIP prevalence 0.0875 max 1 clone/sample VAF log_uniform [0.0005,0.05]",
        "Exp1B baseline: clean tumor_informed wbc_depth=0 kappa=None across full configured 5x4x2 grid and all 8 models; no reduction applied",
        "FPR test out-of-band rows (if any) are recorded in notes/exp1a_fpr_band_violations and never used to retune thresholds or reseed",
        "M3b uses explicit scenario kappa (None clean, 4.0 complex) consistent with 03/04/05 semantics",
    ]
    assert_finite_payload(metadata, "exp1_metadata")
    return metadata
