#!/usr/bin/env python3
# ============================================================================
# File     : ml_training.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Train M4a (L2 logistic regression) and M4b (shallow strong-
#            regularization XGBoost) on B8 features from independent mild OOD
#            training cohorts, persist models and model_metadata.json.
# Inputs   : feature/ml config context, simulator, pipeline/ml hyperparameters.
# Outputs  : Fitted models, metadata dict, artifact md5/bytes or FeatureMLError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml import train_and_save_m4_models
# Notes    : No test/calibration cohort, no early stopping and no threshold
#            calibration participate in training; labels come only from
#            training simulator truth.tf; features come only from obs keys.
# ============================================================================

from __future__ import annotations

import os
import time
import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss, roc_auc_score
from xgboost import XGBClassifier

from lib.features import A12_NAMES, B8_NAMES, make_b8_feature_fn
from lib.features_common import FeatureMLError, build_feature_callers
from lib.features_config import MODEL_FILES
from lib.ml_data import derive_feature_ml_seeds, simulate_training_cohorts
from lib.ml_models import (
    artifact_record,
    environment_versions,
    save_m4a_model,
    save_m4b_model,
    write_model_metadata,
)
from lib.simulator import Simulator
from lib.simulator_common import iso_utc_now, to_builtin


def _check_targets(y, n_samples):
    """Validate binary targets contain both classes with expected length."""
    arr = np.asarray(y)
    if arr.ndim != 1 or arr.shape[0] != int(n_samples):
        raise FeatureMLError("training labels length mismatch")
    if not set(np.unique(arr).tolist()).issubset({0, 1}):
        raise FeatureMLError("training labels must be binary 0/1")
    if not np.any(arr == 0) or not np.any(arr == 1):
        raise FeatureMLError("training labels need both classes")
    return arr.astype(np.int64)


def _training_metrics(y, proba):
    """Compute finite training log-loss, accuracy, ROC AUC and class means."""
    if not np.all(np.isfinite(proba)):
        raise FeatureMLError("training probabilities contain non-finite values")
    clipped = np.clip(proba, 1e-15, 1.0 - 1e-15)
    return {
        "log_loss": float(log_loss(y, clipped)),
        "accuracy": float(accuracy_score(y, (proba >= 0.5).astype(np.int64))),
        "roc_auc": float(roc_auc_score(y, proba)),
        "mean_probability_negative": float(np.mean(proba[y == 0])),
        "mean_probability_positive": float(np.mean(proba[y == 1])),
        "probability_min": float(np.min(proba)),
        "probability_max": float(np.max(proba)),
    }


def fit_m4a_model(features, y, logreg_params, seed):
    """Fit L2 LogisticRegression (lbfgs) on B8 and return model + spec info."""
    x = np.asarray(features, dtype=np.float64)
    y_arr = _check_targets(y, x.shape[0])
    params = {
        "C": float(logreg_params["C"]),
        "max_iter": int(logreg_params["max_iter"]),
    }
    model = LogisticRegression(
        C=params["C"],
        max_iter=params["max_iter"],
        solver="lbfgs",
        random_state=int(seed),
    )
    start = time.perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        model.fit(x, y_arr)
    elapsed = time.perf_counter() - start
    if any(issubclass(item.category, ConvergenceWarning) for item in caught):
        raise FeatureMLError("M4a LogisticRegression did not converge")
    if list(model.classes_.tolist()) != [0, 1]:
        raise FeatureMLError("M4a classes must be [0, 1]")
    proba = model.predict_proba(x)[:, 1]
    coefficients = np.asarray(model.coef_, dtype=np.float64)
    intercept = float(model.intercept_[0])
    if coefficients.shape != (1, len(B8_NAMES)) or not np.all(np.isfinite(coefficients)):
        raise FeatureMLError("M4a coefficients invalid")
    if not np.isfinite(intercept):
        raise FeatureMLError("M4a intercept is not finite")
    if int(getattr(model, "n_features_in_", -1)) != len(B8_NAMES):
        raise FeatureMLError("M4a input dimension is not 8")
    info = {
        "class": "sklearn.linear_model.LogisticRegression",
        "params": params,
        "solver": "lbfgs",
        "penalty": "l2",
        "random_state": int(seed),
        "feature_names": list(B8_NAMES),
        "n_features_in": int(model.n_features_in_),
        "coefficients": coefficients[0].tolist(),
        "intercept": intercept,
        "n_iter": int(np.max(model.n_iter_)),
        "converged": True,
        "training_metrics": _training_metrics(y_arr, proba),
        "elapsed_fit_s": round(float(elapsed), 6),
    }
    return model, info


def _xgb_importance(model, kind):
    """Return per-B8-feature XGBoost booster importance scores for kind."""
    raw = model.get_booster().get_score(importance_type=kind)
    values = []
    for idx in range(len(B8_NAMES)):
        value = raw.get("f{}".format(idx), 0.0)
        values.append(float(value))
    arr = np.asarray(values, dtype=np.float64)
    if arr.shape != (len(B8_NAMES),) or not np.all(np.isfinite(arr)):
        raise FeatureMLError("M4b {} importance invalid".format(kind))
    if np.any(arr < 0.0):
        raise FeatureMLError("M4b {} importance must be nonnegative".format(kind))
    return arr.tolist()


