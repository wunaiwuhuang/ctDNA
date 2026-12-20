#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_report.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build the 05.evaluation validation payload (environment, config
#            and upstream artifact digests, validation spec, checks, summary)
#            with strict finite JSON-safe conversion.
# Inputs   : Loaded evaluation config and validation suite result dict.
# Outputs  : JSON-safe evaluation_validation payload dict.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_report import build_validation_payload
# Notes    : No large matrices are included; only scalar checks/metrics and
#            small synthetic count arrays used for independent verification.
# ============================================================================

from __future__ import annotations

import os
import platform

from scipy.stats import norm

from lib.evaluation import (
    EVALUATION_SEED_OFFSETS,
    THRESHOLD_RULE_DESCRIPTION,
    TRUTH_THEORY_TOLERANCE,
    EvaluationError,
)
from lib.evaluation_fn_core import FNR_IDENTITY_TOLERANCE
from lib.evaluation_fpr import CAL_FPR_TOLERANCE
from lib.evaluation_probit import BOOTSTRAP_PERCENTILES, HETEROZYGOUS_C
from lib.evaluation_probit_core import TRANSITION_HIGH, TRANSITION_LOW
from lib.simulator_common import (
    find_nonfinite,
    iso_utc_now,
    md5_file,
    relative_posix,
    to_builtin,
)

UPSTREAM_ARTIFACTS = (
    ("stage03", "callers_validation.json"),
    ("stage04", "model_metadata.json"),
    ("stage04", "features_ml_validation.json"),
    ("stage04", "m4a_logreg.pkl"),
    ("stage04", "m4b_xgb.json"),
)


def environment_info():
    """Return Python and key scientific library versions for the record."""
    import numpy as np
    import scipy
    import sklearn
    import statsmodels
    import xgboost
    import yaml

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "statsmodels": statsmodels.__version__,
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
    }


def _artifact_record(path, project_root):
    """Return file/relative path/md5/bytes record for an existing input file."""
    if not os.path.isfile(path):
        raise EvaluationError("required upstream artifact missing: {}".format(path))
    return {
        "file": os.path.basename(path),
        "rel_path": relative_posix(path, project_root),
        "md5": md5_file(path),
        "bytes": int(os.path.getsize(path)),
    }


def _upstream_digests(config):
    """Digest stage03/04 artifacts consumed as validation inputs."""
    records = {}
    for stage_key, filename in UPSTREAM_ARTIFACTS:
        path = os.path.join(config[stage_key + "_abs"], filename)
        records[filename] = _artifact_record(path, config["project_root"])
    return records


def _config_record(config):
    """Build config paths, md5s and upstream artifact digests."""
    return {
        "paths_file": config["paths_rel"],
        "paths_md5": config["paths_md5"],
        "pipeline_file": config["pipeline_rel"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_file": config["priors_rel"],
        "priors_md5": config["priors_md5"],
        "workflow_file": config["workflow_file"],
        "workflow_md5": config["workflow_md5"],
        "upstream_artifacts": _upstream_digests(config),
    }


def _validation_spec(config):
    """Build the validation specification block with resolved constants."""
    params = config["params"]
    return {
        "target_fpr": params["target_fpr"],
        "n_calibration_null": params["n_calibration_null"],
        "n_test_null": params["n_test_null"],
        "n_eval_per_grid": params["n_eval_per_grid"],
        "bootstrap_iters": params["bootstrap_iters"],
        "lod_grid_primary_ppm": params["lod_grid_primary_ppm"],
        "lod_grid_extended_ppm": params["lod_grid_extended_ppm"],
        "fpr_validation_band": params["fpr_validation_band"],
        "seeds": {key: int(value) for key, value in params["seeds"].items()},
        "seed_offsets": dict(EVALUATION_SEED_OFFSETS),
        "seed_base": int(params["seed"]),
        "fpr_clean_seeds": {
            "calibration": int(params["seed"]) + 3001,
            "test": int(params["seed"]) + 3002,
            "note": "reuse pre-registered 03.callers clean null offsets",
        },
        "scenario_clean": config["scenario_clean"],
        "scenario_complex": config["scenario_complex"],
        "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
        "probit": {
            "target_response_default": 0.95,
            "target_z_at_default": float(norm.ppf(0.95)),
            "transition_low": TRANSITION_LOW,
            "transition_high": TRANSITION_HIGH,
            "x_transform": "log10(tf_ppm)",
            "heterozygous_c": HETEROZYGOUS_C,
            "equivalent_vaf_conversion": "lod95_ppm * 1e-6 * 0.5 * 100",
            "bootstrap_percentiles": list(BOOTSTRAP_PERCENTILES),
            "bootstrap_method": "within-grid Binomial(n_g, k_g/n_g), linear percentile",
            "fit_method": "custom 2-parameter binomial Probit Fisher scoring",
        },
        "fn": {
            "truth_theory_tolerance": TRUTH_THEORY_TOLERANCE,
            "fnr_identity_tolerance": FNR_IDENTITY_TOLERANCE,
            "simulated_tolerance": 0.05,
            "theory_formula": "exp(-sum_i D_i * f_tumor_i * keep_i)",
            "theory_formula_pre_filter": "exp(-sum_i D_i * f_tumor_i)",
        },
        "fpr_calibration_tolerance": CAL_FPR_TOLERANCE,
    }


def build_validation_payload(config, suite):
    """Assemble the complete evaluation_validation.json payload."""
    generated_at = iso_utc_now()
    checks = to_builtin(suite["checks"])
    bad = find_nonfinite(checks)
    if bad:
        raise EvaluationError(
            "non-finite values in validation checks: {}".format(
                ", ".join(bad[:5])
            )
        )
    check_names = [item["name"] for item in checks]
    payload = {
        "schema_version": "1.0",
        "generated_at": generated_at,
        "run_date": generated_at[:10],
        "environment": environment_info(),
        "seed": int(config["params"]["seed"]),
        "config": _config_record(config),
        "validation_spec": _validation_spec(config),
        "checks": checks,
        "summary": {
            "n_checks": int(suite["n_checks"]),
            "n_passed": int(suite["n_passed"]),
            "n_failed": int(suite["n_failed"]),
            "check_names": check_names,
        },
        "all_passed": bool(suite["all_passed"]),
    }
    return to_builtin(payload)
