#!/usr/bin/env python3
# ============================================================================
# File     : exp3_config.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Resolve Exp3 pipeline/config grids, fixed clean scenario, model
#            list and pre-registered 8xxx seed tables from paths/pipeline.
# Inputs   : $PROJECT_ROOT, $RUN and paths/pipeline/priors configs via
#            lib.evaluation_config.load_evaluation_config (read-only).
# Outputs  : Validated context dict with config, exp3_spec and seed tables,
#            or EvaluationError on invalid/missing configuration.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_config import require_exp3_context
#            ctx = require_exp3_context()
# Notes    : Production seed offsets occupy 8000-8499 only (disjoint from
#            02-05 offsets 0-24/30xx/40xx/50xx/90xx) and are never re-drawn.
# ============================================================================

from __future__ import annotations

import math
import os

from lib.evaluation import EvaluationError, load_evaluation_config
from lib.evaluation_config import require_project_and_run_dirs
from lib.simulator_common import project_path, relative_posix

PRIMARY_MODEL = "M3a"
REFERENCE_MODELS = ("M1b", "M3b", "M3c", "M4b")
EXPECTED_MODELS = (PRIMARY_MODEL,) + REFERENCE_MODELS
THEORY_VALIDATION_N = 10000
THEORY_TOLERANCE = 0.008
TRACKING_MODE = "tumor_informed"
REGIME = "clean"
WBC_DEPTH = 0

MAIN_CAL_OFFSET_BASE = 8000
MAIN_TEST_OFFSET_BASE = 8100
POSITIVE_MAIN_OFFSET_BASE = 8200
POSITIVE_INPUT_OFFSET_BASE = 8300
THEORY_OFFSET_BASE = 8400

PRIOR_USED_OFFSETS = (
    tuple(range(0, 25))
    + (3001, 3002, 3003, 3010, 3011)
    + tuple(range(4001, 4012))
    + (4020, 4021)
    + tuple(range(5003, 5015))
    + (9001, 9002, 9003)
)


def _positive_int(value, label):
    """Validate a positive non-bool integer and return Python int."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise EvaluationError("{} must be a positive integer".format(label))
    if value <= 0:
        raise EvaluationError("{} must be positive".format(label))
    return int(value)


def _positive_real(value, label):
    """Validate a finite positive non-bool real and return Python float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvaluationError("{} must be a finite positive number".format(label))
    out = float(value)
    if not math.isfinite(out) or out <= 0.0:
        raise EvaluationError("{} must be finite and positive".format(label))
    return out


def _parse_tf_grid(values):
    """Validate strictly ascending positive TF ppm grid preserving ints."""
    if not isinstance(values, list) or not values:
        raise EvaluationError("experiments.exp3.tf_phase_diagram_ppm must be a non-empty list")
    out = []
    for index, value in enumerate(values):
        real = _positive_real(value, "tf_phase_diagram_ppm[{}]".format(index))
        item = int(real) if real.is_integer() else real
        out.append(item)
    numeric = [float(item) for item in out]
    if any(numeric[i] >= numeric[i + 1] for i in range(len(numeric) - 1)):
        raise EvaluationError("tf_phase_diagram_ppm must be strictly ascending")
    return out


def _parse_k_grid(values):
    """Validate ascending unique positive integer K grid."""
    if not isinstance(values, list) or not values:
        raise EvaluationError("experiments.exp3.K_grid must be a non-empty list")
    out = []
    for index, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, int):
            raise EvaluationError("K_grid[{}] must be a positive integer".format(index))
        out.append(_positive_int(value, "K_grid[{}]".format(index)))
    if len(set(out)) != len(out) or out != sorted(out):
        raise EvaluationError("K_grid must be unique and ascending")
    return out


def _parse_umi_modes(values):
    """Validate ordered unique UMI modes from {sscs, duplex}."""
    if not isinstance(values, list) or not values:
        raise EvaluationError("experiments.exp3.umi_modes must be a non-empty list")
    out = []
    for value in values:
        if value not in ("sscs", "duplex"):
            raise EvaluationError("unsupported umi_mode: {}".format(value))
        if value in out:
            raise EvaluationError("duplicate umi_mode: {}".format(value))
        out.append(str(value))
    return out