def fit_m4b_model(features, y, xgb_params):
    """Fit shallow strong-regularization XGBClassifier on B8 (CPU, no ES)."""
    x = np.asarray(features, dtype=np.float64)
    y_arr = _check_targets(y, x.shape[0])
    params = dict(xgb_params)
    model_kwargs = {
        "n_estimators": int(params["n_estimators"]),
        "max_depth": int(params["max_depth"]),
        "learning_rate": float(params["learning_rate"]),
        "subsample": float(params["subsample"]),
        "colsample_bytree": float(params["colsample_bytree"]),
        "min_child_weight": float(params["min_child_weight"]),
        "reg_lambda": float(params["reg_lambda"]),
        "eval_metric": str(params["eval_metric"]),
        "random_state": int(params["random_state"]),
        "tree_method": "hist",
        "n_jobs": 1,
        "objective": "binary:logistic",
        "verbosity": 0,
    }
    model = XGBClassifier(**model_kwargs)
    start = time.perf_counter()
    model.fit(x, y_arr)
    elapsed = time.perf_counter() - start
    proba = model.predict_proba(x)[:, 1]
    importances = np.asarray(model.feature_importances_, dtype=np.float64)
    if importances.shape != (len(B8_NAMES),) or not np.all(np.isfinite(importances)):
        raise FeatureMLError("M4b feature_importances_ invalid")
    dim = getattr(model, "n_features_in_", None)
    if dim is None:
        dim = int(model.get_booster().num_features())
    if int(dim) != len(B8_NAMES):
        raise FeatureMLError("M4b input dimension is not 8")
    info = {
        "class": "xgboost.XGBClassifier",
        "params": {key: value for key, value in model_kwargs.items()},
        "feature_names": list(B8_NAMES),
        "n_features_in": int(dim),
        "feature_importances": importances.tolist(),
        "gain": _xgb_importance(model, "gain"),
        "weight": _xgb_importance(model, "weight"),
        "early_stopping_used": False,
        "cpu_deterministic_settings": {
            "tree_method": "hist",
            "n_jobs": 1,
            "objective": "binary:logistic",
        },
        "training_metrics": _training_metrics(y_arr, proba),
        "elapsed_fit_s": round(float(elapsed), 6),
    }
    return model, info


def _config_block(config):
    """Build metadata config block with input md5s."""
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


def _feature_contract_block(design):
    """Build metadata feature contract block (B8 primary, A12 sensitivity)."""
    return {
        "primary_set": "b8",
        "sensitivity_set": "a12",
        "b8_names": list(B8_NAMES),
        "a12_names": list(A12_NAMES),
        "feature_dim": len(B8_NAMES),
        "feature_input_keys": ["D", "n", "e_hat", "c", "keep"],
        "model_input_contract": (
            "fixed B8 (S,8) float64; raw locus matrices are never passed "
            "to linear/tree models"
        ),
        "training_feature_kappa": float(design["kappa"]),
        "training_m3b_kappa_effective": float(design["kappa"]),
        "kappa_semantics": (
            "None=clean/binomial M3b; positive float=Beta-Binomial; "
            "training uses pipeline overdispersion.mild; inference must "
            "pass scenario kappa (complex=4.0, mild=10.0, clean=None)"
        ),
        "a12_role": "sensitivity_only_not_used_in_training",
        "permutation_invariant": True,
    }


def _training_design_block(data_info, seeds):
    """Build metadata training design/OOD block from actual training info."""
    design = data_info["design"]
    return {
        "tracking_mode": design["tracking_mode"],
        "K": design["K"],
        "input_ng": design["input_ng"],
        "umi_mode": design["umi_mode"],
        "regime": design["regime"],
        "kappa": design["kappa"],
        "chip_sample_prevalence": design["chip_sample_prevalence"],
        "chip_max_clones_per_sample": design["chip_max_clones_per_sample"],
        "chip_vaf_range": design["chip_vaf_range"],
        "wbc_depth": design["wbc_depth"],
        "tf_null": design["tf_null"],
        "tf_positive_range": design["tf_positive_range"],
        "tf_positive_distribution": design["tf_positive_distribution"],
        "tf_positive_drawn": data_info["tf_positive_drawn"],
        "n_train": design["n_train"],
        "n_train_null": design["n_train_null"],
        "n_train_positive": design["n_train_positive"],
        "label_counts": data_info["label_counts"],
        "label_source": design["label_source"],
        "features_from_obs_only": True,
        "design_note": design["design_note"],
        "seed_derivation": (
            "project.seed + SEED_OFFSETS (4001..4011, 04.features_ml)"
        ),
        "seeds_used": {
            "training_null": int(seeds["training_null"]),
            "training_positive": int(seeds["training_positive"]),
            "training_tf_draw": int(seeds["training_tf_draw"]),
        },
        "observed_simulator_meta": {
            "null": data_info["training_meta_null"],
            "positive": data_info["training_meta_positive"],
        },
        "early_stopping_used": False,
        "threshold_calibration_used_in_training": False,
        "test_data_used_in_training": False,
    }


