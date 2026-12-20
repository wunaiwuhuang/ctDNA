#!/usr/bin/env python3
# ============================================================================
# File     : evaluation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Stable public facade for the 05.evaluation shared library:
#            independent calibration/test FPR verification, Probit LoD95 with
#            Bootstrap CI and boundary status, FN dual-source attribution with
#            theoretical-zero checks and TF* phase-transition computation.
# Inputs   : Callers/obs/truth/predictions/count grids and project config.
# Outputs  : JSON-safe evaluation dicts, config context and EvaluationError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation import (
#                EvaluationError, load_evaluation_config,
#                evaluate_calibration_and_test, classify_lod_status,
#                probit_lod95, attribute_false_negatives,
#                check_theoretical_zero, compute_tf_star,
#            )
# Notes    : Callers receive only the five obs keys; truth is used only by
#            attribution/theory checks, never by caller/feature scoring.
# ============================================================================

from __future__ import annotations

from lib.callers_common import THRESHOLD_RULE_DESCRIPTION
from lib.evaluation_common import (
    EVALUATION_SEED_OFFSETS,
    LOD_STATUSES,
    OBS_KEYS,
    TF_STAR_STATUSES,
    TRUTH_THEORY_TOLERANCE,
    EvaluationError,
    derive_evaluation_seeds,
    project_obs_five_keys,
    validate_predictions,
)
from lib.evaluation_config import (
    exp1_scenario,
    load_evaluation_config,
    require_project_and_run_dirs,
)
from lib.evaluation_fn import (
    attribute_false_negatives,
    check_theoretical_zero,
)
from lib.evaluation_fpr import evaluate_calibration_and_test
from lib.evaluation_probit import probit_lod95
from lib.evaluation_probit_core import (
    classify_lod_status,
    fit_probit_batch,
)
from lib.evaluation_tf_star import compute_tf_star

__all__ = [
    "EvaluationError",
    "EVALUATION_SEED_OFFSETS",
    "OBS_KEYS",
    "LOD_STATUSES",
    "TF_STAR_STATUSES",
    "TRUTH_THEORY_TOLERANCE",
    "THRESHOLD_RULE_DESCRIPTION",
    "derive_evaluation_seeds",
    "project_obs_five_keys",
    "validate_predictions",
    "load_evaluation_config",
    "require_project_and_run_dirs",
    "exp1_scenario",
    "evaluate_calibration_and_test",
    "classify_lod_status",
    "fit_probit_batch",
    "probit_lod95",
    "attribute_false_negatives",
    "check_theoretical_zero",
    "compute_tf_star",
]
