#!/usr/bin/env python3
# ============================================================================
# File     : ml_verification_smoke.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent n=128 complex smoke verifying B8/A12 feature names,
#            shapes, finiteness, locus permutation invariance, M4a/M4b score
#            permutation diffs <1e-12 and observation-layer isolation.
# Inputs   : feature/ml config, persisted metadata and public APIs.
# Outputs  : Verification check record with JSON-safe metrics.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_verification_smoke import check_independent_features_permutation_and_isolation
# Notes    : Uses reserved verification_smoke seed disjoint from training,
#            calibration, test, sanity and permutation seeds.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.features import B8_NAMES, make_a12_feature_fn
from lib.ml_data import (
    derive_feature_ml_seeds,
    evaluation_ood_scenario,
    simulate_complex_batch,
)
from lib.ml_models import load_trained_m4_callers
from lib.simulator import Simulator

SMOKE_N = 128
SMOKE_TF = 200e-6


def _base_scores(callers, obs):
    """Score obs with both M4a and M4b callers."""
    return {
        model_id: callers[model_id].score(obs)
        for model_id in ("M4a", "M4b")
    }


def _max_diff(first, second):
    """Return max abs diff as Python float."""
    return float(np.max(np.abs(np.asarray(first) - np.asarray(second))))


def _feature_permutation_metrics(config, obs, callers, seed):
    """Compute base features/scores and two locus permutation diffs."""
    pipeline = config["pipeline"]
    scenario = evaluation_ood_scenario(pipeline)
    b8_fn = callers["M4a"].feature_fn
    a12_fn = make_a12_feature_fn(
        pipeline=pipeline,
        kappa=scenario["kappa"],
        target_fpr=config["target_fpr"],
    )
    b8 = b8_fn(obs)
    a12 = a12_fn(obs)
    base_scores = _base_scores(callers, obs)
    rng = np.random.default_rng(seed)
    per_perm = []
    overall = {"b8": 0.0, "a12": 0.0, "M4a": 0.0, "M4b": 0.0}
    for index in range(2):
        perm = rng.permutation(obs["D"].shape[1])
        perm_obs = {
            key: obs[key][:, perm]
            for key in ("D", "n", "e_hat", "c", "keep")
        }
        b8_p = b8_fn(perm_obs)
        a12_p = a12_fn(perm_obs)
        scores_p = _base_scores(callers, perm_obs)
        diffs = {
            "b8": _max_diff(b8, b8_p),
            "a12": _max_diff(a12, a12_p),
            "M4a": _max_diff(base_scores["M4a"], scores_p["M4a"]),
            "M4b": _max_diff(base_scores["M4b"], scores_p["M4b"]),
        }
        for key, value in diffs.items():
            overall[key] = max(overall[key], float(value))
        per_perm.append(
            {
                "permutation_index": index,
                "permutation": [int(x) for x in perm.tolist()],
                "max_abs_diff": diffs,
            }
        )
    return b8, a12, base_scores, per_perm, overall


def _isolation_metrics(config, obs, callers, b8, a12, seed):
    """Append truth-like keys to obs and check features/scores unchanged."""
    pipeline = config["pipeline"]
    scenario = evaluation_ood_scenario(pipeline)
    rng = np.random.default_rng(seed)
    for _ in range(2):
        rng.permutation(obs["D"].shape[1])
    extra_obs = {
        key: np.array(obs[key], copy=True)
        for key in ("D", "n", "e_hat", "c", "keep")
    }
    shape = obs["D"].shape
    extra_obs["e_true"] = rng.uniform(1e-4, 1e-2, size=shape)
    extra_obs["M_tumor"] = rng.integers(0, 5, size=shape, dtype=np.int64)
    extra_obs["f_tumor"] = rng.uniform(0.0, 0.001, size=shape)
    extra_obs["truth_shadow"] = np.full(shape, 999, dtype=np.int64)
    extra_obs["physical_zero"] = np.zeros(shape[0], dtype=bool)
    b8_fn = callers["M4a"].feature_fn
    a12_fn = make_a12_feature_fn(
        pipeline=pipeline,
        kappa=scenario["kappa"],
        target_fpr=config["target_fpr"],
    )
    b8_extra = b8_fn(extra_obs)
    a12_extra = a12_fn(extra_obs)
    base_scores = _base_scores(callers, obs)
    scores_extra = _base_scores(callers, extra_obs)
    metrics = {
        "added_truth_like_keys": [
            "e_true", "M_tumor", "f_tumor", "truth_shadow", "physical_zero"
        ],
        "b8_max_abs_diff": _max_diff(b8, b8_extra),
        "a12_max_abs_diff": _max_diff(a12, a12_extra),
        "M4a_max_abs_diff": _max_diff(
            base_scores["M4a"], scores_extra["M4a"]
        ),
        "M4b_max_abs_diff": _max_diff(
            base_scores["M4b"], scores_extra["M4b"]
        ),
        "obs_keys_exact_five": sorted(obs.keys())
        == ["D", "c", "e_hat", "keep", "n"],
    }
    passed = bool(
        metrics["b8_max_abs_diff"] == 0.0
        and metrics["a12_max_abs_diff"] == 0.0
        and metrics["M4a_max_abs_diff"] == 0.0
        and metrics["M4b_max_abs_diff"] == 0.0
        and metrics["obs_keys_exact_five"]
    )
    return metrics, passed


