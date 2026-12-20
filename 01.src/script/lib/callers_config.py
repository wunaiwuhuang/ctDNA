#!/usr/bin/env python3
# ============================================================================
# File     : callers_config.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Load paths/pipeline configuration, validate caller parameters
#            and build theta grids for the 03.callers library.
# Inputs   : $PROJECT_ROOT (or explicit project_root), paths_<host>.yaml,
#            pipeline.yaml and 05.results/01.priors/priors.json via lib.
# Outputs  : Validated caller parameter dict, theta grid and stage paths.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers_config import load_callers_config
# Notes    : No numeric method default is duplicated in code; values come
#            from pipeline.yaml and may be overridden by explicit arguments.
# ============================================================================

from __future__ import annotations

import math
import os

import numpy as np

from lib.callers_common import (
    MODEL_IDS,
    CallerError,
    validate_positive_int,
    validate_target_fpr,
)
from lib.simulator_common import SimulatorError, project_path
from lib.simulator_config import load_simulator_config


def _as_mapping(value, label):
    """Require a mapping value and raise CallerError otherwise."""
    if not isinstance(value, dict):
        raise CallerError("{} must be a mapping".format(label))
    return value


def _validate_real(value, label):
    """Validate a finite real scalar (not bool) and return float."""
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise CallerError("{} must be a finite real number".format(label))
    out = float(value)
    if not math.isfinite(out):
        raise CallerError("{} must be finite".format(label))
    return out


def validate_theta_grid_range(log10_range, label="theta_grid_log10_range"):
    """Validate a two-element ascending finite log10 range and return tuple."""
    if not isinstance(log10_range, (list, tuple)) or len(log10_range) != 2:
        raise CallerError("{} must be a two-element list".format(label))
    low = _validate_real(log10_range[0], label + "[0]")
    high = _validate_real(log10_range[1], label + "[1]")
    if low >= high:
        raise CallerError("{} must satisfy low < high".format(label))
    if high > 300.0 or low < -300.0:
        raise CallerError("{} is outside safe floating-point range".format(label))
    return low, high


def validate_theta_grid_points(points, label="theta_grid_points"):
    """Validate theta grid point count as an integer >= 2."""
    value = validate_positive_int(points, label)
    if value < 2:
        raise CallerError("{} must be at least 2".format(label))
    return value


def build_theta_grid(log10_range, points):
    """Build the positive log-spaced theta grid from log10 bounds and count."""
    low, high = validate_theta_grid_range(log10_range)
    num = validate_theta_grid_points(points)
    grid = np.logspace(low, high, num=num, dtype=np.float64)
    if not np.all(np.isfinite(grid)) or np.any(grid <= 0.0):
        raise CallerError("theta grid contains non-finite or nonpositive values")
    return grid


def validate_overdispersion(overdispersion):
    """Validate overdispersion mapping values as null or positive finite kappa."""
    mapping = _as_mapping(overdispersion, "pipeline.overdispersion")
    required = ("clean", "complex", "mild")
    missing = [key for key in required if key not in mapping]
    if missing:
        raise CallerError(
            "pipeline.overdispersion missing keys: {}".format(", ".join(missing))
        )
    out = {}
    for key, value in mapping.items():
        if value is None:
            out[str(key)] = None
        else:
            kappa = _validate_real(value, "overdispersion.{}".format(key))
            if kappa <= 0.0:
                raise CallerError(
                    "overdispersion.{} must be null or positive".format(key)
                )
            out[str(key)] = kappa
    return out


def _validate_fpr_band(band):
    """Validate the [low, high] FPR acceptance band from global config."""
    if not isinstance(band, (list, tuple)) or len(band) != 2:
        raise CallerError("global.fpr_validation_band must be a two-element list")
    low = _validate_real(band[0], "fpr_validation_band[0]")
    high = _validate_real(band[1], "fpr_validation_band[1]")
    if low < 0.0 or high > 1.0 or low >= high:
        raise CallerError("global.fpr_validation_band must satisfy 0<=low<high<=1")
    return low, high


def _parse_models(callers):
    """Validate callers.models against the canonical MODEL_IDS registry."""
    models = callers.get("models")
    if not isinstance(models, (list, tuple)) or not all(
        isinstance(item, str) for item in models
    ):
        raise CallerError("callers.models must be a list of model ID strings")
    if tuple(models) != MODEL_IDS:
        raise CallerError(
            "callers.models must equal {}".format(list(MODEL_IDS))
        )
    return list(MODEL_IDS)


