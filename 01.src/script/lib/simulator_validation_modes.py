#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation_modes.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Validate tracking modes/scenario semantics: fixed-panel 50-locus
#            gene grouping, CHIP prevalence/max clones/VAF range, WBC keep,
#            tumor_informed clean/complex CHIP absence/prevalence, residual
#            scenario and channel assignment variability.
# Inputs   : Simulator instance, pipeline mapping, validation params, shared
#            simulation results and base seed.
# Outputs  : check record ``tracking_modes_and_scenarios``.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation_modes import tracking_modes_check
# Notes    : Group sizes/prevalence/VAF bounds are read from pipeline.yaml.
# ============================================================================

from __future__ import annotations

from collections import Counter

import numpy as np

from lib.simulator_config import build_fixed_panel_metadata
from lib.simulator_validation_core import check_record


def _ci95_halfwidth(p, n):
    """Return the 95% normal-approximation half-width for a proportion."""
    return 1.96 * float(np.sqrt(max(0.0, p * (1.0 - p)) / float(n)))


def _panel_metadata_metrics(pipeline):
    """Check fixed-panel metadata group blocks against pipeline gene_groups."""
    metadata = build_fixed_panel_metadata(pipeline)
    expected = pipeline["experiments"]["exp2"]["gene_groups"]
    expected_sizes = {str(k): int(v) for k, v in expected.items()}
    labels = metadata["labels"]
    observed_counts = dict(Counter(labels))
    all_indices = []
    for indices in metadata["group_indices"].values():
        all_indices.extend(indices)
    weights = metadata["equal_group_locus_weights"]
    passed = bool(
        metadata["group_sizes"] == expected_sizes
        and observed_counts == expected_sizes
        and metadata["K"] == int(pipeline["experiments"]["exp2"]["panel_K"])
        and len(labels) == metadata["K"]
        and sorted(all_indices) == list(range(metadata["K"]))
        and abs(float(sum(weights)) - 1.0) <= 1e-12
    )
    return {
        "K": int(metadata["K"]),
        "group_sizes": metadata["group_sizes"],
        "expected_group_sizes": expected_sizes,
        "labels_length": len(labels),
        "label_counts": observed_counts,
        "group_indices_partition_complete": sorted(all_indices) == list(range(metadata["K"])),
        "equal_group_locus_weights_sum": float(sum(weights)),
        "example_genes_keys": sorted(metadata["example_genes"].keys()),
        "passed": passed,
    }, metadata


def _expected_fixed_config(pipeline):
    """Read expected fixed-panel CHIP prevalence/clones/VAF range."""
    exp2 = pipeline["experiments"]["exp2"]
    chip_cfg = pipeline["chip"]
    if "chip_sample_prevalence" in exp2:
        prevalence = exp2["chip_sample_prevalence"]
    else:
        prevalence = chip_cfg["exp2_sample_prevalence"]
    max_clones = int(chip_cfg["exp2_max_clones_per_sample"])
    vaf_range = [float(x) for x in chip_cfg["vaf_range_exp2"]]
    return float(prevalence), max_clones, vaf_range


