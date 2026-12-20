#!/usr/bin/env python3
# ============================================================================
# File     : simulator_scenarios.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Resolve scenario-specific CHIP prevalence/clones/VAF/weights and
#            mechanistic/parametric WBC filter settings from pipeline.yaml.
# Inputs   : pipeline mapping and explicit simulate() scenario overrides.
# Outputs  : Resolved chip/wbc parameter dictionaries or SimulatorError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_scenarios import resolve_chip_params,
#            resolve_wbc
# Notes    : All defaults are read from pipeline.yaml; unsupported depths fail
#            unless wbc_min_support_override is explicitly provided.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.simulator_common import SimulatorError
from lib.simulator_config import TUMOR_INFORMED_MAX_CLONES
from lib.simulator_params import is_number, require_nonneg_int, require_positive_int


def _default_prevalence(pipeline, tracking_mode, regime):
    """Read scenario-specific default CHIP sample prevalence from pipeline."""
    chip = pipeline["chip"]
    if tracking_mode == "fixed_panel":
        exp2 = pipeline.get("experiments", {}).get("exp2", {})
        if isinstance(exp2, dict) and "chip_sample_prevalence" in exp2:
            return exp2["chip_sample_prevalence"]
        if "exp2_sample_prevalence" in chip:
            return chip["exp2_sample_prevalence"]
        raise SimulatorError("pipeline missing fixed_panel CHIP prevalence")
    key_map = {
        "clean": "tumor_informed_clean_prevalence",
        "complex": "exp1_complex_sample_prevalence",
        "mild": "tumor_informed_clean_prevalence",
        "residual": "tumor_informed_residual_prevalence",
    }
    key = key_map[regime]
    if key not in chip:
        raise SimulatorError("pipeline chip missing key: {}".format(key))
    return chip[key]


def _resolve_chip_weights(weights_arg, K, max_clones):
    """Normalize optional locus weights; all-zero or absent means uniform."""
    if weights_arg is None:
        return None, "uniform"
    raw = np.asarray(weights_arg, dtype=np.float64)
    if raw.shape != (K,):
        raise SimulatorError("chip_locus_weights must have length K")
    if not np.all(np.isfinite(raw)) or np.any(raw < 0.0):
        raise SimulatorError("chip_locus_weights must be finite and nonnegative")
    total = float(raw.sum())
    if total <= 0.0:
        return None, "uniform_all_zero_input"
    normalized = raw / total
    if int(np.count_nonzero(normalized > 0.0)) < max_clones:
        raise SimulatorError(
            "chip_locus_weights has fewer positive loci than max clones per sample"
        )
    return normalized, "custom"


