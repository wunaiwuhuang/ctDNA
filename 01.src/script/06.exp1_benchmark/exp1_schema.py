#!/usr/bin/env python3
# ============================================================================
# File     : exp1_schema.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Table column schemas, locked governance/upstream digests,
#            stage06 path resolution, artifact records, environment versions
#            and simulator meta summaries for the Exp1 production run.
# Inputs   : Evaluation config context, simulator meta, artifact paths.
# Outputs  : Schema constants and JSON-safe provenance records.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_schema import EXP1A_COLUMNS, verify_governance_and_collect_upstream
# Notes    : Stage-local helper; shared lib/* modules are never modified.
# ============================================================================

from __future__ import annotations

import os

import numpy as np

from lib.simulator_common import md5_file, relative_posix, to_builtin
from exp1_common import StageError

EXP1A_COLUMNS = (
    "experiment", "regime", "model", "K", "input_ng", "umi_mode",
    "n_calibration_null", "n_test_null", "n_eval_per_grid", "target_fpr",
    "empirical_fpr_calibration", "empirical_fpr_test", "lod95_ppm",
    "lod95_ci_low_ppm", "lod95_ci_high_ppm", "equivalent_vaf_pct",
    "lod95_status", "probit_beta0", "probit_beta1", "probit_converged",
    "threshold_rule", "notes",
)

EXP1B_COLUMNS = (
    "experiment", "K", "input_ng", "umi_mode", "model",
    "n_eval_per_grid", "lod95_ppm", "lod95_ci_low_ppm",
    "lod95_ci_high_ppm", "lod95_status", "notes",
)

CALIBRATION_COLUMNS = (
    "experiment", "regime", "K", "input_ng", "umi_mode", "model",
    "n_calibration_null", "n_test_null", "target_fpr", "calibration_fp",
    "empirical_fpr_calibration", "threshold", "threshold_rule",
    "calibration_seed", "test_seed", "validation_band_low",
    "validation_band_high", "empirical_fpr_test", "test_in_band",
    "fpr_band_status", "notes",
)

GOVERNANCE_MD5 = {
    "paths_md5": "4594b9f9b03b00a017d561d5a97e8623",
    "pipeline_md5": "972b5590a4537c1166b98d1e0caacfca",
    "priors_md5": "e3f7bd694df2d0b14adb172853525410",
    "workflow_md5": "44e5e1930de3419668e700f597146728",
}

UPSTREAM_ARTIFACT_SPECS = (
    ("callers_validation.json", "stage03_abs", "callers_validation.json",
     "2ef8ba823862c58c4396bd1824f88bfc"),
    ("model_metadata.json", "stage04_abs", "model_metadata.json",
     "c9acc2624f41bb9ee1f33b8967d314b8"),
    ("features_ml_validation.json", "stage04_abs",
     "features_ml_validation.json",
     "3e24d129f63733c16b1477dc4a11dac6"),
    ("m4a_logreg.pkl", "stage04_abs", "m4a_logreg.pkl",
     "2f28af5ec79905f9076c89932ddb93aa"),
    ("m4b_xgb.json", "stage04_abs", "m4b_xgb.json",
     "1b30ec57c4454eaca494de424d6efbe4"),
    ("evaluation_validation.json", "stage05_abs", "evaluation_validation.json",
     "967da1b5fcc58a48908af70126c69a86"),
    ("evaluation_verification.json", "stage05_abs",
     "evaluation_verification.json",
     "9ed6d1a88e09969ed3cc2d197059ba68"),
)


def resolve_stage06_dirs(config):
    """Return project-relative and absolute paths of the stage06 results dir."""
    stages = config.get("paths", {}).get("stages")
    name = stages.get("06") if isinstance(stages, dict) else None
    if not isinstance(name, str) or not name:
        raise StageError("paths config lacks stages.06 mapping")
    results_rel = config.get("results_rel")
    if not isinstance(results_rel, str) or not results_rel:
        raise StageError("config lacks results_rel")
    rel = results_rel + "/" + name
    abs_path = os.path.join(config["project_root"], rel)
    if not os.path.isdir(abs_path):
        raise StageError("stage06 results directory missing: {}".format(rel))
    return rel, os.path.abspath(abs_path)


def verify_governance_and_collect_upstream(config):
    """Check locked governance md5s and collect upstream artifact digests."""
    root = config["project_root"]
    config_record = {
        "paths_file": config["paths_rel"],
        "paths_md5": config["paths_md5"],
        "pipeline_file": config["pipeline_rel"],
        "pipeline_md5": config["pipeline_md5"],
        "priors_file": config["priors_rel"],
        "priors_md5": config["priors_md5"],
        "workflow_file": config["workflow_file"],
        "workflow_md5": config["workflow_md5"],
    }
    for key, expected in GOVERNANCE_MD5.items():
        actual = config_record.get(key)
        if actual != expected:
            raise StageError(
                "governance md5 mismatch for {}: expected {} got {}".format(
                    key, expected, actual
                )
            )
    upstream = {}
    for name, dir_key, filename, expected_md5 in UPSTREAM_ARTIFACT_SPECS:
        base = config.get(dir_key)
        if not isinstance(base, str) or not os.path.isdir(base):
            raise StageError("upstream directory missing for {}".format(name))
        path = os.path.join(base, filename)
        if not os.path.isfile(path):
            raise StageError("upstream artifact missing: {}".format(name))
        actual_md5 = md5_file(path)
        if actual_md5 != expected_md5:
            raise StageError(
                "upstream artifact {} md5 mismatch: expected {} got {}".format(
                    name, expected_md5, actual_md5
                )
            )
        upstream[name] = {
            "file": filename,
            "rel_path": relative_posix(path, root),
            "md5": actual_md5,
            "bytes": int(os.path.getsize(path)),
        }
    config_record["upstream_artifacts"] = upstream
    return config_record


def artifact_record(path, project_root, rows=None):
    """Return a JSON-safe artifact record with md5, bytes and optional rows."""
    if not os.path.isfile(path):
        raise StageError("artifact file missing: {}".format(path))
    record = {
        "file": os.path.basename(path),
        "rel_path": relative_posix(path, project_root),
        "md5": md5_file(path),
        "bytes": int(os.path.getsize(path)),
    }
    if rows is not None:
        record["rows"] = int(rows)
    return record


def environment_versions():
    """Return Python and key library versions (matplotlib imported lazily)."""
    import platform

    import matplotlib
    import scipy
    import sklearn
    import xgboost
    import yaml

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "yaml": getattr(yaml, "__version__", "unknown"),
        "matplotlib": matplotlib.__version__,
    }


def meta_summary(meta, extra_keys=None):
    """Extract a compact JSON-safe simulator meta summary."""
    keys = [
        "schema_version", "n_samples", "K", "input_ng", "umi_mode",
        "tracking_mode", "regime", "overdispersion_kappa",
        "overdispersion_kappa_requested", "overdispersion_pipeline",
        "chip", "wbc", "conversion_efficiency", "hge_per_ng", "clonality",
        "channel_mode_effective", "channel_source", "channel_error_rates",
        "depth_gamma_shape", "depth_gamma_applied", "rng",
        "main_analysis_wbc_mode", "parametric_wbc_scope",
        "truth_layer_separate",
    ]
    if extra_keys:
        keys.extend(extra_keys)
    out = {}
    for key in keys:
        if key in meta:
            out[key] = to_builtin(meta[key])
    return out
