#!/usr/bin/env python3
# ============================================================================
# File     : simulator_verify_smoke.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent small-scale (n=200, K=8) smoke verification of the
#            simulator library: contact contract, identities, isolation,
#            byte reproducibility, weighted fixed-panel selection and invalid
#            input rejection.
# Inputs   : loaded simulator config dict (pipeline/priors/project_root).
# Outputs  : metrics dict with pass flag consumed by 02.verify_simulator.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_verify_smoke import run_independent_smoke
# Notes    : This module does not import simulator_validation* modules.
# ============================================================================

from __future__ import annotations

import hashlib

import numpy as np

from lib.simulator import (
    OBS_FIELD_NAMES,
    TRUTH_REQUIRED_FIELDS,
    SimulatorError,
    load_simulator,
)


def _sha256_array(arr):
    """Return sha256 hex digest over contiguous array bytes."""
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def _identity_metrics(obs, truth):
    """Compute exact layer identities and analytical formulas for one result."""
    diff_n = obs["n"].astype(np.int64) - (
        truth["M_prime_tumor"] + truth["m_chip_res"] + truth["m_err"]
    )
    diff_d = obs["D"].astype(np.int64) - (
        truth["M_prime_tumor"] + truth["M_prime_chip"] + truth["M_prime_wt"]
    )
    diff_pool = truth["N_pool"].astype(np.int64) - (
        truth["M_tumor"] + truth["M_chip"] + truth["M_wt"]
    )
    keep = obs["keep"]
    kept_sum = (truth["M_prime_tumor"] * keep.astype(np.int64)).sum(axis=1)
    zero_expected = (truth["tf"] > 0.0) & (kept_sum == 0)
    theoretical = np.exp(-(obs["D"].astype(np.float64) * truth["f_tumor"] * keep).sum(axis=1))
    max_theory = float(np.max(np.abs(theoretical - truth["theoretical_zero_prob"])))
    return {
        "n_max_abs_err": int(np.max(np.abs(diff_n))),
        "D_max_abs_err": int(np.max(np.abs(diff_d))),
        "N_pool_max_abs_err": int(np.max(np.abs(diff_pool))),
        "physical_zero_definition_ok": bool(np.array_equal(zero_expected, truth["physical_zero"])),
        "chip_present_definition_ok": bool(
            np.array_equal(truth["chip_locus"].any(axis=1), truth["chip_present"])
        ),
        "theoretical_zero_prob_max_abs_err": max_theory,
        "passed": bool(
            np.all(diff_n == 0) and np.all(diff_d == 0) and np.all(diff_pool == 0)
            and np.array_equal(zero_expected, truth["physical_zero"])
            and np.array_equal(truth["chip_locus"].any(axis=1), truth["chip_present"])
            and max_theory <= 1e-12
        ),
    }


