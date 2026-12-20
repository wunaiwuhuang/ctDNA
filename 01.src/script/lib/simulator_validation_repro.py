#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation_repro.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Fixed-seed byte reproducibility validation and invalid/feature
#            parameter validation for the 02.simulator API.
# Inputs   : Simulator instance, pipeline mapping, validation params, base seed.
# Outputs  : check records for seed_reproducibility and
#            input_and_parameter_validation.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation_repro import ...
# Notes    : Hashes use sha256 over np.ascontiguousarray(array).tobytes().
# ============================================================================

from __future__ import annotations

import hashlib

import numpy as np

from lib.simulator_common import SimulatorError
from lib.simulator_config import SIMULATOR_CHANNEL_ORDER
from lib.simulator_validation_core import check_record


def _array_hashes(result):
    """Hash every obs/truth array byte-wise with sha256."""
    hashes = {}
    for layer in ("obs", "truth"):
        for key in sorted(result[layer].keys()):
            arr = np.ascontiguousarray(result[layer][key])
            digest = hashlib.sha256(arr.tobytes()).hexdigest()
            hashes["{}.{}".format(layer, key)] = digest
    return hashes


def _arrays_equal(result_a, result_b):
    """Return per-array equality flags for all obs/truth arrays."""
    equal = {}
    for layer in ("obs", "truth"):
        for key in sorted(result_a[layer].keys()):
            equal["{}.{}".format(layer, key)] = bool(
                np.array_equal(result_a[layer][key], result_b[layer][key])
            )
    return equal


def reproducibility_check(sim, params, base_seed):
    """Check two same-seed runs are byte-identical and another seed differs."""
    seed = base_seed + 10
    kwargs = {
        "n_samples": 2000, "K": params["K_core"], "tf": params["tf"],
        "input_ng": params["input_ng"], "umi_mode": params["umi_mode"],
        "tracking_mode": "tumor_informed", "regime": "complex",
        "wbc_depth": params["wbc_depth_300"],
    }
    run1 = sim.simulate(seed=seed, **kwargs)
    run2 = sim.simulate(seed=seed, **kwargs)
    run3 = sim.simulate(seed=seed + 1, **kwargs)
    hashes1 = _array_hashes(run1)
    hashes2 = _array_hashes(run2)
    equal = _arrays_equal(run1, run2)
    hash_equal = {key: hashes1[key] == hashes2[key] for key in hashes1}
    diff_d = not bool(np.array_equal(run1["obs"]["D"], run3["obs"]["D"]))
    diff_m = not bool(
        np.array_equal(run1["truth"]["M_tumor"], run3["truth"]["M_tumor"])
    )
    all_equal = bool(all(equal.values()) and all(hash_equal.values()))
    passed = bool(all_equal and diff_d and diff_m)
    metrics = {
        "n_samples": int(kwargs["n_samples"]), "K": int(kwargs["K"]),
        "tf": float(params["tf"]), "input_ng": float(params["input_ng"]),
        "umi_mode": params["umi_mode"], "tracking_mode": "tumor_informed",
        "regime": "complex", "wbc_depth": int(params["wbc_depth_300"]),
        "seed": int(seed), "alternate_seed": int(seed + 1),
        "n_arrays_compared": len(equal),
        "arrays_equal": equal,
        "hashes_equal": hash_equal,
        "all_arrays_byte_equal": all_equal,
        "run1_hashes": hashes1,
        "run2_hashes": hashes2,
        "different_seed_differs_obs_D": diff_d,
        "different_seed_differs_truth_M_tumor": diff_m,
        "alternate_seed_obs_D_sha256": hashlib.sha256(
            np.ascontiguousarray(run3["obs"]["D"]).tobytes()
        ).hexdigest(),
        "pass": passed,
    }
    return check_record("seed_reproducibility", passed, metrics)


