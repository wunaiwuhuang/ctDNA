#!/usr/bin/env python3
# ============================================================================
# File     : exp2_config.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Load Exp2 configuration: fixed 50-locus panel validation, primary
#            model M3a, fixed_panel clean SSCS scenario, CHIP prevalence/
#            clone/VAF/weight design, five strategies with observation keep
#            masks and deterministic seeds.
# Inputs   : paths/pipeline configs and priors.json via lib.evaluation_config.
# Outputs  : Validated Exp2 config dict with panel/strategy/chip/seed fields.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_config import load_exp2_config
# Notes    : No shared library is modified; numeric defaults come from
#            pipeline.yaml except the documented per-locus CHIP weight design.
# ============================================================================

from __future__ import annotations

import os

import numpy as np

from lib.evaluation_config import load_evaluation_config
from lib.simulator import build_fixed_panel_metadata
from lib.simulator_common import project_path

from exp2_common import (
    CHIP_RAW_WEIGHTS_BY_GROUP,
    EXP2_SEED_PROTOCOL,
    GROUPS_3,
    STRATEGY_DEFS,
    Exp2Error,
    derive_exp2_seeds,
    is_int_value,
)


def _resolve_stage07(base, root):
    """Resolve the stage 07 results directory from paths stages registry."""
    stages = base["paths"].get("stages")
    if not isinstance(stages, dict) or not isinstance(stages.get("07"), str):
        raise Exp2Error("paths config lacks stages.07 mapping")
    rel = os.path.join(base["results_rel"], stages["07"]).replace(os.sep, "/")
    abs_path = project_path(root, rel)
    if not os.path.isdir(abs_path):
        raise Exp2Error("stage07 results directory missing: {}".format(rel))
    return rel, abs_path


def _validate_panel(panel, exp2_cfg):
    """Validate the fixed-panel metadata against experiments.exp2 config."""
    panel_k = exp2_cfg.get("panel_K")
    if not is_int_value(panel_k) or int(panel_k) <= 0:
        raise Exp2Error("experiments.exp2.panel_K must be a positive integer")
    if int(panel.get("K", -1)) != int(panel_k):
        raise Exp2Error("panel K does not match experiments.exp2.panel_K")
    sizes = panel.get("group_sizes")
    if not isinstance(sizes, dict) or set(sizes) != set(GROUPS_3):
        raise Exp2Error(
            "panel gene_groups must be exactly {}".format(list(GROUPS_3))
        )
    for group in GROUPS_3:
        if not is_int_value(sizes[group]) or int(sizes[group]) <= 0:
            raise Exp2Error("panel group size invalid for {}".format(group))
    labels = panel.get("labels")
    if not isinstance(labels, list) or len(labels) != int(panel_k):
        raise Exp2Error("panel labels length must equal K")
    if any(label not in GROUPS_3 for label in labels):
        raise Exp2Error("panel labels contain unknown group names")


def _resolve_primary_model(pipeline):
    """Resolve and require the primary reader M3a from pipeline config."""
    exp3 = pipeline.get("experiments", {}).get("exp3", {})
    model_id = exp3.get("primary_model") if isinstance(exp3, dict) else None
    if model_id != "M3a":
        raise Exp2Error(
            "experiments.exp3.primary_model must be M3a for Exp2, got {!r}".format(
                model_id
            )
        )
    return "M3a"


def _resolve_scenario(pipeline, params):
    """Resolve the fixed Exp2 clean SSCS scenario from pipeline config."""
    exp1 = pipeline.get("experiments", {}).get("exp1", {})
    core = exp1.get("core") if isinstance(exp1, dict) else None
    umi_mode = core.get("umi_mode") if isinstance(core, dict) else None
    if umi_mode != "sscs":
        raise Exp2Error(
            "Exp2 requires SSCS (experiments.exp1.core.umi_mode='sscs')"
        )
    input_ng = pipeline.get("simulator", {}).get("default_input_ng")
    try:
        input_ng = float(input_ng)
    except (TypeError, ValueError) as exc:
        raise Exp2Error("simulator.default_input_ng must be numeric") from exc
    if not np.isfinite(input_ng) or input_ng <= 0.0:
        raise Exp2Error("simulator.default_input_ng must be finite and positive")
    overdispersion = pipeline.get("overdispersion", {})
    kappa = overdispersion.get("clean")
    if kappa is not None:
        raise Exp2Error("overdispersion.clean must be null for Exp2 clean scenario")
    wbc_mode = pipeline.get("wbc_filter", {}).get("mode")
    if wbc_mode != "mechanistic":
        raise Exp2Error("wbc_filter.mode must be mechanistic for Exp2")
    return {
        "tracking_mode": "fixed_panel",
        "regime": "clean",
        "overdispersion_kappa": None,
        "umi_mode": "sscs",
        "input_ng": input_ng,
        "wbc_mode": "mechanistic",
        "beta_escape": 0.0,
        "depth_gamma_shape": None,
        "target_fpr": float(params["target_fpr"]),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "bootstrap_iters": int(params["bootstrap_iters"]),
        "fpr_validation_band": list(params["fpr_validation_band"]),
    }


