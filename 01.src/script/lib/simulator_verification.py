#!/usr/bin/env python3
# ============================================================================
# File     : simulator_verification.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of simulator_validation.json against
#            current protected configs and contract thresholds: schema/config
#            md5, required checks, physical-zero, identities/integrity, seed
#            reproducibility, then scenario checks from the companion module.
# Inputs   : loaded config dict and parsed simulator_validation.json.
# Outputs  : ordered check records {name, passed, metrics}.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_verification import run_artifact_verification
# Notes    : Does not call simulator_validation* generator modules.
# ============================================================================

from __future__ import annotations

import math

import numpy as np

from lib.simulator import OBS_FIELD_NAMES, TRUTH_REQUIRED_FIELDS
from lib.simulator_verification_scenarios import (
    modes_check,
    param_perf_check_records,
    wbc_check,
)

ZERO_ABS_DIFF_THRESHOLD = 0.008
REQUIRED_CHECK_NAMES = (
    "clean_physical_zero_analytical",
    "complex_wbc_physical_zero_analytical",
    "identity_clean_k16", "integrity_clean_k16",
    "identity_complex_k16", "integrity_complex_k16",
    "identity_fixed_panel_k50", "integrity_fixed_panel_k50",
    "seed_reproducibility", "wbc_mechanistic_behavior",
    "tracking_modes_and_scenarios", "input_and_parameter_validation",
    "performance_benchmark",
)
REQUIRED_TOP_KEYS = (
    "schema_version", "generated_at", "run_date", "environment", "seed",
    "config", "validation_spec", "checks", "summary", "all_passed",
)


def _record(name, passed, metrics):
    """Create one verification check record."""
    return {"name": str(name), "passed": bool(passed), "metrics": metrics}


def _by_name(validation):
    """Index validation checks by name and return (map, structure_ok)."""
    checks = validation.get("checks")
    structure_ok = isinstance(checks, list) and len(checks) > 0
    by_name = {}
    if isinstance(checks, list):
        for item in checks:
            valid = (
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and isinstance(item.get("passed"), bool)
                and isinstance(item.get("metrics"), dict)
            )
            if not valid:
                structure_ok = False
                continue
            if item["name"] in by_name:
                structure_ok = False
            by_name[item["name"]] = item
    return by_name, bool(structure_ok)


def _schema_check(validation, config, by_name, structure_ok):
    """Verify top-level schema, config md5s, seed, summary and dates."""
    missing = [key for key in REQUIRED_TOP_KEYS if key not in validation]
    env = validation.get("environment") if isinstance(validation.get("environment"), dict) else {}
    env_ok = isinstance(env.get("python"), str) and isinstance(env.get("numpy"), str)
    cfg = validation.get("config") if isinstance(validation.get("config"), dict) else {}
    md5_ok = {
        "paths_md5": cfg.get("paths_md5") == config["paths_md5"],
        "pipeline_md5": cfg.get("pipeline_md5") == config["pipeline_md5"],
        "priors_md5": cfg.get("priors_md5") == config["priors_md5"],
    }
    spec = validation.get("validation_spec") if isinstance(validation.get("validation_spec"), dict) else {}
    seed_ok = validation.get("seed") == int(config["pipeline"]["project"]["seed"])
    dates_ok = (
        isinstance(validation.get("generated_at"), str)
        and isinstance(validation.get("run_date"), str)
        and len(validation["generated_at"]) >= 10
        and validation["generated_at"][:10] == validation["run_date"]
    )
    checks = validation.get("checks") if isinstance(validation.get("checks"), list) else []
    n_passed = sum(1 for item in checks if isinstance(item, dict) and item.get("passed") is True)
    summary = validation.get("summary") if isinstance(validation.get("summary"), dict) else {}
    summary_ok = bool(
        summary.get("n_checks") == len(checks)
        and summary.get("n_passed") == n_passed
        and summary.get("n_failed") == len(checks) - n_passed
        and summary.get("check_names")
        == [item.get("name") for item in checks if isinstance(item, dict)]
    )
    all_passed_ok = bool(
        validation.get("all_passed") is (len(checks) > 0 and n_passed == len(checks))
    )
    spec_ok = bool(
        spec.get("physical_zero_abs_diff_threshold") == ZERO_ABS_DIFF_THRESHOLD
        and spec.get("n_zero_samples") == 10000
        and isinstance(spec.get("scenario_seeds"), dict)
    )
    passed = bool(
        not missing and structure_ok and env_ok and all(md5_ok.values())
        and seed_ok and dates_ok and summary_ok and all_passed_ok and spec_ok
    )
    return _record("schema_and_config", passed, {
        "missing_top_keys": missing, "checks_structure_ok": structure_ok,
        "environment": env, "environment_ok": env_ok,
        "config_md5_matches": md5_ok, "seed_ok": seed_ok, "dates_ok": dates_ok,
        "summary_ok": summary_ok, "all_passed_consistent": all_passed_ok,
        "validation_spec_ok": spec_ok, "n_checks": len(checks),
        "passed": passed,
    })


