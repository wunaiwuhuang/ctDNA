#!/usr/bin/env python3
# ============================================================================
# File     : exp2_metadata.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Build exp2_metadata.json payload: config/upstream md5s, model,
#            scenario, panel metadata, CHIP weight design, strategy definitions,
#            gene-group rules, seed table, cohort counts, chip/WBC diagnostics,
#            threshold evidence, artifacts and timing.
# Inputs   : Exp2 config, experiment results, main/calibration rows, artifact
#            records, run directory and timing.
# Outputs  : JSON-safe metadata dict (strictly finite; no arrays persisted).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : payload = build_metadata_payload(...)
# Notes    : Artifact md5/bytes cover the CSV/JSON/figure products; the
#            metadata file's own md5/bytes live in manifest.tsv and the
#            verification JSON (self-hash cannot be embedded).
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import THRESHOLD_RULE_DESCRIPTION
from lib.simulator_common import iso_utc_now, relative_posix

from exp2_common import EXP2_STAGE, GENE_GROUP_ORDER, GROUPS_3, Exp2Error


def _environment_versions():
    """Collect interpreter and key package versions without side effects."""
    import importlib.metadata as metadata
    import sys

    import numpy
    import scipy
    import yaml

    versions = {
        "python": sys.version.split()[0],
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "yaml": getattr(yaml, "__version__", None),
    }
    for package in ("matplotlib", "statsmodels", "scikit-learn"):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def _strategy_definitions_metadata(config):
    """Convert strategy definitions into JSON-safe descriptive records."""
    out = []
    for item in config["strategy_defs"]:
        keep_mask = item["keep_mask_loci"]
        out.append(
            {
                "strategy": item["strategy"],
                "blacklist_groups": list(item["blacklist_groups"]),
                "blacklist_loci_indices": list(item["blacklist_loci_indices"]),
                "blacklist_loci_count": int(item["blacklist_loci_count"]),
                "kept_loci_count": int(item["kept_loci_count"]),
                "keep_mask_loci": [bool(value) for value in keep_mask.tolist()],
                "wbc_depth": int(item["wbc_depth"]),
                "wbc_mode": item["wbc_mode"],
                "wbc_min_support": int(item["wbc_min_support"]),
                "description": item["description"],
            }
        )
    return out


def _cohort_metadata(config, experiment):
    """Build per-strategy cohort counts, seeds and group partition records."""
    cohorts = {}
    for name in experiment["strategies"]:
        state = experiment["states"][name]
        cal = state["calibration"]
        lod = state["lod"]
        pos = {}
        for tf in config["tf_grid"]:
            tf_res = state["tf_results"][float(tf)]
            pos["{:g}".format(float(tf))] = {
                "n": int(tf_res["n_samples"]),
                "seed": int(tf_res["seed"]),
                "chip_present_fraction": float(tf_res["chip_present_fraction"]),
                "n_pos_by_group": dict(tf_res["n_pos_by_group"]),
                "tp_by_group": dict(tf_res["tp_by_group"]),
            }
        group_counts = {}
        for group in GENE_GROUP_ORDER:
            n_pos_by_tf = {}
            for tf in config["tf_grid"]:
                tf_res = state["tf_results"][float(tf)]
                n_pos_by_tf["{:g}".format(float(tf))] = int(
                    tf_res["n_pos_by_group"][group]
                )
            group_counts[group] = {
                "n_neg": int(cal["negative_metrics"][group]["n_neg"]),
                "n_pos_by_tf": n_pos_by_tf,
                "n_pos_lod_grid": list(lod["n_per_grid"][group]),
                "detected_lod_grid": list(lod["detected_counts"][group]),
            }
        test_diag = cal["test_chip_diagnostics"]
        cal_diag = cal["cal_chip_diagnostics"]
        cohorts[name] = {
            "cal_null_chip": {
                "n": int(cal["n_cal_chip"]),
                "seed": int(cal["seeds"]["cal_null_chip"]),
                "n_chip_present": int(cal_diag["n_chip_present"]),
                "chip_prevalence_empirical": float(
                    cal_diag["chip_prevalence_empirical"]
                ),
            },
            "test_null_chip": {
                "n": int(cal["n_test_chip"]),
                "seed": int(cal["seeds"]["test_null_chip"]),
                "n_chip_present": int(test_diag["n_chip_present"]),
                "n_no_chip": int(
                    cal["n_test_chip"] - test_diag["n_chip_present"]
                ),
                "chip_prevalence_empirical": float(
                    test_diag["chip_prevalence_empirical"]
                ),
            },
            "cal_null_nochip": {
                "n": int(cal["n_cal_nochip"]),
                "seed": int(cal["seeds"]["cal_null_nochip"]),
                "chip_prevalence_design": 0.0,
            },
            "positive_tf": pos,
            "lod_grid": {
                "n_per_grid": int(config["n_eval_per_grid"]),
                "seeds_used": lod["seeds_used"],
                "probit_seeds": lod["probit_seeds"],
            },
            "group_counts": group_counts,
        }
    return cohorts