def _resolve_vaf_range(pipeline, tracking_mode, vaf_arg):
    """Resolve and validate the CHIP log-uniform VAF range."""
    chip = pipeline["chip"]
    if vaf_arg is None:
        key = "vaf_range_exp2" if tracking_mode == "fixed_panel" else "vaf_range_exp1"
        if key not in chip:
            raise SimulatorError("pipeline chip missing key: {}".format(key))
        vaf_arg = chip[key]
    if not isinstance(vaf_arg, (list, tuple)) or len(vaf_arg) != 2:
        raise SimulatorError("chip_vaf_range must be a two-element sequence")
    lo, hi = float(vaf_arg[0]), float(vaf_arg[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and 0.0 < lo <= hi < 1.0):
        raise SimulatorError("chip_vaf_range must satisfy 0 < lo <= hi < 1")
    distribution = chip.get("vaf_distribution")
    if distribution != "log_uniform":
        raise SimulatorError(
            "unsupported chip.vaf_distribution: {}".format(distribution)
        )
    return [lo, hi], distribution


def resolve_chip_params(pipeline, tracking_mode, regime, K, prevalence_arg,
                        max_clones_arg, vaf_arg, weights_arg):
    """Resolve CHIP scenario prevalence, clones, VAF range and weights."""
    chip = pipeline["chip"]
    if prevalence_arg is None:
        prevalence = _default_prevalence(pipeline, tracking_mode, regime)
    else:
        prevalence = prevalence_arg
    if not is_number(prevalence) or not np.isfinite(float(prevalence)):
        raise SimulatorError("chip_sample_prevalence must be finite numeric")
    prevalence = float(prevalence)
    if prevalence < 0.0 or prevalence > 1.0:
        raise SimulatorError("chip_sample_prevalence must lie in [0,1]")
    if max_clones_arg is None:
        if tracking_mode == "fixed_panel":
            if "exp2_max_clones_per_sample" not in chip:
                raise SimulatorError(
                    "pipeline chip missing exp2_max_clones_per_sample"
                )
            max_clones = require_positive_int(
                chip["exp2_max_clones_per_sample"],
                "chip.exp2_max_clones_per_sample",
            )
        else:
            max_clones = int(TUMOR_INFORMED_MAX_CLONES)
    else:
        max_clones = require_positive_int(
            max_clones_arg, "chip_max_clones_per_sample"
        )
    if max_clones > K:
        raise SimulatorError("chip_max_clones_per_sample must be <= K")
    vaf_range, distribution = _resolve_vaf_range(pipeline, tracking_mode, vaf_arg)
    weights, weights_mode = _resolve_chip_weights(weights_arg, K, max_clones)
    return {
        "prevalence": prevalence,
        "max_clones": max_clones,
        "vaf_range": vaf_range,
        "distribution": distribution,
        "locus_weights": weights,
        "locus_weights_mode": weights_mode,
    }


def _lookup_min_support(mapping, depth):
    """Find the configured minimum support for an exact WBC depth."""
    for key, value in mapping.items():
        try:
            if int(key) == int(depth):
                if not is_number(value) or int(value) != value or int(value) <= 0:
                    raise SimulatorError("invalid min_support_by_depth value")
                return int(value)
        except (TypeError, ValueError):
            continue
    return None


def resolve_wbc(pipeline, wbc_depth, wbc_mode, beta_escape,
                min_support_override):
    """Resolve WBC mode, depth, minimum support and beta_escape."""
    wbc_cfg = pipeline["wbc_filter"]
    if wbc_mode is None:
        wbc_mode = wbc_cfg.get("mode")
    if wbc_mode not in ("mechanistic", "parametric"):
        raise SimulatorError("unsupported wbc_mode: {}".format(wbc_mode))
    if wbc_depth is None:
        depths = wbc_cfg.get("mechanistic_depths")
        if not isinstance(depths, list) or not depths:
            raise SimulatorError("pipeline wbc_filter.mechanistic_depths missing")
        wbc_depth = depths[0]
    wbc_depth = require_nonneg_int(wbc_depth, "wbc_depth")
    if not is_number(beta_escape) or not np.isfinite(float(beta_escape)):
        raise SimulatorError("beta_escape must be finite numeric")
    beta_escape = float(beta_escape)
    if beta_escape < 0.0 or beta_escape > 1.0:
        raise SimulatorError("beta_escape must lie in [0,1]")
    override = None
    if min_support_override is not None:
        override = require_positive_int(
            min_support_override, "wbc_min_support_override"
        )
        if wbc_depth == 0:
            raise SimulatorError("wbc_min_support_override requires wbc_depth > 0")
        if override > wbc_depth:
            raise SimulatorError("wbc_min_support_override cannot exceed wbc_depth")
    mapping = wbc_cfg.get("min_support_by_depth")
    if not isinstance(mapping, dict):
        raise SimulatorError("pipeline wbc_filter.min_support_by_depth missing")
    min_support = 0
    if wbc_depth > 0:
        if override is not None:
            min_support = int(override)
        else:
            found = _lookup_min_support(mapping, wbc_depth)
            if found is None:
                supported = sorted(str(key) for key in mapping.keys())
                raise SimulatorError(
                    "unsupported wbc_depth {}; supported: {} "
                    "(or pass wbc_min_support_override)".format(
                        wbc_depth, supported
                    )
                )
            min_support = found
    return {
        "wbc_depth": wbc_depth,
        "wbc_mode": wbc_mode,
        "wbc_min_support": int(min_support),
        "beta_escape": beta_escape,
        "min_support_override": None if override is None else int(override),
        "min_support_by_depth": {
            str(key): int(val) for key, val in mapping.items()
        },
    }
