#!/usr/bin/env python3
# ============================================================================
# File     : callers.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Stable public facade for the 03.callers shared library. Exports
#            BaseMRDCaller, MLCaller, M1a/M1b/M2/M3a/M3b/M3c callers, model
#            registry/classes, observation validation and threshold helpers.
# Inputs   : pipeline.yaml, paths_<host>.yaml and observation dictionaries.
# Outputs  : In-memory scores, calibrated thresholds and 0/1 predictions.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.callers import build_statistical_caller, MLCaller
#            caller = build_statistical_caller("M3a")
#            scores = caller.score(obs)
#            threshold = caller.fit_threshold(null_obs, target_fpr)
#            calls = caller.predict(test_obs, threshold)
# Notes    : M4a/M4b are instantiated in 04.features_ml via MLCaller with
#            feature_fn and fitted sklearn/xgboost predictor; MODEL_IDS lists
#            all eight benchmark models.
# ============================================================================

from lib.callers_base import BaseMRDCaller, MLCaller
from lib.callers_common import (
    DEFAULT_BATCH_SIZE,
    MODEL_IDS,
    REQUIRED_OBS_KEYS,
    STATISTICAL_MODEL_IDS,
    THRESHOLD_RULE_DESCRIPTION,
    CallerError,
    fit_threshold_from_scores,
    validate_obs,
    validate_target_fpr,
    validate_threshold,
)
from lib.callers_config import (
    get_scenario_kappa,
    load_caller_params,
    load_callers_config,
)
from lib.callers_m3 import M3aCaller, M3bCaller, M3cCaller
from lib.callers_midp import M1aCaller, M1bCaller, M2Caller

STATISTICAL_CALLER_CLASSES = {
    "M1a": M1aCaller,
    "M1b": M1bCaller,
    "M2": M2Caller,
    "M3a": M3aCaller,
    "M3b": M3bCaller,
    "M3c": M3cCaller,
}


def build_statistical_caller(model_id, **kwargs):
    """Instantiate a statistical caller by model ID with optional overrides."""
    if model_id not in STATISTICAL_CALLER_CLASSES:
        raise CallerError(
            "unknown statistical model_id: {} (expected one of {})".format(
                model_id, ", ".join(STATISTICAL_MODEL_IDS)
            )
        )
    return STATISTICAL_CALLER_CLASSES[model_id](**kwargs)


__all__ = [
    "BaseMRDCaller",
    "MLCaller",
    "M1aCaller",
    "M1bCaller",
    "M2Caller",
    "M3aCaller",
    "M3bCaller",
    "M3cCaller",
    "CallerError",
    "MODEL_IDS",
    "STATISTICAL_MODEL_IDS",
    "STATISTICAL_CALLER_CLASSES",
    "REQUIRED_OBS_KEYS",
    "DEFAULT_BATCH_SIZE",
    "THRESHOLD_RULE_DESCRIPTION",
    "build_statistical_caller",
    "fit_threshold_from_scores",
    "load_caller_params",
    "load_callers_config",
    "get_scenario_kappa",
    "validate_obs",
    "validate_target_fpr",
    "validate_threshold",
]
