#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_isolation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: cohort/seed isolation, OOD train-vs-eval
#            separation, pipeline-derived hyperparameters and no-leakage audit
#            of training labels/features/threshold use.
# Inputs   : feature/ml config, persisted metadata, training result, seeds.
# Outputs  : Check record for features_ml_validation.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_isolation import check_cohort_seed_isolation_and_ood
# Notes    : Training uses mild kappa=10 + 4.375% CHIP without WBC filter;
#            calibration/test use complex kappa=4 + 8.75% CHIP + WBC 300x.
# ============================================================================

from __future__ import annotations

from lib.features_common import FeatureMLError
from lib.ml_data import SEED_OFFSETS, evaluation_ood_scenario


def _seed_checks(seeds):
    """Check all derived 04 seeds are distinct and disjoint by split."""
    values = [int(value) for value in seeds.values()]
    distinct = len(set(values)) == len(values)
    train_keys = ("training_null", "training_positive", "training_tf_draw")
    eval_keys = (
        "calibration_null",
        "test_null",
        "sanity_null",
        "sanity_positive",
        "permutation_test",
        "contract_sample",
        "verification_smoke",
    )
    train_set = {int(seeds[key]) for key in train_keys}
    eval_set = {int(seeds[key]) for key in eval_keys}
    other_than_verification = set(values) - {int(seeds["verification_smoke"])}
    return {
        "seed_table": {key: int(value) for key, value in seeds.items()},
        "seed_offsets": dict(SEED_OFFSETS),
        "all_distinct": bool(distinct),
        "training_seeds": sorted(train_set),
        "evaluation_and_validation_seeds": sorted(eval_set),
        "training_eval_disjoint": bool(train_set.isdisjoint(eval_set)),
        "verification_seed_isolated": bool(
            int(seeds["verification_smoke"]) not in other_than_verification
        ),
        "derivation_rule": "project.seed + SEED_OFFSETS (4001..4011)",
    }


def _ood_differences(training_design, eval_scenario):
    """Compare training design against complex OOD evaluation scenario."""
    return {
        "regime_differs": bool(
            training_design["regime"] != eval_scenario["regime"]
        ),
        "kappa_differs": bool(
            float(training_design["kappa"]) != float(eval_scenario["kappa"])
        ),
        "chip_prevalence_lower_in_training": bool(
            float(training_design["chip_sample_prevalence"])
            < float(eval_scenario["chip_sample_prevalence"])
        ),
        "wbc_depth_differs": bool(
            int(training_design["wbc_depth"]) != int(eval_scenario["wbc_depth"])
        ),
    }


def _hyperparam_checks(metadata, ml_params):
    """Verify persisted model hyperparameters match pipeline ml section."""
    specs = metadata.get("model_specs", {})
    m4a_params = specs.get("M4a", {}).get("params", {})
    m4b_params = specs.get("M4b", {}).get("params", {})
    m4a_ok = bool(
        m4a_params.get("max_iter") == ml_params["logreg"]["max_iter"]
        and float(m4a_params.get("C", -1.0)) == float(ml_params["logreg"]["C"])
        and specs.get("M4a", {}).get("solver") == "lbfgs"
    )
    m4b_expected = ml_params["xgb"]
    m4b_ok = True
    for key, value in m4b_expected.items():
        recorded = m4b_params.get(key)
        if isinstance(value, float):
            if recorded is None or float(recorded) != float(value):
                m4b_ok = False
        elif recorded != value:
            m4b_ok = False
    m4b_ok = bool(
        m4b_ok
        and m4b_params.get("tree_method") == "hist"
        and int(m4b_params.get("n_jobs", -1)) == 1
        and m4b_params.get("objective") == "binary:logistic"
        and specs.get("M4b", {}).get("early_stopping_used") is False
    )
    return {
        "m4a_params_match_pipeline": m4a_ok,
        "m4b_params_match_pipeline": m4b_ok,
        "m4a_recorded_params": m4a_params,
        "m4b_recorded_params": m4b_params,
        "early_stopping_used": specs.get("M4b", {}).get("early_stopping_used"),
    }


