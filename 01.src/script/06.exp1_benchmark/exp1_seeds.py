#!/usr/bin/env python3
# ============================================================================
# File     : exp1_seeds.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Pre-registered Exp1A/Exp1B seed derivation (project.seed + fixed
#            offsets 6001..8999 reserved for stage 06) and Exp1B grid parsing.
# Inputs   : project.seed, primary LoD grid length, model id order, pipeline
#            experiments.exp1.expansion_secondary mapping.
# Outputs  : Deterministic seed tables and ordered Exp1B condition list.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_seeds import derive_exp1a_seeds, derive_exp1b_seeds
# Notes    : Seed table is fixed before production runs; never reselected
#            based on results. Offsets do not overlap stages 02-05.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

from exp1_common import StageError

STAGE06_SEED_MIN_OFFSET = 6001
STAGE06_SEED_MAX_OFFSET = 8999

EXP1A_CLEAN_CAL_OFFSET = 6001
EXP1A_CLEAN_TEST_OFFSET = 6002
EXP1A_COMPLEX_CAL_OFFSET = 6003
EXP1A_COMPLEX_TEST_OFFSET = 6004
EXP1A_CLEAN_POSITIVE_BASE = 6100
EXP1A_COMPLEX_POSITIVE_BASE = 6120
EXP1A_CLEAN_PROBIT_BASE = 6140
EXP1A_COMPLEX_PROBIT_BASE = 6150
EXP1A_MAX_GRID_LEN = 20
EXP1A_MAX_MODELS = 10

EXP1B_CAL_BASE = 6300
EXP1B_POSITIVE_BASE = 6400
EXP1B_PROBIT_BASE = 6900


def _validate_project_seed(project_seed):
    """Validate nonnegative integer project seed (reject bool)."""
    if isinstance(project_seed, bool) or not isinstance(project_seed, int):
        raise StageError("project.seed must be an integer")
    if project_seed < 0:
        raise StageError("project.seed must be nonnegative")
    return int(project_seed)


def _validate_offsets_in_range(offsets):
    """Check all offsets stay inside stage06 reserved band and are unique."""
    values = list(offsets)
    if len(set(values)) != len(values):
        raise StageError("stage06 seed offsets are not unique")
    for value in values:
        if value < STAGE06_SEED_MIN_OFFSET or value > STAGE06_SEED_MAX_OFFSET:
            raise StageError(
                "stage06 seed offset {} outside reserved range".format(value)
            )
    return True


def derive_exp1a_seeds(project_seed, grid_len, model_ids):
    """Derive fixed Exp1A seeds for clean/complex cal, test, grids, probit.

    Offsets: cal/test 6001-6004; clean positive 6100+g; complex positive
    6120+g; clean probit 6140+model_index; complex probit 6150+model_index.
    """
    base = _validate_project_seed(project_seed)
    if isinstance(grid_len, bool) or not isinstance(grid_len, int) or grid_len <= 0:
        raise StageError("grid_len must be a positive integer")
    if grid_len > EXP1A_MAX_GRID_LEN:
        raise StageError("primary LoD grid too long for reserved offsets")
    models = list(model_ids)
    if not models or len(models) > EXP1A_MAX_MODELS:
        raise StageError("model_ids length invalid for reserved offsets")
    if len(set(models)) != len(models):
        raise StageError("model_ids must be unique")
    out = {
        "clean": {
            "cal": base + EXP1A_CLEAN_CAL_OFFSET,
            "test": base + EXP1A_CLEAN_TEST_OFFSET,
            "positive": [
                base + EXP1A_CLEAN_POSITIVE_BASE + g for g in range(grid_len)
            ],
            "probit": {
                model: base + EXP1A_CLEAN_PROBIT_BASE + idx
                for idx, model in enumerate(models)
            },
        },
        "complex": {
            "cal": base + EXP1A_COMPLEX_CAL_OFFSET,
            "test": base + EXP1A_COMPLEX_TEST_OFFSET,
            "positive": [
                base + EXP1A_COMPLEX_POSITIVE_BASE + g for g in range(grid_len)
            ],
            "probit": {
                model: base + EXP1A_COMPLEX_PROBIT_BASE + idx
                for idx, model in enumerate(models)
            },
        },
    }
    offsets = [
        EXP1A_CLEAN_CAL_OFFSET, EXP1A_CLEAN_TEST_OFFSET,
        EXP1A_COMPLEX_CAL_OFFSET, EXP1A_COMPLEX_TEST_OFFSET,
    ]
    offsets.extend(EXP1A_CLEAN_POSITIVE_BASE + g for g in range(grid_len))
    offsets.extend(EXP1A_COMPLEX_POSITIVE_BASE + g for g in range(grid_len))
    offsets.extend(EXP1A_CLEAN_PROBIT_BASE + idx for idx in range(len(models)))
    offsets.extend(EXP1A_COMPLEX_PROBIT_BASE + idx for idx in range(len(models)))
    _validate_offsets_in_range(offsets)
    return out