def _required_check(validation, by_name):
    """Verify every required validation check exists, passed, and is consistent."""
    missing = [name for name in REQUIRED_CHECK_NAMES if name not in by_name]
    failed = [
        name for name in REQUIRED_CHECK_NAMES
        if name in by_name and by_name[name].get("passed") is not True
    ]
    extra_failed = [
        name for name, item in by_name.items()
        if name not in REQUIRED_CHECK_NAMES and item.get("passed") is not True
    ]
    passed = bool(
        not missing and not failed and not extra_failed
        and validation.get("all_passed") is True
    )
    return _record("required_checks_passed", passed, {
        "required_check_names": list(REQUIRED_CHECK_NAMES),
        "missing_checks": missing, "failed_checks": failed,
        "extra_failed_checks": extra_failed,
        "n_checks_present": len(by_name),
        "all_passed": validation.get("all_passed") is True,
        "passed": passed,
    })


def _physical_zero_check(by_name, pipeline):
    """Recompute physical-zero threshold/consistency from validation metric values."""
    clean_check = by_name["clean_physical_zero_analytical"]
    complex_check = by_name["complex_wbc_physical_zero_analytical"]
    clean = clean_check["metrics"]
    comp = complex_check["metrics"]
    clean_recomputed = abs(
        clean["empirical_zero_prob"] - clean["theoretical_zero_prob_mean"]
    )
    comp_recomputed = abs(
        comp["empirical_zero_prob"] - comp["theoretical_zero_prob_mean"]
    )
    pre_recomputed = abs(
        comp["empirical_zero_prob_pre_filter"]
        - comp["theoretical_zero_prob_pre_filter_mean"]
    )
    clean_ok = bool(
        clean_check["passed"] is True and clean.get("pass") is True
        and math.isfinite(clean_recomputed)
        and clean_recomputed <= ZERO_ABS_DIFF_THRESHOLD
        and abs(clean["abs_diff"] - clean_recomputed) <= 1e-12
        and clean["n"] == 10000
    )
    mapping = {
        str(key): int(val)
        for key, val in pipeline["wbc_filter"]["min_support_by_depth"].items()
    }
    complex_ok = bool(
        complex_check["passed"] is True and comp.get("pass") is True
        and math.isfinite(comp_recomputed) and math.isfinite(pre_recomputed)
        and comp_recomputed <= ZERO_ABS_DIFF_THRESHOLD
        and pre_recomputed <= ZERO_ABS_DIFF_THRESHOLD
        and abs(comp["abs_diff"] - comp_recomputed) <= 1e-12
        and abs(comp["abs_diff_pre_filter"] - pre_recomputed) <= 1e-12
        and comp["n"] == 10000
        and comp["wbc_min_support"] == mapping.get(str(comp["wbc_depth"]))
        and comp["n_wbc_filtered_nonchip_loci"] == 0
        and comp["n_wbc_filtered_loci"] >= 0
    )
    metrics = {
        "clean": {
            "empirical": clean["empirical_zero_prob"],
            "theoretical_mean": clean["theoretical_zero_prob_mean"],
            "abs_diff_reported": clean["abs_diff"],
            "abs_diff_recomputed": clean_recomputed,
            "threshold": ZERO_ABS_DIFF_THRESHOLD,
            "n": clean["n"], "seed": clean["seed"], "ok": clean_ok,
        },
        "complex": {
            "empirical_kept": comp["empirical_zero_prob"],
            "theoretical_kept_mean": comp["theoretical_zero_prob_mean"],
            "abs_diff_kept_reported": comp["abs_diff"],
            "abs_diff_kept_recomputed": comp_recomputed,
            "abs_diff_pre_reported": comp["abs_diff_pre_filter"],
            "abs_diff_pre_recomputed": pre_recomputed,
            "wbc_depth": comp["wbc_depth"],
            "wbc_min_support": comp["wbc_min_support"],
            "n_wbc_filtered_loci": comp["n_wbc_filtered_loci"],
            "chip_sample_prevalence_empirical": comp["chip_sample_fraction_empirical"],
            "f_chip_min_observed": comp["f_chip_min_observed"],
            "f_chip_max_observed": comp["f_chip_max_observed"],
            "n": comp["n"], "seed": comp["seed"], "ok": complex_ok,
        },
        "passed": bool(clean_ok and complex_ok),
    }
    return _record("physical_zero_analytical", metrics["passed"], metrics)


