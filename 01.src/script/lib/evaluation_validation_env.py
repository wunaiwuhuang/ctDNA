#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_env.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation validation of config digests, pipeline-derived
#            evaluation parameters, cross-stage seed protocol and clean/
#            complex Exp1 scenario resolution.
# Inputs   : Loaded evaluation config from lib.evaluation_config.
# Outputs  : Check record with config md5, params, seeds and scenario metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_env import (
#                check_environment_config_and_seeds,
#            )
# Notes    : Seeds use fixed 50xx offsets, distinct from 03 (30xx) and
#            04 (40xx) seed ranges.
# ============================================================================

from __future__ import annotations

import re

from lib.simulator_common import md5_file

HEX32_RE = re.compile(r"^[0-9a-f]{32}$")


def _config_digest_checks(config):
    """Verify recorded config md5s match files on disk."""
    pairs = {
        "paths": (
            config["paths_abs"], config["paths_md5"], config["paths_rel"]
        ),
        "pipeline": (
            config["pipeline_abs"], config["pipeline_md5"],
            config["pipeline_rel"],
        ),
        "priors": (
            config["priors_abs"], config["priors_md5"], config["priors_rel"]
        ),
        "workflow": (
            config["workflow_abs"], config["workflow_md5"],
            config["workflow_file"],
        ),
    }
    checks = {}
    digests = {}
    for name, (path, recorded, rel_path) in pairs.items():
        actual = md5_file(path)
        checks[name + "_md5_format"] = bool(
            isinstance(recorded, str) and HEX32_RE.match(recorded)
        )
        checks[name + "_md5_matches_disk"] = bool(actual == recorded)
        digests[name] = {"file": rel_path, "md5": actual}
    return checks, digests


def _param_checks(config):
    """Compare parsed evaluation params with pipeline and seed ranges."""
    params = config["params"]
    global_cfg = config["pipeline"]["global"]
    pipeline = config["pipeline"]
    primary = [float(x) for x in params["lod_grid_primary_ppm"]]
    extended = [float(x) for x in params["lod_grid_extended_ppm"]]
    base = int(params["seed"])
    seed_values = list(params["seeds"].values())
    reserved = {base + offset for offset in range(3001, 3020)}
    reserved |= {base + offset for offset in range(4001, 4021)}
    checks = {
        "target_fpr_matches_pipeline": bool(
            params["target_fpr"] == float(global_cfg["target_fpr"])
            and params["target_fpr"] == 0.01
        ),
        "n_calibration_null_matches": bool(
            params["n_calibration_null"] == int(global_cfg["n_calibration_null"])
            and params["n_calibration_null"] == 10000
        ),
        "n_test_null_matches": bool(
            params["n_test_null"] == int(global_cfg["n_test_null"])
            and params["n_test_null"] == 5000
        ),
        "n_eval_per_grid_matches": bool(
            params["n_eval_per_grid"] == int(global_cfg["n_eval_per_grid"])
        ),
        "bootstrap_iters_matches": bool(
            params["bootstrap_iters"] == int(global_cfg["bootstrap_iters"])
            and params["bootstrap_iters"] == 500
        ),
        "fpr_validation_band_matches": bool(
            [float(x) for x in params["fpr_validation_band"]]
            == [float(x) for x in global_cfg["fpr_validation_band"]]
        ),
        "lod_grid_primary_matches": bool(
            primary == [float(x) for x in global_cfg["lod_grid_primary_ppm"]]
        ),
        "lod_grid_extended_matches": bool(
            extended == [float(x) for x in global_cfg["lod_grid_extended_ppm"]]
        ),
        "seeds_distinct": bool(len(set(seed_values)) == len(seed_values)),
        "seeds_disjoint_from_03_04": bool(
            all(value not in reserved for value in seed_values)
        ),
        "all_seeds_ge_base_plus_5000": bool(
            all(value >= base + 5000 for value in seed_values)
        ),
    }
    clean = config["scenario_clean"]
    core = pipeline["experiments"]["exp1"]["core"]
    complex_scenario = config["scenario_complex"]
    checks.update(
        {
            "clean_scenario_matches_exp1_core": bool(
                clean["K"] == int(core["K"])
                and clean["input_ng"] == float(core["input_ng"])
                and clean["umi_mode"] == str(core["umi_mode"])
                and clean["regime"] == "clean"
                and clean["wbc_depth"] == 0
                and clean["kappa"] is None
            ),
            "complex_scenario_matches_pipeline": bool(
                complex_scenario["K"] == int(core["K"])
                and complex_scenario["regime"] == "complex"
                and complex_scenario["wbc_depth"] == 300
                and complex_scenario["kappa"] == float(
                    pipeline["overdispersion"]["complex"]
                )
                and complex_scenario["kappa"] == 4.0
            ),
        }
    )
    return checks, primary, extended


def check_environment_config_and_seeds(config):
    """Validate config digests, pipeline-derived params and seed protocol."""
    digest_checks, digests = _config_digest_checks(config)
    param_checks, primary, extended = _param_checks(config)
    checks = {**digest_checks, **param_checks}
    params = config["params"]
    metrics = {
        "config_digests": digests,
        "params": {
            "seed": int(params["seed"]),
            "target_fpr": params["target_fpr"],
            "n_calibration_null": params["n_calibration_null"],
            "n_test_null": params["n_test_null"],
            "n_eval_per_grid": params["n_eval_per_grid"],
            "bootstrap_iters": params["bootstrap_iters"],
            "fpr_validation_band": params["fpr_validation_band"],
            "lod_grid_primary_ppm": primary,
            "lod_grid_extended_ppm": extended,
        },
        "seeds": {key: int(value) for key, value in params["seeds"].items()},
        "scenario_clean": config["scenario_clean"],
        "scenario_complex": config["scenario_complex"],
        "checks": checks,
    }
    return {
        "name": "environment_config_and_seed_protocol",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
