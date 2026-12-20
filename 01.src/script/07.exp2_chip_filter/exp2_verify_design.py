#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_design.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent verification of exp2_metadata.json design fields:
#            config/upstream md5s, model/scenario, fixed-panel metadata,
#            CHIP weight design and five strategy definitions/keep masks.
# Inputs   : Exp2 config and metadata dict.
# Outputs  : Evidence dicts; raises Exp2Error on any discrepancy.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_verify_design import check_metadata_schema_and_design
# Notes    : Panel metadata is recomputed independently with
#            build_fixed_panel_metadata; CHIP weights are recomputed from the
#            documented design constants and panel labels.
# ============================================================================

from __future__ import annotations

from lib.evaluation import THRESHOLD_RULE_DESCRIPTION
from lib.simulator import build_fixed_panel_metadata

from exp2_common import CHIP_RAW_WEIGHTS_BY_GROUP, GROUPS_3
from exp2_verify_tables import require


def _check_metadata_config_model_scenario(config, metadata):
    """Validate schema, config md5s, model identity and scenario parameters."""
    require(metadata.get("schema_version") == "1.0", "metadata schema_version")
    require(metadata.get("stage") == "07.exp2_chip_filter", "metadata stage")
    cfg_meta = metadata.get("config", {})
    for key in ("paths_md5", "pipeline_md5", "workflow_md5", "priors_md5"):
        require(cfg_meta.get(key) == config[key], "config md5 mismatch: " + key)
    file_map = {
        "paths_file": "paths_rel",
        "pipeline_file": "pipeline_rel",
        "workflow_file": "workflow_file",
        "priors_file": "priors_rel",
    }
    for meta_key, cfg_key in file_map.items():
        require(cfg_meta.get(meta_key) == config[cfg_key],
                "config path mismatch: " + meta_key)
    require(cfg_meta.get("project_seed") == int(config["params"]["seed"]),
            "project_seed mismatch")
    model = metadata.get("model", {})
    require(model.get("id") == "M3a", "metadata model must be M3a")
    require("primary_model" in str(model.get("source", "")), "model source missing")
    require(len(str(model.get("rationale", ""))) > 0, "model rationale missing")
    require(model.get("threshold_rule") == THRESHOLD_RULE_DESCRIPTION,
            "threshold rule mismatch")
    caller_cfg = config["pipeline"]["callers"]
    params = model.get("caller_params", {})
    require(list(params.get("theta_grid_log10_range", []))
            == list(caller_cfg["theta_grid_log10_range"]), "theta range mismatch")
    require(int(params.get("theta_grid_points", -1))
            == int(caller_cfg["theta_grid_points"]), "theta points mismatch")
    scenario = metadata.get("scenario", {})
    require(scenario.get("tracking_mode") == "fixed_panel", "tracking mode")
    require(int(scenario.get("panel_K", -1)) == int(config["panel"]["K"]), "panel K")
    require(scenario.get("regime") == "clean", "regime must be clean")
    require(scenario.get("overdispersion_kappa") is None, "kappa must be null")
    require(scenario.get("umi_mode") == "sscs", "umi mode must be sscs")
    require(abs(float(scenario.get("input_ng", -1.0))
                - float(config["scenario"]["input_ng"])) <= 1e-12, "input_ng")
    require(abs(float(scenario.get("target_fpr", -1.0))
                - float(config["target_fpr"])) <= 1e-12, "target fpr")
    require(int(scenario.get("n_calibration_null", -1))
            == int(config["n_calibration_null"]), "n_calibration_null")
    require(int(scenario.get("n_test_null", -1)) == int(config["n_test_null"]),
            "n_test_null")
    require(int(scenario.get("n_eval_per_grid", -1))
            == int(config["n_eval_per_grid"]), "n_eval_per_grid")
    require(int(scenario.get("bootstrap_iters", -1))
            == int(config["bootstrap_iters"]), "bootstrap_iters")
    require(list(scenario.get("fpr_validation_band", []))
            == list(config["fpr_validation_band"]), "validation band")
    require(scenario.get("gene_groups") == config["panel"]["group_sizes"],
            "scenario gene_groups mismatch")
    require(scenario.get("wbc_mode") == "mechanistic", "wbc mode")
    return {
        "config_md5s_match": True,
        "model": "M3a",
        "scenario": "fixed_panel/clean/sscs",
        "n_calibration_null": int(config["n_calibration_null"]),
        "n_test_null": int(config["n_test_null"]),
        "n_eval_per_grid": int(config["n_eval_per_grid"]),
        "bootstrap_iters": int(config["bootstrap_iters"]),
    }