def _fixed_chip_metrics(obs, truth, meta, panel_meta, pipeline):
    """Check fixed-panel CHIP prevalence, clone counts, VAF and group counts."""
    n_samples, K = obs["D"].shape
    chip = meta["chip"]
    expected_prev, expected_max, expected_range = _expected_fixed_config(pipeline)
    configured_prev = float(chip["sample_prevalence"])
    empirical_prev = float(truth["chip_present"].mean())
    ci_half = _ci95_halfwidth(configured_prev, n_samples)
    prevalence_ok = abs(empirical_prev - configured_prev) <= ci_half
    clone_count = truth["chip_clone_count"]
    locus_per_sample = truth["chip_locus"].sum(axis=1)
    present = truth["chip_present"]
    max_clones = int(chip["max_clones_per_sample"])
    clones_ok = bool(
        int(clone_count.max()) <= max_clones
        and np.all(clone_count[present] >= 1)
        and np.all(clone_count[~present] == 0)
        and np.array_equal(locus_per_sample, clone_count)
    )
    chip_mask = truth["chip_locus"]
    if np.any(chip_mask):
        f_chip = truth["f_chip"][chip_mask]
        f_lo, f_hi = float(f_chip.min()), float(f_chip.max())
    else:
        f_lo, f_hi = None, None
    vaf_lo, vaf_hi = [float(x) for x in chip["vaf_range"]]
    vaf_ok = bool(f_lo is not None and f_lo >= vaf_lo and f_hi <= vaf_hi)
    config_ok = bool(
        configured_prev == expected_prev and max_clones == expected_max
        and [vaf_lo, vaf_hi] == expected_range
    )
    group_counts = {
        group: int(truth["chip_locus"][:, indices].sum())
        for group, indices in panel_meta["group_indices"].items()
    }
    metrics = {
        "n_samples": int(n_samples), "K": int(K),
        "chip_sample_prevalence_configured": configured_prev,
        "chip_sample_prevalence_empirical": empirical_prev,
        "prevalence_abs_diff": abs(empirical_prev - configured_prev),
        "prevalence_ci95_halfwidth": ci_half,
        "prevalence_within_ci95": bool(prevalence_ok),
        "chip_present_count": int(present.sum()),
        "chip_locus_count": int(chip_mask.sum()),
        "chip_max_clones_configured": max_clones,
        "chip_max_clones_observed": int(clone_count.max()),
        "chip_locus_per_present_min": int(locus_per_sample[present].min()) if np.any(present) else 0,
        "chip_locus_per_present_max": int(locus_per_sample[present].max()) if np.any(present) else 0,
        "chip_clone_rule_ok": clones_ok,
        "f_chip_min_observed": f_lo, "f_chip_max_observed": f_hi,
        "f_chip_range_configured": [vaf_lo, vaf_hi],
        "f_chip_within_range": vaf_ok,
        "config_matches_pipeline": config_ok,
        "chip_locus_group_counts": group_counts,
        "passed": bool(prevalence_ok and clones_ok and vaf_ok and config_ok),
    }
    return metrics


def _fixed_locus_keep_metrics(obs, truth, meta):
    """Check fixed-panel WBC keep and per-locus broadcast channel properties."""
    n_samples, K = obs["D"].shape
    wbc_depth = int(meta["wbc"]["wbc_depth"])
    wbc_min = int(meta["wbc"]["wbc_min_support"])
    keep_rule = bool(np.array_equal(obs["keep"], ~(truth["n_wbc"] >= wbc_min)))
    keep_shape_ok = bool(
        obs["keep"].shape == (n_samples, K) and obs["keep"].dtype == np.bool_
        and wbc_depth > 0
    )
    ehat_rows_constant = bool(np.all(obs["e_hat"] == obs["e_hat"][0]))
    channel_ok = bool(
        ehat_rows_constant and meta["channel_mode_effective"] == "per_locus"
        and meta["channel_source"] == "sampled_spectrum"
    )
    return {
        "wbc_depth": wbc_depth, "wbc_min_support": wbc_min,
        "wbc_keep_shape": list(obs["keep"].shape),
        "wbc_keep_dtype": str(obs["keep"].dtype),
        "wbc_keep_rule_holds": keep_rule,
        "wbc_filtered_loci": int(np.count_nonzero(~obs["keep"])),
        "e_hat_constant_across_samples": ehat_rows_constant,
        "channel_mode_effective": meta["channel_mode_effective"],
        "channel_ok": channel_ok,
        "passed": bool(keep_rule and keep_shape_ok and channel_ok),
    }


def _fixed_panel_metrics(res, panel_meta, pipeline):
    """Combine fixed-panel CHIP and WBC/channel checks for one result."""
    obs, truth, meta = res["obs"], res["truth"], res["meta"]
    chip_metrics = _fixed_chip_metrics(obs, truth, meta, panel_meta, pipeline)
    keep_metrics = _fixed_locus_keep_metrics(obs, truth, meta)
    metrics = {
        "n_samples": int(obs["D"].shape[0]), "K": int(obs["D"].shape[1]),
        "tracking_mode": meta["tracking_mode"], "regime": meta["regime"],
        "seed": int(meta["seed"]),
    }
    metrics.update({k: v for k, v in chip_metrics.items() if k not in metrics})
    metrics.update({k: v for k, v in keep_metrics.items() if k not in metrics})
    metrics["passed"] = bool(chip_metrics["passed"] and keep_metrics["passed"])
    metrics["pass"] = metrics["passed"]
    return metrics


