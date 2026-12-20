#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_meta.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independent verification of exp1_metadata.json, artifact md5/
#            bytes, figure signatures, scenario semantics and workspace
#            hygiene (no bytecode/part files, temp dir only README.md).
# Inputs   : Evaluation config, stage06 stable artifacts.
# Outputs  : Check result dict {passed, summary, metrics} for 02 verifier.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_meta import check_metadata_and_artifacts
# Notes    : Digests are computed independently with hashlib.
# ============================================================================

from __future__ import annotations

import hashlib
import os

from lib.callers import MODEL_IDS
from lib.simulator_common import SimulatorError, load_json_strict
from exp1_verify_parse import (
    column_dicts,
    parse_exp1a_row,
    parse_exp1b_row,
    read_csv_table,
)

EXPECTED_ARTIFACT_NAMES = (
    "exp1_lod95.csv",
    "exp1b_sensitivity.csv",
    "exp1_calibration_fpr.csv",
    "exp1_counts.json",
    "exp1_lod95.png",
    "exp1_lod95.pdf",
    "exp1b_sensitivity.png",
    "exp1b_sensitivity.pdf",
)
METADATA_REQUIRED_KEYS = (
    "schema_version", "generated_at", "run_date", "stage", "experiment",
    "producer_run_id", "seed", "environment", "config", "evaluation_params",
    "scenarios", "exp1b_scope", "seeds", "optimization", "timings_seconds",
    "exp1a_calibration", "exp1a_fpr_band", "exp1a_fpr_band_violations",
    "exp1a_fpr_test_all_in_band", "exp1b_calibration_summary", "probit",
    "row_counts", "artifacts", "notes",
)
ALLOWED_TOP_LEVEL = set(EXPECTED_ARTIFACT_NAMES) | {
    "exp1_metadata.json", "exp1_verification.json", "runs", "README.md",
}


def file_digest(path):
    """Return (md5, bytes) independently using hashlib."""
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1048576)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest(), int(os.path.getsize(path))


def load_metadata(stage06_abs):
    """Load exp1_metadata.json strictly, converting errors to ValueError."""
    path = os.path.join(stage06_abs, "exp1_metadata.json")
    try:
        return load_json_strict(path, "exp1_metadata.json")
    except SimulatorError as exc:
        raise ValueError(str(exc)) from exc


def _check_config_and_params(config, metadata):
    """Validate metadata config digests and evaluation parameter snapshot."""
    errors = []
    recorded = metadata.get("config", {})
    expected_pairs = (
        ("paths_md5", config["paths_md5"], config["paths_rel"]),
        ("pipeline_md5", config["pipeline_md5"], config["pipeline_rel"]),
        ("priors_md5", config["priors_md5"], config["priors_rel"]),
        ("workflow_md5", config["workflow_md5"], config["workflow_file"]),
    )
    for key, actual, rel_file in expected_pairs:
        if recorded.get(key) != actual:
            errors.append("metadata config {} mismatch".format(key))
        file_key = key.replace("_md5", "_file")
        if recorded.get(file_key) != rel_file:
            errors.append("metadata config {} mismatch".format(file_key))
    upstream = recorded.get("upstream_artifacts", {})
    root = config["project_root"]
    for name, record in upstream.items():
        path = os.path.join(root, record.get("rel_path", ""))
        if not os.path.isfile(path):
            errors.append("upstream artifact missing: {}".format(name))
            continue
        md5, size = file_digest(path)
        if record.get("md5") != md5 or int(record.get("bytes", -1)) != size:
            errors.append("upstream artifact digest mismatch: {}".format(name))
    if len(upstream) < 7:
        errors.append("metadata upstream artifacts incomplete")
    params = metadata.get("evaluation_params", {})
    cfg_params = config["params"]
    for key in ("target_fpr", "n_calibration_null", "n_test_null",
                "n_eval_per_grid", "bootstrap_iters"):
        if params.get(key) != cfg_params.get(key):
            errors.append("metadata evaluation_params {} mismatch".format(key))
    if params.get("lod_grid_primary_ppm") != [
        float(v) for v in cfg_params["lod_grid_primary_ppm"]
    ]:
        errors.append("metadata LoD grid mismatch")
    if params.get("fpr_validation_band") != [
        float(v) for v in cfg_params["fpr_validation_band"]
    ]:
        errors.append("metadata FPR band mismatch")
    return errors


