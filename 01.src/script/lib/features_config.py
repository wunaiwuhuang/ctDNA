#!/usr/bin/env python3
# ============================================================================
# File     : features_config.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Parse pipeline features/ml parameters and load the 04 stage
#            config context (paths, workflow/pipeline/priors md5, stage dirs).
# Inputs   : $PROJECT_ROOT or explicit project_root; paths_<host>.yaml,
#            pipeline.yaml and priors.json via lib.simulator_config.
# Outputs  : Validated feature/ml parameter dicts and config context or
#            FeatureMLError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.features_config import load_feature_ml_config
# Notes    : Numeric defaults come from pipeline.yaml; no method defaults are
#            duplicated here. Workflow md5 is recorded for run traceability.
# ============================================================================

from __future__ import annotations

import math
import os
from collections.abc import Mapping

from lib.callers import CallerError
from lib.callers_common import validate_positive_int
from lib.callers_config import parse_caller_params
from lib.features_common import B8_NAMES, FeatureMLError, validate_pipeline_feature_contract
from lib.simulator_common import SimulatorError, md5_file, project_path, relative_posix
from lib.simulator_config import load_simulator_config

MODEL_FILES = {
    "M4a": "m4a_logreg.pkl",
    "M4b": "m4b_xgb.json",
    "metadata": "model_metadata.json",
    "validation": "features_ml_validation.json",
    "verification": "features_ml_verification.json",
}
XGB_REQUIRED_KEYS = (
    "n_estimators",
    "max_depth",
    "learning_rate",
    "subsample",
    "colsample_bytree",
    "min_child_weight",
    "reg_lambda",
    "eval_metric",
    "random_state",
)


def _require_mapping(container, key, label):
    value = container.get(key) if isinstance(container, Mapping) else None
    if not isinstance(value, Mapping):
        raise FeatureMLError("{} must be a mapping".format(label))
    return value