def _contract_metrics(res, n_samples, K):
    """Check obs/truth field contract, isolation, shapes, dtypes and sanity."""
    obs, truth = res["obs"], res["truth"]
    obs_keys = sorted(obs.keys())
    truth_keys = sorted(truth.keys())
    missing_truth = [key for key in TRUTH_REQUIRED_FIELDS if key not in truth]
    overlap = sorted(set(obs_keys) & set(truth_keys))
    obs_shapes_ok = all(
        obs[key].shape == (n_samples, K) for key in OBS_FIELD_NAMES
    )
    shapes_ok = bool(
        obs_shapes_ok
        and truth["physical_zero"].shape == (n_samples,)
        and truth["physical_zero_pre_filter"].shape == (n_samples,)
        and truth["chip_present"].shape == (n_samples,)
        and truth["M_tumor_total"].shape == (n_samples,)
        and truth["M_prime_tumor_kept_total"].shape == (n_samples,)
        and truth["theoretical_zero_prob"].shape == (n_samples,)
        and truth["theoretical_zero_prob_pre_filter"].shape == (n_samples,)
        and truth["tf"].shape == (n_samples,)
        and truth["chip_locus"].shape == (n_samples, K)
    )
    dtypes_ok = bool(
        obs["D"].dtype == np.int64 and obs["n"].dtype == np.int64
        and obs["e_hat"].dtype == np.float64 and obs["c"].dtype == np.float64
        and obs["keep"].dtype == np.bool_
        and truth["physical_zero"].dtype == np.bool_
        and truth["chip_present"].dtype == np.bool_
        and truth["chip_locus"].dtype == np.bool_
        and truth["M_tumor"].dtype == np.int64
        and truth["theoretical_zero_prob"].dtype == np.float64
    )
    nonfinite = 0
    negative = 0
    for container in (obs, truth):
        for arr in container.values():
            if arr.dtype.kind == "b":
                continue
            if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
                nonfinite += int(arr.size - np.count_nonzero(np.isfinite(arr)))
            if arr.dtype.kind in ("i", "u", "f"):
                negative += int(np.count_nonzero(arr < 0))
    conditions = {
        "obs_keys_exact": set(obs_keys) == set(OBS_FIELD_NAMES) and len(obs_keys) == 5,
        "truth_required_fields_present": len(missing_truth) == 0,
        "obs_truth_separation": len(overlap) == 0,
        "shapes_ok": shapes_ok,
        "dtypes_ok": dtypes_ok,
        "no_nonfinite": nonfinite == 0,
        "no_negative": negative == 0,
    }
    identities = _identity_metrics(obs, truth)
    passed = bool(all(conditions.values()) and identities["passed"])
    return {
        "obs_keys": obs_keys,
        "truth_keys_count": len(truth_keys),
        "missing_truth_fields": missing_truth,
        "obs_truth_overlap": overlap,
        "conditions": {key: bool(val) for key, val in conditions.items()},
        "nonfinite_count": nonfinite,
        "negative_count": negative,
        "identities": identities,
        "passed": passed,
    }


def _repro_core_smoke(sim, pipeline, seed, n_samples, K):
    """Run core smoke and same/different-seed reproducibility checks."""
    tf = float(pipeline["experiments"]["exp3"]["primary_tf"])
    umi_mode = pipeline["experiments"]["exp1"]["core"]["umi_mode"]
    kwargs = {
        "n_samples": n_samples, "K": K, "tf": tf,
        "input_ng": sim.default_input_ng, "umi_mode": umi_mode,
        "tracking_mode": "tumor_informed", "regime": "clean",
    }
    run1 = sim.simulate(seed=seed, **kwargs)
    run2 = sim.simulate(seed=seed, **kwargs)
    run3 = sim.simulate(seed=seed + 1, **kwargs)
    arrays_equal = {}
    hashes_equal = {}
    for layer in ("obs", "truth"):
        for key in sorted(run1[layer].keys()):
            label = "{}.{}".format(layer, key)
            arrays_equal[label] = bool(
                np.array_equal(run1[layer][key], run2[layer][key])
            )
            hashes_equal[label] = bool(
                _sha256_array(run1[layer][key]) == _sha256_array(run2[layer][key])
            )
    contract = _contract_metrics(run1, n_samples, K)
    same_seed = bool(all(arrays_equal.values()) and all(hashes_equal.values()))
    diff_seed = bool(
        not np.array_equal(run1["obs"]["D"], run3["obs"]["D"])
        and not np.array_equal(run1["truth"]["M_tumor"], run3["truth"]["M_tumor"])
    )
    passed = bool(contract["passed"] and same_seed and diff_seed)
    return {
        "n_samples": n_samples, "K": K, "seed": int(seed),
        "tf": tf, "umi_mode": umi_mode, "tracking_mode": "tumor_informed",
        "regime": "clean",
        "contract": contract,
        "n_arrays_compared": len(arrays_equal),
        "same_seed_all_arrays_equal": same_seed,
        "same_seed_n_hash_equal": int(sum(1 for val in hashes_equal.values() if val)),
        "obs_D_sha256_run1": _sha256_array(run1["obs"]["D"]),
        "obs_D_sha256_run2": _sha256_array(run2["obs"]["D"]),
        "truth_M_tumor_sha256_run1": _sha256_array(run1["truth"]["M_tumor"]),
        "different_seed_differs": diff_seed,
        "passed": passed,
    }


