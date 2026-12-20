#!/usr/bin/env python3
# ============================================================================
# File     : simulator.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Stable public facade for the 02.simulator shared library. Exports
#            Simulator, load_simulator, load_simulator_config,
#            build_fixed_panel_metadata, field-name constants and SimulatorError.
# Inputs   : pipeline.yaml, paths_<host>.yaml and priors.json (read-only).
# Outputs  : In-memory simulation results {'obs', 'truth', 'meta'}.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator import load_simulator
#            sim = load_simulator()
#            result = sim.simulate(n_samples=1000, K=16, tf=100e-6, seed=202604)
#            obs, truth, meta = result["obs"], result["truth"], result["meta"]
# Notes    : Pass only result["obs"] to callers/feature code; truth is for
#            evaluation modules only. No truth key is ever present in obs.
# ============================================================================

from lib.simulator_common import SimulatorError
from lib.simulator_config import (
    SIMULATOR_CHANNEL_ORDER,
    build_fixed_panel_metadata,
    load_simulator,
    load_simulator_config,
)
from lib.simulator_core import Simulator
from lib.simulator_layers import (
    OBS_FIELD_NAMES,
    TRUTH_EXTRA_FIELDS,
    TRUTH_REQUIRED_FIELDS,
)

__all__ = [
    "Simulator",
    "SimulatorError",
    "OBS_FIELD_NAMES",
    "TRUTH_REQUIRED_FIELDS",
    "TRUTH_EXTRA_FIELDS",
    "SIMULATOR_CHANNEL_ORDER",
    "build_fixed_panel_metadata",
    "load_simulator",
    "load_simulator_config",
]
