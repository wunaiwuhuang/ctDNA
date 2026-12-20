#!/usr/bin/env python3
# ============================================================================
# File     : simulator_params.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Validate and resolve simulator request parameters (dimensions,
#            seed, tf/input_ng vectors, UMI/error channels, tracking/regime,
#            overdispersion kappa, depth Gamma shape, channel mode).
# Inputs   : pipeline mapping and user simulate() arguments.
# Outputs  : Resolved parameter dictionaries / numpy vectors or SimulatorError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_params import resolve_core_request
# Notes    : Defaults come from pipeline.yaml; no numeric defaults duplicated.
# ============================================================================

from __future__ import annotations

import numbers

import numpy as np

from lib.simulator_common import SimulatorError
from lib.simulator_config import SIMULATOR_CHANNEL_ORDER


def is_number(value):
    """Return True for a finite/non-bool real numeric scalar."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def require_positive_int(value, name):
    """Validate a positive integer (bool rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise SimulatorError("{} must be a positive integer".format(name))
    value = int(value)
    if value <= 0:
        raise SimulatorError("{} must be a positive integer".format(name))
    return value


def require_nonneg_int(value, name):
    """Validate a nonnegative integer (bool rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise SimulatorError("{} must be a nonnegative integer".format(name))
    value = int(value)
    if value < 0:
        raise SimulatorError("{} must be a nonnegative integer".format(name))
    return value


def resolve_seed(seed, fallback_seed, fallback_origin):
    """Return (seed_int, source) from an explicit seed or class default."""
    if seed is None:
        return int(fallback_seed), str(fallback_origin)
    if isinstance(seed, bool) or not isinstance(seed, numbers.Integral):
        raise SimulatorError("seed must be a nonnegative integer")
    seed_int = int(seed)
    if seed_int < 0:
        raise SimulatorError("seed must be a nonnegative integer")
    return seed_int, "explicit"


def vector_param(value, n_samples, name, default=None, minimum=0.0,
                 strict_min=False):
    """Coerce a scalar or length-n_samples array parameter and validate range."""
    if value is None:
        value = default
    try:
        raw = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise SimulatorError("{} must be numeric: {}".format(name, exc))
    if raw.ndim == 0:
        raw = np.full(int(n_samples), float(raw), dtype=np.float64)
    elif raw.ndim == 1 and raw.shape[0] == int(n_samples):
        raw = raw.copy()
    else:
        raise SimulatorError(
            "{} must be a scalar or length-{} vector".format(name, n_samples)
        )
    if not np.all(np.isfinite(raw)):
        raise SimulatorError("{} must be finite".format(name))
    if strict_min:
        if np.any(raw <= minimum):
            raise SimulatorError("{} must be > {}".format(name, minimum))
    elif np.any(raw < minimum):
        raise SimulatorError("{} must be >= {}".format(name, minimum))
    return np.ascontiguousarray(raw, dtype=np.float64)


def summarize_vector(vec, include_positive=False):
    """Build a JSON-safe summary for a sample-level numeric vector."""
    if vec.size == 0:
        return {}
    if np.all(vec == vec[0]) and not include_positive:
        return float(vec[0])
    out = {
        "min": float(vec.min()),
        "max": float(vec.max()),
        "mean": float(vec.mean()),
        "n_samples": int(vec.size),
    }
    if include_positive:
        out["n_positive"] = int(np.count_nonzero(vec > 0.0))
    return out


def error_table(pipeline, umi_mode):
    """Return ordered channel error rates for a UMI chemistry as ndarray."""
    errors = pipeline["error_channels"].get(umi_mode)
    if not isinstance(errors, dict):
        raise SimulatorError("error_channels missing umi_mode: {}".format(umi_mode))
    rates = []
    for channel in SIMULATOR_CHANNEL_ORDER:
        if channel not in errors:
            raise SimulatorError(
                "error_channels.{} missing {}".format(umi_mode, channel)
            )
        value = errors[channel]
        if not is_number(value):
            raise SimulatorError(
                "error rate must be numeric: {}/{}".format(umi_mode, channel)
            )
        value = float(value)
        if not np.isfinite(value) or value <= 0.0 or value >= 1.0:
            raise SimulatorError(
                "error rate must lie in (0,1): {}/{}".format(umi_mode, channel)
            )
        rates.append(value)
    return np.asarray(rates, dtype=np.float64)


def resolve_umi(pipeline, umi_mode):
    """Resolve UMI mode, conversion efficiency and channel error table."""
    if umi_mode is None:
        exp = pipeline.get("experiments", {}).get("exp1", {})
        core = exp.get("core") if isinstance(exp, dict) else None
        if isinstance(core, dict) and "umi_mode" in core:
            umi_mode = core["umi_mode"]
        else:
            raise SimulatorError("cannot resolve default umi_mode from pipeline")
    if not isinstance(umi_mode, str) or umi_mode not in ("sscs", "duplex"):
        raise SimulatorError("umi_mode must be 'sscs' or 'duplex'")
    conversion = pipeline["simulator"].get("conversion_efficiency")
    if not isinstance(conversion, dict) or umi_mode not in conversion:
        raise SimulatorError(
            "conversion_efficiency missing umi_mode: {}".format(umi_mode)
        )
    eta = conversion[umi_mode]
    if not is_number(eta) or not np.isfinite(float(eta)):
        raise SimulatorError("conversion_efficiency must be finite numeric")
    eta = float(eta)
    if eta <= 0.0 or eta > 1.0:
        raise SimulatorError("conversion_efficiency must lie in (0,1]")
    return umi_mode, eta, error_table(pipeline, umi_mode)


def resolve_tracking(pipeline, tracking_mode):
    """Resolve and validate tracking_mode against pipeline tracking_modes."""
    allowed = list(pipeline["simulator"]["tracking_modes"])
    if tracking_mode is None:
        tracking_mode = allowed[0]
    valid = ("tumor_informed", "fixed_panel")
    if tracking_mode not in valid or tracking_mode not in allowed:
        raise SimulatorError("unsupported tracking_mode: {}".format(tracking_mode))
    return str(tracking_mode)


def resolve_regime(regime):
    """Resolve and validate the overdispersion/CHIP scenario regime."""
    if regime is None:
        regime = "clean"
    if not isinstance(regime, str) or regime not in (
        "clean", "complex", "mild", "residual"
    ):
        raise SimulatorError("unsupported regime: {}".format(regime))
    return regime


def resolve_kappa(pipeline, requested, regime):
    """Resolve overdispersion kappa ('auto' maps regime to pipeline values)."""
    overdispersion = pipeline["overdispersion"]
    if isinstance(requested, str):
        if requested != "auto":
            raise SimulatorError("overdispersion_kappa string must be 'auto'")
        key = "clean" if regime == "residual" else regime
        if key not in overdispersion:
            raise SimulatorError(
                "pipeline overdispersion missing regime key: {}".format(key)
            )
        value = overdispersion[key]
        if value is None:
            return None, "auto({}->null)".format(key)
        if not is_number(value) or not np.isfinite(float(value)) or float(value) <= 0.0:
            raise SimulatorError("pipeline overdispersion value must be null or > 0")
        return float(value), "auto({})".format(key)
    if requested is None:
        return None, "explicit_null"
    if not is_number(requested) or not np.isfinite(float(requested)):
        raise SimulatorError("overdispersion_kappa must be 'auto', null or > 0")
    if float(requested) <= 0.0:
        raise SimulatorError("overdispersion_kappa must be > 0 or null")
    return float(requested), "explicit"


def resolve_depth_gamma(pipeline, depth_gamma_shape):
    """Resolve optional Gamma depth shape (None means pipeline default)."""
    sim_cfg = pipeline["simulator"]
    if depth_gamma_shape is None:
        value = sim_cfg.get("depth_gamma_shape")
    else:
        value = depth_gamma_shape
    if value is None:
        return None
    if not is_number(value) or not np.isfinite(float(value)) or float(value) <= 0.0:
        raise SimulatorError("depth_gamma_shape must be null or finite > 0")
    return float(value)


def resolve_channel_mode(channel_mode, tracking_mode):
    """Return effective channel mode (auto maps by tracking_mode)."""
    if channel_mode is None:
        channel_mode = "auto"
    if channel_mode not in ("auto", "per_sample", "per_locus"):
        raise SimulatorError("channel_mode must be auto, per_sample or per_locus")
    if channel_mode == "auto":
        return "per_sample" if tracking_mode == "tumor_informed" else "per_locus"
    return channel_mode


def resolve_core_request(pipeline, defaults, n_samples, K, tf, seed, input_ng,
                         umi_mode, tracking_mode, regime, overdispersion_kappa,
                         channel_mode, depth_gamma_shape):
    """Resolve dimensions, seed, vectors, modes and channel parameters."""
    n_samples = require_positive_int(n_samples, "n_samples")
    K = require_positive_int(K, "K")
    seed_int, seed_source = resolve_seed(
        seed, defaults["seed"], defaults["seed_origin"]
    )
    tf_vec = vector_param(tf, n_samples, "tf", minimum=0.0)
    if np.any(tf_vec >= 1.0):
        raise SimulatorError("tf must be < 1")
    input_vec = vector_param(
        input_ng, n_samples, "input_ng", default=defaults["default_input_ng"],
        minimum=0.0,
    )
    umi, eta, errors = resolve_umi(pipeline, umi_mode)
    tracking = resolve_tracking(pipeline, tracking_mode)
    regime = resolve_regime(regime)
    if tracking == "fixed_panel" and regime == "residual":
        raise SimulatorError(
            "regime='residual' is only supported for tumor_informed"
        )
    kappa, kappa_requested = resolve_kappa(pipeline, overdispersion_kappa, regime)
    effective_channel_mode = resolve_channel_mode(channel_mode, tracking)
    gamma_shape = resolve_depth_gamma(pipeline, depth_gamma_shape)
    return {
        "n_samples": n_samples,
        "K": K,
        "seed": seed_int,
        "seed_source": seed_source,
        "tf_vec": tf_vec,
        "input_vec": input_vec,
        "umi_mode": umi,
        "eta": eta,
        "error_table": errors,
        "tracking_mode": tracking,
        "regime": regime,
        "kappa": kappa,
        "kappa_requested": kappa_requested,
        "channel_mode_effective": effective_channel_mode,
        "channel_mode_requested": "auto" if channel_mode is None else channel_mode,
        "depth_gamma_shape": gamma_shape,
    }
