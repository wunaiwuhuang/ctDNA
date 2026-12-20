#!/usr/bin/env python3
# ============================================================================
# File     : ml.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Stable public facade for 04.features_ml ML models: training,
#            artifact persistence, metadata loading and load_trained_m4_callers
#            returning unified MLCaller interfaces for M4a/M4b.
# Inputs   : feature/ml config context, saved model artifacts and metadata.
# Outputs  : MLCaller instances {"M4a","M4b"}, metadata and artifact records.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml import load_trained_m4_callers, load_model_metadata
#            callers = load_trained_m4_callers(kappa=4.0)
#            scores = callers["M4a"].score(obs)
# Notes    : M4a/M4b consuming only B8 features through MLCaller; downstream
#            05-08 should pass the scenario kappa matching their simulated
#            overdispersion regime (None clean, 4.0 complex, 10.0 mild).
# ============================================================================

from __future__ import annotations

from lib.features_common import FeatureMLError
from lib.ml_data import (
    SEED_OFFSETS,
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
    training_design,
)
from lib.ml_models import (
    environment_versions,
    load_model_metadata,
    load_trained_m4_callers,
)
from lib.ml_training import (
    fit_m4a_model,
    fit_m4b_model,
    train_and_save_m4_models,
)

__all__ = [
    "FeatureMLError",
    "SEED_OFFSETS",
    "derive_feature_ml_seeds",
    "evaluation_ood_scenario",
    "training_design",
    "environment_versions",
    "fit_m4a_model",
    "fit_m4b_model",
    "train_and_save_m4_models",
    "load_model_metadata",
    "load_trained_m4_callers",
]