def _check_metadata_panel_chip(config, metadata):
    """Recompute panel metadata and CHIP weight design from pipeline config."""
    expected_panel = build_fixed_panel_metadata(config["pipeline"])
    panel = metadata.get("panel", {})
    for key in ("schema_version", "K", "group_sizes", "group_indices", "labels",
                "n_groups", "example_genes"):
        require(panel.get(key) == expected_panel.get(key),
                "panel metadata mismatch: " + key)
    require(int(panel["K"]) == 50, "panel K must be 50")
    require(int(panel["group_sizes"]["myeloid_chip"]) == 15
            and int(panel["group_sizes"]["chip_driver_overlap"]) == 15
            and int(panel["group_sizes"]["lung_specific"]) == 20,
            "panel group sizes must be 15/15/20")
    chip = metadata.get("chip_design", {})
    require(abs(float(chip.get("sample_prevalence", -1.0))
                - float(config["chip"]["sample_prevalence"])) <= 1e-12,
            "chip prevalence mismatch")
    require(int(chip.get("max_clones_per_sample", -1))
            == int(config["chip"]["max_clones_per_sample"]), "max clones")
    require([float(x) for x in chip.get("vaf_range", [])]
            == [float(x) for x in config["chip"]["vaf_range"]], "vaf range")
    require(chip.get("vaf_distribution") == "log_uniform", "vaf distribution")
    require(chip.get("raw_weights_by_group") == dict(CHIP_RAW_WEIGHTS_BY_GROUP),
            "raw weights mapping")
    labels = expected_panel["labels"]
    expected_vector = [
        float(CHIP_RAW_WEIGHTS_BY_GROUP[label]) for label in labels
    ]
    require([float(x) for x in chip.get("raw_weight_vector", [])] == expected_vector,
            "raw weight vector mismatch")
    total = sum(expected_vector)
    mass = {}
    for group in GROUPS_3:
        group_mass = sum(
            expected_vector[i] for i, label in enumerate(labels) if label == group
        )
        mass[group] = group_mass / total
    meta_mass = chip.get("normalized_group_mass", {})
    for group in GROUPS_3:
        require(abs(float(meta_mass.get(group, -1.0)) - mass[group]) <= 1e-12,
                "normalized group mass mismatch: " + group)
    require(abs(mass["myeloid_chip"] - 60.0 / 110.0) <= 1e-12,
            "myeloid group mass must be 60/110")
    require(abs(mass["chip_driver_overlap"] - 30.0 / 110.0) <= 1e-12,
            "overlap group mass must be 30/110")
    require(abs(mass["lung_specific"] - 20.0 / 110.0) <= 1e-12,
            "lung group mass must be 20/110")
    require(len(str(chip.get("design_note", ""))) > 0, "chip design note missing")
    return {
        "panel_K": 50,
        "group_sizes": dict(panel["group_sizes"]),
        "normalized_group_mass": mass,
        "chip_prevalence": float(chip["sample_prevalence"]),
        "max_clones_per_sample": int(chip["max_clones_per_sample"]),
    }


def _check_metadata_strategies(config, metadata):
    """Validate the five strategy definitions and observation keep masks."""
    defs = metadata.get("strategy_definitions", [])
    expected_defs = config["strategy_defs"]
    require(len(defs) == 5, "strategy_definitions must have 5 entries")
    require([item.get("strategy") for item in defs]
            == [item["strategy"] for item in expected_defs], "strategy order")
    panel = metadata["panel"]
    summary = {}
    for got, exp in zip(defs, expected_defs):
        name = exp["strategy"]
        require(got.get("blacklist_groups") == list(exp["blacklist_groups"]),
                "blacklist groups mismatch " + name)
        require(int(got.get("blacklist_loci_count", -1))
                == int(exp["blacklist_loci_count"]), "blacklist count " + name)
        require(int(got.get("kept_loci_count", -1))
                == int(exp["kept_loci_count"]), "kept loci count " + name)
        require(int(got.get("wbc_depth", -1)) == int(exp["wbc_depth"]),
                "wbc depth mismatch " + name)
        require(got.get("wbc_mode") == "mechanistic", "wbc mode " + name)
        require(int(got.get("wbc_min_support", -1))
                == int(exp["wbc_min_support"]), "wbc min support " + name)
        require(len(str(got.get("description", ""))) > 0, "description " + name)
        blacklist_indices = sorted(
            idx for group in exp["blacklist_groups"]
            for idx in panel["group_indices"][group]
        )
        require(sorted(int(x) for x in got.get("blacklist_loci_indices", []))
                == blacklist_indices, "blacklist indices mismatch " + name)
        expected_mask = [idx not in blacklist_indices for idx in range(int(panel["K"]))]
        got_mask = [bool(value) for value in got.get("keep_mask_loci", [])]
        require(got_mask == expected_mask, "keep mask mismatch " + name)
        summary[name] = {
            "blacklist_groups": got["blacklist_groups"],
            "wbc_depth": int(got["wbc_depth"]),
            "wbc_min_support": int(got["wbc_min_support"]),
            "kept_loci_count": int(got["kept_loci_count"]),
        }
    expected_depths = {
        "S0_none": (0, 0), "S1a_myeloid_blacklist": (0, 0),
        "S1b_aggressive_blacklist": (0, 0), "S2_wbc_300x": (300, 2),
        "S3_wbc_3000x": (3000, 3),
    }
    for name, (depth, support) in expected_depths.items():
        require(summary[name]["wbc_depth"] == depth, "wbc depth spec " + name)
        require(summary[name]["wbc_min_support"] == support,
                "wbc min support spec " + name)
    expected_kept = {
        "S0_none": 50, "S1a_myeloid_blacklist": 35,
        "S1b_aggressive_blacklist": 20, "S2_wbc_300x": 50,
        "S3_wbc_3000x": 50,
    }
    for name, kept in expected_kept.items():
        require(summary[name]["kept_loci_count"] == kept, "kept spec " + name)
    return summary


def check_metadata_schema_and_design(config, metadata):
    """Run all metadata design/schema checks and return combined evidence."""
    config_ev = _check_metadata_config_model_scenario(config, metadata)
    panel_ev = _check_metadata_panel_chip(config, metadata)
    strategy_ev = _check_metadata_strategies(config, metadata)
    definition = metadata.get("gene_group_definition", {})
    for key in ("threshold_scope", "positive_grouping", "negative_grouping",
                "all_row", "group_rows", "uncalibrated_fpr",
                "recalibrated_lod95"):
        require(len(str(definition.get(key, ""))) > 0,
                "gene_group_definition missing " + key)
    return {
        "config_model_scenario": config_ev,
        "panel_chip": panel_ev,
        "strategies": strategy_ev,
        "gene_group_definition_present": True,
    }
