#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation_core.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Core mathematical validation checks for 02.simulator: shared
#            clean/complex/fixed-panel simulations, physical-zero analytical
#            checks and clean performance metrics.
# Inputs   : loaded simulator config and Simulator instance.
# Outputs  : check records {name, passed, metrics} and shared simulation dict.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation_core import ...
# Notes    : Every pass flag is computed from actual arrays; threshold is 0.008.
# ============================================================================

from __future__ import annotations

import resource
import time

import numpy as np

from lib.simulator_common import SimulatorError

ZERO_ABS_DIFF_THRESHOLD = 0.008
TEN_MINUTE_BUDGET_S = 600.0
VALIDATION_N_ZERO = 10000


def _require_wbc_depth(pipeline, depth):
    """Find the configured min support for a required validation depth."""
    mapping = pipeline["wbc_filter"].get("min_support_by_depth", {})
    for key, value in mapping.items():
        try:
            if int(key) == int(depth):
                return int(key), int(value)
        except (TypeError, ValueError):
            continue
    raise SimulatorError(
        "pipeline wbc_filter.min_support_by_depth lacks required depth {}".format(depth)
    )


def validation_params(config):
    """Read validation target parameters from pipeline.yaml (no defaults)."""
    pipeline = config["pipeline"]
    exp1_core = pipeline["experiments"]["exp1"]["core"]
    depth_300, min_300 = _require_wbc_depth(pipeline, 300)
    depth_3000, min_3000 = _require_wbc_depth(pipeline, 3000)
    return {
        "base_seed": int(pipeline["project"]["seed"]),
        "K_core": int(exp1_core["K"]),
        "panel_K": int(pipeline["experiments"]["exp2"]["panel_K"]),
        "input_ng": float(exp1_core["input_ng"]),
        "tf": float(pipeline["experiments"]["exp3"]["primary_tf"]),
        "umi_mode": str(exp1_core["umi_mode"]),
        "wbc_depth_300": depth_300,
        "wbc_min_300": min_300,
        "wbc_depth_3000": depth_3000,
        "wbc_min_3000": min_3000,
        "n_zero": VALIDATION_N_ZERO,
    }


def check_record(name, passed, metrics):
    """Create one standard check record with boolean passed flag."""
    return {"name": str(name), "passed": bool(passed), "metrics": metrics}


def _run_zero_scenario(sim, params, seed, regime, wbc_depth):
    """Run one 10k-sample zero-probability validation simulation."""
    return sim.simulate(
        n_samples=params["n_zero"], K=params["K_core"], tf=params["tf"],
        seed=seed, input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        tracking_mode="tumor_informed", regime=regime, wbc_depth=wbc_depth,
    )


def run_shared_simulations(sim, params):
    """Run shared clean/complex/fixed-panel simulations once for validation."""
    base = params["base_seed"]
    start = time.perf_counter()
    clean = _run_zero_scenario(sim, params, base, "clean", 0)
    clean_elapsed = time.perf_counter() - start
    complex_res = _run_zero_scenario(
        sim, params, base + 1, "complex", params["wbc_depth_300"]
    )
    fixed_res = sim.simulate(
        n_samples=params["n_zero"], K=params["panel_K"], tf=params["tf"],
        seed=base + 2, input_ng=params["input_ng"], umi_mode=params["umi_mode"],
        tracking_mode="fixed_panel", regime="complex",
        wbc_depth=params["wbc_depth_300"],
    )
    return {
        "params": params,
        "seeds": {"clean": base, "complex": base + 1, "fixed_panel": base + 2},
        "clean": clean,
        "complex": complex_res,
        "fixed_panel": fixed_res,
        "clean_elapsed_s": float(clean_elapsed),
    }


def clean_zero_check(params, res, seed):
    """Check clean physical-zero empirical vs analytical probability."""
    truth = res["truth"]
    empirical = float(truth["physical_zero"].mean())
    theoretical = float(truth["theoretical_zero_prob"].mean())
    diff = abs(empirical - theoretical)
    passed = bool(np.isfinite(diff) and diff <= ZERO_ABS_DIFF_THRESHOLD)
    metrics = {
        "n": int(params["n_zero"]), "K": int(params["K_core"]),
        "seed": int(seed), "input_ng": float(params["input_ng"]),
        "tf": float(params["tf"]), "umi_mode": params["umi_mode"],
        "tracking_mode": "tumor_informed", "regime": "clean",
        "empirical_zero_prob": empirical,
        "theoretical_zero_prob_mean": theoretical,
        "abs_diff": float(diff),
        "threshold_abs_diff": ZERO_ABS_DIFF_THRESHOLD,
        "physical_zero_count": int(truth["physical_zero"].sum()),
        "molecule_present_count": int(np.count_nonzero(~truth["physical_zero"])),
        "pass": passed,
    }
    return check_record("clean_physical_zero_analytical", passed, metrics)


