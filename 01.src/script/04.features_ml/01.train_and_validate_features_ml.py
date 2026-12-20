#!/usr/bin/env python3
# ============================================================================
# File     : 01.train_and_validate_features_ml.py
# Stage    : 04.features_ml (01.src/script/04.features_ml/)
# Purpose  : Train M4a (L2 logistic regression) and M4b (XGBoost) on B8
#            features from independent mild OOD training cohorts, persist
#            models/metadata, run the 6-check validation suite and write
#            05.results/04.features_ml/features_ml_validation.json.
# Inputs   : $PROJECT_ROOT, $RUN, paths_<host>.yaml, pipeline.yaml, priors.
# Outputs  : m4a_logreg.pkl, m4b_xgb.json, model_metadata.json,
#            features_ml_validation.json and $RUN/artifacts.txt; exits non-zero
#            if any validation check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 04.features_ml \
#            01.train_and_validate_features_ml.py
# Notes    : Training/labels use only training simulator truth.tf; features
#            and model scores read only the five observation-layer keys.
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.callers_config import require_project_and_run_dirs
from lib.features_common import FeatureMLError
from lib.features_config import MODEL_FILES, load_feature_ml_config
from lib.ml import train_and_save_m4_models
from lib.ml_validation import run_validation_suite
from lib.ml_validation_report import build_validation_payload
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    md5_file,
    relative_posix,
    write_artifacts,
)


def _print_training_summary(train_result):
    """Print training counts, timings and artifact digests."""
    info = train_result["train_info"]
    metadata = train_result["metadata"]
    print(
        "training: total={} negative={} positive={} elapsed_s={} "
        "feature_elapsed_s={}".format(
            info["label_counts"]["total"],
            info["label_counts"]["negative"],
            info["label_counts"]["positive"],
            info["total_training_elapsed_s"],
            info["feature_extraction_elapsed_s"],
        )
    )
    for model_id in ("M4a", "M4b"):
        art = train_result["artifacts"][model_id]
        spec = metadata["model_specs"][model_id]
        metrics = spec["training_metrics"]
        print(
            "{}: fit_s={} train_auc={:.6f} logloss={:.6f} file={} "
            "md5={} bytes={}".format(
                model_id,
                spec["elapsed_fit_s"],
                metrics["roc_auc"],
                metrics["log_loss"],
                art["file"],
                art["md5"],
                art["bytes"],
            )
        )
    meta_art = train_result["metadata_artifact"]
    print(
        "metadata: file={} md5={} bytes={}".format(
            meta_art["file"], meta_art["md5"], meta_art["bytes"]
        )
    )


def _print_fpr_summary(payload):
    """Print thresholds and calibration/test FPR evidence per model."""
    checks = {item["name"]: item for item in payload["checks"]}
    fpr = checks.get("independent_calibration_and_test_fpr", {})
    models = fpr.get("metrics", {}).get("models", {})
    for model_id in ("M4a", "M4b"):
        item = models.get(model_id, {})
        if item:
            print(
                "{}: threshold={:.12g} fpr_cal={:.6f} fpr_test={:.6f} "
                "in_band={} elapsed_s={}".format(
                    model_id,
                    item.get("threshold", float("nan")),
                    item.get("calibration_fpr", float("nan")),
                    item.get("test_fpr", float("nan")),
                    item.get("test_fpr_in_band"),
                    item.get("elapsed_total_s"),
                )
            )


def _print_validation_summary(payload, target_path, project_root):
    """Print check outcomes, key metrics and validation artifact digest."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    _print_fpr_summary(payload)
    checks = {item["name"]: item for item in payload["checks"]}
    perm = checks.get("permutation_invariance", {}).get("metrics", {})
    print(
        "permutation_max_abs_diff={} sanity={}".format(
            perm.get("max_abs_diff"),
            checks.get("model_validity_and_data_checks", {})
            .get("metrics", {})
            .get("sanity_auc", {})
            .get("models"),
        )
    )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"],
            payload["summary"]["n_passed"],
            payload["summary"]["n_failed"],
            payload["all_passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path),
            os.path.getsize(target_path),
        )
    )


def main():
    """Train models, run validation suite, write JSON/artifacts and enforce."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_feature_ml_config(project_root)
    train_result = train_and_save_m4_models(config)
    _print_training_summary(train_result)
    suite = run_validation_suite(config, train_result)
    payload = build_validation_payload(config, train_result, suite)
    target = os.path.join(config["stage04_abs"], MODEL_FILES["validation"])
    atomic_write_json(target, payload, config["temp_abs"])
    rel_paths = [
        config["model_paths"]["M4a"],
        config["model_paths"]["M4b"],
        config["model_paths"]["metadata"],
        config["model_paths"]["validation"],
    ]
    write_artifacts(run_dir, rel_paths)
    _print_validation_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise FeatureMLError(
            "features_ml validation failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FeatureMLError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
