#!/usr/bin/env python3
# ============================================================================
# File     : exp2_common.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Shared Exp2 constants, error type, run-directory guard and the
#            deterministic seed derivation protocol.
# Inputs   : $PROJECT_ROOT/$RUN env vars, project.seed, tf grid and LoD grid.
# Outputs  : Constants, Exp2Error, env directory guard and seed tables.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_common import Exp2Error, derive_exp2_seeds
# Notes    : Design constants for CHIP per-locus weights and strategy names
#            mirror the task specification and pipeline.yaml experiments.exp2.
# ============================================================================

from __future__ import annotations

import os

import numpy as np

EXP2_STAGE = "07.exp2_chip_filter"
GROUPS_3 = ("myeloid_chip", "chip_driver_overlap", "lung_specific")
GENE_GROUP_ORDER = ("myeloid_chip", "chip_driver_overlap", "lung_specific", "all")
MAIN_COLUMNS = (
    "strategy",
    "tf",
    "gene_group",
    "n_samples",
    "tp",
    "fp",
    "tn",
    "fn",
    "sensitivity",
    "specificity",
    "fpr",
    "youden",
    "delta_sensitivity_vs_S0",
    "uncalibrated_fpr",
    "recalibrated_lod95_ppm",
    "recalibrated_lod95_status",
    "notes",
)
CALIBRATION_COLUMNS = (
    "strategy",
    "model",
    "blacklist_groups",
    "wbc_depth",
    "wbc_min_support",
    "target_fpr",
    "validation_band_low",
    "validation_band_high",
    "seed_cal_chip",
    "seed_test_chip",
    "seed_cal_nochip",
    "n_cal_chip",
    "n_test_chip",
    "n_cal_nochip",
    "threshold_recalibrated",
    "cal_fp_chip",
    "cal_fpr_chip",
    "test_fp_chip",
    "test_fpr_chip",
    "test_in_band",
    "calibration_leq_target",
    "predict_equals_score_gt_threshold",
    "threshold_source",
    "threshold_recomputed_from_cal_scores",
    "threshold_nochip",
    "threshold_nochip_minus_chip",
    "cal_nochip_fp",
    "cal_nochip_fpr",
    "test_fp_uncalibrated",
    "uncalibrated_fpr",
    "uncalibrated_fpr_delta",
    "notes",
)
CHIP_RAW_WEIGHTS_BY_GROUP = {
    "myeloid_chip": 4.0,
    "chip_driver_overlap": 2.0,
    "lung_specific": 1.0,
}
EXP2_SEED_BASE_OFFSET = 7000
EXP2_SEED_STRIDE = 200
STRATEGY_DEFS = {
    "S0_none": {
        "blacklist_groups": (),
        "wbc_depth": 0,
        "description": (
            "No CHIP filtering: all 50 loci kept (keep=True), wbc_depth=0."
        ),
    },
    "S1a_myeloid_blacklist": {
        "blacklist_groups": ("myeloid_chip",),
        "wbc_depth": 0,
        "description": (
            "Observation-layer blacklist of 15 myeloid_chip loci "
            "(keep=False), wbc_depth=0; 35 loci retained."
        ),
    },
    "S1b_aggressive_blacklist": {
        "blacklist_groups": ("myeloid_chip", "chip_driver_overlap"),
        "wbc_depth": 0,
        "description": (
            "Observation-layer blacklist of 15 myeloid_chip + 15 "
            "chip_driver_overlap loci (keep=False), wbc_depth=0; "
            "20 lung_specific loci retained."
        ),
    },
    "S2_wbc_300x": {
        "blacklist_groups": (),
        "wbc_depth": 300,
        "description": (
            "No blacklist; mechanistic 300x WBC filter with pipeline "
            "min_support_by_depth=2."
        ),
    },
    "S3_wbc_3000x": {
        "blacklist_groups": (),
        "wbc_depth": 3000,
        "description": (
            "No blacklist; mechanistic 3000x WBC filter with pipeline "
            "min_support_by_depth=3."
        ),
    },
}
EXP2_SEED_PROTOCOL = {
    "base": "project.seed + 7000",
    "strategy_stride": 200,
    "cohort_offsets": {
        "cal_null_chip": 1,
        "test_null_chip": 2,
        "cal_null_nochip": 3,
        "pos_tf_indexed": "4 + tf_grid_index (0-based)",
        "lod_grid_indexed": "10 + lod_grid_index (0-based)",
        "probit_group_indexed": "30 + gene_group_index (0-based)",
    },
}


class Exp2Error(RuntimeError):
    """Project exception raised when Exp2 configuration or checks fail."""


def require_project_and_run_dirs():
    """Return (project_root, run_dir) from required env vars or raise."""
    root = os.environ.get("PROJECT_ROOT", "").strip()
    run_dir = os.environ.get("RUN", "").strip()
    if not root or not os.path.isdir(root):
        raise Exp2Error(
            "PROJECT_ROOT env is required and must be a directory; "
            "run via run_wrapper.sh"
        )
    if not run_dir or not os.path.isdir(run_dir):
        raise Exp2Error(
            "RUN env is required and must be a directory; run via run_wrapper.sh"
        )
    return os.path.abspath(root), os.path.abspath(run_dir)


def is_int_value(value):
    """Return True for a plain/NumPy integer that is not bool."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, np.integer))


def tf_seed_key(tf):
    """Return the seed-table key for a positive classification TF."""
    pct = round(float(tf) * 100.0, 6)
    return "pos_tf_{:g}pct".format(pct)


def derive_exp2_seeds(project_seed, strategy_names, tf_grid, lod_grid):
    """Derive all Exp2 simulation/probit seeds without collisions."""
    if not is_int_value(project_seed) or int(project_seed) < 0:
        raise Exp2Error("project.seed must be a nonnegative integer")
    base = int(project_seed) + EXP2_SEED_BASE_OFFSET
    table = {}
    used = {}
    for s_idx, name in enumerate(strategy_names):
        sbase = base + s_idx * EXP2_SEED_STRIDE
        seeds = {
            "cal_null_chip": sbase + 1,
            "test_null_chip": sbase + 2,
            "cal_null_nochip": sbase + 3,
        }
        for tf_idx, tf in enumerate(tf_grid):
            seeds[tf_seed_key(tf)] = sbase + 4 + tf_idx
        for g_idx, tf_ppm in enumerate(lod_grid):
            seeds["lod_grid_{:g}ppm".format(float(tf_ppm))] = sbase + 10 + g_idx
        for g_idx, group in enumerate(GENE_GROUP_ORDER):
            seeds["probit_{}".format(group)] = sbase + 30 + g_idx
        for key, value in seeds.items():
            if value in used:
                raise Exp2Error(
                    "duplicate Exp2 seed {} shared by {} and {}".format(
                        value, used[value], (name, key)
                    )
                )
            used[value] = (name, key)
        table[name] = seeds
    return table
