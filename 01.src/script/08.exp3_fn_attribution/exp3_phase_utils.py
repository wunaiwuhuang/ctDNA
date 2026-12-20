#!/usr/bin/env python3
# ============================================================================
# File     : exp3_phase_utils.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Shared helpers for Exp3 phases: canonical threshold keys, five-
#            model caller construction and fixed-scenario simulation wrapper.
# Inputs   : Exp3 scenario/spec values, seed, simulator and clean kappa=None.
# Outputs  : Validated caller map, canonical key tuple and obs/truth batch.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_phase_utils import build_callers, simulate_condition
# Notes    : Calls simulator/callers/ml APIs only; no threshold or model
#            logic is modified and no truth key enters caller/feature input.
# ============================================================================

from __future__ import annotations

from lib.callers import build_statistical_caller
from lib.ml import load_trained_m4_callers


def calibration_key(scope, K, input_ng, umi_mode, model):
    """Return canonical lookup key for calibration thresholds and seeds."""
    return (
        str(scope),
        int(K),
        round(float(input_ng), 6),
        str(umi_mode),
        str(model),
    )


def build_callers():
    """Instantiate the five Exp3 models with clean kappa=None semantics."""
    callers = {
        "M1b": build_statistical_caller("M1b"),
        "M3a": build_statistical_caller("M3a"),
        "M3b": build_statistical_caller("M3b", kappa=None),
        "M3c": build_statistical_caller("M3c"),
    }
    ml_callers = load_trained_m4_callers(kappa=None)
    callers["M4b"] = ml_callers["M4b"]
    return callers


def simulate_condition(simulator, scenario, n_samples, K, tf_fraction,
                       input_ng, umi_mode, seed):
    """Simulate one clean tumor-informed cohort with the fixed Exp3 scenario."""
    return simulator.simulate(
        n_samples=int(n_samples),
        K=int(K),
        tf=float(tf_fraction),
        seed=int(seed),
        input_ng=float(input_ng),
        umi_mode=str(umi_mode),
        tracking_mode=scenario["tracking_mode"],
        regime=scenario["regime"],
        wbc_depth=int(scenario["wbc_depth"]),
        overdispersion_kappa=scenario["overdispersion_kappa"],
    )
