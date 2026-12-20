#!/usr/bin/env python3
# ============================================================================
# File     : ml_models.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Persist/load M4a logistic-regression and M4b XGBoost models plus
#            metadata, and expose load_trained_m4_callers/load_model_metadata
#            as stable APIs for 05-08 downstream reuse.
# Inputs   : feature/ml config context (project root, paths, pipeline) and
#            fitted sklearn/xgboost models.
# Outputs  : MLCaller instances {"M4a","M4b"}, validated metadata and saved
#            artifacts (m4a_logreg.pkl, m4b_xgb.json, model_metadata.json).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml import load_trained_m4_callers, load_model_metadata
# Notes    : Model files are small; no raw locus matrices are persisted.
#            load_trained_m4_callers binds B8 feature_fn with the caller's
#            scenario kappa (None=clean/binomial; complex=4.0; mild=10.0).
# ============================================================================

from __future__ import annotations

import os
import pickle
import platform
import tempfile

from lib.callers import MLCaller
from lib.features import B8_NAMES, make_b8_feature_fn
from lib.features_common import FeatureMLError, resolve_feature_kappa
from lib.features_config import MODEL_FILES, load_feature_ml_config
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    load_json_strict,
    md5_file,
)

REQUIRED_METADATA_KEYS = (
    "schema_version",
    "generated_at",
    "run_date",
    "environment",
    "config",
    "feature_contract",
    "training_design",
    "seeds",
    "model_specs",
    "artifacts",
    "training_metrics",
)


def environment_versions():
    """Return Python and key scientific library versions for records."""
    import numpy as np
    import scipy
    import sklearn
    import xgboost
    import yaml

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _atomic_writer(target_path, temp_dir, writer, suffix=".part"):
    """Atomically write a binary/text file via a temp file in temp_dir."""
    if not os.path.isdir(temp_dir):
        raise FeatureMLError("temp directory not found: {}".format(temp_dir))
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".features_ml_tmp_", suffix=suffix, dir=temp_dir
        )
        os.close(fd)
        writer(tmp_path)
        os.replace(tmp_path, target_path)
        tmp_path = None
    except FeatureMLError:
        raise
    except Exception as exc:
        raise FeatureMLError(
            "failed to atomically write {}: {}".format(target_path, exc)
        ) from exc
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def save_m4a_model(model, target_path, temp_dir):
    """Persist fitted M4a LogisticRegression with pickle via atomic replace."""
    def _writer(tmp_path):
        with open(tmp_path, "wb") as handle:
            pickle.dump(model, handle, protocol=pickle.HIGHEST_PROTOCOL)

    _atomic_writer(target_path, temp_dir, _writer)


def save_m4b_model(model, target_path, temp_dir):
    """Persist fitted M4b XGBClassifier in native JSON format atomically.

    The temp file must end with ``.json`` so XGBoost selects JSON (not UBJSON).
    """
    _atomic_writer(
        target_path, temp_dir, lambda tmp_path: model.save_model(tmp_path),
        suffix=".json",
    )


def write_model_metadata(metadata, target_path, temp_dir):
    """Atomically write strict JSON model_metadata.json."""
    try:
        atomic_write_json(target_path, metadata, temp_dir)
    except SimulatorError as exc:
        raise FeatureMLError("failed to write model metadata: {}".format(exc)) from exc


def _file_digest(path):
    """Return (md5, bytes) for an existing file or raise FeatureMLError."""
    if not os.path.isfile(path):
        raise FeatureMLError("artifact file not found: {}".format(path))
    try:
        return md5_file(path), os.path.getsize(path)
    except SimulatorError as exc:
        raise FeatureMLError(str(exc)) from exc


def artifact_record(path, project_root):
    """Build a JSON-safe artifact record with project-relative path/md5/bytes."""
    md5, size = _file_digest(path)
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(project_root))
    return {
        "file": os.path.basename(path),
        "rel_path": rel.replace(os.sep, "/"),
        "md5": md5,
        "bytes": int(size),
    }


def _validate_metadata_schema(metadata):
    """Validate metadata top-level schema and B8 feature contract."""
    if not isinstance(metadata, dict):
        raise FeatureMLError("model metadata must be a JSON object")
    missing = [key for key in REQUIRED_METADATA_KEYS if key not in metadata]
    if missing:
        raise FeatureMLError(
            "model metadata missing keys: {}".format(", ".join(missing))
        )
    if metadata.get("schema_version") != "1.0":
        raise FeatureMLError("unsupported model metadata schema_version")
    contract = metadata.get("feature_contract")
    if not isinstance(contract, dict):
        raise FeatureMLError("model metadata feature_contract must be mapping")
    if list(contract.get("b8_names", [])) != list(B8_NAMES):
        raise FeatureMLError("model metadata b8_names mismatch")
    if int(contract.get("feature_dim", -1)) != len(B8_NAMES):
        raise FeatureMLError("model metadata feature_dim must be 8")
    return metadata