def _parse_input_grid(values):
    """Validate ordered unique positive input_ng grid in nanograms."""
    if not isinstance(values, list) or not values:
        raise EvaluationError("experiments.exp3.input_ng_grid must be a non-empty list")
    out = []
    for index, value in enumerate(values):
        out.append(_positive_real(value, "input_ng_grid[{}]".format(index)))
    if len(set(out)) != len(out):
        raise EvaluationError("input_ng_grid values must be unique")
    return out


def _resolve_scenario_config(pipeline):
    """Validate fixed clean scenario config and resolve main input and K anchor."""
    overdispersion = pipeline.get("overdispersion", {})
    clean_kappa = (
        overdispersion.get("clean") if isinstance(overdispersion, dict) else None
    )
    if clean_kappa is not None:
        raise EvaluationError("overdispersion.clean must be null for Exp3 clean scenario")
    depths = pipeline.get("wbc_filter", {}).get("mechanistic_depths", [])
    if not isinstance(depths, list) or not depths or 0 not in depths:
        raise EvaluationError("wbc_filter.mechanistic_depths must include 0")
    clean_prev = pipeline.get("chip", {}).get("tumor_informed_clean_prevalence")
    if clean_prev is None or float(clean_prev) != 0.0:
        raise EvaluationError("chip.tumor_informed_clean_prevalence must be 0.0")
    tracking_modes = pipeline.get("simulator", {}).get("tracking_modes", [])
    if TRACKING_MODE not in tracking_modes:
        raise EvaluationError("simulator.tracking_modes lacks tumor_informed")
    main_input = _positive_real(
        pipeline.get("simulator", {}).get("default_input_ng"),
        "simulator.default_input_ng",
    )
    exp1_core = pipeline.get("experiments", {}).get("exp1", {}).get("core")
    if not isinstance(exp1_core, dict) or "K" not in exp1_core:
        raise EvaluationError("pipeline lacks experiments.exp1.core.K")
    input_k = _positive_int(exp1_core["K"], "experiments.exp1.core.K")
    return main_input, input_k, exp1_core.get("umi_mode")


def resolve_exp3_spec(pipeline, params):
    """Resolve Exp3 grids, scenario, models and cohort sizes from pipeline.

    Fixed scientific scenario is clean tumor-informed with wbc_depth=0,
    kappa=None and overdispersion_kappa=None (CHIP prevalence zero). Main
    input_ng is pipeline simulator.default_input_ng (30 ng); input sensitivity
    uses the configured grid at primary TF and K from exp1 core (16).
    """
    exp3 = pipeline.get("experiments", {}).get("exp3")
    if not isinstance(exp3, dict):
        raise EvaluationError("pipeline lacks experiments.exp3 mapping")
    for key in ("primary_tf", "tf_phase_diagram_ppm", "K_grid", "umi_modes",
                "primary_model", "input_ng_grid"):
        if key not in exp3:
            raise EvaluationError("experiments.exp3 missing {}".format(key))
    if exp3["primary_model"] != PRIMARY_MODEL:
        raise EvaluationError("exp3 primary_model must be M3a")
    primary_tf = _positive_real(exp3["primary_tf"], "experiments.exp3.primary_tf")
    if primary_tf >= 1.0:
        raise EvaluationError("experiments.exp3.primary_tf must be < 1")
    tf_grid = _parse_tf_grid(exp3["tf_phase_diagram_ppm"])
    k_grid = _parse_k_grid(exp3["K_grid"])
    umi_modes = _parse_umi_modes(exp3["umi_modes"])
    input_grid = _parse_input_grid(exp3["input_ng_grid"])
    main_input, input_k, main_umi = _resolve_scenario_config(pipeline)
    if main_umi is not None and main_umi not in umi_modes:
        raise EvaluationError("exp1 core umi_mode must be in exp3 umi_modes")
    models = [PRIMARY_MODEL] + [m for m in REFERENCE_MODELS if m != PRIMARY_MODEL]
    if tuple(models) != EXPECTED_MODELS:
        raise EvaluationError("unexpected Exp3 model list")
    return {
        "experiment": "exp3_fn_attribution",
        "scenario": {
            "tracking_mode": TRACKING_MODE,
            "regime": REGIME,
            "wbc_depth": WBC_DEPTH,
            "kappa": None,
            "overdispersion_kappa": None,
            "clean_chip_prevalence": 0.0,
            "main_input_ng": float(main_input),
            "umi_modes": list(umi_modes),
        },
        "primary_model": PRIMARY_MODEL,
        "reference_models": list(REFERENCE_MODELS),
        "models": models,
        "primary_tf": float(primary_tf),
        "primary_tf_ppm": float(primary_tf) * 1e6,
        "tf_ppm_grid": tf_grid,
        "K_grid": k_grid,
        "umi_modes": umi_modes,
        "input_ng_grid": input_grid,
        "input_sensitivity_K": int(input_k),
        "input_sensitivity_tf_ppm": float(primary_tf) * 1e6,
        "target_fpr": float(params["target_fpr"]),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "n_eval_per_grid": int(params["n_eval_per_grid"]),
        "n_theory_validation": int(THEORY_VALIDATION_N),
        "theory_tolerance": float(THEORY_TOLERANCE),
        "fpr_validation_band": [float(params["fpr_validation_band"][0]),
                                float(params["fpr_validation_band"][1])],
        "seed": int(params["seed"]),
    }


