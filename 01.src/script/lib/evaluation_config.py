#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_config.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Load and validate 05.evaluation configuration context from
#            paths_<host>.yaml, pipeline.yaml and priors.json; resolve stage05
#            paths, workflow digest, global evaluation params and Exp1 scenario.
# Inputs   : $PROJECT_ROOT (or explicit project_root) and config files.
# Outputs  : Validated evaluation config dict, EvaluationError on failure.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_config import load_evaluation_config
# Notes    : Numeric defaults come from pipeline.yaml, never duplicated here.
# ============================================================================

from __future__ import annotations

import os

import numpy as np

from lib.callers_common import CallerError
from lib.callers_config import require_project_and_run_dirs as _require_dirs
from lib.evaluation_common import (
    EvaluationError,
    derive_evaluation_seeds,
    is_real_scalar,
    validate_probability,
)
from lib.simulator_common import (
    SimulatorError,
    md5_file,
    project_path,
    relative_posix,
)
from lib.simulator_config import load_simulator_config


def require_project_and_run_dirs():
    """Return absolute PROJECT_ROOT/RUN directories or raise EvaluationError."""
    try:
        return _require_dirs()
    except CallerError as exc:
        raise EvaluationError(str(exc)) from exc


def _positive_int(value, label, allow_zero=False):
    """Validate a plain integer >= 0 (or > 0 when allow_zero is False)."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise EvaluationError("{} must be an integer".format(label))
    out = int(value)
    if out < 0 or (out == 0 and not allow_zero):
        raise EvaluationError(
            "{} must be {}integer".format(
                label, "a nonnegative " if allow_zero else "a positive "
            )
        )
    return out


def _positive_real_list(values, label, allow_zero=False):
    """Validate a non-empty list of finite nonnegative/positive floats."""
    if not isinstance(values, list) or not values:
        raise EvaluationError("{} must be a non-empty list".format(label))
    out = []
    for index, value in enumerate(values):
        if not is_real_scalar(value):
            raise EvaluationError(
                "{}[{}] must be a finite real number".format(label, index)
            )
        real = float(value)
        if not np.isfinite(real) or real < 0.0 or (real == 0.0 and not allow_zero):
            raise EvaluationError(
                "{}[{}] must be {}finite".format(
                    label, index, "nonnegative " if allow_zero else "positive "
                )
            )
        out.append(real)
    return out


def _validation_band(band):
    """Validate the two-element ascending [low, high] FPR acceptance band."""
    if not isinstance(band, (list, tuple)) or len(band) != 2:
        raise EvaluationError(
            "global.fpr_validation_band must be a two-element list"
        )
    low = validate_probability(band[0], "fpr_validation_band[0]", False)
    high = validate_probability(band[1], "fpr_validation_band[1]", False)
    if low >= high:
        raise EvaluationError(
            "global.fpr_validation_band must satisfy low < high"
        )
    return [float(low), float(high)]


def _parse_global_params(pipeline):
    """Parse and validate the global evaluation fields from pipeline.yaml."""
    project = pipeline.get("project")
    global_cfg = pipeline.get("global")
    if not isinstance(project, dict) or not isinstance(global_cfg, dict):
        raise EvaluationError("pipeline lacks project/global mappings")
    seed = _positive_int(project.get("seed"), "project.seed", allow_zero=True)
    params = {
        "seed": seed,
        "target_fpr": validate_probability(
            global_cfg.get("target_fpr"), "global.target_fpr"
        ),
        "n_calibration_null": _positive_int(
            global_cfg.get("n_calibration_null"), "global.n_calibration_null"
        ),
        "n_test_null": _positive_int(
            global_cfg.get("n_test_null"), "global.n_test_null"
        ),
        "n_eval_per_grid": _positive_int(
            global_cfg.get("n_eval_per_grid"), "global.n_eval_per_grid"
        ),
        "bootstrap_iters": _positive_int(
            global_cfg.get("bootstrap_iters"),
            "global.bootstrap_iters",
            allow_zero=False,
        ),
        "lod_grid_primary_ppm": _positive_real_list(
            global_cfg.get("lod_grid_primary_ppm"), "global.lod_grid_primary_ppm"
        ),
        "lod_grid_extended_ppm": _positive_real_list(
            global_cfg.get("lod_grid_extended_ppm"),
            "global.lod_grid_extended_ppm",
            allow_zero=True,
        ),
        "fpr_validation_band": _validation_band(
            global_cfg.get("fpr_validation_band")
        ),
    }
    params["seeds"] = derive_evaluation_seeds(seed)
    return params


def _resolve_workflow(root, paths):
    """Resolve project.workflow relative path and md5 from paths config."""
    project = paths.get("project")
    if not isinstance(project, dict) or not isinstance(
        project.get("workflow"), str
    ):
        raise EvaluationError("paths config lacks project.workflow")
    workflow_rel = project["workflow"]
    try:
        workflow_abs = project_path(root, workflow_rel)
    except SimulatorError as exc:
        raise EvaluationError(str(exc)) from exc
    if not os.path.isfile(workflow_abs):
        raise EvaluationError("workflow file not found: {}".format(workflow_rel))
    return {
        "workflow_file": relative_posix(workflow_abs, root),
        "workflow_md5": md5_file(workflow_abs),
        "workflow_abs": workflow_abs,
    }


def _stage_result_dir(root, sim_cfg, stage_key):
    """Resolve one stage results directory from paths stages registry."""
    paths = sim_cfg["paths"]
    stages = paths.get("stages")
    if not isinstance(stages, dict) or not isinstance(stages.get(stage_key), str):
        raise EvaluationError(
            "paths config lacks stages.{} mapping".format(stage_key)
        )
    results_rel = sim_cfg.get("results_rel")
    if not isinstance(results_rel, str) or not results_rel:
        raise EvaluationError("paths config lacks dirs.results")
    rel = os.path.join(results_rel, stages[stage_key]).replace(os.sep, "/")
    try:
        abs_path = project_path(root, rel)
    except SimulatorError as exc:
        raise EvaluationError(str(exc)) from exc
    if not os.path.isdir(abs_path):
        raise EvaluationError(
            "stage {} results directory missing: {}".format(stage_key, rel)
        )
    return rel, abs_path


def _stage05_dirs(root, sim_cfg):
    """Resolve stage03/04/05 results directories and artifact rel paths."""
    out = {}
    for key in ("03", "04", "05"):
        rel, abs_path = _stage_result_dir(root, sim_cfg, key)
        out["stage{}_rel".format(key)] = rel
        out["stage{}_abs".format(key)] = abs_path
    out["stage05_validation_rel"] = out["stage05_rel"] + "/evaluation_validation.json"
    out["stage05_verification_rel"] = (
        out["stage05_rel"] + "/evaluation_verification.json"
    )
    return out


def exp1_scenario(pipeline, regime="clean"):
    """Resolve the Exp1 core scenario settings for clean or complex regime.

    Returns K, input_ng, umi_mode, tracking_mode, regime, wbc_depth and
    scenario kappa (None for clean; float for complex/mild) from pipeline.
    """
    if regime not in ("clean", "complex", "mild"):
        raise EvaluationError("unsupported regime: {}".format(regime))
    exp1 = pipeline.get("experiments", {}).get("exp1", {})
    core = exp1.get("core") if isinstance(exp1, dict) else None
    if not isinstance(core, dict):
        raise EvaluationError("pipeline lacks experiments.exp1.core mapping")
    for key in ("K", "input_ng", "umi_mode"):
        if key not in core:
            raise EvaluationError("experiments.exp1.core missing {}".format(key))
    k_value = _positive_int(core["K"], "experiments.exp1.core.K")
    input_ng = core["input_ng"]
    if not is_real_scalar(input_ng) or float(input_ng) <= 0.0:
        raise EvaluationError("experiments.exp1.core.input_ng invalid")
    umi_mode = core["umi_mode"]
    if umi_mode not in ("sscs", "duplex"):
        raise EvaluationError("experiments.exp1.core.umi_mode invalid")
    depths_cfg = pipeline.get("wbc_filter", {}).get("mechanistic_depths")
    if not isinstance(depths_cfg, list) or not depths_cfg:
        raise EvaluationError("pipeline lacks wbc_filter.mechanistic_depths")
    depths = [_positive_int(value, "mechanistic_depths item", allow_zero=True)
              for value in depths_cfg]
    positive = sorted(value for value in depths if value > 0)
    if regime == "clean":
        wbc_depth = min(depths)
    else:
        if not positive:
            raise EvaluationError("no positive mechanistic WBC depth configured")
        wbc_depth = positive[0]
    overdispersion = pipeline.get("overdispersion")
    if not isinstance(overdispersion, dict):
        raise EvaluationError("pipeline lacks overdispersion mapping")
    kappa = overdispersion.get(regime)
    if kappa is not None:
        if not is_real_scalar(kappa) or float(kappa) <= 0.0:
            raise EvaluationError("overdispersion.{} invalid".format(regime))
        kappa = float(kappa)
    return {
        "K": k_value,
        "input_ng": float(core["input_ng"]),
        "umi_mode": str(umi_mode),
        "tracking_mode": "tumor_informed",
        "regime": str(regime),
        "wbc_depth": int(wbc_depth),
        "kappa": kappa,
    }


def load_evaluation_config(project_root=None):
    """Load paths/pipeline/priors context plus evaluation params and stage05.

    Returns the simulator config keys extended with ``params`` (global
    evaluation defaults and derived seeds), workflow md5, ``stage05_*`` paths
    and Exp1 clean/complex scenario descriptors.
    """
    try:
        sim_cfg = load_simulator_config(project_root)
    except SimulatorError as exc:
        raise EvaluationError("failed to load project config: {}".format(exc)) from exc
    root = sim_cfg["project_root"]
    params = _parse_global_params(sim_cfg["pipeline"])
    workflow = _resolve_workflow(root, sim_cfg["paths"])
    stage05 = _stage05_dirs(root, sim_cfg)
    out = dict(sim_cfg)
    out.update(workflow)
    out.update(stage05)
    out["params"] = params
    out["scenario_clean"] = exp1_scenario(sim_cfg["pipeline"], "clean")
    out["scenario_complex"] = exp1_scenario(sim_cfg["pipeline"], "complex")
    return out