def _verify_metadata_artifacts(config, metadata):
    """Verify recorded model files exist with matching names, md5 and bytes."""
    artifacts = metadata.get("artifacts")
    if not isinstance(artifacts, dict):
        raise FeatureMLError("model metadata artifacts must be a mapping")
    for model_id in ("M4a", "M4b"):
        record = artifacts.get(model_id)
        if not isinstance(record, dict):
            raise FeatureMLError("model metadata missing artifact {}".format(model_id))
        expected_name = MODEL_FILES[model_id]
        if record.get("file") != expected_name:
            raise FeatureMLError(
                "artifact {} file name mismatch: {}".format(
                    model_id, record.get("file")
                )
            )
        path = os.path.join(config["stage04_abs"], expected_name)
        md5, size = _file_digest(path)
        if record.get("md5") != md5 or int(record.get("bytes", -1)) != int(size):
            raise FeatureMLError(
                "artifact {} md5/bytes mismatch vs metadata".format(model_id)
            )


def _check_config_md5(config, metadata):
    """Verify metadata config md5s match the current loaded config."""
    recorded = metadata.get("config")
    if not isinstance(recorded, dict):
        raise FeatureMLError("model metadata config must be a mapping")
    expected = {
        "paths_md5": config["paths_md5"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_md5": config["priors_md5"],
        "workflow_md5": config["workflow_md5"],
    }
    for key, value in expected.items():
        if recorded.get(key) != value:
            raise FeatureMLError(
                "model metadata config {} does not match current config".format(key)
            )


def _load_metadata_from_config(config):
    """Load, strictly parse and validate model_metadata.json for config."""
    path = os.path.join(config["stage04_abs"], MODEL_FILES["metadata"])
    try:
        metadata = load_json_strict(path, "model_metadata.json")
    except SimulatorError as exc:
        raise FeatureMLError(str(exc)) from exc
    _validate_metadata_schema(metadata)
    _check_config_md5(config, metadata)
    _verify_metadata_artifacts(config, metadata)
    return metadata


def _load_fitted_models(config):
    """Load fitted M4a pickle and M4b native JSON model from stage04 dir."""
    m4a_path = os.path.join(config["stage04_abs"], MODEL_FILES["M4a"])
    try:
        with open(m4a_path, "rb") as handle:
            m4a_model = pickle.load(handle)
    except Exception as exc:
        raise FeatureMLError("failed to load M4a model: {}".format(exc)) from exc
    if not callable(getattr(m4a_model, "predict_proba", None)):
        raise FeatureMLError("loaded M4a model lacks predict_proba")
    dim_a = getattr(m4a_model, "n_features_in_", None)
    if dim_a is not None and int(dim_a) != len(B8_NAMES):
        raise FeatureMLError("loaded M4a model input dimension is not 8")
    from xgboost import XGBClassifier

    m4b_path = os.path.join(config["stage04_abs"], MODEL_FILES["M4b"])
    try:
        m4b_model = XGBClassifier()
        m4b_model.load_model(m4b_path)
    except Exception as exc:
        raise FeatureMLError("failed to load M4b model: {}".format(exc)) from exc
    if not callable(getattr(m4b_model, "predict_proba", None)):
        raise FeatureMLError("loaded M4b model lacks predict_proba")
    dim_b = getattr(m4b_model, "n_features_in_", None)
    if dim_b is not None and int(dim_b) != len(B8_NAMES):
        raise FeatureMLError("loaded M4b model input dimension is not 8")
    return {"M4a": m4a_model, "M4b": m4b_model}


def load_model_metadata(project_root=None):
    """Load and validate persisted 04 model_metadata.json.

    Verifies B8 contract, config md5s and model artifact md5/bytes; raises
    FeatureMLError when metadata is missing, corrupt or inconsistent.
    """
    config = load_feature_ml_config(project_root)
    return _load_metadata_from_config(config)


def load_trained_m4_callers(project_root=None, pipeline=None, kappa=None,
                            target_fpr=None):
    """Load saved M4a/M4b models as MLCaller objects with B8 feature_fn.

    Returns ``{"M4a": MLCaller, "M4b": MLCaller}`` with model_id M4a/M4b and
    positive-class probability scores. ``kappa`` belongs to the inference
    scenario B8 feature function: None=clean/binomial, 4.0=complex, 10.0=mild
    (training kappa is stored in metadata as mild=10.0). ``pipeline`` defaults
    to current project pipeline; ``target_fpr`` defaults to pipeline global.
    """
    config = load_feature_ml_config(project_root)
    metadata = _load_metadata_from_config(config)
    models = _load_fitted_models(config)
    effective_pipeline = pipeline if pipeline is not None else config["pipeline"]
    resolved_kappa = resolve_feature_kappa(kappa)
    feature_fn = make_b8_feature_fn(
        pipeline=effective_pipeline,
        kappa=resolved_kappa,
        target_fpr=target_fpr,
    )
    if list(feature_fn.feature_names) != list(B8_NAMES):
        raise FeatureMLError("feature_fn feature names do not match B8_NAMES")
    callers = {
        "M4a": MLCaller(feature_fn=feature_fn, model=models["M4a"], model_id="M4a"),
        "M4b": MLCaller(feature_fn=feature_fn, model=models["M4b"], model_id="M4b"),
    }
    if metadata.get("model_specs", {}).get("M4b", {}).get("feature_names") != list(
        B8_NAMES
    ):
        raise FeatureMLError("M4b metadata feature_names do not match B8_NAMES")
    return callers
