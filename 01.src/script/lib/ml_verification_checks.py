#!/usr/bin/env python3
# ============================================================================
# File     : ml_verification_checks.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification checks for 04 artifacts: validation JSON
#            schema/config/required checks/FPR evidence, seed/OOD records and
#            model loading/reload consistency/interface/kappa binding.
# Inputs   : feature/ml config, parsed validation JSON, loaded metadata.
# Outputs  : Verification check records with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_verification_checks import check_validation_schema_and_config
# Notes    : Verification logic reads persisted artifacts independently and
#            never mutates validation outputs.
# ============================================================================

from __future__ import annotations

import os
import pickle

import numpy as np
from xgboost import XGBClassifier

from lib.callers import BaseMRDCaller, MLCaller, fit_threshold_from_scores
from lib.features import B8_NAMES
from lib.features_config import MODEL_FILES
from lib.features_common import FeatureMLError
from lib.ml_data import (
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
    simulate_complex_batch,
)
from lib.ml_models import load_model_metadata, load_trained_m4_callers
from lib.ml_validation import REQUIRED_CHECK_NAMES
from lib.simulator_common import find_nonfinite, md5_file


def _check_by_name(checks, name):
    for item in checks:
        if isinstance(item, dict) and item.get("name") == name:
            return item
    return {}


def _config_md5_match(config, recorded):
    """Compare recorded config md5s with current loaded config."""
    return bool(
        recorded.get("paths_md5") == config["paths_md5"]
        and recorded.get("pipeline_md5") == config["pipeline_md5"]
        and recorded.get("priors_md5") == config["priors_md5"]
        and recorded.get("workflow_md5") == config["workflow_md5"]
    )


def _artifact_disk_checks(config, validation, metadata):
    """Cross-check validation artifacts, metadata artifacts and disk md5s."""
    recorded = validation.get("artifacts", {})
    meta_art = metadata.get("artifacts", {})
    out = {}
    passed = True
    for model_id in ("M4a", "M4b"):
        path = os.path.join(config["stage04_abs"], MODEL_FILES[model_id])
        disk_md5 = md5_file(path)
        disk_bytes = os.path.getsize(path)
        rec = recorded.get(model_id, {})
        met = meta_art.get(model_id, {})
        ok = bool(
            rec.get("md5") == disk_md5 == met.get("md5")
            and int(rec.get("bytes", -1)) == int(disk_bytes)
            == int(met.get("bytes", -2))
            and rec.get("file") == MODEL_FILES[model_id]
        )
        out[model_id] = {
            "disk_md5": disk_md5,
            "disk_bytes": int(disk_bytes),
            "validation_md5": rec.get("md5"),
            "metadata_md5": met.get("md5"),
            "matches": ok,
        }
        passed = passed and ok
    meta_path = os.path.join(config["stage04_abs"], MODEL_FILES["metadata"])
    meta_disk_md5 = md5_file(meta_path)
    meta_rec = recorded.get("metadata", {})
    meta_ok = bool(
        meta_rec.get("md5") == meta_disk_md5 == validation.get("artifacts", {})
        .get("metadata", {})
        .get("md5")
    )
    out["metadata"] = {
        "disk_md5": meta_disk_md5,
        "validation_md5": meta_rec.get("md5"),
        "matches": meta_ok,
    }
    return out, bool(passed and meta_ok)