def _scenario_ok(meta, scenario, seed):
    """Check smoke batch meta matches expected complex scenario and seed."""
    return bool(
        meta.get("seed") == int(seed)
        and meta.get("regime") == "complex"
        and meta.get("overdispersion_kappa") == float(scenario["kappa"])
        and meta.get("wbc_depth") == int(scenario["wbc_depth"])
        and meta.get("chip_sample_prevalence")
        == float(scenario["chip_sample_prevalence"])
        and meta.get("K") == int(scenario["K"])
    )


def check_independent_features_permutation_and_isolation(config, metadata):
    """Run independent n=128 feature/permutation/isolation verification."""
    pipeline = config["pipeline"]
    seeds = derive_feature_ml_seeds(config["caller_params"]["seed"])
    seed = seeds["verification_smoke"]
    scenario = evaluation_ood_scenario(pipeline)
    simulator = Simulator(
        pipeline, config["priors"], seed=config["caller_params"]["seed"]
    )
    batch = simulate_complex_batch(
        simulator, pipeline, SMOKE_N, seed, tf=SMOKE_TF
    )
    obs = batch["obs"]
    meta = batch["meta_summary"]
    callers = load_trained_m4_callers(
        project_root=config["project_root"],
        pipeline=pipeline,
        kappa=scenario["kappa"],
        target_fpr=config["target_fpr"],
    )
    b8, a12, _, per_perm, overall = _feature_permutation_metrics(
        config, obs, callers, seed
    )
    feature_fn = callers["M4a"].feature_fn
    names_ok = bool(
        list(getattr(feature_fn, "feature_names", [])) == list(B8_NAMES)
        and list(pipeline["features"]["b8_names"]) == list(B8_NAMES)
    )
    isolation, isolation_passed = _isolation_metrics(
        config, obs, callers, b8, a12, seed
    )
    scenario_ok = _scenario_ok(meta, scenario, seed)
    metrics = {
        "seed": int(seed),
        "sample_count": SMOKE_N,
        "K": int(obs["D"].shape[1]),
        "tf": float(SMOKE_TF),
        "scenario_meta": meta,
        "scenario_checks": scenario_ok,
        "feature_names": list(getattr(feature_fn, "feature_names", [])),
        "names_match_pipeline_b8": names_ok,
        "b8_shape": list(b8.shape),
        "a12_shape": list(a12.shape),
        "b8_finite": bool(np.all(np.isfinite(b8))),
        "a12_finite": bool(np.all(np.isfinite(a12))),
        "permutation_count": 2,
        "per_permutation": per_perm,
        "max_abs_diff": overall,
        "permutation_passed": bool(
            overall["M4a"] < 1e-12 and overall["M4b"] < 1e-12
            and overall["b8"] < 1e-12 and overall["a12"] < 1e-12
        ),
        "observation_isolation": isolation,
        "observation_isolation_passed": isolation_passed,
        "metadata_feature_dim": metadata.get("feature_contract", {}).get(
            "feature_dim"
        ),
        "model_input_dims": {
            model_id: metadata.get("model_specs", {}).get(model_id, {}).get(
                "n_features_in"
            )
            for model_id in ("M4a", "M4b")
        },
    }
    passed = bool(
        scenario_ok
        and names_ok
        and b8.shape == (SMOKE_N, 8)
        and a12.shape == (SMOKE_N, 12)
        and metrics["b8_finite"]
        and metrics["a12_finite"]
        and metrics["permutation_passed"]
        and isolation_passed
        and metrics["model_input_dims"] == {"M4a": 8, "M4b": 8}
    )
    return {
        "name": "independent_features_permutation_and_isolation",
        "passed": passed,
        "metrics": metrics,
    }