def _threshold_metadata(config, experiment):
    """Build per-strategy threshold/calibration FPR summary metadata."""
    out = {}
    for name in experiment["strategies"]:
        state = experiment["states"][name]
        cal = state["calibration"]
        fpr = cal["fpr_result"]
        neg_all = cal["negative_metrics"]["all"]
        out[name] = {
            "threshold_recalibrated": float(cal["threshold_chip"]),
            "threshold_nochip": float(cal["threshold_nochip"]),
            "threshold_nochip_minus_chip": float(
                cal["threshold_nochip_minus_chip"]
            ),
            "cal_fp_chip": int(fpr["cal_fp"]),
            "cal_fpr_chip": float(fpr["cal_fpr"]),
            "test_fp_chip": int(fpr["test_fp"]),
            "test_fpr_chip": float(fpr["test_fpr"]),
            "test_in_band": bool(fpr["test_in_band"]),
            "calibration_leq_target": bool(fpr["calibration_leq_target"]),
            "predict_equals_score_gt_threshold": bool(
                fpr["predict_equals_score_gt_threshold"]
            ),
            "threshold_source": fpr["threshold_source"],
            "threshold_recomputed_from_cal_scores": bool(
                fpr["threshold_recomputed_from_cal_scores"]
            ),
            "threshold_rule": fpr["threshold_rule"],
            "cal_nochip_fp": int(cal["cal_nochip_fp"]),
            "cal_nochip_fpr": float(cal["cal_nochip_fpr"]),
            "test_fp_uncalibrated": int(neg_all["fp_uncalibrated"]),
            "uncalibrated_fpr": float(neg_all["uncalibrated_fpr"]),
            "uncalibrated_fpr_delta": float(
                neg_all["uncalibrated_fpr_delta"]
            ),
            "calibration_fpr_result": fpr,
            "negative_metrics_by_group": cal["negative_metrics"],
        }
    return out


