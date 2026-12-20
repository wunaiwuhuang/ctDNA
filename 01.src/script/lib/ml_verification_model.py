#!/usr/bin/env python3
# ============================================================================
# File     : ml_verification_model.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of load_trained_m4_callers interface,
#            scenario kappa binding, metadata reload and prediction equality
#            after reload/manual model loading.
# Inputs   : feature/ml config and loaded metadata.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_verification_model import check_model_loading_and_reload
# Notes    : Reload comparisons use fresh caller instances and direct pickle/
#            XGBoost JSON loads from persisted artifacts.
# ============================================================================

from __future__ import annotations

import os
import pickle

import numpy as np
from xgboost import XGBClassifier

from lib.callers import BaseMRDCaller, MLCaller
from lib.features import B8_NAMES
from lib.features_config import MODEL_FILES
from lib.ml_data import (
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
    simulate_complex_batch,
)
from lib.ml_models import load_model_metadata, load_trained_m4_callers
from lib.simulator import Simulator

RELOAD_TOLERANCE = 1e-12


def _manual_model_predictions(config, features):
    """Load persisted models directly and return manual positive probabilities."""
    stage_abs = config["stage04_abs"]
    m4a_path = os.path.join(stage_abs, MODEL_FILES["M4a"])
    m4b_path = os.path.join(stage_abs, MODEL_FILES["M4b"])
    with open(m4a_path, "rb") as handle:
        m4a_model = pickle.load(handle)
    m4b_model = XGBClassifier()
    m4b_model.load_model(m4b_path)
    return {
        "M4a": np.asarray(
            m4a_model.predict_proba(features)[:, 1], dtype=np.float64
        ),
        "M4b": np.asarray(
            m4b_model.predict_proba(features)[:, 1], dtype=np.float64
        ),
    }


def _verify_one_model(config, callers_a, callers_b, obs, model_id):
    """Verify one model's interface, reload and manual-load prediction equality."""
    caller = callers_a.get(model_id)
    ok = bool(
        caller is not None
        and isinstance(caller, MLCaller)
        and isinstance(caller, BaseMRDCaller)
        and caller.model_id == model_id
        and getattr(caller, "predictor_source", None) == "predict_proba"
    )
    if caller is None:
        return False, {"interface_ok": False}
    feature_fn = caller.feature_fn
    scores_a = caller.score(obs)
    scores_b = callers_b[model_id].score(obs)
    features = feature_fn(obs)
    manual = _manual_model_predictions(config, features)[model_id]
    reload_diff = float(np.max(np.abs(scores_a - scores_b)))
    manual_diff = float(np.max(np.abs(scores_a - manual)))
    finite = bool(
        np.all(np.isfinite(scores_a))
        and scores_a.shape == (obs["D"].shape[0],)
        and np.all((scores_a >= 0.0) & (scores_a <= 1.0))
    )
    passed = bool(
        ok and finite and reload_diff <= RELOAD_TOLERANCE
        and manual_diff <= RELOAD_TOLERANCE
    )
    metrics = {
        "interface_ok": ok,
        "model_id": caller.model_id,
        "predictor_source": getattr(caller, "predictor_source", None),
        "feature_names": list(getattr(feature_fn, "feature_names", [])),
        "feature_dim": int(getattr(feature_fn, "n_features", -1)),
        "feature_fn_kappa": getattr(feature_fn, "kappa", "missing"),
        "feature_fn_m3b_kappa": (
            getattr(feature_fn.callers.get("M3b"), "kappa", "missing")
            if hasattr(feature_fn, "callers")
            else "missing"
        ),
        "score_shape": list(scores_a.shape),
        "score_finite_and_probability": finite,
        "reload_max_abs_diff": reload_diff,
        "manual_model_max_abs_diff": manual_diff,
        "score_details_matches": bool(
            np.array_equal(caller.score_details(obs)["score"], scores_a)
        ),
    }
    return passed, metrics


def _clean_kappa_binding(config):
    """Check default kappa=None binds clean/Binomial M3b callers."""
    callers = load_trained_m4_callers(
        project_root=config["project_root"],
        pipeline=config["pipeline"],
        kappa=None,
        target_fpr=config["target_fpr"],
    )
    out = {}
    for model_id in ("M4a", "M4b"):
        fn = callers[model_id].feature_fn
        out[model_id] = {
            "kappa": getattr(fn, "kappa", "missing"),
            "m3b_kappa": getattr(fn.callers.get("M3b"), "kappa", "missing"),
        }
    return out


def _metadata_reload_ok(config, metadata):
    """Verify reloaded metadata matches B8 contract and config md5s."""
    recorded = metadata.get("config", {})
    contract = metadata.get("feature_contract", {})
    return bool(
        contract.get("b8_names") == list(B8_NAMES)
        and contract.get("feature_dim") == 8
        and recorded.get("paths_md5") == config["paths_md5"]
        and recorded.get("pipeline_md5") == config["pipeline_md5"]
        and recorded.get("priors_md5") == config["priors_md5"]
        and recorded.get("workflow_md5") == config["workflow_md5"]
    )


def check_model_loading_and_reload(config, metadata):
    """Verify load_trained_m4_callers interface, kappa binding and reloads."""
    pipeline = config["pipeline"]
    scenario = evaluation_ood_scenario(pipeline)
    complex_kappa = scenario["kappa"]
    target_fpr = config["target_fpr"]
    callers_a = load_trained_m4_callers(
        project_root=config["project_root"], pipeline=pipeline,
        kappa=complex_kappa, target_fpr=target_fpr,
    )
    callers_b = load_trained_m4_callers(
        project_root=config["project_root"], pipeline=pipeline,
        kappa=complex_kappa, target_fpr=target_fpr,
    )
    meta_reloaded = load_model_metadata(config["project_root"])
    seeds = derive_feature_ml_seeds(config["caller_params"]["seed"])
    simulator = Simulator(
        pipeline, config["priors"], seed=config["caller_params"]["seed"]
    )
    obs = simulate_complex_batch(
        simulator, pipeline, 64, seeds["verification_smoke"], tf=0.0
    )["obs"]
    model_checks = {}
    passed = True
    for model_id in ("M4a", "M4b"):
        ok, metrics = _verify_one_model(
            config, callers_a, callers_b, obs, model_id
        )
        passed = passed and ok
        model_checks[model_id] = metrics
    clean_binding = _clean_kappa_binding(config)
    meta_ok = _metadata_reload_ok(config, meta_reloaded)
    metrics = {
        "callers_returned_keys": sorted(callers_a.keys()),
        "models": model_checks,
        "clean_kappa_binding": clean_binding,
        "metadata_reloaded_ok": meta_ok,
        "metadata_loaded": True,
        "verification_obs_seed": int(seeds["verification_smoke"]),
        "verification_obs_shape": list(obs["D"].shape),
    }
    passed = bool(
        passed and meta_ok
        and sorted(callers_a.keys()) == ["M4a", "M4b"]
        and all(
            item.get("feature_names") == list(B8_NAMES)
            and item.get("feature_dim") == 8
            and item.get("feature_fn_kappa") == complex_kappa
            and item.get("feature_fn_m3b_kappa") == complex_kappa
            and item.get("score_details_matches")
            for item in model_checks.values()
        )
        and all(
            item.get("kappa") is None and item.get("m3b_kappa") is None
            for item in clean_binding.values()
        )
    )
    return {
        "name": "model_loading_and_reload_consistency",
        "passed": passed,
        "metrics": metrics,
    }