def _calibration_records(spec, project_seed, test_mode):
    """Build calibration or test seed records for main and input scopes."""
    out = []
    base = MAIN_TEST_OFFSET_BASE if test_mode else MAIN_CAL_OFFSET_BASE
    for K in spec["K_grid"]:
        for umi in spec["umi_modes"]:
            for model in spec["models"]:
                offset = base + len(out)
                out.append({
                    "scope": "main", "K": int(K),
                    "input_ng": float(spec["scenario"]["main_input_ng"]),
                    "umi_mode": str(umi), "model": str(model),
                    "offset": int(offset), "seed": int(project_seed + offset),
                })
    for input_ng in spec["input_ng_grid"]:
        for umi in spec["umi_modes"]:
            for model in spec["models"]:
                offset = base + len(out)
                out.append({
                    "scope": "input_sensitivity",
                    "K": int(spec["input_sensitivity_K"]),
                    "input_ng": float(input_ng),
                    "umi_mode": str(umi), "model": str(model),
                    "offset": int(offset), "seed": int(project_seed + offset),
                })
    return out


def _positive_records(spec, project_seed):
    """Build main-grid and input-sensitivity positive cohort seed records."""
    main = []
    for tf_ppm in spec["tf_ppm_grid"]:
        for K in spec["K_grid"]:
            for umi in spec["umi_modes"]:
                offset = POSITIVE_MAIN_OFFSET_BASE + len(main)
                main.append({
                    "tf_ppm": tf_ppm, "K": int(K), "umi_mode": str(umi),
                    "input_ng": float(spec["scenario"]["main_input_ng"]),
                    "offset": int(offset), "seed": int(project_seed + offset),
                })
    input_records = []
    for input_ng in spec["input_ng_grid"]:
        for umi in spec["umi_modes"]:
            offset = POSITIVE_INPUT_OFFSET_BASE + len(input_records)
            input_records.append({
                "tf_ppm": spec["input_sensitivity_tf_ppm"],
                "K": int(spec["input_sensitivity_K"]),
                "umi_mode": str(umi), "input_ng": float(input_ng),
                "offset": int(offset), "seed": int(project_seed + offset),
            })
    return main, input_records


def _theory_records(spec, project_seed):
    """Build independent 10k theory-validation seed records per UMI mode."""
    out = []
    for umi in spec["umi_modes"]:
        offset = THEORY_OFFSET_BASE + len(out)
        out.append({
            "tf_ppm": spec["primary_tf_ppm"],
            "K": int(spec["input_sensitivity_K"]),
            "umi_mode": str(umi),
            "input_ng": float(spec["scenario"]["main_input_ng"]),
            "offset": int(offset), "seed": int(project_seed + offset),
        })
    return out