def _invalid_cases(params):
    """Return (name, override kwargs) for invalid-input rejection tests."""
    bad_nan = float("nan")
    return [
        ("n_samples_zero", {"n_samples": 0}),
        ("K_zero", {"K": 0}),
        ("tf_negative", {"tf": -0.1}),
        ("tf_ge_one", {"tf": 1.0}),
        ("tf_nan", {"tf": bad_nan}),
        ("input_ng_negative", {"input_ng": -1.0}),
        ("umi_mode_invalid", {"umi_mode": "invalid"}),
        ("tracking_mode_invalid", {"tracking_mode": "invalid"}),
        ("regime_invalid", {"regime": "invalid"}),
        ("fixed_panel_residual", {"tracking_mode": "fixed_panel", "regime": "residual"}),
        ("wbc_depth_negative", {"wbc_depth": -1}),
        ("wbc_depth_unsupported", {"wbc_depth": 123}),
        ("prevalence_out_of_range", {"chip_sample_prevalence": 1.5}),
        ("max_clones_zero", {"chip_max_clones_per_sample": 0}),
        ("vaf_range_reversed", {"chip_vaf_range": [0.5, 0.1]}),
        ("vaf_range_zero_bound", {"chip_vaf_range": [0.0, 0.1]}),
        ("channel_indices_wrong_shape", {"channel_indices": [0, 1, 2]}),
        ("channel_indices_out_of_range", {"channel_indices": [0, 1, 2, 6]}),
        ("c_override_negative", {"c_override": -0.1}),
        ("c_override_nan", {"c_override": bad_nan}),
        ("c_override_wrong_shape", {"c_override": [0.1, 0.2]}),
        ("beta_escape_out_of_range", {"beta_escape": 1.5}),
        ("kappa_negative", {"overdispersion_kappa": -1.0}),
        ("kappa_bad_string", {"overdispersion_kappa": "bad"}),
        ("depth_gamma_shape_negative", {"depth_gamma_shape": -1.0}),
        ("min_support_override_zero", {"wbc_depth": 300, "wbc_min_support_override": 0}),
        ("tf_vector_wrong_length", {"tf": np.full(3, params["tf"])}),
        ("input_vector_wrong_length", {"input_ng": [10.0, 20.0]}),
    ]


def _run_invalid_cases(sim, params, base_seed):
    """Run invalid-input cases and record whether SimulatorError was raised."""
    base_kwargs = {
        "n_samples": 4, "K": 4, "tf": params["tf"], "seed": base_seed + 20,
        "input_ng": params["input_ng"], "umi_mode": params["umi_mode"],
    }
    results = {}
    for name, overrides in _invalid_cases(params):
        kwargs = dict(base_kwargs)
        kwargs.update(overrides)
        raised = False
        try:
            sim.simulate(**kwargs)
        except SimulatorError:
            raised = True
        results[name] = raised
    return results


def _basic_feature_cases(sim, pipeline, params, base_seed):
    """Exercise WBC override, explicit channels, c_override and Gamma shape."""
    checks = {}
    override_res = sim.simulate(
        n_samples=6, K=4, tf=params["tf"], seed=base_seed + 21,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        wbc_depth=250, wbc_min_support_override=2,
    )
    meta = override_res["meta"]
    checks["wbc_override_accepted"] = bool(
        meta["wbc"]["wbc_depth"] == 250
        and meta["wbc"]["wbc_min_support"] == 2
        and meta["wbc"]["min_support_override"] == 2
        and override_res["obs"]["keep"].shape == (6, 4)
    )
    channels = [0, 1, 2, 3]
    chan_res = sim.simulate(
        n_samples=5, K=4, tf=params["tf"], seed=base_seed + 22,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        channel_indices=channels,
    )
    err = pipeline["error_channels"][params["umi_mode"]]
    expected = np.asarray([err[SIMULATOR_CHANNEL_ORDER[i]] for i in channels])
    observed = chan_res["obs"]["e_hat"]
    checks["explicit_channel_indices_applied"] = bool(
        np.allclose(observed, np.broadcast_to(expected, (5, 4)))
        and chan_res["meta"]["channel_source"] == "explicit_indices"
    )
    cov_res = sim.simulate(
        n_samples=4, K=3, tf=params["tf"], seed=base_seed + 23,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"], c_override=0.25,
    )
    checks["c_override_applied"] = bool(
        np.all(cov_res["obs"]["c"] == 0.25)
        and cov_res["meta"]["clonality"]["c_override_used"] is True
    )
    gamma_shape = float(pipeline["simulator"]["optional_depth_gamma_shape_sensitivity"])
    gam_res = sim.simulate(
        n_samples=50, K=4, tf=params["tf"], seed=base_seed + 24,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        depth_gamma_shape=gamma_shape,
    )
    checks["depth_gamma_shape_applied"] = bool(
        gam_res["meta"]["depth_gamma_applied"] is True
        and gam_res["meta"]["depth_gamma_shape"] == gamma_shape
        and np.all(np.isfinite(gam_res["obs"]["D"]))
    )
    return checks


