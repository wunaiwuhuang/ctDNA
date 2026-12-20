#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_artifacts.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: model/metadata artifact existence, md5/bytes
#            consistency and absence of large persisted training/test matrices.
# Inputs   : feature/ml config, persisted metadata and training result.
# Outputs  : Check record for features_ml_validation.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_artifacts import check_artifacts_and_metadata
# Notes    : Only compact model artifacts and JSON metadata are persisted.
# ============================================================================

from __future__ import annotations

import os

from lib.features import A12_NAMES, B8_NAMES
from lib.features_config import MODEL_FILES
from lib.ml_models import artifact_record
from lib.simulator_common import md5_file

FORBIDDEN_MATRIX_EXTS = (".npy", ".npz", ".parquet", ".arrow", ".feather")


def _artifact_matches_disk(config, metadata):
    """Verify metadata M4a/M4b artifact records match files on disk."""
    artifacts = metadata.get("artifacts", {})
    out = {}
    passed = True
    for model_id in ("M4a", "M4b"):
        path = os.path.join(config["stage04_abs"], MODEL_FILES[model_id])
        record = artifact_record(path, config["project_root"])
        recorded = artifacts.get(model_id, {})
        match = bool(
            recorded.get("file") == record["file"]
            and recorded.get("md5") == record["md5"]
            and int(recorded.get("bytes", -1)) == int(record["bytes"])
        )
        out[model_id] = {
            "disk_record": record,
            "recorded_md5": recorded.get("md5"),
            "recorded_bytes": recorded.get("bytes"),
            "matches": match,
        }
        passed = passed and match
    return out, bool(passed)


def _stage04_inventory(config):
    """List top-level stage04 entries and detect forbidden matrix files."""
    stage_abs = config["stage04_abs"]
    entries = []
    forbidden = []
    for name in sorted(os.listdir(stage_abs)):
        path = os.path.join(stage_abs, name)
        if os.path.isdir(path):
            entries.append({"name": name, "kind": "dir"})
            continue
        size = os.path.getsize(path)
        entries.append({"name": name, "kind": "file", "bytes": int(size)})
        lower = name.lower()
        if lower.endswith(FORBIDDEN_MATRIX_EXTS):
            forbidden.append(name)
    return {
        "entries": entries,
        "forbidden_matrix_files": forbidden,
        "no_persisted_matrices": bool(not forbidden),
    }


def _metadata_checks(config, metadata):
    """Validate metadata feature/model/environment/config fields."""
    contract = metadata.get("feature_contract", {})
    specs = metadata.get("model_specs", {})
    return {
        "schema_version": metadata.get("schema_version"),
        "b8_names_match": contract.get("b8_names") == list(B8_NAMES),
        "a12_names_match": contract.get("a12_names") == list(A12_NAMES),
        "feature_dim_is_8": contract.get("feature_dim") == 8,
        "a12_sensitivity_only": contract.get("a12_role")
        == "sensitivity_only_not_used_in_training",
        "training_uses_b8_only": bool(
            specs.get("M4a", {}).get("feature_names") == list(B8_NAMES)
            and specs.get("M4b", {}).get("feature_names") == list(B8_NAMES)
        ),
        "environment_recorded": bool(metadata.get("environment")),
        "config_matches": bool(
            metadata.get("config", {}).get("pipeline_md5")
            == config["pipeline_md5"]
            and metadata.get("config", {}).get("paths_md5")
            == config["paths_md5"]
        ),
        "features_from_obs_only": contract.get("feature_input_keys")
        == ["D", "n", "e_hat", "c", "keep"],
        "pipeline_ml_counts_match": bool(
            metadata.get("training_design", {}).get("n_train")
            == config["ml_params"]["n_train"]
            and metadata.get("training_design", {}).get("n_train_null")
            == config["ml_params"]["n_train_null"]
            and metadata.get("training_design", {}).get("n_train_positive")
            == config["ml_params"]["n_train_positive"]
        ),
    }


def _train_records_match(train_result, artifact_checks, metadata_disk):
    """Check in-memory training artifact records match disk digests."""
    artifacts = (
        train_result.get("artifacts", {}) if isinstance(train_result, dict) else {}
    )
    meta_art = (
        train_result.get("metadata_artifact", {})
        if isinstance(train_result, dict)
        else {}
    )
    return bool(
        artifacts.get("M4a", {}).get("md5")
        == artifact_checks["M4a"]["disk_record"]["md5"]
        and artifacts.get("M4b", {}).get("md5")
        == artifact_checks["M4b"]["disk_record"]["md5"]
        and meta_art.get("md5") == metadata_disk["md5"]
    )


def check_artifacts_and_metadata(config, metadata, train_result):
    """Verify saved model/metadata artifacts and no matrix files on disk."""
    pipeline = config["pipeline"]
    stage_abs = config["stage04_abs"]
    metadata_path = os.path.join(stage_abs, MODEL_FILES["metadata"])
    metadata_disk = artifact_record(metadata_path, config["project_root"])
    metadata_ok = bool(
        metadata_disk["md5"] == md5_file(metadata_path)
        and int(metadata_disk["bytes"]) == os.path.getsize(metadata_path)
    )
    artifact_checks, artifacts_ok = _artifact_matches_disk(config, metadata)
    inventory = _stage04_inventory(config)
    train_records_match = _train_records_match(
        train_result, artifact_checks, metadata_disk
    )
    metadata_checks = _metadata_checks(config, metadata)
    metrics = {
        "metadata_artifact": metadata_disk,
        "metadata_self_consistent": metadata_ok,
        "model_artifacts": artifact_checks,
        "model_artifacts_match_metadata": artifacts_ok,
        "train_result_artifacts_match_disk": train_records_match,
        "stage04_inventory": inventory,
        "metadata_checks": metadata_checks,
        "artifact_files": [metadata_disk] + [
            artifact_checks[key]["disk_record"] for key in ("M4a", "M4b")
        ],
    }
    passed = bool(
        metadata_ok
        and artifacts_ok
        and train_records_match
        and inventory["no_persisted_matrices"]
        and all(metadata_checks.values())
        and pipeline["features"]["b8_names"] == list(B8_NAMES)
    )
    return {
        "name": "artifacts_and_metadata",
        "passed": passed,
        "metrics": metrics,
    }