def _real(value, label, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FeatureMLError("{} must be a finite real number".format(label))
    out = float(value)
    if not math.isfinite(out):
        raise FeatureMLError("{} must be finite".format(label))
    if positive and out <= 0.0:
        raise FeatureMLError("{} must be > 0".format(label))
    return out


def _parse_ml_counts(ml_cfg):
    """Validate ml.n_train/train_null/train_positive counts and ood_shift."""
    try:
        n_train = validate_positive_int(ml_cfg["n_train"], "ml.n_train")
        n_null = validate_positive_int(
            ml_cfg["n_train_null"], "ml.n_train_null"
        )
        n_pos = validate_positive_int(
            ml_cfg["n_train_positive"], "ml.n_train_positive"
        )
    except CallerError as exc:
        raise FeatureMLError(str(exc)) from exc
    if n_null + n_pos != n_train:
        raise FeatureMLError(
            "ml.n_train_null + ml.n_train_positive must equal ml.n_train"
        )
    if not isinstance(ml_cfg["ood_shift"], bool):
        raise FeatureMLError("ml.ood_shift must be a boolean")
    return n_train, n_null, n_pos, bool(ml_cfg["ood_shift"])


def _parse_logreg(ml_cfg):
    """Validate pipeline ml.logreg hyperparameters (max_iter, C)."""
    logreg = _require_mapping(ml_cfg, "logreg", "pipeline.ml.logreg")
    for key in ("max_iter", "C"):
        if key not in logreg:
            raise FeatureMLError("pipeline.ml.logreg missing {}".format(key))
    try:
        max_iter = validate_positive_int(logreg["max_iter"], "ml.logreg.max_iter")
    except CallerError as exc:
        raise FeatureMLError(str(exc)) from exc
    return {"max_iter": max_iter, "C": _real(logreg["C"], "ml.logreg.C", True)}


def _parse_xgb(ml_cfg):
    """Validate pipeline ml.xgb hyperparameters and return typed dict."""
    xgb = _require_mapping(ml_cfg, "xgb", "pipeline.ml.xgb")
    xgb_missing = [key for key in XGB_REQUIRED_KEYS if key not in xgb]
    if xgb_missing:
        raise FeatureMLError(
            "pipeline.ml.xgb missing keys: {}".format(", ".join(xgb_missing))
        )
    try:
        n_estimators = validate_positive_int(
            xgb["n_estimators"], "ml.xgb.n_estimators"
        )
        max_depth = validate_positive_int(xgb["max_depth"], "ml.xgb.max_depth")
        random_state = validate_positive_int(
            xgb["random_state"], "ml.xgb.random_state"
        )
    except CallerError as exc:
        raise FeatureMLError(str(exc)) from exc
    if not isinstance(xgb["eval_metric"], str) or not xgb["eval_metric"]:
        raise FeatureMLError("ml.xgb.eval_metric must be a non-empty string")
    return {
        "n_estimators": n_estimators,
        "max_depth": max_depth,
        "learning_rate": _real(xgb["learning_rate"], "ml.xgb.learning_rate", True),
        "subsample": _real(xgb["subsample"], "ml.xgb.subsample", True),
        "colsample_bytree": _real(
            xgb["colsample_bytree"], "ml.xgb.colsample_bytree", True
        ),
        "min_child_weight": _real(
            xgb["min_child_weight"], "ml.xgb.min_child_weight", True
        ),
        "reg_lambda": _real(xgb["reg_lambda"], "ml.xgb.reg_lambda"),
        "eval_metric": str(xgb["eval_metric"]),
        "random_state": random_state,
    }


def parse_ml_params(pipeline):
    """Parse and validate pipeline features/ml settings for 04.features_ml."""
    if not isinstance(pipeline, Mapping):
        raise FeatureMLError("pipeline must be a mapping")
    feature_contract = validate_pipeline_feature_contract(pipeline)
    ml_cfg = _require_mapping(pipeline, "ml", "pipeline.ml")
    required = (
        "n_train", "n_train_null", "n_train_positive", "ood_shift",
        "logreg", "xgb",
    )
    missing = [key for key in required if key not in ml_cfg]
    if missing:
        raise FeatureMLError(
            "pipeline.ml missing keys: {}".format(", ".join(missing))
        )
    n_train, n_null, n_pos, ood_shift = _parse_ml_counts(ml_cfg)
    return {
        "feature_contract": feature_contract,
        "b8_names": list(B8_NAMES),
        "n_train": n_train,
        "n_train_null": n_null,
        "n_train_positive": n_pos,
        "ood_shift": ood_shift,
        "logreg": _parse_logreg(ml_cfg),
        "xgb": _parse_xgb(ml_cfg),
    }


def _workflow_info(project_root, paths_cfg):
    """Resolve workflow file and md5 from paths project.workflow."""
    project_cfg = paths_cfg.get("project")
    if not isinstance(project_cfg, Mapping):
        raise FeatureMLError("paths config lacks project mapping")
    workflow_rel = project_cfg.get("workflow")
    if not isinstance(workflow_rel, str) or not workflow_rel:
        raise FeatureMLError("paths config lacks project.workflow")
    try:
        workflow_abs = project_path(project_root, workflow_rel)
        if not os.path.isfile(workflow_abs):
            raise FeatureMLError("workflow file not found: {}".format(workflow_rel))
        md5 = md5_file(workflow_abs)
    except SimulatorError as exc:
        raise FeatureMLError("failed to resolve workflow: {}".format(exc)) from exc
    return {
        "workflow_file": relative_posix(workflow_abs, project_root),
        "workflow_md5": md5,
    }


def load_feature_ml_config(project_root=None):
    """Load simulator/pipeline context plus 04 feature/ml config and paths.

    Returns the simulator config keys plus ``caller_params``, ``ml_params``,
    ``target_fpr``, ``stage04_rel/abs``, ``workflow_file/md5`` and
    ``model_paths`` resolved through the host paths registry.
    """
    try:
        sim_cfg = load_simulator_config(project_root)
    except SimulatorError as exc:
        raise FeatureMLError("failed to load project config: {}".format(exc)) from exc
    pipeline = sim_cfg["pipeline"]
    try:
        caller_params = parse_caller_params(pipeline)
    except CallerError as exc:
        raise FeatureMLError("invalid caller params: {}".format(exc)) from exc
    ml_params = parse_ml_params(pipeline)
    root = sim_cfg["project_root"]
    paths = sim_cfg["paths"]
    stages = paths.get("stages")
    if not isinstance(stages, Mapping) or not isinstance(stages.get("04"), str):
        raise FeatureMLError("paths config lacks stages.04 mapping")
    results_rel = sim_cfg.get("results_rel")
    if not isinstance(results_rel, str) or not results_rel:
        raise FeatureMLError("paths config lacks dirs.results")
    stage04_rel = "{}/{}".format(results_rel.rstrip("/"), stages["04"])
    try:
        stage04_abs = project_path(root, stage04_rel)
    except SimulatorError as exc:
        raise FeatureMLError("invalid stage04 path: {}".format(exc)) from exc
    if not os.path.isdir(stage04_abs):
        raise FeatureMLError(
            "stage 04 results directory missing: {}".format(stage04_rel)
        )
    workflow = _workflow_info(root, paths)
    out = dict(sim_cfg)
    out.update(
        {
            "caller_params": caller_params,
            "ml_params": ml_params,
            "target_fpr": float(caller_params["target_fpr"]),
            "workflow_file": workflow["workflow_file"],
            "workflow_md5": workflow["workflow_md5"],
            "stage04_rel": stage04_rel,
            "stage04_abs": stage04_abs,
            "model_paths": {
                key: "{}/{}".format(stage04_rel, name)
                for key, name in MODEL_FILES.items()
            },
        }
    )
    return out