def _required_check_flags(checks):
    """Verify required check names passed and extract key evidence flags."""
    by_name = {item.get("name"): item for item in checks if isinstance(item, dict)}
    present = {name: bool(by_name.get(name, {}).get("passed")) for name in REQUIRED_CHECK_NAMES}
    perm = by_name.get("permutation_invariance", {}).get("metrics", {})
    fpr = by_name.get("independent_calibration_and_test_fpr", {}).get("metrics", {})
    iso = by_name.get("cohort_seed_isolation_and_ood", {}).get("metrics", {})
    contract = by_name.get("feature_contract", {}).get("metrics", {})
    model = by_name.get("model_validity_and_data_checks", {}).get("metrics", {})
    artifacts = by_name.get("artifacts_and_metadata", {}).get("metrics", {})
    fpr_models = fpr.get("models", {})
    fpr_flags = {
        model_id: bool(
            item.get("test_fpr_in_band")
            and item.get("predict_matches_score_gt")
            and item.get("threshold_recomputed_from_cal_only")
            and item.get("calibration_fpr_le_target")
            and item.get("score_finite")
        )
        for model_id, item in fpr_models.items()
    }
    evidence = {
        "contract_recompute_passed": bool(
            contract.get("independent_recompute_passed")
            and contract.get("edge_cases_passed")
        ),
        "permutation_diff_below_1e_12": bool(
            perm.get("max_abs_diff", {}).get("M4a", 1.0) < 1e-12
            and perm.get("max_abs_diff", {}).get("M4b", 1.0) < 1e-12
        ),
        "raw_locus_matrix_not_fed_to_model": bool(
            perm.get("input_contract_checks", {}).get(
                "raw_locus_matrix_not_fed_to_model"
            )
        ),
        "seed_isolation_and_ood": bool(
            iso.get("seeds", {}).get("all_distinct")
            and iso.get("seeds", {}).get("training_eval_disjoint")
            and iso.get("ood_clearly_different")
            and all(iso.get("no_leakage_checks", {}).values())
        ),
        "fpr_models_in_band": bool(
            set(fpr_flags.keys()) == {"M4a", "M4b"} and all(fpr_flags.values())
        ),
        "model_reload_and_invalid": bool(
            model.get("reload_consistency_passed")
            and model.get("invalid_inputs", {}).get("all_rejected")
            and model.get("feature_importance", {}).get("valid")
            and model.get("sanity_auc", {}).get("passed")
        ),
        "artifact_checks": bool(
            artifacts.get("model_artifacts_match_metadata")
            and artifacts.get("stage04_inventory", {}).get("no_persisted_matrices")
        ),
    }
    return present, evidence, fpr_flags


def check_validation_schema_and_config(config, validation, metadata):
    """Verify validation JSON top schema, config, summary, md5 and evidence."""
    required_top = (
        "schema_version", "generated_at", "run_date", "environment", "seed",
        "config", "training_config", "artifacts", "checks", "summary",
        "all_passed",
    )
    missing_top = [key for key in required_top if key not in validation]
    checks = validation.get("checks", [])
    summary = validation.get("summary", {})
    check_names = [item.get("name") for item in checks if isinstance(item, dict)]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    summary_ok = bool(
        summary.get("n_checks") == len(checks)
        and summary.get("n_passed") == n_passed
        and summary.get("n_failed") == len(checks) - n_passed
        and summary.get("check_names") == check_names
    )
    present, evidence, fpr_flags = _required_check_flags(checks)
    artifact_checks, artifacts_ok = _artifact_disk_checks(
        config, validation, metadata
    )
    training_cfg = validation.get("training_config", {})
    feature_cfg = training_cfg.get("feature_contract", {})
    names_ok = bool(
        list(training_cfg.get("pipeline_features", {}).get("b8_names", []))
        == list(B8_NAMES)
        and list(feature_cfg.get("b8_names", [])) == list(B8_NAMES)
        and feature_cfg.get("feature_dim") == 8
    )
    nonfinite = find_nonfinite(validation)
    metrics = {
        "schema_version": validation.get("schema_version"),
        "missing_top_keys": missing_top,
        "config_md5_match": _config_md5_match(
            config, validation.get("config", {})
        ),
        "seed_matches": validation.get("seed")
        == int(config["caller_params"]["seed"]),
        "summary_matches_checks": summary_ok,
        "nonfinite_count": len(nonfinite),
        "all_passed_flag": validation.get("all_passed"),
        "required_checks_present_passed": present,
        "evidence": evidence,
        "fpr_model_flags": fpr_flags,
        "artifact_checks": artifact_checks,
        "artifacts_match": artifacts_ok,
        "feature_names_match": names_ok,
    }
    passed = bool(
        not missing_top
        and validation.get("schema_version") == "1.0"
        and metrics["config_md5_match"]
        and metrics["seed_matches"]
        and summary_ok
        and len(nonfinite) == 0
        and validation.get("all_passed") is True
        and all(present.values())
        and all(evidence.values())
        and artifacts_ok
        and names_ok
    )
    return {
        "name": "validation_schema_and_config",
        "passed": passed,
        "metrics": metrics,
    }