def _gene_group_definition():
    """Return the documented self-consistent gene_group stratification rules."""
    return {
        "threshold_scope": (
            "Strategy-level threshold fitted on the full CHIP-containing "
            "negative calibration cohort (prevalence 0.45, target FPR 1%, "
            "calibration-only) and shared by all gene_group rows."
        ),
        "positive_grouping": (
            "Positive sample dominant tumor group = argmax over the three "
            "groups of mean truth f_tumor across loci in that group "
            "(equivalently mean clonality c since TF is constant per cohort); "
            "ties resolved by configured group order "
            "myeloid_chip, chip_driver_overlap, lung_specific."
        ),
        "negative_grouping": (
            "CHIP-containing negative sample dominant group = argmax over "
            "groups of sum truth f_chip across loci in that group; ties by "
            "configured group order; samples without CHIP are assigned -1."
        ),
        "all_row": (
            "Full 50-locus Panel, all positive test samples plus all "
            "CHIP-containing independent test negative samples (CHIP and "
            "no-CHIP negatives)."
        ),
        "group_rows": (
            "Positive subset with dominant tumor group g and negative subset "
            "with CHIP dominant group g (CHIP-present negatives only; "
            "no-CHIP negatives are included only in the all row and excluded "
            "from group rows)."
        ),
        "uncalibrated_fpr": (
            "Row-specific: applies the no-CHIP-baseline threshold of the same "
            "strategy to the same negative subset used by that row (all row "
            "uses all 5000 CHIP-containing test negatives)."
        ),
        "recalibrated_lod95": (
            "probit_lod95 on the positive TF grid (10-800 ppm, n=2000/grid, "
            "independent seed per gradient) with the strategy's recalibrated "
            "threshold; counts are stratified by the same positive dominant "
            "tumor group rule. LoD95 is a strategy x gene_group quantity and "
            "is repeated across the two TF rows in the main table."
        ),
        "notes": (
            "Each strategy uses independent simulation seeds distinct from the "
            "other strategies and from calibration/test splits."
        ),
    }


def _results_summary(config, experiment, main_rows, calibration_rows):
    """Summarize key strategy-level outcomes and LoD95 statuses."""
    in_band = {}
    lod_summary = {}
    for name in experiment["strategies"]:
        state = experiment["states"][name]
        in_band[name] = bool(state["calibration"]["fpr_result"]["test_in_band"])
        lod_summary[name] = {}
        for group in GENE_GROUP_ORDER:
            item = state["lod"]["probit_results"][group]
            lod_summary[name][group] = {
                "lod95_ppm": item["lod95_ppm"],
                "status": item["lod95_status"],
                "ci_low_ppm": item["lod95_ci_low_ppm"],
                "ci_high_ppm": item["lod95_ci_high_ppm"],
            }
    return {
        "n_main_rows": len(main_rows),
        "n_calibration_rows": len(calibration_rows),
        "strategies": experiment["strategies"],
        "tf_grid": [float(value) for value in config["tf_grid"]],
        "gene_group_order": list(GENE_GROUP_ORDER),
        "lod_grid_ppm": [float(value) for value in config["lod_grid_ppm"]],
        "test_fpr_in_band_by_strategy": in_band,
        "n_strategies_test_fpr_in_band": int(sum(in_band.values())),
        "lod95_by_strategy_group": lod_summary,
    }


def _config_metadata(config):
    """Build config/upstream md5 metadata from the loaded config."""
    return {
        "paths_file": config["paths_rel"],
        "paths_md5": config["paths_md5"],
        "pipeline_file": config["pipeline_rel"],
        "pipeline_md5": config["pipeline_md5"],
        "workflow_file": config["workflow_file"],
        "workflow_md5": config["workflow_md5"],
        "priors_file": config["priors_rel"],
        "priors_md5": config["priors_md5"],
        "project_seed": int(config["params"]["seed"]),
    }


def _run_metadata(project_root, run_dir, start_iso, end_iso, elapsed_s):
    """Build run directory/log/timing metadata using relative paths."""
    log_env = os.environ.get("RUN_LOG", "").strip()
    log_rel = None
    if log_env and os.path.isfile(log_env):
        log_rel = relative_posix(log_env, project_root)
    return {
        "run_id": os.environ.get("RUN_ID", ""),
        "run_dir": relative_posix(run_dir, project_root),
        "log": log_rel,
        "script_start": start_iso,
        "script_end": end_iso,
        "script_elapsed_s": float(elapsed_s),
    }