def _training_meta_checks(training_design, seeds_cfg, train_info):
    """Validate actual training simulator meta matches mild OOD design."""
    observed = training_design.get("observed_simulator_meta", {})
    null_meta = observed.get("null", {})
    pos_meta = observed.get("positive", {})
    design = training_design
    checks = {
        "null_regime_mild": null_meta.get("regime") == design.get("regime") == "mild",
        "positive_regime_mild": pos_meta.get("regime") == design.get("regime") == "mild",
        "null_kappa_matches": null_meta.get("overdispersion_kappa")
        == design.get("kappa"),
        "positive_kappa_matches": pos_meta.get("overdispersion_kappa")
        == design.get("kappa"),
        "chip_prevalence_matches": bool(
            null_meta.get("chip_sample_prevalence")
            == design.get("chip_sample_prevalence")
            and pos_meta.get("chip_sample_prevalence")
            == design.get("chip_sample_prevalence")
        ),
        "wbc_depth_matches": bool(
            null_meta.get("wbc_depth") == design.get("wbc_depth")
            and pos_meta.get("wbc_depth") == design.get("wbc_depth")
        ),
        "seeds_match": bool(
            null_meta.get("seed") == training_design["seeds_used"]["training_null"]
            == seeds_cfg["training_null"]
            and pos_meta.get("seed")
            == training_design["seeds_used"]["training_positive"]
            == seeds_cfg["training_positive"]
        ),
        "counts_match_pipeline": bool(
            design.get("n_train") == train_info.get("design", {}).get("n_train")
            and training_design.get("label_counts", {}).get("negative")
            == design.get("n_train_null")
            and training_design.get("label_counts", {}).get("positive")
            == design.get("n_train_positive")
        ),
        "tf_positive_range_ok": bool(
            design.get("tf_positive_range")
            == [1e-6, 1e-2]
            and design.get("tf_positive_drawn", {}).get("min", 0.0) >= 1e-6
            and design.get("tf_positive_drawn", {}).get("max", 0.0) <= 1e-2
        ),
    }
    return checks


def _design_summary(training_design):
    """Select training design fields recorded in validation metrics."""
    keys = (
        "tracking_mode", "K", "input_ng", "umi_mode", "regime", "kappa",
        "chip_sample_prevalence", "chip_max_clones_per_sample",
        "chip_vaf_range", "wbc_depth", "tf_positive_range", "label_counts",
    )
    return {key: training_design.get(key) for key in keys}


def _no_leak_checks(ml_params, training_design, hyper):
    """Build no-leakage flags for labels/features/threshold/hyperparams."""
    return {
        "ood_shift_true": bool(ml_params["ood_shift"] is True),
        "labels_from_training_truth_only": bool(
            training_design.get("label_source")
            == "training simulator truth.tf > 0 only"
        ),
        "features_from_obs_only": bool(
            training_design.get("features_from_obs_only") is True
        ),
        "threshold_not_used_in_training": bool(
            training_design.get("threshold_calibration_used_in_training") is False
        ),
        "test_data_not_used_in_training": bool(
            training_design.get("test_data_used_in_training") is False
        ),
        "early_stopping_not_used": bool(
            training_design.get("early_stopping_used") is False
            and hyper["early_stopping_used"] is False
        ),
        "n_train_matches_pipeline": bool(
            training_design.get("n_train") == ml_params["n_train"]
            and training_design.get("n_train_null") == ml_params["n_train_null"]
            and training_design.get("n_train_positive")
            == ml_params["n_train_positive"]
        ),
        "model_hyperparams_from_pipeline": bool(
            hyper["m4a_params_match_pipeline"]
            and hyper["m4b_params_match_pipeline"]
        ),
    }


def check_cohort_seed_isolation_and_ood(config, metadata, train_result, seeds):
    """Run seed/cohort isolation, OOD separation and no-leakage checks."""
    if not isinstance(train_result, dict):
        raise FeatureMLError("train_result missing for isolation check")
    pipeline = config["pipeline"]
    ml_params = config["ml_params"]
    seed_info = _seed_checks(seeds)
    training_design = metadata.get("training_design", {})
    eval_scenario = evaluation_ood_scenario(pipeline)
    ood_diff = _ood_differences(training_design, eval_scenario)
    hyper = _hyperparam_checks(metadata, ml_params)
    meta_checks = _training_meta_checks(
        training_design, metadata.get("seeds", {}),
        train_result.get("train_info", {}),
    )
    no_leak = _no_leak_checks(ml_params, training_design, hyper)
    metrics = {
        "seeds": seed_info,
        "training_design": _design_summary(training_design),
        "evaluation_ood_scenario": eval_scenario,
        "ood_differences": ood_diff,
        "ood_clearly_different": bool(all(ood_diff.values())),
        "training_meta_checks": meta_checks,
        "hyperparameters": hyper,
        "no_leakage_checks": no_leak,
    }
    passed = bool(
        seed_info["all_distinct"]
        and seed_info["training_eval_disjoint"]
        and seed_info["verification_seed_isolated"]
        and all(ood_diff.values())
        and all(meta_checks.values())
        and hyper["m4a_params_match_pipeline"]
        and hyper["m4b_params_match_pipeline"]
        and all(no_leak.values())
    )
    return {
        "name": "cohort_seed_isolation_and_ood",
        "passed": passed,
        "metrics": metrics,
    }
