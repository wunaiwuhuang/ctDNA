#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation_wbc.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Validation of mechanistic WBC filter behavior at depths 0/300/3000
#            plus parametric escape sensitivity mode.
# Inputs   : Simulator instance, pipeline mapping, validation params, base seed.
# Outputs  : check record ``wbc_mechanistic_behavior`` with concrete counts.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation_wbc import wbc_behavior_check
# Notes    : High/low/mid VAF ranges are test constructions, not defaults.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.simulator_validation_core import check_record


def _wbc_sim(sim, params, seed, n_samples, K, vaf_range, wbc_depth,
             wbc_mode="mechanistic", beta_escape=0.0):
    """Run a fixed-panel CHIP-positive scenario for WBC behavior testing."""
    return sim.simulate(
        n_samples=n_samples, K=K, tf=params["tf"], seed=seed,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        tracking_mode="fixed_panel", regime="clean",
        chip_sample_prevalence=1.0, chip_max_clones_per_sample=1,
        chip_vaf_range=vaf_range, wbc_depth=wbc_depth,
        wbc_mode=wbc_mode, beta_escape=beta_escape,
    )


def _config_metrics(pipeline):
    """Read configured WBC depths/min supports and check required 2/3 values."""
    wbc_cfg = pipeline["wbc_filter"]
    mapping = wbc_cfg.get("min_support_by_depth", {})
    as_int = {str(key): int(value) for key, value in mapping.items()}
    depths = [int(value) for value in wbc_cfg.get("mechanistic_depths", [])]
    configured_300 = as_int.get("300")
    configured_3000 = as_int.get("3000")
    ok = bool(
        configured_300 == 2 and configured_3000 == 3
        and 300 in depths and 3000 in depths and 0 in depths
    )
    return {
        "config_mechanistic_depths": depths,
        "config_min_support_by_depth": as_int,
        "configured_min_support_300": configured_300,
        "configured_min_support_3000": configured_3000,
        "config_ok": ok,
    }


def _depth0_metrics(sim, params, seed):
    """Verify wbc_depth=0 leaves all keep=True and retains all CHIP molecules."""
    res = _wbc_sim(
        sim, params, seed, n_samples=200, K=4, vaf_range=[0.05, 0.1], wbc_depth=0
    )
    obs, truth = res["obs"], res["truth"]
    keep_all = bool(np.all(obs["keep"]))
    nwbc_zero = bool(np.all(truth["n_wbc"] == 0))
    mchip_kept = bool(np.array_equal(truth["m_chip_res"], truth["M_prime_chip"]))
    return {
        "n_samples": 200, "K": 4, "seed": int(seed),
        "keep_all_true": keep_all, "n_wbc_all_zero": nwbc_zero,
        "m_chip_res_equals_M_prime_chip": mchip_kept,
        "chip_locus_count": int(truth["chip_locus"].sum()),
        "wbc_depth_meta": int(res["meta"]["wbc"]["wbc_depth"]),
        "wbc_min_support_meta": int(res["meta"]["wbc"]["wbc_min_support"]),
        "passed": bool(keep_all and nwbc_zero and mchip_kept),
    }


def _depth300_vaf_case(sim, params, seed, vaf_range):
    """Run depth 300 at a VAF range and summarize keep/n_wbc behavior."""
    res = _wbc_sim(
        sim, params, seed, n_samples=500, K=4, vaf_range=vaf_range, wbc_depth=300
    )
    obs, truth = res["obs"], res["truth"]
    chip = truth["chip_locus"]
    n_wbc_chip = truth["n_wbc"][chip]
    keep_chip = obs["keep"][chip]
    min_support = int(res["meta"]["wbc"]["wbc_min_support"])
    rule_ok = bool(np.array_equal(obs["keep"], ~(truth["n_wbc"] >= min_support)))
    filtered_chip = int(np.count_nonzero(~keep_chip))
    total_chip = int(chip.sum())
    return {
        "n_samples": 500, "K": 4, "seed": int(seed),
        "vaf_range": [float(vaf_range[0]), float(vaf_range[1])],
        "wbc_depth": 300, "wbc_min_support": min_support,
        "rule_keep_equals_not_ge_min_support": rule_ok,
        "chip_locus_count": total_chip,
        "filtered_chip_loci": filtered_chip,
        "kept_chip_loci": int(np.count_nonzero(keep_chip)),
        "filtered_chip_fraction": float(filtered_chip) / float(max(1, total_chip)),
        "kept_chip_fraction": float(np.count_nonzero(keep_chip)) / float(max(1, total_chip)),
        "n_wbc_chip_min": int(n_wbc_chip.min()),
        "n_wbc_chip_max": int(n_wbc_chip.max()),
        "n_wbc_chip_mean": float(n_wbc_chip.mean()),
        "n_wbc_ge_min_support_count": int(np.count_nonzero(n_wbc_chip >= min_support)),
    }