def _extra_feature_cases(sim, pipeline, params, base_seed):
    """Exercise scalar/vector tf/input_ng, Duplex chemistry and mild kappa."""
    checks = {}
    vec_tf = np.asarray([0.0, 0.0001, 0.0002, 0.0, 0.00005])
    vec_input = np.asarray([10.0, 20.0, 30.0, 40.0, 50.0])
    vec_res = sim.simulate(
        n_samples=5, K=3, tf=vec_tf, seed=base_seed + 25,
        input_ng=vec_input, umi_mode=params["umi_mode"],
    )
    meta_vec = vec_res["meta"]
    checks["tf_and_input_ng_vectors"] = bool(
        np.array_equal(vec_res["truth"]["tf"], vec_tf)
        and isinstance(meta_vec["input_ng"], dict)
        and meta_vec["input_ng"]["min"] == 10.0
        and meta_vec["input_ng"]["max"] == 50.0
        and meta_vec["tf"]["n_positive"] == 3
    )
    duplex_res = sim.simulate(
        n_samples=20, K=4, tf=params["tf"], seed=base_seed + 26,
        input_ng=params["input_ng"], umi_mode="duplex", regime="mild",
    )
    duplex_errors = pipeline["error_channels"]["duplex"]
    allowed = np.asarray([duplex_errors[ch] for ch in SIMULATOR_CHANNEL_ORDER])
    checks["duplex_and_mild_kappa"] = bool(
        duplex_res["meta"]["umi_mode"] == "duplex"
        and duplex_res["meta"]["conversion_efficiency"]
        == float(pipeline["simulator"]["conversion_efficiency"]["duplex"])
        and duplex_res["meta"]["overdispersion_kappa"]
        == float(pipeline["overdispersion"]["mild"])
        and np.all(np.isin(duplex_res["obs"]["e_hat"], allowed))
        and np.array_equal(
            duplex_res["obs"]["n"],
            duplex_res["truth"]["M_prime_tumor"]
            + duplex_res["truth"]["m_chip_res"] + duplex_res["truth"]["m_err"],
        )
    )
    return checks


def _positive_feature_cases(sim, pipeline, params, base_seed):
    """Run all feature-option positive cases."""
    checks = _basic_feature_cases(sim, pipeline, params, base_seed)
    checks.update(_extra_feature_cases(sim, pipeline, params, base_seed))
    return checks


def parameter_validation_check(sim, pipeline, params, base_seed):
    """Check invalid inputs raise SimulatorError and feature options work."""
    invalid_results = _run_invalid_cases(sim, params, base_seed)
    n_raised = int(sum(1 for value in invalid_results.values() if value))
    failed_invalid = sorted(name for name, ok in invalid_results.items() if not ok)
    feature_results = _positive_feature_cases(sim, pipeline, params, base_seed)
    passed = bool(n_raised == len(invalid_results) and all(feature_results.values()))
    metrics = {
        "invalid_cases": invalid_results,
        "n_invalid_cases": len(invalid_results),
        "n_invalid_raised": n_raised,
        "failed_invalid_cases": failed_invalid,
        "feature_cases": feature_results,
        "pass": passed,
    }
    return check_record("input_and_parameter_validation", passed, metrics)