def _check_clean_scenario(config, entry):
    """Validate clean scenario and simulator meta summary semantics."""
    errors = []
    pipeline = config["pipeline"]
    expected = config["scenario_clean"]
    scenario = entry.get("scenario", {})
    for key in ("K", "input_ng", "umi_mode", "tracking_mode", "regime",
                "wbc_depth", "kappa"):
        if scenario.get(key) != expected[key]:
            errors.append("clean.{} mismatch".format(key))
    meta = entry.get("simulator_meta_summary", {})
    chip = meta.get("chip", {})
    wbc = meta.get("wbc", {})
    if chip.get("sample_prevalence") != float(
        pipeline["chip"]["tumor_informed_clean_prevalence"]
    ):
        errors.append("clean chip prevalence mismatch")
    if wbc.get("wbc_depth") != 0 or meta.get("overdispersion_kappa") is not None:
        errors.append("clean wbc/kappa mismatch")
    return errors


def _check_complex_scenario(config, entry):
    """Validate complex scenario and simulator meta summary semantics."""
    errors = []
    pipeline = config["pipeline"]
    expected = config["scenario_complex"]
    scenario = entry.get("scenario", {})
    for key in ("K", "input_ng", "umi_mode", "tracking_mode", "regime",
                "wbc_depth", "kappa"):
        if scenario.get(key) != expected[key]:
            errors.append("complex.{} mismatch".format(key))
    meta = entry.get("simulator_meta_summary", {})
    chip = meta.get("chip", {})
    wbc = meta.get("wbc", {})
    if chip.get("sample_prevalence") != float(
        pipeline["chip"]["exp1_complex_sample_prevalence"]
    ):
        errors.append("complex chip prevalence mismatch")
    if int(chip.get("max_clones_per_sample", -1)) != 1:
        errors.append("complex chip max clones mismatch")
    if chip.get("vaf_range") != [
        float(v) for v in pipeline["chip"]["vaf_range_exp1"]
    ]:
        errors.append("complex chip vaf range mismatch")
    if wbc.get("wbc_depth") != 300 or wbc.get("wbc_min_support") != 2:
        errors.append("complex wbc mismatch")
    if meta.get("overdispersion_kappa") != float(
        pipeline["overdispersion"]["complex"]
    ):
        errors.append("complex kappa mismatch")
    return errors


def _check_exp1b_scope(config, scope):
    """Validate Exp1B scope block against pipeline expansion grid."""
    errors = []
    secondary = config["pipeline"]["experiments"]["exp1"]["expansion_secondary"]
    if scope.get("K_grid") != [int(v) for v in secondary["K_grid"]]:
        errors.append("exp1b K_grid mismatch")
    if scope.get("input_ng_grid") != [
        float(v) for v in secondary["input_ng_grid"]
    ]:
        errors.append("exp1b input_ng_grid mismatch")
    if scope.get("umi_modes") != [str(v) for v in secondary["umi_modes"]]:
        errors.append("exp1b umi_modes mismatch")
    if scope.get("regime") != "clean" or scope.get("tracking_mode") != "tumor_informed":
        errors.append("exp1b baseline scenario mismatch")
    if scope.get("wbc_depth") != 0 or scope.get("kappa") is not None:
        errors.append("exp1b baseline wbc/kappa mismatch")
    if scope.get("reduction_applied") is not False:
        errors.append("exp1b reduction flag mismatch")
    n_conditions = (
        len(secondary["K_grid"]) * len(secondary["input_ng_grid"])
        * len(secondary["umi_modes"])
    )
    if int(scope.get("n_conditions", -1)) != n_conditions:
        errors.append("exp1b n_conditions mismatch")
    if int(scope.get("n_rows", -1)) != n_conditions * len(MODEL_IDS):
        errors.append("exp1b n_rows mismatch")
    if scope.get("test_null_used") is not False:
        errors.append("exp1b test_null_used mismatch")
    return errors