def _clean_metrics(clean_res, pipeline):
    """Check clean tumor_informed has no CHIP and per-sample channels."""
    obs, truth, meta = (clean_res["obs"], clean_res["truth"], clean_res["meta"])
    clean_prevalence = float(meta["chip"]["sample_prevalence"])
    expected_prevalence = float(pipeline["chip"]["tumor_informed_clean_prevalence"])
    unique_ehat_rows = int(np.unique(obs["e_hat"], axis=0).shape[0])
    clean_channel_ok = bool(
        unique_ehat_rows > 1 and meta["channel_mode_effective"] == "per_sample"
    )
    config_ok = clean_prevalence == expected_prevalence
    passed = bool(
        int(truth["chip_present"].sum()) == 0
        and int(truth["chip_locus"].sum()) == 0
        and float(truth["chip_present"].mean()) == 0.0
        and config_ok and bool(np.all(obs["keep"])) and clean_channel_ok
    )
    return {
        "chip_present_count": int(truth["chip_present"].sum()),
        "chip_locus_count": int(truth["chip_locus"].sum()),
        "chip_sample_prevalence_empirical": 0.0,
        "chip_sample_prevalence_configured": clean_prevalence,
        "expected_prevalence": expected_prevalence,
        "config_matches_pipeline": config_ok,
        "keep_all_true": bool(np.all(obs["keep"])),
        "unique_e_hat_rows": unique_ehat_rows,
        "channel_mode_effective": meta["channel_mode_effective"],
        "passed": passed,
    }


def _complex_metrics(complex_res, pipeline):
    """Check complex tumor_informed CHIP prevalence/one locus/WBC behavior."""
    obs, truth, meta = (complex_res["obs"], complex_res["truth"], complex_res["meta"])
    configured = float(meta["chip"]["sample_prevalence"])
    expected = float(pipeline["chip"]["exp1_complex_sample_prevalence"])
    empirical = float(truth["chip_present"].mean())
    n_samples = int(obs["D"].shape[0])
    ci_half = _ci95_halfwidth(configured, n_samples)
    prevalence_ok = abs(empirical - configured) <= ci_half
    locus_count = truth["chip_locus"].sum(axis=1)
    present = truth["chip_present"]
    one_locus_ok = bool(
        int(truth["chip_locus"].sum()) == int(present.sum())
        and np.all(locus_count[present] == 1)
        and np.all(locus_count[~present] == 0)
    )
    chip_mask = truth["chip_locus"]
    f_chip = truth["f_chip"][chip_mask]
    vaf_lo, vaf_hi = [float(x) for x in meta["chip"]["vaf_range"]]
    vaf_ok = bool(
        chip_mask.any() and float(f_chip.min()) >= vaf_lo
        and float(f_chip.max()) <= vaf_hi
    )
    wbc_min = int(meta["wbc"]["wbc_min_support"])
    keep_rule = bool(np.array_equal(obs["keep"], ~(truth["n_wbc"] >= wbc_min)))
    filtered = ~obs["keep"]
    filtered_chip = int(np.count_nonzero(filtered & chip_mask))
    filtered_nonchip = int(np.count_nonzero(filtered & (~chip_mask)))
    wbc_ok = bool(
        keep_rule and filtered_nonchip == 0 and filtered_chip > 0
        and int(meta["wbc"]["wbc_depth"]) > 0
    )
    config_ok = bool(configured == expected)
    passed = bool(
        prevalence_ok and one_locus_ok and vaf_ok and wbc_ok and config_ok
    )
    return {
        "n_samples": n_samples, "seed": int(meta["seed"]),
        "chip_sample_prevalence_configured": configured,
        "expected_prevalence": expected,
        "config_matches_pipeline": config_ok,
        "chip_sample_prevalence_empirical": empirical,
        "prevalence_abs_diff": abs(empirical - configured),
        "prevalence_ci95_halfwidth": ci_half,
        "prevalence_within_ci95": bool(prevalence_ok),
        "chip_present_count": int(present.sum()),
        "chip_locus_count": int(chip_mask.sum()),
        "one_chip_locus_per_present_sample": one_locus_ok,
        "f_chip_min_observed": float(f_chip.min()),
        "f_chip_max_observed": float(f_chip.max()),
        "f_chip_range_configured": [vaf_lo, vaf_hi],
        "f_chip_within_range": vaf_ok,
        "wbc_depth": int(meta["wbc"]["wbc_depth"]),
        "wbc_min_support": wbc_min,
        "wbc_keep_rule_holds": keep_rule,
        "wbc_filtered_chip_loci": filtered_chip,
        "wbc_filtered_nonchip_loci": filtered_nonchip,
        "passed": passed,
    }


