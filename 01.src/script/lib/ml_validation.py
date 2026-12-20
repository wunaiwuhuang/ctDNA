#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate the 04.features_ml validation suite (feature contract,
#            permutation invariance, seed/OOD isolation, independent FPR,
#            model validity/reload and artifact checks) and collect records.
# Inputs   : feature/ml config context and training result from training step.
# Outputs  : Suite dict (checks/summary/all_passed) or failed check records.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation import run_validation_suite
# Notes    : Check exceptions are captured as passed=false with error text so
#            validation JSON can still be written before non-zero exit.
# ============================================================================

from __future__ import annotations

from lib.ml_data import derive_feature_ml_seeds, evaluation_ood_scenario
from lib.ml_models import load_model_metadata, load_trained_m4_callers
from lib.ml_validation_artifacts import check_artifacts_and_metadata
from lib.ml_validation_contract import check_feature_contract
from lib.ml_validation_fpr import check_independent_calibration_and_test_fpr
from lib.ml_validation_isolation import check_cohort_seed_isolation_and_ood
from lib.ml_validation_model import check_model_validity_and_data_checks
from lib.ml_validation_permutation import check_permutation_invariance
from lib.simulator import Simulator

REQUIRED_CHECK_NAMES = (
    "feature_contract",
    "permutation_invariance",
    "cohort_seed_isolation_and_ood",
    "independent_calibration_and_test_fpr",
    "model_validity_and_data_checks",
    "artifacts_and_metadata",
)


def _safe_check(name, function):
    """Run one validation check, converting exceptions to failed records."""
    try:
        return function()
    except Exception as exc:
        return {
            "name": name,
            "passed": False,
            "metrics": {
                "error": "{}: {}".format(type(exc).__name__, exc)
            },
        }


def run_validation_suite(config, train_result):
    """Run all six 04.features_ml validation checks and return suite dict."""
    params = config["caller_params"]
    pipeline = config["pipeline"]
    seeds = derive_feature_ml_seeds(params["seed"])
    simulator = Simulator(pipeline, config["priors"], seed=params["seed"])
    metadata = load_model_metadata(config["project_root"])
    scenario = evaluation_ood_scenario(pipeline)
    complex_kappa = scenario["kappa"]
    callers_complex = load_trained_m4_callers(
        project_root=config["project_root"],
        pipeline=pipeline,
        kappa=complex_kappa,
        target_fpr=config["target_fpr"],
    )
    trained_models = (
        train_result.get("models") if isinstance(train_result, dict) else None
    )
    checks = [
        _safe_check(
            "feature_contract",
            lambda: check_feature_contract(config, simulator, metadata, seeds),
        ),
        _safe_check(
            "permutation_invariance",
            lambda: check_permutation_invariance(
                config, simulator, callers_complex, metadata,
                trained_models, seeds,
            ),
        ),
        _safe_check(
            "cohort_seed_isolation_and_ood",
            lambda: check_cohort_seed_isolation_and_ood(
                config, metadata, train_result, seeds
            ),
        ),
        _safe_check(
            "independent_calibration_and_test_fpr",
            lambda: check_independent_calibration_and_test_fpr(
                config, simulator, callers_complex, seeds
            ),
        ),
        _safe_check(
            "model_validity_and_data_checks",
            lambda: check_model_validity_and_data_checks(
                config, simulator, callers_complex, metadata,
                trained_models, seeds,
            ),
        ),
        _safe_check(
            "artifacts_and_metadata",
            lambda: check_artifacts_and_metadata(
                config, metadata, train_result
            ),
        ),
    ]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    return {
        "checks": checks,
        "n_checks": len(checks),
        "n_passed": int(n_passed),
        "n_failed": int(len(checks) - n_passed),
        "all_passed": bool(len(checks) == len(REQUIRED_CHECK_NAMES)
                           and n_passed == len(checks)),
        "required_check_names": list(REQUIRED_CHECK_NAMES),
    }
