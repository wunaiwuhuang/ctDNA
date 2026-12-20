#!/usr/bin/env python3
# ============================================================================
# File     : simulator_core.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Public ``Simulator`` class: validates config/arguments, drives
#            one deterministic PCG64 RNG stream through L1-L4 and returns
#            strictly separated obs/truth/meta dictionaries.
# Inputs   : pipeline mapping, priors mapping, optional seed, simulate kwargs.
# Outputs  : {'obs': ..., 'truth': ..., 'meta': ...}.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_config import load_simulator; sim = load_simulator()
# Notes    : All numeric defaults resolve from pipeline.yaml.
# ============================================================================

from __future__ import annotations

import numbers

import numpy as np

from lib.simulator_common import SimulatorError
from lib.simulator_config import validate_pipeline_sections, validate_prior_spectrum
from lib.simulator_layers import build_obs_truth, simulate_l1, simulate_l2, simulate_l3
from lib.simulator_meta import build_meta
from lib.simulator_params import resolve_core_request
from lib.simulator_sampling import (
    draw_channel_indices,
    sample_chip_fields,
    sample_clonality,
)
from lib.simulator_scenarios import resolve_chip_params, resolve_wbc


class Simulator:
    """Four-layer count-level Monte Carlo simulator with strict obs/truth split.

    Parameters
    ----------
    pipeline : dict
        Parsed ``pipeline.yaml`` mapping (single source of numeric defaults).
    priors : dict
        Parsed ``priors.json`` providing ``mutation_spectrum_6``.
    seed : int or None
        Default RNG seed; when None, ``pipeline['project']['seed']`` is used.
    """

    def __init__(self, pipeline, priors, seed=None):
        """Validate config mappings and store defaults from pipeline.yaml."""
        validate_pipeline_sections(pipeline)
        self.pipeline = pipeline
        self.priors = priors
        self.spectrum_probs = validate_prior_spectrum(priors)
        pipeline_seed = int(pipeline["project"]["seed"])
        if seed is not None and (
            isinstance(seed, bool)
            or not isinstance(seed, numbers.Integral)
            or int(seed) < 0
        ):
            raise SimulatorError("Simulator seed must be a nonnegative integer")
        self.default_seed = pipeline_seed
        if seed is None:
            self.seed = pipeline_seed
            self.seed_origin = "pipeline_default"
        else:
            self.seed = int(seed)
            self.seed_origin = "constructor"
        try:
            self.default_input_ng = float(pipeline["simulator"]["default_input_ng"])
            self.hge_per_ng = float(pipeline["simulator"]["hge_per_ng"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SimulatorError("invalid simulator default parameter: {}".format(exc))
        if not np.isfinite(self.default_input_ng) or self.default_input_ng < 0.0:
            raise SimulatorError("simulator.default_input_ng must be finite and >= 0")
        if not np.isfinite(self.hge_per_ng) or self.hge_per_ng <= 0.0:
            raise SimulatorError("simulator.hge_per_ng must be finite and > 0")

    def simulate(self, n_samples, K, tf, seed=None, input_ng=None, umi_mode=None,
                 tracking_mode=None, regime=None, chip_sample_prevalence=None,
                 chip_max_clones_per_sample=None, chip_vaf_range=None,
                 chip_locus_weights=None, wbc_depth=None, wbc_mode=None,
                 beta_escape=0.0, overdispersion_kappa="auto",
                 channel_mode="auto", c_override=None, channel_indices=None,
                 depth_gamma_shape=None, wbc_min_support_override=None):
        """Simulate one cohort and return strict obs/truth/meta dictionaries.

        ``obs`` contains exactly D, n, e_hat, c, keep; ``truth`` contains the
        truth-layer fields; ``meta`` records modes, seed and resolved parameters.
        See 01.src/script/02.simulator/README.md for the full API contract.
        """
        defaults = {
            "seed": self.seed,
            "seed_origin": self.seed_origin,
            "default_input_ng": self.default_input_ng,
        }
        core = resolve_core_request(
            self.pipeline, defaults, n_samples, K, tf, seed, input_ng, umi_mode,
            tracking_mode, regime, overdispersion_kappa, channel_mode,
            depth_gamma_shape,
        )
        chip_params = resolve_chip_params(
            self.pipeline, core["tracking_mode"], core["regime"], core["K"],
            chip_sample_prevalence, chip_max_clones_per_sample, chip_vaf_range,
            chip_locus_weights,
        )
        wbc = resolve_wbc(
            self.pipeline, wbc_depth, wbc_mode, beta_escape,
            wbc_min_support_override,
        )
        rng = np.random.Generator(np.random.PCG64(core["seed"]))
        clonality_cfg = self.pipeline["simulator"]["clonality"]
        c = sample_clonality(
            rng, core["n_samples"], core["K"], clonality_cfg, c_override=c_override
        )
        channels = draw_channel_indices(
            rng, core["n_samples"], core["K"], core["channel_mode_effective"],
            self.spectrum_probs, channel_indices,
        )
        chip_fields = sample_chip_fields(
            rng, core["n_samples"], core["K"], chip_params["prevalence"],
            chip_params["max_clones"], chip_params["vaf_range"],
            chip_params["locus_weights"], chip_params["distribution"],
        )
        l1 = simulate_l1(
            rng, core["input_vec"], core["tf_vec"], c, chip_fields["f_chip"],
            self.hge_per_ng,
        )
        l2 = simulate_l2(
            rng, l1, core["eta"], core["depth_gamma_shape"],
            core["n_samples"], core["K"],
        )
        e_hat = core["error_table"][channels].astype(np.float64)
        l3 = simulate_l3(
            rng, l2, e_hat, core["kappa"], chip_fields["f_chip"],
            wbc["wbc_depth"], wbc["wbc_mode"], wbc["wbc_min_support"],
            wbc["beta_escape"], core["n_samples"], core["K"],
        )
        obs, truth = build_obs_truth(
            l1, l2, l3, core["tf_vec"], c, chip_fields["f_chip"], chip_fields, e_hat
        )
        meta = build_meta(
            self.pipeline, core, chip_params, wbc, self.hge_per_ng,
            self.spectrum_probs, c_override is not None,
            channel_indices is not None, channels,
        )
        return {"obs": obs, "truth": truth, "meta": meta}