def _identity_integrity_label(by_name, label):
    """Verify identity and integrity check metrics for one condition label."""
    identity = by_name["identity_" + label]
    integrity = by_name["integrity_" + label]
    items = identity["metrics"].get("items", {})
    required_items = (
        "n_identity", "D_identity", "N_pool_identity",
        "physical_zero_definition", "physical_zero_pre_filter_definition",
        "M_prime_tumor_kept_total_definition", "M_tumor_total_definition",
        "chip_present_definition", "theoretical_zero_prob_formula",
        "theoretical_zero_prob_pre_filter_formula",
    )
    missing_items = [key for key in required_items if key not in items]
    bad_items = []
    for key, item in items.items():
        max_err = item.get("max_abs_err")
        limit = 1e-12 if key.startswith("theoretical_") else 0
        if not (
            item.get("passed") is True and item.get("checked_elements", 0) > 0
            and isinstance(max_err, (int, float)) and 0 <= max_err <= limit
        ):
            bad_items.append(key)
    integrity_m = integrity["metrics"]
    obs_keys = sorted(integrity_m.get("obs_keys", []))
    bool_checks = integrity_m.get("boolean_field_checks", {})
    integrity_ok = bool(
        integrity["passed"] is True
        and obs_keys == sorted(OBS_FIELD_NAMES)
        and integrity_m.get("obs_truth_key_overlap") == []
        and integrity_m.get("truth_missing_fields") == []
        and integrity_m.get("shape_dtype_mismatches") == []
        and integrity_m.get("nonfinite_count") == 0
        and integrity_m.get("negative_count") == 0
        and integrity_m.get("arrays_checked") == 28
        and integrity_m.get("numeric_elements_checked", 0) > 0
        and all(item.get("passed") is True for item in bool_checks.values())
        and all(value is True for value in integrity_m.get("items", {}).values())
        and all(
            key in integrity_m.get("truth_keys", [])
            for key in TRUTH_REQUIRED_FIELDS
        )
    )
    passed = bool(
        identity["passed"] is True and not missing_items and not bad_items
        and integrity_ok
    )
    return {
        "identity_passed": identity["passed"] is True,
        "missing_identity_items": missing_items,
        "bad_identity_items": bad_items,
        "identity_item_count": len(items),
        "identity_all_max_abs_err_zero": all(
            item.get("max_abs_err") == 0 for key, item in items.items()
            if not key.startswith("theoretical_")
        ),
        "integrity_passed": integrity["passed"] is True,
        "integrity_checks_ok": integrity_ok,
        "obs_keys": obs_keys,
        "numeric_elements_checked": integrity_m.get("numeric_elements_checked"),
        "arrays_checked": integrity_m.get("arrays_checked"),
        "passed": passed,
    }