def _chip_range_metrics(truth, meta):
    """Summarize observed CHIP locus VAF range and configured range."""
    chip_mask = truth["chip_locus"]
    if np.any(chip_mask):
        f_chip = truth["f_chip"][chip_mask]
        lo_obs, hi_obs = float(f_chip.min()), float(f_chip.max())
    else:
        lo_obs, hi_obs = None, None
    return {
        "f_chip_min_observed": lo_obs,
        "f_chip_max_observed": hi_obs,
        "f_chip_range_configured": list(meta["chip"]["vaf_range"]),
        "chip_sample_prevalence_configured": float(meta["chip"]["sample_prevalence"]),
        "chip_locus_count": int(chip_mask.sum()),
    }


def complex_zero_check(params, res, seed):
    """Check complex/WBC physical-zero empirical vs kept and pre-filter analytical."""
    obs = res["obs"]
    truth = res["truth"]
    meta = res["meta"]
    empirical = float(truth["physical_zero"].mean())
    theoretical = float(truth["theoretical_zero_prob"].mean())
    diff = abs(empirical - theoretical)
    empirical_pre = float(truth["physical_zero_pre_filter"].mean())
    theoretical_pre = float(truth["theoretical_zero_prob_pre_filter"].mean())
    diff_pre = abs(empirical_pre - theoretical_pre)
    passed = bool(
        np.isfinite(diff) and np.isfinite(diff_pre)
        and diff <= ZERO_ABS_DIFF_THRESHOLD
        and diff_pre <= ZERO_ABS_DIFF_THRESHOLD
    )
    keep = obs["keep"]
    chip_locus = truth["chip_locus"]
    metrics = {
        "n": int(params["n_zero"]), "K": int(params["K_core"]),
        "seed": int(seed), "input_ng": float(params["input_ng"]),
        "tf": float(params["tf"]), "umi_mode": params["umi_mode"],
        "tracking_mode": "tumor_informed", "regime": "complex",
        "wbc_depth": int(meta["wbc"]["wbc_depth"]),
        "wbc_min_support": int(meta["wbc"]["wbc_min_support"]),
        "wbc_mode": meta["wbc"]["wbc_mode"],
        "empirical_zero_prob": empirical,
        "theoretical_zero_prob_mean": theoretical,
        "abs_diff": float(diff),
        "threshold_abs_diff": ZERO_ABS_DIFF_THRESHOLD,
        "empirical_zero_prob_pre_filter": empirical_pre,
        "theoretical_zero_prob_pre_filter_mean": theoretical_pre,
        "abs_diff_pre_filter": float(diff_pre),
        "physical_zero_count": int(truth["physical_zero"].sum()),
        "molecule_present_count": int(np.count_nonzero(~truth["physical_zero"])),
        "physical_zero_pre_filter_count": int(truth["physical_zero_pre_filter"].sum()),
        "molecule_present_pre_filter_count": int(
            np.count_nonzero(~truth["physical_zero_pre_filter"])
        ),
        "chip_sample_count": int(truth["chip_present"].sum()),
        "chip_sample_fraction_empirical": float(truth["chip_present"].mean()),
        "n_wbc_filtered_loci": int(np.count_nonzero(~keep)),
        "n_wbc_filtered_samples": int(np.count_nonzero(np.any(~keep, axis=1))),
        "n_wbc_filtered_chip_loci": int(np.count_nonzero((~keep) & chip_locus)),
        "n_wbc_filtered_nonchip_loci": int(np.count_nonzero((~keep) & (~chip_locus))),
        "pass": passed,
    }
    metrics.update(_chip_range_metrics(truth, meta))
    return check_record("complex_wbc_physical_zero_analytical", passed, metrics)


def performance_check(params, res, elapsed_s):
    """Record clean 10k K=16 runtime, memory footprint and array shapes."""
    obs = res["obs"]
    truth = res["truth"]
    obs_bytes = int(sum(arr.nbytes for arr in obs.values()))
    truth_bytes = int(sum(arr.nbytes for arr in truth.values()))
    peak_rss_kb = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    shapes = {
        "obs": {key: list(value.shape) for key, value in obs.items()},
        "truth": {key: list(value.shape) for key, value in truth.items()},
    }
    passed = bool(
        np.isfinite(elapsed_s) and elapsed_s >= 0.0 and elapsed_s <= TEN_MINUTE_BUDGET_S
    )
    metrics = {
        "n_samples": int(params["n_zero"]), "K": int(params["K_core"]),
        "clean_10k_k16_elapsed_s": float(elapsed_s),
        "budget_s": TEN_MINUTE_BUDGET_S,
        "within_10min_budget": passed,
        "obs_bytes": obs_bytes, "truth_bytes": truth_bytes,
        "total_result_bytes": obs_bytes + truth_bytes,
        "peak_rss_kb": peak_rss_kb,
        "array_shapes": shapes,
    }
    return check_record("performance_benchmark", passed, metrics)