def build_seed_tables(project_seed, spec):
    """Build complete pre-registered seed tables and unique/disjoint checks."""
    base = int(project_seed)
    cal = _calibration_records(spec, base, test_mode=False)
    test = _calibration_records(spec, base, test_mode=True)
    pos_main, pos_input = _positive_records(spec, base)
    theory = _theory_records(spec, base)
    all_records = cal + test + pos_main + pos_input + theory
    seeds = [int(record["seed"]) for record in all_records]
    offsets = [int(record["offset"]) for record in all_records]
    all_unique = len(set(seeds)) == len(seeds) and len(set(offsets)) == len(offsets)
    prior_set = set(PRIOR_USED_OFFSETS)
    disjoint = not any(offset in prior_set for offset in offsets)
    if not all_unique or not disjoint:
        raise EvaluationError("Exp3 derived seeds/offsets are not unique and disjoint")
    main_cal_n = len(spec["K_grid"]) * len(spec["umi_modes"]) * len(spec["models"])
    input_cal_n = len(spec["input_ng_grid"]) * len(spec["umi_modes"]) * len(spec["models"])
    return {
        "project_seed": base,
        "derivation_rule": "project.seed + fixed production offsets 8000-8499",
        "offset_ranges": {
            "calibration_main": [MAIN_CAL_OFFSET_BASE, MAIN_CAL_OFFSET_BASE + main_cal_n - 1],
            "calibration_input_sensitivity": [MAIN_CAL_OFFSET_BASE + main_cal_n,
                                              MAIN_CAL_OFFSET_BASE + main_cal_n + input_cal_n - 1],
            "test_main": [MAIN_TEST_OFFSET_BASE, MAIN_TEST_OFFSET_BASE + main_cal_n - 1],
            "test_input_sensitivity": [MAIN_TEST_OFFSET_BASE + main_cal_n,
                                       MAIN_TEST_OFFSET_BASE + main_cal_n + input_cal_n - 1],
            "positive_main": [POSITIVE_MAIN_OFFSET_BASE, POSITIVE_MAIN_OFFSET_BASE + len(pos_main) - 1],
            "positive_input_sensitivity": [POSITIVE_INPUT_OFFSET_BASE, POSITIVE_INPUT_OFFSET_BASE + len(pos_input) - 1],
            "theory_validation": [THEORY_OFFSET_BASE, THEORY_OFFSET_BASE + len(theory) - 1],
        },
        "prior_used_offsets_ranges": ["0-24", "3001-3011", "4001-4021", "5003-5014", "9001-9003"],
        "prior_offsets_disjoint": bool(disjoint),
        "all_unique": bool(all_unique),
        "n_total": len(all_records),
        "calibration": cal,
        "test": test,
        "positive_main": pos_main,
        "positive_input_sensitivity": pos_input,
        "theory_validation": theory,
    }


def _resolve_stage08(config):
    """Resolve stage08 result/temp directories and validate they exist."""
    paths = config.get("paths", {})
    stages = paths.get("stages", {}) if isinstance(paths, dict) else {}
    stage_name = stages.get("08") if isinstance(stages, dict) else None
    results_rel = config.get("results_rel")
    if not isinstance(stage_name, str) or not results_rel:
        raise EvaluationError("paths config lacks stages.08 or dirs.results")
    rel = os.path.join(results_rel, stage_name).replace(os.sep, "/")
    abs_path = project_path(config["project_root"], rel)
    if not os.path.isdir(abs_path):
        raise EvaluationError("stage08 results directory missing: {}".format(rel))
    if not os.path.isdir(config["temp_abs"]):
        raise EvaluationError("temp directory missing: {}".format(config["temp_rel"]))
    return relative_posix(abs_path, config["project_root"]), abs_path


def require_exp3_context():
    """Load validated production context for 01.run_exp3.py.

    Requires $PROJECT_ROOT/$RUN via the wrapper convention, loads config via
    lib.evaluation, resolves Exp3 spec and pre-registered seed tables, and
    returns paths for stage08 outputs, temp dir and run artifacts.
    """
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    spec = resolve_exp3_spec(config["pipeline"], config["params"])
    seeds = build_seed_tables(config["params"]["seed"], spec)
    stage08_rel, stage08_abs = _resolve_stage08(config)
    return {
        "config": config,
        "project_root": config["project_root"],
        "run_dir": run_dir,
        "run_id": os.environ.get("RUN_ID", ""),
        "stage08_rel": stage08_rel,
        "stage08_abs": stage08_abs,
        "temp_abs": config["temp_abs"],
        "spec": spec,
        "seeds": seeds,
    }
