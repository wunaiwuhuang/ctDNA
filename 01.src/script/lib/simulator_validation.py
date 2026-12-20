#!/usr/bin/env python3
# ============================================================================
# File     : simulator_validation.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Orchestrate the complete 02.simulator validation suite and return
#            the ordered list of check records used by simulator_validation.json.
# Inputs   : loaded simulator config dict from load_simulator_config().
# Outputs  : dict with checks, params, seeds and aggregate passed count.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_validation import run_validation_suite
# Notes    : Any failed check makes all_checks_passed False for non-zero exit.
# ============================================================================

from __future__ import annotations

from lib.simulator_core import Simulator
from lib.simulator_validation_core import (
    clean_zero_check,
    complex_zero_check,
    performance_check,
    run_shared_simulations,
    validation_params,
)
from lib.simulator_validation_integrity import identity_check, integrity_check
from lib.simulator_validation_modes import tracking_modes_check
from lib.simulator_validation_repro import (
    parameter_validation_check,
    reproducibility_check,
)
from lib.simulator_validation_wbc import wbc_behavior_check


def _condition_context(label, params, ctx):
    """Return context labels for one identity/integrity condition."""
    seeds = ctx["seeds"]
    if label == "clean_k16":
        return {
            "n_samples": int(params["n_zero"]), "K": int(params["K_core"]),
            "tracking_mode": "tumor_informed", "regime": "clean",
            "wbc_depth": 0, "seed": int(seeds["clean"]),
        }
    if label == "complex_k16":
        return {
            "n_samples": int(params["n_zero"]), "K": int(params["K_core"]),
            "tracking_mode": "tumor_informed", "regime": "complex",
            "wbc_depth": int(params["wbc_depth_300"]),
            "seed": int(seeds["complex"]),
        }
    return {
        "n_samples": int(params["n_zero"]), "K": int(params["panel_K"]),
        "tracking_mode": "fixed_panel", "regime": "complex",
        "wbc_depth": int(params["wbc_depth_300"]),
        "seed": int(seeds["fixed_panel"]),
    }


def run_validation_suite(config):
    """Run all validation checks and return checks plus seed/summary context."""
    pipeline = config["pipeline"]
    priors = config["priors"]
    sim = Simulator(pipeline, priors)
    params = validation_params(config)
    ctx = run_shared_simulations(sim, params)
    base = params["base_seed"]
    checks = []
    checks.append(clean_zero_check(params, ctx["clean"], ctx["seeds"]["clean"]))
    checks.append(complex_zero_check(
        params, ctx["complex"], ctx["seeds"]["complex"]
    ))
    for label in ("clean_k16", "complex_k16", "fixed_panel_k50"):
        context = _condition_context(label, params, ctx)
        res = ctx["clean"] if label == "clean_k16" else (
            ctx["complex"] if label == "complex_k16" else ctx["fixed_panel"]
        )
        checks.append(identity_check(label, res, context))
        checks.append(integrity_check(label, res, context))
    checks.append(reproducibility_check(sim, params, base))
    checks.append(wbc_behavior_check(sim, pipeline, params, base))
    checks.append(tracking_modes_check(sim, pipeline, params, ctx, base))
    checks.append(parameter_validation_check(sim, pipeline, params, base))
    checks.append(performance_check(
        params, ctx["clean"], ctx["clean_elapsed_s"]
    ))
    n_passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "seed": int(base),
        "params": params,
        "seeds": ctx["seeds"],
        "n_checks": len(checks),
        "n_passed": int(n_passed),
        "n_failed": int(len(checks) - n_passed),
        "all_passed": bool(len(checks) > 0 and n_passed == len(checks)),
    }


def required_check_names():
    """Return the stable ordered list of required validation check names."""
    return [
        "clean_physical_zero_analytical",
        "complex_wbc_physical_zero_analytical",
        "identity_clean_k16",
        "integrity_clean_k16",
        "identity_complex_k16",
        "integrity_complex_k16",
        "identity_fixed_panel_k50",
        "integrity_fixed_panel_k50",
        "seed_reproducibility",
        "wbc_mechanistic_behavior",
        "tracking_modes_and_scenarios",
        "input_and_parameter_validation",
        "performance_benchmark",
    ]