def _check_scenario_semantics(config, metadata):
    """Validate clean/complex scenario and Exp1B scope semantics vs pipeline."""
    scenarios = metadata.get("scenarios", {})
    errors = []
    errors.extend(_check_clean_scenario(config, scenarios.get("clean", {})))
    errors.extend(_check_complex_scenario(config, scenarios.get("complex", {})))
    errors.extend(_check_exp1b_scope(config, metadata.get("exp1b_scope", {})))
    return errors


def _check_artifact_records(config, stage06_abs, metadata):
    """Validate metadata artifact digests and figure file validity."""
    errors = []
    root = config["project_root"]
    records = metadata.get("artifacts", {})
    for name in EXPECTED_ARTIFACT_NAMES:
        record = records.get(name)
        if not isinstance(record, dict):
            errors.append("metadata missing artifact record {}".format(name))
            continue
        path = os.path.join(stage06_abs, name)
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            errors.append("artifact missing/empty on disk: {}".format(name))
            continue
        md5, size = file_digest(path)
        if record.get("md5") != md5 or int(record.get("bytes", -1)) != size:
            errors.append("artifact md5/bytes mismatch: {}".format(name))
        expected_rel = os.path.join(
            os.path.relpath(stage06_abs, root), name
        ).replace(os.sep, "/")
        if record.get("rel_path") != expected_rel:
            errors.append("artifact rel_path mismatch: {}".format(name))
        if name.endswith(".png"):
            with open(path, "rb") as handle:
                if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                    errors.append("PNG signature invalid: {}".format(name))
        if name.endswith(".pdf"):
            with open(path, "rb") as handle:
                if not handle.read(5).startswith(b"%PDF"):
                    errors.append("PDF signature invalid: {}".format(name))
    return errors


def _hygiene_errors(config, stage06_abs):
    """Check workspace hygiene: no bytecode/part files, temp only README."""
    errors = []
    entries = sorted(os.listdir(stage06_abs))
    unexpected = [name for name in entries if name not in ALLOWED_TOP_LEVEL]
    if unexpected:
        errors.append("unexpected stage06 entries: {}".format(unexpected[:5]))
    bad_files = []
    bad_dirs = []
    for base in (
        stage06_abs,
        os.path.join(
            config["project_root"], "01.src", "script", "06.exp1_benchmark"
        ),
    ):
        if not os.path.isdir(base):
            continue
        for root_dir, dirs, files in os.walk(base):
            for dirname in dirs:
                if dirname == "__pycache__":
                    bad_dirs.append(os.path.join(root_dir, dirname))
            for filename in files:
                if filename.endswith((".pyc", ".pyo", ".part")):
                    bad_files.append(os.path.join(root_dir, filename))
    if bad_dirs or bad_files:
        errors.append(
            "bytecode/part files found: {} {}".format(
                bad_dirs[:2], bad_files[:2]
            )
        )
    temp_dir = config["temp_abs"]
    temp_entries = sorted(os.listdir(temp_dir)) if os.path.isdir(temp_dir) else []
    bad_temp = [
        name for name in temp_entries
        if name in ("mpl_exp1", "exp1_smoke_stage", "exp1_smoke_run")
        or name.endswith((".part", ".pyc", ".pyo"))
    ]
    if bad_temp or "README.md" not in temp_entries:
        errors.append("99.temp hygiene issue: {}".format(bad_temp or temp_entries))
    return errors