def parse_caller_params(pipeline):
    """Parse and validate caller parameters from a loaded pipeline mapping."""
    cfg = _as_mapping(pipeline, "pipeline")
    project = _as_mapping(cfg.get("project"), "pipeline.project")
    global_cfg = _as_mapping(cfg.get("global"), "pipeline.global")
    callers = _as_mapping(cfg.get("callers"), "pipeline.callers")
    seed = project.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise CallerError("project.seed must be a nonnegative integer")
    if int(seed) < 0:
        raise CallerError("project.seed must be a nonnegative integer")
    required_keys = (
        "m1a_min_support",
        "m1b_min_loci",
        "theta_grid_log10_range",
        "theta_grid_points",
        "m3c_min_k",
        "m3c_trim_top_n",
    )
    missing = [key for key in required_keys if key not in callers]
    if missing:
        raise CallerError(
            "pipeline.callers missing keys: {}".format(", ".join(missing))
        )
    return {
        "models": _parse_models(callers),
        "m1a_min_support": validate_positive_int(
            callers["m1a_min_support"], "callers.m1a_min_support"
        ),
        "m1b_min_loci": validate_positive_int(
            callers["m1b_min_loci"], "callers.m1b_min_loci"
        ),
        "theta_grid_log10_range": validate_theta_grid_range(
            callers["theta_grid_log10_range"]
        ),
        "theta_grid_points": validate_theta_grid_points(
            callers["theta_grid_points"]
        ),
        "m3c_min_k": validate_positive_int(callers["m3c_min_k"], "callers.m3c_min_k"),
        "m3c_trim_top_n": validate_positive_int(
            callers["m3c_trim_top_n"], "callers.m3c_trim_top_n"
        ),
        "overdispersion": validate_overdispersion(cfg.get("overdispersion")),
        "target_fpr": validate_target_fpr(global_cfg.get("target_fpr")),
        "n_calibration_null": validate_positive_int(
            global_cfg.get("n_calibration_null"), "global.n_calibration_null"
        ),
        "n_test_null": validate_positive_int(
            global_cfg.get("n_test_null"), "global.n_test_null"
        ),
        "fpr_validation_band": _validate_fpr_band(
            global_cfg.get("fpr_validation_band")
        ),
        "seed": int(seed),
    }


def get_scenario_kappa(params, scenario):
    """Return the overdispersion kappa for a named scenario (None allowed)."""
    table = _as_mapping(params.get("overdispersion"), "params.overdispersion")
    if scenario not in table:
        raise CallerError("unknown overdispersion scenario: {}".format(scenario))
    return table[scenario]


def load_caller_params(project_root=None):
    """Load validated caller parameters from project configuration."""
    try:
        sim_cfg = load_simulator_config(project_root)
    except SimulatorError as exc:
        raise CallerError("failed to load project config: {}".format(exc)) from exc
    return parse_caller_params(sim_cfg["pipeline"])


def require_project_and_run_dirs():
    """Return existing absolute PROJECT_ROOT and RUN directories from env."""
    root = os.environ.get("PROJECT_ROOT", "").strip()
    run_dir = os.environ.get("RUN", "").strip()
    if not root or not os.path.isdir(root):
        raise CallerError("PROJECT_ROOT is required; run via run_wrapper.sh")
    if not run_dir or not os.path.isdir(run_dir):
        raise CallerError("RUN is required; run via run_wrapper.sh")
    return os.path.abspath(root), os.path.abspath(run_dir)


def load_callers_config(project_root=None):
    """Load simulator/pipeline context plus validated caller parameters.

    Returns the simulator config keys plus ``params``, ``stage03_rel`` and
    ``stage03_abs`` resolved through the host paths registry.
    """
    try:
        sim_cfg = load_simulator_config(project_root)
    except SimulatorError as exc:
        raise CallerError("failed to load project config: {}".format(exc)) from exc
    params = parse_caller_params(sim_cfg["pipeline"])
    root = sim_cfg["project_root"]
    paths = sim_cfg["paths"]
    stages = paths.get("stages")
    if not isinstance(stages, dict) or not isinstance(stages.get("03"), str):
        raise CallerError("paths config lacks stages.03 mapping")
    results_rel = sim_cfg.get("results_rel")
    if not isinstance(results_rel, str) or not results_rel:
        raise CallerError("paths config lacks dirs.results")
    stage03_rel = os.path.join(results_rel, stages["03"]).replace(os.sep, "/")
    stage03_abs = project_path(root, stage03_rel)
    if not os.path.isdir(stage03_abs):
        raise CallerError("stage 03 results directory missing: {}".format(stage03_rel))
    out = dict(sim_cfg)
    out["params"] = params
    out["stage03_rel"] = stage03_rel
    out["stage03_abs"] = stage03_abs
    return out
