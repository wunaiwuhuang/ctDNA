#!/usr/bin/env python3
# ============================================================================
# File     : simulator_meta.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build the JSON-safe metadata dictionary returned by
#            Simulator.simulate (modes, seed, resolved parameters, formulas).
# Inputs   : pipeline mapping and resolved core/chip/wbc parameter dicts.
# Outputs  : Plain Python dict suitable for records and JSON serialisation.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_meta import build_meta
# Notes    : Metadata never contains array-level truth values of samples.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.simulator_config import SIMULATOR_CHANNEL_ORDER
from lib.simulator_params import summarize_vector


def _clonality_meta(pipeline, c_override_used):
    """Build clonality metadata from pipeline defaults or override flag."""
    clonality = pipeline["simulator"]["clonality"]
    return {
        "clonal_prob": float(clonality["clonal_prob"]),
        "clonal_fraction": float(clonality["clonal_fraction"]),
        "subclonal_range": [float(x) for x in clonality["subclonal_range"]],
        "c_override_used": bool(c_override_used),
        "c_source": "override" if c_override_used else "pipeline_clonality_prior",
    }


def _chip_meta(chip_params):
    """Build CHIP scenario metadata from resolved chip parameters."""
    weights = chip_params["locus_weights"]
    rule = (
        "uniform_integer_1_to_max_clones"
        if chip_params["max_clones"] > 1
        else "exactly_1"
    )
    return {
        "sample_prevalence": float(chip_params["prevalence"]),
        "max_clones_per_sample": int(chip_params["max_clones"]),
        "clone_count_rule": rule,
        "vaf_distribution": chip_params["distribution"],
        "vaf_range": [float(x) for x in chip_params["vaf_range"]],
        "locus_weights_mode": chip_params["locus_weights_mode"],
        "locus_weights_normalized": (
            None if weights is None else [float(x) for x in weights]
        ),
    }


def _wbc_meta(wbc):
    """Build WBC filter metadata from resolved WBC parameters."""
    mode = wbc["wbc_mode"]
    chip_res_rule = (
        "I(keep=1)*M_prime_chip"
        if mode == "mechanistic"
        else "Z*M_prime_chip with Z~Bernoulli(beta_escape)"
    )
    return {
        "wbc_depth": int(wbc["wbc_depth"]),
        "wbc_mode": mode,
        "wbc_min_support": int(wbc["wbc_min_support"]),
        "beta_escape": float(wbc["beta_escape"]),
        "min_support_override": wbc["min_support_override"],
        "min_support_by_depth": wbc["min_support_by_depth"],
        "keep_rule": "keep = ~((wbc_depth>0) & (n_wbc>=wbc_min_support))",
        "m_chip_res_rule": chip_res_rule,
    }


def _channel_meta(core, spectrum_probs, explicit_channels, channels):
    """Build channel assignment and error-channel metadata."""
    errors = core["error_table"]
    error_meta = {
        SIMULATOR_CHANNEL_ORDER[idx]: float(errors[idx])
        for idx in range(len(SIMULATOR_CHANNEL_ORDER))
    }
    unique_count = int(np.unique(channels).size)
    return {
        "channel_order": list(SIMULATOR_CHANNEL_ORDER),
        "mutation_spectrum_6": [float(x) for x in spectrum_probs],
        "channel_error_rates": error_meta,
        "channel_mode_requested": core["channel_mode_requested"],
        "channel_mode_effective": core["channel_mode_effective"],
        "channel_source": "explicit_indices" if explicit_channels else "sampled_spectrum",
        "channel_unique_count": unique_count,
    }


def build_meta(pipeline, core, chip_params, wbc, hge_per_ng, spectrum_probs,
               c_override_used, explicit_channels, channels):
    """Assemble the complete JSON-safe metadata dictionary for one run."""
    overdispersion = pipeline["overdispersion"]
    kappa = core["kappa"]
    meta = {
        "schema_version": "1.0",
        "n_samples": int(core["n_samples"]),
        "K": int(core["K"]),
        "tracking_mode": core["tracking_mode"],
        "regime": core["regime"],
        "umi_mode": core["umi_mode"],
        "seed": int(core["seed"]),
        "seed_source": core["seed_source"],
        "input_ng": summarize_vector(core["input_vec"]),
        "tf": summarize_vector(core["tf_vec"], include_positive=True),
        "hge_per_ng": float(hge_per_ng),
        "conversion_efficiency": float(core["eta"]),
        "depth_gamma_shape": core["depth_gamma_shape"],
        "depth_gamma_applied": core["depth_gamma_shape"] is not None,
        "overdispersion_kappa": kappa,
        "overdispersion_kappa_requested": core["kappa_requested"],
        "overdispersion_pipeline": {
            str(key): (None if value is None else float(value))
            for key, value in overdispersion.items()
        },
        "clonality": _clonality_meta(pipeline, c_override_used),
        "chip": _chip_meta(chip_params),
        "wbc": _wbc_meta(wbc),
        "e_true_rule": (
            "e_true=e_hat (kappa is null)"
            if kappa is None
            else "e_true~Beta(kappa*e_hat,kappa*(1-e_hat)) clipped to [1e-12,1-1e-12]"
        ),
        "physical_zero_definition": (
            "TF>0 and sum_i(M_prime_tumor_i * I(keep_i=1)) == 0"
        ),
        "physical_zero_pre_filter_definition": (
            "TF>0 and sum_i(M_prime_tumor_i) == 0 (L2 pre-WBC reference)"
        ),
        "theoretical_zero_prob_formula": "exp(-sum_i D_i*f_tumor_i*I(keep_i=1))",
        "theoretical_zero_prob_pre_filter_formula": "exp(-sum_i D_i*f_tumor_i)",
        "rng": "numpy.random.Generator(PCG64(seed))",
        "truth_layer_separate": True,
        "main_analysis_wbc_mode": "mechanistic",
        "parametric_wbc_scope": "sensitivity_only",
    }
    meta.update(_channel_meta(core, spectrum_probs, explicit_channels, channels))
    return meta