def _weighted_fixed_smoke(sim, pipeline, seed):
    """Check explicit channel weights force locus 0 and WBC rule in fixed_panel."""
    n_samples, K = 200, 8
    weights = np.zeros(K, dtype=np.float64)
    weights[0] = 1.0
    tf = float(pipeline["experiments"]["exp3"]["primary_tf"])
    umi_mode = pipeline["experiments"]["exp1"]["core"]["umi_mode"]
    res = sim.simulate(
        n_samples=n_samples, K=K, tf=tf, seed=seed,
        input_ng=sim.default_input_ng, umi_mode=umi_mode,
        tracking_mode="fixed_panel", regime="complex",
        chip_sample_prevalence=1.0, chip_max_clones_per_sample=1,
        chip_vaf_range=[0.001, 0.01], chip_locus_weights=weights,
        wbc_depth=300,
    )
    truth, obs, meta = res["truth"], res["obs"], res["meta"]
    forced = bool(
        int(truth["chip_locus"][:, 0].sum()) == n_samples
        and int(truth["chip_locus"][:, 1:].sum()) == 0
        and int(truth["chip_present"].sum()) == n_samples
    )
    weight_meta_ok = bool(
        meta["chip"]["locus_weights_mode"] == "custom"
        and meta["chip"]["locus_weights_normalized"][0] == 1.0
        and all(val == 0.0 for val in meta["chip"]["locus_weights_normalized"][1:])
    )
    keep_rule = bool(
        np.array_equal(
            obs["keep"],
            ~(truth["n_wbc"] >= meta["wbc"]["wbc_min_support"]),
        )
    )
    ehat_rows_constant = bool(np.all(obs["e_hat"] == obs["e_hat"][0]))
    contract = _contract_metrics(res, n_samples, K)
    passed = bool(
        contract["passed"] and forced and weight_meta_ok and keep_rule
        and ehat_rows_constant and meta["tracking_mode"] == "fixed_panel"
    )
    return {
        "n_samples": n_samples, "K": K, "seed": int(seed),
        "chip_locus_forced_index0": forced,
        "locus_weights_meta_ok": weight_meta_ok,
        "wbc_keep_rule_holds": keep_rule,
        "e_hat_constant_rows": ehat_rows_constant,
        "contract": contract,
        "passed": passed,
    }


def _invalid_input_smoke(sim, pipeline, seed):
    """Verify representative invalid inputs raise SimulatorError."""
    tf = float(pipeline["experiments"]["exp3"]["primary_tf"])
    results = {}
    try:
        sim.simulate(n_samples=0, K=4, tf=tf, seed=seed)
        results["n_samples_zero"] = False
    except SimulatorError:
        results["n_samples_zero"] = True
    try:
        sim.simulate(n_samples=4, K=4, tf=tf, seed=seed, wbc_depth=123)
        results["unsupported_wbc_depth"] = False
    except SimulatorError:
        results["unsupported_wbc_depth"] = True
    try:
        sim.simulate(n_samples=4, K=4, tf=1.5, seed=seed)
        results["tf_ge_one"] = False
    except SimulatorError:
        results["tf_ge_one"] = True
    return {
        "cases": results, "seed": int(seed),
        "passed": bool(all(results.values())),
    }


def run_independent_smoke(config):
    """Run all independent smoke checks and return aggregate metrics."""
    pipeline = config["pipeline"]
    sim = load_simulator(config["project_root"])
    base = int(pipeline["project"]["seed"])
    core = _repro_core_smoke(sim, pipeline, base + 9001, 200, 8)
    fixed = _weighted_fixed_smoke(sim, pipeline, base + 9002)
    invalid = _invalid_input_smoke(sim, pipeline, base + 9003)
    passed = bool(core["passed"] and fixed["passed"] and invalid["passed"])
    return {
        "core_smoke": core,
        "weighted_fixed_panel_smoke": fixed,
        "invalid_input_smoke": invalid,
        "passed": passed,
    }
