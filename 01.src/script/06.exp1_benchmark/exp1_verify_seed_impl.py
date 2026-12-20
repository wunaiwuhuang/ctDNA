#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_seed_impl.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent expected stage06 seed offset formulas, metadata seed
#            table verification and uniqueness/non-overlap range checks.
# Inputs   : Evaluation config, metadata seeds block.
# Outputs  : Expected seed mapping and validation error lists/metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_seed_impl import expected_seed_offsets
# Notes    : Seed derivation duplicated independently from 01 implementation.
# ============================================================================

from __future__ import annotations

from lib.callers import MODEL_IDS


def expected_seed_offsets(config):
    """Independently derive expected stage06 seed offsets and mapping."""
    pipeline = config["pipeline"]
    grid = config["params"]["lod_grid_primary_ppm"]
    secondary = pipeline["experiments"]["exp1"]["expansion_secondary"]
    conditions = []
    for k_value in secondary["K_grid"]:
        for ng_value in secondary["input_ng_grid"]:
            for umi_mode in secondary["umi_modes"]:
                conditions.append({
                    "condition_index": len(conditions),
                    "K": int(k_value),
                    "input_ng": float(ng_value),
                    "umi_mode": str(umi_mode),
                })
    expected = {
        "exp1a": {
            "clean": {
                "cal": 6001, "test": 6002,
                "positive": [6100 + g for g in range(len(grid))],
                "probit": {
                    model: 6140 + idx for idx, model in enumerate(MODEL_IDS)
                },
            },
            "complex": {
                "cal": 6003, "test": 6004,
                "positive": [6120 + g for g in range(len(grid))],
                "probit": {
                    model: 6150 + idx for idx, model in enumerate(MODEL_IDS)
                },
            },
        },
        "exp1b_conditions": [],
    }
    for cond in conditions:
        ci = cond["condition_index"]
        expected["exp1b_conditions"].append({
            "condition_index": ci,
            "K": cond["K"],
            "input_ng": cond["input_ng"],
            "umi_mode": cond["umi_mode"],
            "cal_offset": 6300 + ci,
            "positive_offsets": [
                6400 + ci * len(grid) + g for g in range(len(grid))
            ],
            "probit_offsets": {
                model: 6900 + ci * len(MODEL_IDS) + idx
                for idx, model in enumerate(MODEL_IDS)
            },
        })
    return expected, conditions


def verify_meta_seed_tables(base, metadata, expected, errors):
    """Verify metadata seeds block matches independent offset formulas."""
    seeds_meta = metadata.get("seeds", {})
    for regime in ("clean", "complex"):
        recorded = seeds_meta.get("exp1a", {}).get(regime, {})
        exp = expected["exp1a"][regime]
        if recorded.get("cal") != base + exp["cal"]:
            errors.append("exp1a {} cal seed mismatch".format(regime))
        if recorded.get("test") != base + exp["test"]:
            errors.append("exp1a {} test seed mismatch".format(regime))
        if recorded.get("positive") != [
            base + off for off in exp["positive"]
        ]:
            errors.append("exp1a {} positive seeds mismatch".format(regime))
        if recorded.get("probit") != {
            model: base + off for model, off in exp["probit"].items()
        }:
            errors.append("exp1a {} probit seeds mismatch".format(regime))
    seed_rows = seeds_meta.get("exp1b", {}).get("conditions", [])
    if len(seed_rows) != len(expected["exp1b_conditions"]):
        errors.append("exp1b seed table length mismatch")
        return
    for row, exp in zip(seed_rows, expected["exp1b_conditions"]):
        for key in ("condition_index", "K", "input_ng", "umi_mode"):
            if row.get(key) != exp[key]:
                errors.append("exp1b seed row {} mismatch".format(key))
        if row.get("cal_seed") != base + exp["cal_offset"]:
            errors.append("exp1b cal seed mismatch cond {}".format(
                exp["condition_index"]
            ))
        if row.get("positive_seeds") != [
            base + off for off in exp["positive_offsets"]
        ]:
            errors.append("exp1b positive seeds mismatch cond {}".format(
                exp["condition_index"]
            ))
        if row.get("probit_seeds") != {
            model: base + off for model, off in exp["probit_offsets"].items()
        }:
            errors.append("exp1b probit seeds mismatch cond {}".format(
                exp["condition_index"]
            ))


def seed_offsets_and_uniqueness(expected):
    """Check all expected seed offsets are unique and non-overlapping."""
    errors = []
    all_offsets = []
    for regime in ("clean", "complex"):
        exp = expected["exp1a"][regime]
        all_offsets.extend([exp["cal"], exp["test"]])
        all_offsets.extend(exp["positive"])
        all_offsets.extend(exp["probit"].values())
    for exp in expected["exp1b_conditions"]:
        all_offsets.append(exp["cal_offset"])
        all_offsets.extend(exp["positive_offsets"])
        all_offsets.extend(exp["probit_offsets"].values())
    if len(all_offsets) != len(set(all_offsets)):
        errors.append("stage06 derived seed offsets not unique")
    if min(all_offsets) < 6001 or max(all_offsets) > 8999:
        errors.append("stage06 seed offsets outside reserved range")
    reserved = {0, 1, 2}
    reserved |= set(range(3001, 3020))
    reserved |= set(range(4001, 4021))
    reserved |= set(range(5001, 5015))
    reserved |= set(range(9001, 9004))
    if set(all_offsets) & reserved:
        errors.append("stage06 seeds overlap upstream reserved offsets")
    metrics = {
        "n_distinct_seeds": len(set(all_offsets)),
        "offset_min": min(all_offsets),
        "offset_max": max(all_offsets),
    }
    return errors, metrics
