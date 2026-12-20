#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_report.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build the strict-JSON features_ml_validation.json payload from
#            config, training result and validation suite records.
# Inputs   : feature/ml config context, training result dict, suite dict.
# Outputs  : JSON-safe validation payload dict.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_report import build_validation_payload
# Notes    : Records feature contract, training/OOD/seed configuration,
#            model artifacts md5/bytes, checks, summary and all_passed.
# ============================================================================

from __future__ import annotations

from lib.features import A12_NAMES, B8_NAMES
from lib.features_config import MODEL_FILES
from lib.ml_data import (
    SEED_OFFSETS,
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
)
from lib.ml_models import environment_versions
from lib.simulator_common import iso_utc_now, to_builtin

SEED_ROLES = {
    "training_null": "training null simulation (tf=0, mild kappa=10)",
    "training_positive": "training positive simulation (tf log-uniform)",
    "training_tf_draw": "numpy RNG seed drawing training positive TF vector",
    "calibration_null": "independent complex OOD calibration null cohort",
    "test_null": "independent complex OOD test null cohort",
    "sanity_null": "independent complex sanity null (AUC check only)",
    "sanity_positive": "independent complex sanity positive 200ppm (AUC only)",
    "permutation_test": "independent complex permutation invariance batch",
    "contract_sample": "feature contract clean sample batch",
    "verification_smoke": "reserved independent verification smoke seed",
}


def _config_block(config):
    """Build validation config block with paths/workflow md5s."""
    return {
        "paths_file": config["paths_rel"],
        "paths_md5": config["paths_md5"],
        "pipeline_file": config["pipeline_rel"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_file": config["priors_rel"],
        "priors_md5": config["priors_md5"],
        "workflow_file": config["workflow_file"],
        "workflow_md5": config["workflow_md5"],
    }


def _seed_table(seeds):
    """Build explicit derived seed table with offsets and roles."""
    rows = []
    for name, offset in SEED_OFFSETS.items():
        rows.append(
            {
                "name": name,
                "value": int(seeds[name]),
                "offset_from_project_seed": int(offset),
                "role": SEED_ROLES.get(name, ""),
            }
        )
    return rows


def _training_config_block(config, metadata):
    """Assemble training_config/feature/OOD/seed/model summary for JSON."""
    pipeline = config["pipeline"]
    params = config["caller_params"]
    seeds = derive_feature_ml_seeds(params["seed"])
    return {
        "feature_contract": metadata.get("feature_contract"),
        "pipeline_features": {
            "primary_set": pipeline["features"]["primary_set"],
            "sensitivity_set": pipeline["features"]["sensitivity_set"],
            "b8_names": list(pipeline["features"]["b8_names"]),
            "a12_names_expected": list(A12_NAMES),
            "b8_matches_expected": list(pipeline["features"]["b8_names"])
            == list(B8_NAMES),
        },
        "ml_pipeline_params": config["ml_params"],
        "target_fpr": float(config["target_fpr"]),
        "n_calibration_null": int(params["n_calibration_null"]),
        "n_test_null": int(params["n_test_null"]),
        "fpr_validation_band": [
            float(x) for x in params["fpr_validation_band"]
        ],
        "training_design": metadata.get("training_design"),
        "evaluation_ood_scenario": evaluation_ood_scenario(pipeline),
        "seeds": {key: int(value) for key, value in seeds.items()},
        "seed_table": _seed_table(seeds),
        "model_specs": metadata.get("model_specs"),
        "training_metrics": metadata.get("training_metrics"),
        "artifact_files": {
            "M4a": MODEL_FILES["M4a"],
            "M4b": MODEL_FILES["M4b"],
            "metadata": MODEL_FILES["metadata"],
            "validation": MODEL_FILES["validation"],
            "verification": MODEL_FILES["verification"],
        },
    }


def _artifact_block(train_result):
    """Build artifacts md5/bytes block for models and metadata."""
    artifacts = train_result.get("artifacts", {})
    metadata_artifact = train_result.get("metadata_artifact", {})
    return {
        "M4a": artifacts.get("M4a", {}),
        "M4b": artifacts.get("M4b", {}),
        "metadata": metadata_artifact,
    }


def build_validation_payload(config, train_result, suite):
    """Build the complete features_ml_validation.json payload."""
    generated_at = iso_utc_now()
    metadata = train_result["metadata"]
    checks = suite["checks"]
    check_names = [item["name"] for item in checks]
    n_passed = sum(1 for item in checks if item.get("passed") is True)
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "environment": environment_versions(),
        "seed": int(config["caller_params"]["seed"]),
        "config": _config_block(config),
        "training_config": _training_config_block(config, metadata),
        "artifacts": _artifact_block(train_result),
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": int(n_passed),
            "n_failed": int(len(checks) - n_passed),
            "check_names": check_names,
            "required_check_names": list(suite["required_check_names"]),
        },
        "all_passed": bool(suite["all_passed"]),
    }
    return to_builtin(payload)