def _design_notes():
    """Return the documented design/interpretation notes list."""
    return [
        "M3a is the sole main-table reader per pipeline.experiments.exp3.primary_model; B.4 has no model column.",
        "Scenario: fixed_panel K=50, clean regime (overdispersion_kappa=None), SSCS, input_ng=30.0, TF positive test 0.2%/0.4% and LoD grid 10-800 ppm.",
        "CHIP clone locus weights: myeloid_chip 4.0, chip_driver_overlap 2.0, lung_specific 1.0 per locus (normalized group mass 60/110, 30/110, 20/110); prevalence 0.45, max 2 clones/sample, log-uniform VAF [0.0008,0.08].",
        "Strategies S1a/S1b apply observation-layer keep=False masks; S2/S3 use mechanistic WBC depth 300/3000 with pipeline min support 2/3.",
        "Thresholds are fitted only on independent CHIP-containing calibration null cohorts (prevalence 0.45, n=10000, target FPR 1%); test FPR is evaluated on independent CHIP-containing null cohorts (n=5000) and band status is recorded without seed tuning or threshold callback.",
        "Uncalibrated FPR applies a threshold fitted on an independent no-CHIP calibration null cohort (prevalence 0, n=10000) to the same CHIP-containing test negative subset; threshold differences are recorded in exp2_calibration_fpr.csv.",
        "gene_group rows use dominant tumor group for positives and dominant CHIP group for CHIP-containing negatives; no-CHIP negatives are included only in all.",
        "recalibrated_lod95_ppm/status are strategy x gene_group quantities repeated across the two TF rows; bootstrap_iters=500 with fixed per-strategy/group seeds.",
        "Self-hash exclusion: metadata lists artifact md5/bytes for CSV/JSON/figure files; exp2_metadata.json md5/bytes are recorded in manifest.tsv and exp2_verification.json.",
    ]


def build_metadata_payload(config, experiment, main_rows, calibration_rows,
                           artifact_infos, run_dir, start_iso, end_iso,
                           elapsed_s):
    """Assemble the strict Exp2 metadata payload with all evidence fields."""
    project_root = config["project_root"]
    panel = dict(config["panel"])
    scenario = dict(config["scenario"])
    scenario.update(
        {
            "panel_K": int(panel["K"]),
            "tracking_mode": "fixed_panel",
            "gene_groups": dict(panel["group_sizes"]),
            "wbc_mode": "mechanistic",
            "beta_escape": 0.0,
            "depth_gamma_shape": None,
        }
    )
    diagnostics = {}
    for name in experiment["strategies"]:
        cal = experiment["states"][name]["calibration"]
        diagnostics[name] = {
            "test_null_chip": cal["test_chip_diagnostics"],
            "cal_null_chip": cal["cal_chip_diagnostics"],
        }
    payload = {
        "schema_version": "1.0",
        "stage": EXP2_STAGE,
        "generated_at": iso_utc_now(),
        "run": _run_metadata(
            project_root, run_dir, start_iso, end_iso, elapsed_s
        ),
        "config": _config_metadata(config),
        "environment": _environment_versions(),
        "model": {
            "id": config["model_id"],
            "source": config["model_source"],
            "rationale": (
                "Workflow appendix B.4 has no model column; M3a is the "
                "pipeline primary reader (experiments.exp3.primary_model) "
                "and is used as the sole main-table reader for Exp2."
            ),
            "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
            "caller_params": {
                "theta_grid_log10_range": list(
                    config["pipeline"]["callers"]["theta_grid_log10_range"]
                ),
                "theta_grid_points": int(
                    config["pipeline"]["callers"]["theta_grid_points"]
                ),
            },
        },
        "scenario": scenario,
        "panel": panel,
        "chip_design": dict(config["chip"]),
        "strategy_definitions": _strategy_definitions_metadata(config),
        "gene_group_definition": _gene_group_definition(),
        "seeds": {
            "protocol": config["seed_protocol"],
            "project_seed": int(config["params"]["seed"]),
            "table": config["seeds"],
        },
        "cohorts": _cohort_metadata(config, experiment),
        "diagnostics": diagnostics,
        "thresholds": _threshold_metadata(config, experiment),
        "results_summary": _results_summary(
            config, experiment, main_rows, calibration_rows
        ),
        "artifacts": artifact_infos,
        "notes": _design_notes(),
    }
    if int(panel["K"]) <= 0:
        raise Exp2Error("invalid panel K")
    return payload