def _resolve_chip_design(pipeline, exp2_cfg, panel):
    """Resolve CHIP prevalence/clones/VAF and per-locus group weights."""
    chip_cfg = pipeline.get("chip", {})
    prevalence = exp2_cfg.get("chip_sample_prevalence")
    if prevalence is None:
        prevalence = chip_cfg.get("exp2_sample_prevalence")
    if prevalence is None:
        raise Exp2Error("pipeline lacks Exp2 CHIP sample prevalence")
    try:
        prevalence = float(prevalence)
    except (TypeError, ValueError) as exc:
        raise Exp2Error("Exp2 CHIP prevalence must be numeric") from exc
    if not np.isfinite(prevalence) or prevalence <= 0.0 or prevalence > 1.0:
        raise Exp2Error("Exp2 CHIP prevalence must lie in (0,1]")
    max_clones = chip_cfg.get("exp2_max_clones_per_sample")
    if not is_int_value(max_clones) or int(max_clones) <= 0:
        raise Exp2Error("chip.exp2_max_clones_per_sample must be positive int")
    max_clones = int(max_clones)
    if max_clones > int(panel["K"]):
        raise Exp2Error("exp2_max_clones_per_sample must be <= panel K")
    vaf_range = chip_cfg.get("vaf_range_exp2")
    if not isinstance(vaf_range, (list, tuple)) or len(vaf_range) != 2:
        raise Exp2Error("chip.vaf_range_exp2 must be a two-element list")
    lo, hi = float(vaf_range[0]), float(vaf_range[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and 0.0 < lo <= hi < 1.0):
        raise Exp2Error("chip.vaf_range_exp2 must satisfy 0 < lo <= hi < 1")
    if chip_cfg.get("vaf_distribution") != "log_uniform":
        raise Exp2Error("chip.vaf_distribution must be log_uniform")
    labels = panel["labels"]
    raw_vector = [
        float(CHIP_RAW_WEIGHTS_BY_GROUP[label]) for label in labels
    ]
    total = float(sum(raw_vector))
    if total <= 0.0:
        raise Exp2Error("CHIP locus weights must have positive sum")
    group_mass = {}
    for group in GROUPS_3:
        mass = sum(
            raw_vector[idx]
            for idx, label in enumerate(labels)
            if label == group
        )
        group_mass[group] = float(mass / total)
    locus_prob = {
        group: float(CHIP_RAW_WEIGHTS_BY_GROUP[group] / total)
        for group in GROUPS_3
    }
    return {
        "sample_prevalence": prevalence,
        "max_clones_per_sample": max_clones,
        "vaf_range": [lo, hi],
        "vaf_distribution": "log_uniform",
        "raw_weights_by_group": dict(CHIP_RAW_WEIGHTS_BY_GROUP),
        "raw_weight_vector": raw_vector,
        "normalized_group_mass": group_mass,
        "normalized_locus_prob_by_group": locus_prob,
        "design_note": (
            "Per-locus CHIP clone weights: myeloid_chip=4.0, "
            "chip_driver_overlap=2.0, lung_specific=1.0; normalized group "
            "mass 60/110=54.545%, 30/110=27.273%, 20/110=18.182%."
        ),
    }


def _min_support_for(mapping, depth):
    """Look up configured WBC min support for one positive depth."""
    for key, value in mapping.items():
        try:
            if int(key) == int(depth):
                if not is_int_value(value) or int(value) <= 0:
                    raise Exp2Error("invalid min_support_by_depth value")
                return int(value)
        except (TypeError, ValueError):
            continue
    raise Exp2Error(
        "wbc_filter.min_support_by_depth missing depth {}".format(depth)
    )


def _build_strategy_defs(pipeline, exp2_cfg, panel):
    """Build validated strategy definitions with observation keep masks."""
    names = exp2_cfg.get("strategies")
    if not isinstance(names, list) or not names:
        raise Exp2Error("experiments.exp2.strategies must be a non-empty list")
    if len(set(names)) != len(names) or set(names) != set(STRATEGY_DEFS):
        raise Exp2Error(
            "experiments.exp2.strategies must list the five defined strategies"
        )
    wbc_cfg = pipeline.get("wbc_filter", {})
    depths_cfg = wbc_cfg.get("mechanistic_depths")
    if not isinstance(depths_cfg, list) or not depths_cfg:
        raise Exp2Error("wbc_filter.mechanistic_depths missing")
    depths = [int(value) for value in depths_cfg]
    support_map = wbc_cfg.get("min_support_by_depth", {})
    if not isinstance(support_map, dict):
        raise Exp2Error("wbc_filter.min_support_by_depth must be a mapping")
    panel_k = int(panel["K"])
    out = []
    for name in names:
        template = STRATEGY_DEFS[name]
        blacklist_groups = list(template["blacklist_groups"])
        wbc_depth = int(template["wbc_depth"])
        if wbc_depth not in depths:
            raise Exp2Error(
                "strategy {} wbc_depth {} not in mechanistic_depths".format(
                    name, wbc_depth
                )
            )
        blacklist_indices = []
        for group in blacklist_groups:
            blacklist_indices.extend(panel["group_indices"][group])
        blacklist_indices = sorted(int(idx) for idx in blacklist_indices)
        keep_mask = np.ones(panel_k, dtype=bool)
        if blacklist_indices:
            keep_mask[blacklist_indices] = False
        min_support = 0
        if wbc_depth > 0:
            min_support = _min_support_for(support_map, wbc_depth)
        out.append(
            {
                "strategy": name,
                "blacklist_groups": blacklist_groups,
                "blacklist_loci_indices": blacklist_indices,
                "blacklist_loci_count": len(blacklist_indices),
                "keep_mask_loci": keep_mask,
                "kept_loci_count": int(keep_mask.sum()),
                "wbc_depth": wbc_depth,
                "wbc_mode": "mechanistic",
                "wbc_min_support": int(min_support),
                "description": template["description"],
            }
        )
    return out


def _validate_tf_grid(tf_grid):
    """Validate Exp2 classification TF grid (positive fractions)."""
    if not isinstance(tf_grid, list) or not tf_grid:
        raise Exp2Error("experiments.exp2.tf_grid must be a non-empty list")
    out = []
    for value in tf_grid:
        try:
            tf = float(value)
        except (TypeError, ValueError) as exc:
            raise Exp2Error("tf_grid values must be numeric") from exc
        if not np.isfinite(tf) or tf <= 0.0 or tf >= 1.0:
            raise Exp2Error("tf_grid values must lie strictly inside (0,1)")
        out.append(tf)
    if len(set(out)) != len(out):
        raise Exp2Error("tf_grid values must be unique")
    if out != sorted(out):
        raise Exp2Error("tf_grid values must be ascending")
    return out


def load_exp2_config(project_root=None):
    """Load validated Exp2 config combining project config and design."""
    base = load_evaluation_config(project_root)
    root = base["project_root"]
    pipeline = base["pipeline"]
    params = base["params"]
    exp2_cfg = pipeline.get("experiments", {}).get("exp2")
    if not isinstance(exp2_cfg, dict):
        raise Exp2Error("pipeline lacks experiments.exp2 mapping")
    panel = build_fixed_panel_metadata(pipeline)
    _validate_panel(panel, exp2_cfg)
    stage07_rel, stage07_abs = _resolve_stage07(base, root)
    model_id = _resolve_primary_model(pipeline)
    scenario = _resolve_scenario(pipeline, params)
    chip = _resolve_chip_design(pipeline, exp2_cfg, panel)
    strategy_defs = _build_strategy_defs(pipeline, exp2_cfg, panel)
    tf_grid = _validate_tf_grid(exp2_cfg.get("tf_grid"))
    lod_grid = [float(value) for value in params["lod_grid_primary_ppm"]]
    seeds = derive_exp2_seeds(
        params["seed"],
        [item["strategy"] for item in strategy_defs],
        tf_grid,
        lod_grid,
    )
    out = dict(base)
    out.update(
        {
            "stage07_rel": stage07_rel,
            "stage07_abs": stage07_abs,
            "panel": panel,
            "model_id": model_id,
            "model_source": "pipeline.experiments.exp3.primary_model",
            "tf_grid": tf_grid,
            "lod_grid_ppm": lod_grid,
            "scenario": scenario,
            "chip": chip,
            "strategy_defs": strategy_defs,
            "strategy_map": {
                item["strategy"]: item for item in strategy_defs
            },
            "seeds": seeds,
            "seed_protocol": dict(EXP2_SEED_PROTOCOL),
            "target_fpr": float(params["target_fpr"]),
            "n_calibration_null": int(params["n_calibration_null"]),
            "n_test_null": int(params["n_test_null"]),
            "n_eval_per_grid": int(params["n_eval_per_grid"]),
            "bootstrap_iters": int(params["bootstrap_iters"]),
            "fpr_validation_band": list(params["fpr_validation_band"]),
        }
    )
    return out