def check_seed_and_training_record_consistency(config, validation, metadata):
    """Verify seed isolation and training/OOD records across JSON artifacts."""
    pipeline = config["pipeline"]
    seeds = derive_feature_ml_seeds(config["caller_params"]["seed"])
    validation_seeds = validation.get("training_config", {}).get("seeds", {})
    meta_seeds = metadata.get("seeds", {})
    seeds_match = bool(
        {key: int(value) for key, value in validation_seeds.items()}
        == {key: int(value) for key, value in meta_seeds.items()}
        == {key: int(value) for key, value in seeds.items()}
    )
    values = list(seeds.values())
    distinct = len(set(values)) == len(values)
    train_keys = ("training_null", "training_positive", "training_tf_draw")
    eval_keys = (
        "calibration_null", "test_null", "sanity_null", "sanity_positive",
        "permutation_test", "contract_sample", "verification_smoke",
    )
    train_set = {seeds[key] for key in train_keys}
    eval_set = {seeds[key] for key in eval_keys}
    disjoint = train_set.isdisjoint(eval_set)
    design = metadata.get("training_design", {})
    eval_scenario = evaluation_ood_scenario(pipeline)
    ood_diff = {
        "regime_differs": design.get("regime") != eval_scenario["regime"],
        "kappa_differs": design.get("kappa") != eval_scenario["kappa"],
        "chip_prevalence_lower_in_training": bool(
            float(design.get("chip_sample_prevalence", 9.0))
            < float(eval_scenario["chip_sample_prevalence"])
        ),
        "wbc_depth_differs": design.get("wbc_depth") != eval_scenario["wbc_depth"],
    }
    pipeline_counts_ok = bool(
        design.get("n_train") == config["ml_params"]["n_train"]
        and design.get("n_train_null") == config["ml_params"]["n_train_null"]
        and design.get("n_train_positive") == config["ml_params"]["n_train_positive"]
    )
    labels_ok = bool(
        design.get("label_source") == "training simulator truth.tf > 0 only"
        and design.get("features_from_obs_only") is True
        and design.get("threshold_calibration_used_in_training") is False
        and design.get("test_data_used_in_training") is False
    )
    local_seed_base = int(config["caller_params"]["seed"])
    local_seeds = {
        "verification_recalibration_cal": local_seed_base + 4020,
        "verification_recalibration_test": local_seed_base + 4021,
    }
    local_distinct = bool(
        len(set(local_seeds.values())) == len(local_seeds)
        and set(local_seeds.values()).isdisjoint(set(values))
    )
    metrics = {
        "seeds_match_across_metadata_validation": seeds_match,
        "all_seeds_distinct": distinct,
        "training_eval_disjoint": disjoint,
        "verification_smoke_seed": int(seeds["verification_smoke"]),
        "verification_smoke_distinct_from_training": bool(
            seeds["verification_smoke"] not in train_set
        ),
        "verification_local_seeds": local_seeds,
        "verification_local_seeds_disjoint": local_distinct,
        "seed_table": {key: int(value) for key, value in seeds.items()},
        "ood_differences": ood_diff,
        "ood_all_differ": bool(all(ood_diff.values())),
        "pipeline_counts_match": pipeline_counts_ok,
        "labels_no_leakage": labels_ok,
    }
    passed = bool(
        seeds_match and distinct and disjoint
        and seeds["verification_smoke"] not in train_set
        and local_distinct and all(ood_diff.values())
        and pipeline_counts_ok and labels_ok
    )
    return {
        "name": "seed_and_training_record_consistency",
        "passed": passed,
        "metrics": metrics,
    }