def derive_exp1b_seeds(project_seed, n_conditions, grid_len, model_ids):
    """Derive fixed Exp1B seeds per condition: cal, positive grids, probit.

    Offsets: cal 6300+condition; positive 6400+condition*grid_len+g;
    probit 6900+condition*n_models+model_index.
    """
    base = _validate_project_seed(project_seed)
    if isinstance(n_conditions, bool) or not isinstance(n_conditions, int):
        raise StageError("n_conditions must be an integer")
    if n_conditions <= 0:
        raise StageError("n_conditions must be positive")
    if isinstance(grid_len, bool) or not isinstance(grid_len, int):
        raise StageError("grid_len must be an integer")
    if grid_len <= 0:
        raise StageError("grid_len must be positive")
    models = list(model_ids)
    if not models:
        raise StageError("model_ids must be non-empty")
    if len(set(models)) != len(models):
        raise StageError("model_ids must be unique")
    if EXP1B_CAL_BASE + n_conditions > EXP1B_POSITIVE_BASE:
        raise StageError("Exp1B calibration seeds exceed reserved block")
    if EXP1B_POSITIVE_BASE + n_conditions * grid_len > EXP1B_PROBIT_BASE:
        raise StageError("Exp1B positive seeds exceed reserved block")
    if EXP1B_PROBIT_BASE + n_conditions * len(models) > STAGE06_SEED_MAX_OFFSET + 1:
        raise StageError("Exp1B probit seeds exceed reserved range")
    conditions = []
    offsets = []
    for cond_index in range(n_conditions):
        cal_offset = EXP1B_CAL_BASE + cond_index
        pos_offsets = [
            EXP1B_POSITIVE_BASE + cond_index * grid_len + g
            for g in range(grid_len)
        ]
        probit_offsets = {
            model: EXP1B_PROBIT_BASE + cond_index * len(models) + idx
            for idx, model in enumerate(models)
        }
        offsets.append(cal_offset)
        offsets.extend(pos_offsets)
        offsets.extend(probit_offsets.values())
        conditions.append({
            "condition_index": cond_index,
            "cal_seed": base + cal_offset,
            "positive_seeds": [base + off for off in pos_offsets],
            "probit_seeds": {
                model: base + off for model, off in probit_offsets.items()
            },
        })
    _validate_offsets_in_range(offsets)
    return conditions


def _validate_positive_number(value, label):
    """Validate a finite positive numeric grid value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StageError("{} must be numeric".format(label))
    real = float(value)
    if not math.isfinite(real) or real <= 0.0:
        raise StageError("{} must be finite and positive".format(label))
    return real


def build_exp1b_grid(pipeline):
    """Read expansion_secondary grid and expand ordered condition list.

    Order: K outer, input_ng middle, umi_mode inner (config list order).
    Returns (conditions, scope) where scope records the exact configured grid.
    """
    exp1 = pipeline.get("experiments", {}).get("exp1")
    secondary = exp1.get("expansion_secondary") if isinstance(exp1, Mapping) else None
    if not isinstance(secondary, Mapping):
        raise StageError("pipeline lacks experiments.exp1.expansion_secondary")
    k_grid = secondary.get("K_grid")
    ng_grid = secondary.get("input_ng_grid")
    umi_modes = secondary.get("umi_modes")
    if not isinstance(k_grid, list) or not k_grid:
        raise StageError("expansion_secondary.K_grid must be non-empty list")
    if not isinstance(ng_grid, list) or not ng_grid:
        raise StageError("expansion_secondary.input_ng_grid must be non-empty list")
    if not isinstance(umi_modes, list) or not umi_modes:
        raise StageError("expansion_secondary.umi_modes must be non-empty list")
    k_values = []
    for index, value in enumerate(k_grid):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise StageError("K_grid[{}] must be a positive integer".format(index))
        k_values.append(int(value))
    ng_values = [
        _validate_positive_number(value, "input_ng_grid[{}]".format(index))
        for index, value in enumerate(ng_grid)
    ]
    umi_values = []
    for value in umi_modes:
        if value not in ("sscs", "duplex"):
            raise StageError("unsupported umi_mode in grid: {!r}".format(value))
        umi_values.append(str(value))
    conditions = []
    for k_value in k_values:
        for input_ng in ng_values:
            for umi_mode in umi_values:
                conditions.append({
                    "condition_index": len(conditions),
                    "K": int(k_value),
                    "input_ng": float(input_ng),
                    "umi_mode": umi_mode,
                })
    scope = {
        "grid_source": "pipeline.experiments.exp1.expansion_secondary",
        "K_grid": k_values,
        "input_ng_grid": ng_values,
        "umi_modes": umi_values,
        "n_conditions": len(conditions),
        "condition_order": "K outer, input_ng middle, umi_mode inner",
    }
    return conditions, scope
