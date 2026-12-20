#!/usr/bin/env python3
# ============================================================================
# File     : ml_validation_permutation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 04 validation check: locus permutation invariance of B8/A12 and
#            M4a/M4b scores (<1e-12), plus fixed B8-only model input checks.
# Inputs   : feature/ml config, simulator, saved callers, metadata, models.
# Outputs  : Check record for features_ml_validation.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_validation_permutation import check_permutation_invariance
# Notes    : Permutations synchronise all five obs arrays; models must only
#            ever consume the 8-column B8 matrix, never raw locus columns.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.features import B8_NAMES, make_a12_feature_fn
from lib.features_common import FeatureMLError
from lib.ml_data import evaluation_ood_scenario, simulate_complex_batch

PERMUTATION_TOLERANCE = 1e-12
PERMUTATION_TF = 200e-6


def _permute_obs(obs, perm):
    """Return a new five-key obs with columns consistently permuted."""
    return {
        key: obs[key][:, perm]
        for key in ("D", "n", "e_hat", "c", "keep")
    }


def _max_abs_diff(first, second):
    """Return max absolute difference as Python float."""
    return float(np.max(np.abs(np.asarray(first) - np.asarray(second))))


def _model_dims(models):
    """Return input dimensions reported by fitted M4a/M4b models."""
    dims = {}
    for model_id in ("M4a", "M4b"):
        model = models[model_id]
        dim = getattr(model, "n_features_in_", None)
        if dim is None and hasattr(model, "get_booster"):
            dim = model.get_booster().num_features()
        dims[model_id] = None if dim is None else int(dim)
    return dims


def _wrong_dim_rejected(models):
    """Check both models reject a 16-column raw-locus-shaped input matrix."""
    rejected = {}
    dummy = np.zeros((4, 16), dtype=np.float64)
    for model_id in ("M4a", "M4b"):
        try:
            models[model_id].predict_proba(dummy)
            rejected[model_id] = False
        except Exception:
            rejected[model_id] = True
    return rejected


def _base_scores(callers, obs):
    """Score base obs with both M4a and M4b callers."""
    return {
        model_id: callers[model_id].score(obs)
        for model_id in ("M4a", "M4b")
    }


def _run_permutations(obs, feature_fn, a12_fn, callers_complex, seed):
    """Compute base/permuted features and scores and collect max diffs."""
    base_b8 = feature_fn(obs)
    base_a12 = a12_fn(obs)
    base_scores = _base_scores(callers_complex, obs)
    rng = np.random.default_rng(seed)
    per_perm = []
    overall = {"b8": 0.0, "a12": 0.0, "M4a": 0.0, "M4b": 0.0}
    for index in range(3):
        perm = rng.permutation(obs["D"].shape[1])
        perm_obs = _permute_obs(obs, perm)
        b8_p = feature_fn(perm_obs)
        a12_p = a12_fn(perm_obs)
        scores_p = _base_scores(callers_complex, perm_obs)
        diffs = {
            "b8": _max_abs_diff(base_b8, b8_p),
            "a12": _max_abs_diff(base_a12, a12_p),
            "M4a": _max_abs_diff(base_scores["M4a"], scores_p["M4a"]),
            "M4b": _max_abs_diff(base_scores["M4b"], scores_p["M4b"]),
        }
        for key, value in diffs.items():
            overall[key] = max(overall[key], float(value))
        per_perm.append({
            "permutation_index": index,
            "permutation": [int(x) for x in perm.tolist()],
            "max_abs_diff": diffs,
        })
    return base_b8, base_a12, base_scores, per_perm, overall


def _input_contract_checks(obs, base_b8, base_scores, feature_fn,
                           metadata, trained_models):
    """Check fixed 8-column B8 model inputs and rejection of raw loci."""
    dims = _model_dims(trained_models)
    rejected = _wrong_dim_rejected(trained_models)
    contract = metadata.get("feature_contract", {})
    feature_names = list(getattr(feature_fn, "feature_names", []))
    direct_diffs = {}
    for model_id in ("M4a", "M4b"):
        direct = trained_models[model_id].predict_proba(base_b8)[:, 1]
        direct_diffs[model_id] = _max_abs_diff(base_scores[model_id], direct)
    return {
        "feature_fn_output_shape": list(base_b8.shape),
        "feature_fn_feature_names": feature_names,
        "feature_fn_names_match_b8": feature_names == list(B8_NAMES),
        "metadata_feature_dim": contract.get("feature_dim"),
        "model_input_dims": dims,
        "model_inputs_fixed_to_8": bool(
            dims.get("M4a") == 8 and dims.get("M4b") == 8
        ),
        "raw_locus_count": int(obs["D"].shape[1]),
        "raw_16_column_input_rejected": rejected,
        "raw_locus_matrix_not_fed_to_model": bool(
            base_b8.shape[1] == 8
            and all(rejected.values())
            and dims.get("M4a") == 8
            and dims.get("M4b") == 8
            and feature_names == list(B8_NAMES)
        ),
        "direct_model_on_b8_equals_caller_score": direct_diffs,
    }


def check_permutation_invariance(config, simulator, callers_complex, metadata,
                                 trained_models, seeds):
    """Run permutation-invariance and B8-only input checks."""
    if not isinstance(trained_models, dict):
        raise FeatureMLError("trained_models missing for permutation check")
    pipeline = config["pipeline"]
    scenario = evaluation_ood_scenario(pipeline)
    sample = simulate_complex_batch(
        simulator, pipeline, 256, seeds["permutation_test"],
        tf=PERMUTATION_TF,
    )
    obs = sample["obs"]
    feature_fn = callers_complex["M4a"].feature_fn
    a12_fn = make_a12_feature_fn(
        pipeline=pipeline,
        kappa=scenario["kappa"],
        target_fpr=config["target_fpr"],
    )
    base_b8, base_a12, base_scores, per_perm, overall = _run_permutations(
        obs, feature_fn, a12_fn, callers_complex, seeds["permutation_test"]
    )
    input_checks = _input_contract_checks(
        obs, base_b8, base_scores, feature_fn, metadata, trained_models
    )
    metrics = {
        "seed": int(seeds["permutation_test"]),
        "sample_count": int(obs["D"].shape[0]),
        "K": int(obs["D"].shape[1]),
        "tf": float(PERMUTATION_TF),
        "scenario": sample["meta_summary"],
        "permutation_count": 3,
        "tolerance": PERMUTATION_TOLERANCE,
        "per_permutation": per_perm,
        "max_abs_diff": overall,
        "input_contract_checks": input_checks,
    }
    passed = bool(
        base_b8.shape == (256, 8)
        and base_a12.shape == (256, 12)
        and np.all(np.isfinite(base_b8))
        and np.all(np.isfinite(base_a12))
        and all(np.all(np.isfinite(v)) for v in base_scores.values())
        and overall["M4a"] < PERMUTATION_TOLERANCE
        and overall["M4b"] < PERMUTATION_TOLERANCE
        and overall["b8"] < PERMUTATION_TOLERANCE
        and overall["a12"] < PERMUTATION_TOLERANCE
        and input_checks["raw_locus_matrix_not_fed_to_model"]
        and all(
            value <= PERMUTATION_TOLERANCE
            for value in input_checks[
                "direct_model_on_b8_equals_caller_score"
            ].values()
        )
    )
    return {"name": "permutation_invariance", "passed": passed, "metrics": metrics}