def _identities_check(by_name):
    """Verify identity/integrity checks for clean, complex and fixed panel."""
    labels = ("clean_k16", "complex_k16", "fixed_panel_k50")
    results = {}
    for label in labels:
        if "identity_" + label not in by_name or "integrity_" + label not in by_name:
            results[label] = {"passed": False, "missing": True}
        else:
            results[label] = _identity_integrity_label(by_name, label)
    passed = all(item["passed"] for item in results.values())
    return _record("identity_and_integrity", passed, {
        "labels": results, "passed": passed,
    })


def _repro_check(by_name):
    """Verify recorded same-seed array/hash equality and different-seed difference."""
    check = by_name["seed_reproducibility"]
    m = check["metrics"]
    arrays_equal = m.get("arrays_equal", {})
    hashes_equal = m.get("hashes_equal", {})
    run1 = m.get("run1_hashes", {})
    run2 = m.get("run2_hashes", {})
    hashes_match = bool(run1 == run2 and all(hashes_equal.values()))
    passed = bool(
        check["passed"] is True and m.get("pass") is True
        and m.get("all_arrays_byte_equal") is True
        and len(arrays_equal) == m.get("n_arrays_compared", 0)
        and len(hashes_equal) == m.get("n_arrays_compared", 0)
        and all(value is True for value in arrays_equal.values())
        and hashes_match
        and m.get("different_seed_differs_obs_D") is True
        and m.get("different_seed_differs_truth_M_tumor") is True
    )
    metrics = {
        "n_arrays_compared": m.get("n_arrays_compared"),
        "all_arrays_byte_equal": m.get("all_arrays_byte_equal"),
        "hashes_match": hashes_match,
        "different_seed_differs_obs_D": m.get("different_seed_differs_obs_D"),
        "different_seed_differs_truth_M_tumor":
            m.get("different_seed_differs_truth_M_tumor"),
        "seed": m.get("seed"), "alternate_seed": m.get("alternate_seed"),
        "n_samples": m.get("n_samples"), "K": m.get("K"),
        "passed": passed,
    }
    return _record("seed_reproducibility", passed, metrics)


def run_artifact_verification(config, validation):
    """Run all verification checks against a parsed validation JSON object."""
    pipeline = config["pipeline"]
    by_name, structure_ok = _by_name(validation)
    checks = [
        _schema_check(validation, config, by_name, structure_ok),
        _required_check(validation, by_name),
    ]
    if all(name in by_name for name in REQUIRED_CHECK_NAMES):
        checks.append(_physical_zero_check(by_name, pipeline))
        checks.append(_identities_check(by_name))
        checks.append(_repro_check(by_name))
        checks.append(wbc_check(by_name, pipeline))
        checks.append(modes_check(by_name, pipeline))
        checks.extend(param_perf_check_records(by_name))
    else:
        checks.append(_record("physical_zero_analytical", False, {"error": "missing required checks"}))
        checks.append(_record("identity_and_integrity", False, {"error": "missing required checks"}))
        checks.append(_record("seed_reproducibility", False, {"error": "missing required checks"}))
        checks.append(_record("wbc_filter_config_and_behavior", False, {"error": "missing required checks"}))
        checks.append(_record("tracking_modes_and_fixed_panel", False, {"error": "missing required checks"}))
        checks.append(_record("input_parameter_validation", False, {"error": "missing required checks"}))
        checks.append(_record("performance_benchmark", False, {"error": "missing required checks"}))
    return checks