def _threshold3_metrics(sim, params, seed):
    """Compare min_support 2 vs 3 using depth 300/3000 at moderate VAF."""
    seed_a, seed_b = seed, seed + 1
    res3000 = _wbc_sim(
        sim, params, seed_a, n_samples=1000, K=2, vaf_range=[0.0005, 0.0009],
        wbc_depth=3000,
    )
    res300 = _wbc_sim(
        sim, params, seed_b, n_samples=1000, K=2, vaf_range=[0.0005, 0.0009],
        wbc_depth=300,
    )
    n3000 = res3000["truth"]["n_wbc"]
    keep3000 = res3000["obs"]["keep"]
    n300 = res300["truth"]["n_wbc"]
    keep300 = res300["obs"]["keep"]
    eq2_3000 = int(np.count_nonzero(n3000 == 2))
    ge3_3000 = int(np.count_nonzero(n3000 >= 3))
    eq2_kept_3000 = int(np.count_nonzero((n3000 == 2) & keep3000))
    ge3_filtered_3000 = int(np.count_nonzero((n3000 >= 3) & (~keep3000)))
    eq2_300 = int(np.count_nonzero(n300 == 2))
    eq2_filtered_300 = int(np.count_nonzero((n300 == 2) & (~keep300)))
    rule3000 = bool(np.array_equal(keep3000, ~(n3000 >= 3)))
    rule300 = bool(np.array_equal(keep300, ~(n300 >= 2)))
    passed = bool(
        rule3000 and rule300 and eq2_3000 > 0 and ge3_3000 > 0
        and eq2_kept_3000 == eq2_3000 and ge3_filtered_3000 == ge3_3000
        and eq2_300 > 0 and eq2_filtered_300 == eq2_300
    )
    return {
        "depth3000_seed": int(seed_a), "depth300_seed": int(seed_b),
        "depth3000_rule_keep_equals_not_ge_3": rule3000,
        "depth300_rule_keep_equals_not_ge_2": rule300,
        "depth3000_n_wbc_eq2_count": eq2_3000,
        "depth3000_n_wbc_eq2_kept_count": eq2_kept_3000,
        "depth3000_n_wbc_ge3_count": ge3_3000,
        "depth3000_n_wbc_ge3_filtered_count": ge3_filtered_3000,
        "depth300_n_wbc_eq2_count": eq2_300,
        "depth300_n_wbc_eq2_filtered_count": eq2_filtered_300,
        "passed": passed,
    }


def _parametric_metrics(sim, params, seed):
    """Verify parametric escape sensitivity mode uses Z*M_prime_chip only."""
    beta = 0.30
    res = _wbc_sim(
        sim, params, seed, n_samples=1000, K=4, vaf_range=[0.01, 0.02],
        wbc_depth=0, wbc_mode="parametric", beta_escape=beta,
    )
    obs, truth = res["obs"], res["truth"]
    m_chip = truth["M_prime_chip"]
    m_chip_res = truth["m_chip_res"]
    positive = m_chip > 0
    escape_fraction = (
        float(np.mean(m_chip_res[positive] == m_chip[positive]))
        if np.any(positive) else float("nan")
    )
    tolerance = 3.5 * float(np.sqrt(beta * (1.0 - beta) / max(1, int(positive.sum()))))
    binary_ok = bool(
        np.all(m_chip_res <= m_chip)
        and np.all(m_chip_res * (m_chip - m_chip_res) == 0)
    )
    identity_ok = bool(
        np.array_equal(
            obs["n"],
            truth["M_prime_tumor"] + truth["m_chip_res"] + truth["m_err"],
        )
    )
    keep_all = bool(np.all(obs["keep"]))
    within_tol = bool(
        np.isfinite(escape_fraction) and abs(escape_fraction - beta) <= tolerance
    )
    passed = bool(binary_ok and identity_ok and keep_all and within_tol)
    return {
        "n_samples": 1000, "K": 4, "seed": int(seed),
        "beta_escape": beta, "empirical_escape_fraction": escape_fraction,
        "escape_tolerance": tolerance,
        "chip_loci_with_M_prime_chip_positive": int(np.count_nonzero(positive)),
        "m_chip_res_binary_subset_of_M_prime_chip": binary_ok,
        "keep_all_true_in_parametric_mode": keep_all,
        "n_identity_holds": identity_ok,
        "note": "parametric mode is sensitivity-only; main analysis uses mechanistic",
        "passed": passed,
    }


def wbc_behavior_check(sim, pipeline, params, base_seed):
    """Run all WBC mechanism checks and build one aggregate check record."""
    config = _config_metrics(pipeline)
    depth0 = _depth0_metrics(sim, params, base_seed + 30)
    high = _depth300_vaf_case(sim, params, base_seed + 31, [0.05, 0.1])
    high["passed"] = bool(
        high["rule_keep_equals_not_ge_min_support"]
        and high["filtered_chip_fraction"] >= 0.99
        and high["filtered_chip_loci"] > 0
    )
    low = _depth300_vaf_case(sim, params, base_seed + 32, [0.00001, 0.00002])
    low["passed"] = bool(
        low["rule_keep_equals_not_ge_min_support"]
        and low["kept_chip_fraction"] >= 0.99
    )
    threshold3 = _threshold3_metrics(sim, params, base_seed + 33)
    parametric = _parametric_metrics(sim, params, base_seed + 35)
    passed = bool(
        config["config_ok"] and depth0["passed"] and high["passed"]
        and low["passed"] and threshold3["passed"] and parametric["passed"]
    )
    metrics = {
        "config": config,
        "depth0": depth0,
        "depth300_high_vaf": high,
        "depth300_low_vaf": low,
        "threshold3_vs_2": threshold3,
        "parametric_mode": parametric,
        "pass": passed,
    }
    return check_record("wbc_mechanistic_behavior", passed, metrics)