def _metadata_consistency_errors(config, stage06_abs, metadata):
    """Check metadata row counts, timings, statuses and calibration summary."""
    errors = []
    header_a, rows_a = read_csv_table(
        os.path.join(stage06_abs, "exp1_lod95.csv"), "exp1_lod95.csv"
    )
    header_b, rows_b = read_csv_table(
        os.path.join(stage06_abs, "exp1b_sensitivity.csv"),
        "exp1b_sensitivity.csv"
    )
    header_c, rows_c = read_csv_table(
        os.path.join(stage06_abs, "exp1_calibration_fpr.csv"),
        "exp1_calibration_fpr.csv",
    )
    row_counts = metadata.get("row_counts", {})
    if int(row_counts.get("exp1a", -1)) != len(rows_a):
        errors.append("metadata row_counts.exp1a mismatch")
    if int(row_counts.get("exp1b", -1)) != len(rows_b):
        errors.append("metadata row_counts.exp1b mismatch")
    if int(row_counts.get("exp1_calibration_fpr", -1)) != len(rows_c):
        errors.append("metadata row_counts.calibration mismatch")
    timings = metadata.get("timings_seconds", {})
    for key in ("exp1a_total", "exp1b_total", "total_production"):
        value = timings.get(key)
        if not isinstance(value, (int, float)) or value <= 0.0:
            errors.append("metadata timing {} invalid".format(key))
    if len(timings.get("exp1b_conditions", [])) != int(
        metadata.get("exp1b_scope", {}).get("n_conditions", -1)
    ):
        errors.append("metadata exp1b condition timings count mismatch")
    parsed_a = [
        parse_exp1a_row(row, config, "exp1a row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_a, rows_a))
    ]
    parsed_b = [
        parse_exp1b_row(row, config, "exp1b row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_b, rows_b))
    ]
    status_counts = metadata.get("probit", {}).get("status_counts", {})
    for tag, parsed in (("exp1a", parsed_a), ("exp1b", parsed_b)):
        counts = {}
        for row in parsed:
            counts[row["lod95_status"]] = counts.get(row["lod95_status"], 0) + 1
        if counts != status_counts.get(tag):
            errors.append("metadata status_counts.{} mismatch".format(tag))
    cache = metadata.get("optimization", {}).get("shared_b8_feature_cache", {})
    if cache.get("enabled") is not True:
        errors.append("metadata feature cache flag missing")
    if not metadata.get("notes"):
        errors.append("metadata notes empty")
    return errors


def check_metadata_and_artifacts(config, stage06_abs):
    """Verify metadata/artifact digests, figures and workspace hygiene."""
    metadata = load_metadata(stage06_abs)
    for key in METADATA_REQUIRED_KEYS:
        if key not in metadata:
            raise ValueError("metadata missing key {}".format(key))
    if metadata.get("schema_version") != "1.0":
        raise ValueError("metadata schema_version mismatch")
    if int(metadata.get("seed", -1)) != int(config["params"]["seed"]):
        raise ValueError("metadata seed mismatch")
    errors = []
    errors.extend(_check_config_and_params(config, metadata))
    errors.extend(_check_scenario_semantics(config, metadata))
    errors.extend(_check_artifact_records(config, stage06_abs, metadata))
    errors.extend(_metadata_consistency_errors(config, stage06_abs, metadata))
    hygiene_errors = _hygiene_errors(config, stage06_abs)
    errors.extend(hygiene_errors)
    artifacts_info = {}
    for name in EXPECTED_ARTIFACT_NAMES + ("exp1_metadata.json",):
        path = os.path.join(stage06_abs, name)
        md5, size = file_digest(path)
        artifacts_info[name] = {"md5": md5, "bytes": size}
    passed = not errors
    metrics = {
        "metadata_md5": artifacts_info["exp1_metadata.json"]["md5"],
        "metadata_bytes": artifacts_info["exp1_metadata.json"]["bytes"],
        "artifacts": artifacts_info,
        "n_errors": len(errors),
        "errors": errors[:20],
        "hygiene_ok": not hygiene_errors,
    }
    summary = "metadata/artifacts/hygiene errors={} artifacts={}".format(
        len(errors), len(artifacts_info)
    )
    return {"passed": passed, "summary": summary, "metrics": metrics}