def _clean_complex_metrics(clean_res, complex_res, pipeline):
    """Combine clean and complex tumor_informed scenario metrics."""
    clean = _clean_metrics(clean_res, pipeline)
    complex_m = _complex_metrics(complex_res, pipeline)
    return {
        "clean": clean,
        "complex": complex_m,
        "passed": bool(clean["passed"] and complex_m["passed"]),
    }


def _residual_metrics(sim, pipeline, params, base_seed):
    """Run a small residual-scenario simulation and check configured behavior."""
    seed = base_seed + 3
    res = sim.simulate(
        n_samples=5000, K=params["K_core"], tf=params["tf"], seed=seed,
        input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        tracking_mode="tumor_informed", regime="residual",
    )
    truth, meta = res["truth"], res["meta"]
    configured = float(pipeline["chip"]["tumor_informed_residual_prevalence"])
    empirical = float(truth["chip_present"].mean())
    tolerance = 3.5 * float(np.sqrt(configured * (1.0 - configured) / 5000.0))
    kappa_ok = meta["overdispersion_kappa"] is None
    vaf_lo, vaf_hi = [float(x) for x in meta["chip"]["vaf_range"]]
    chip_mask = truth["chip_locus"]
    f_chip = truth["f_chip"][chip_mask] if np.any(chip_mask) else np.asarray([])
    range_ok = bool(
        meta["chip"]["sample_prevalence"] == configured
        and chip_mask.any()
        and float(f_chip.min()) >= vaf_lo and float(f_chip.max()) <= vaf_hi
        and int(truth["chip_clone_count"].max()) == 1
    )
    within = abs(empirical - configured) <= tolerance
    passed = bool(within and kappa_ok and range_ok)
    return {
        "n_samples": 5000, "K": int(params["K_core"]), "seed": int(seed),
        "configured_prevalence": configured,
        "empirical_prevalence": empirical,
        "prevalence_tolerance_3.5sd": tolerance,
        "prevalence_within_tolerance": bool(within),
        "chip_present_count": int(truth["chip_present"].sum()),
        "overdispersion_kappa": meta["overdispersion_kappa"],
        "overdispersion_residual_maps_to_clean_null": kappa_ok,
        "contract_ok": bool(meta["chip"]["sample_prevalence"] == configured),
        "vaf_range_ok": range_ok,
        "vaf_range_configured": [vaf_lo, vaf_hi],
        "passed": passed,
    }


def tracking_modes_check(sim, pipeline, params, ctx, base_seed):
    """Check tracking modes and scenario parameters against pipeline config."""
    panel_metrics, panel_meta = _panel_metadata_metrics(pipeline)
    fixed = _fixed_panel_metrics(ctx["fixed_panel"], panel_meta, pipeline)
    clean_complex = _clean_complex_metrics(
        ctx["clean"], ctx["complex"], pipeline
    )
    residual = _residual_metrics(sim, pipeline, params, base_seed)
    passed = bool(
        panel_metrics["passed"] and fixed["passed"]
        and clean_complex["passed"] and residual["passed"]
    )
    metrics = {
        "fixed_panel_metadata": panel_metrics,
        "fixed_panel_scenario": fixed,
        "tumor_informed_clean_and_complex": clean_complex,
        "residual_scenario": residual,
        "pass": passed,
    }
    return check_record("tracking_modes_and_scenarios", passed, metrics)