def build_model_metadata(config, data_info, seeds, feature_elapsed, m4a_info,
                         m4b_info, total_elapsed, artifacts):
    """Assemble strict-JSON model_metadata.json payload."""
    generated_at = iso_utc_now()
    design = data_info["design"]
    metadata = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "environment": environment_versions(),
        "config": _config_block(config),
        "feature_contract": _feature_contract_block(design),
        "training_design": _training_design_block(data_info, seeds),
        "seeds": {key: int(value) for key, value in seeds.items()},
        "model_specs": {"M4a": m4a_info, "M4b": m4b_info},
        "artifacts": {
            "M4a": artifacts["M4a"],
            "M4b": artifacts["M4b"],
            "metadata_file": MODEL_FILES["metadata"],
        },
        "training_metrics": {
            "n_train": design["n_train"],
            "n_train_null": design["n_train_null"],
            "n_train_positive": design["n_train_positive"],
            "feature_extraction_elapsed_s": round(float(feature_elapsed), 6),
            "m4a_fit_elapsed_s": m4a_info["elapsed_fit_s"],
            "m4b_fit_elapsed_s": m4b_info["elapsed_fit_s"],
            "total_training_elapsed_s": round(float(total_elapsed), 6),
        },
    }
    return to_builtin(metadata)


def _extract_training_features(config, design, obs):
    """Compute B8 training features with cached callers at mild kappa."""
    callers_cache = build_feature_callers(config["pipeline"], design["kappa"])
    feature_fn = make_b8_feature_fn(
        pipeline=config["pipeline"],
        kappa=design["kappa"],
        target_fpr=config["target_fpr"],
        callers=callers_cache,
    )
    start = time.perf_counter()
    features = feature_fn(obs)
    elapsed = time.perf_counter() - start
    expected_rows = design["n_train"]
    if features.shape != (expected_rows, len(B8_NAMES)):
        raise FeatureMLError(
            "training feature shape {} does not match ({},8)".format(
                features.shape, expected_rows
            )
        )
    if not np.all(np.isfinite(features)):
        raise FeatureMLError("training features contain non-finite values")
    return features, elapsed


def train_and_save_m4_models(config):
    """Train M4a/M4b on mild OOD training data, save artifacts + metadata.

    Returns a dict with ``metadata``, ``models`` (in-memory for reload
    comparison only), ``train_info``, ``artifacts`` and ``metadata_artifact``.
    """
    start_total = time.perf_counter()
    pipeline = config["pipeline"]
    caller_params = config["caller_params"]
    ml_params = config["ml_params"]
    seeds = derive_feature_ml_seeds(caller_params["seed"])
    simulator = Simulator(pipeline, config["priors"], seed=caller_params["seed"])
    obs, y, data_info = simulate_training_cohorts(simulator, pipeline, seeds)
    design = data_info["design"]
    features, feature_elapsed = _extract_training_features(
        config, design, obs
    )
    m4a_model, m4a_info = fit_m4a_model(
        features, y, ml_params["logreg"], seed=caller_params["seed"]
    )
    m4b_model, m4b_info = fit_m4b_model(features, y, ml_params["xgb"])
    stage04_abs = config["stage04_abs"]
    temp_abs = config["temp_abs"]
    m4a_path = os.path.join(stage04_abs, MODEL_FILES["M4a"])
    m4b_path = os.path.join(stage04_abs, MODEL_FILES["M4b"])
    save_m4a_model(m4a_model, m4a_path, temp_abs)
    save_m4b_model(m4b_model, m4b_path, temp_abs)
    artifacts = {
        "M4a": artifact_record(m4a_path, config["project_root"]),
        "M4b": artifact_record(m4b_path, config["project_root"]),
    }
    total_elapsed = time.perf_counter() - start_total
    metadata = build_model_metadata(
        config, data_info, seeds, feature_elapsed, m4a_info, m4b_info,
        total_elapsed, artifacts,
    )
    metadata_path = os.path.join(stage04_abs, MODEL_FILES["metadata"])
    write_model_metadata(metadata, metadata_path, temp_abs)
    metadata_artifact = artifact_record(metadata_path, config["project_root"])
    return {
        "metadata": metadata,
        "models": {"M4a": m4a_model, "M4b": m4b_model},
        "train_info": {
            "design": design,
            "label_counts": data_info["label_counts"],
            "tf_positive_drawn": data_info["tf_positive_drawn"],
            "feature_extraction_elapsed_s": round(float(feature_elapsed), 6),
            "total_training_elapsed_s": round(float(total_elapsed), 6),
        },
        "artifacts": artifacts,
        "metadata_artifact": metadata_artifact,
    }
