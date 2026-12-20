#!/usr/bin/env python3
# ============================================================================
# File     : 02.validate_priors.py
# Stage    : 01.priors (01.src/script/01.priors/)
# Purpose  : Validate priors.json against schema, inventory/disk md5, source
#            tables, pipeline defaults and scientific consistency rules.
# Inputs   : $PROJECT_ROOT, $RUN, paths_*.yaml, pipeline.yaml,
#            rawdata_inventory.json, priors.json and actual source files.
# Outputs  : 05.results/01.priors/priors_validation.json and $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : bash 01.src/script/lib/run_wrapper.sh 01.priors 02.validate_priors.py
# Notes    : Python 3.6.8 compatible; exits non-zero on any failed check.
# ============================================================================

from __future__ import print_function

import json
import os
import sys

sys.dont_write_bytecode = True

from lib.priors_common import (
    PriorsError,
    iso_utc_now,
    load_config,
    relative_posix,
    require_env_dir,
    resolve_project_dirs,
)
from lib.priors_stats import atomic_write_json, md5_file, write_artifacts
from lib.priors_validation_meta import (
    check_filter_audit,
    check_json_finite,
    check_notes,
    check_sources,
    check_top_level_schema,
    resolve_inventory_file,
    run_check,
)
from lib.priors_validation_distribution import (
    check_clonal_fraction,
    check_k_avail,
    check_spectrum_12,
    check_spectrum_6,
    check_spectrum_by_study,
)
from lib.priors_validation_science import (
    check_cfdna_input,
    check_cfdna_input_source,
    check_chip_gene_weights,
    check_chip_vaf,
)


def _reject_constant(value):
    """Reject NaN/Infinity JSON constants during strict parsing."""
    raise ValueError("non-finite JSON constant: {}".format(value))


def _load_priors_strict(path):
    """Read and strictly parse priors.json, rejecting NaN/Infinity constants."""
    if not os.path.isfile(path):
        raise PriorsError("priors.json not found: {}".format(path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        data = json.loads(text, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise PriorsError("failed strict JSON parse of priors.json: {}".format(exc))
    if not isinstance(data, dict):
        raise PriorsError("priors.json root is not an object")
    return data


def _load_inventory(project_root, paths_info):
    """Load rawdata_inventory.json for validation."""
    inv_rel = os.path.join(paths_info["stage00_rel"], "rawdata_inventory.json")
    inv_path = os.path.join(project_root, inv_rel)
    try:
        with open(inv_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise PriorsError("failed to read rawdata inventory: {}".format(exc))
    if not isinstance(data, dict) or not isinstance(data.get("studies"), list):
        raise PriorsError("rawdata inventory lacks studies list")
    return data


def _build_payload(priors_path, project_root, checks):
    """Build priors_validation.json payload with truthful pass/fail counts."""
    passed = sum(1 for item in checks if item.get("passed") is True)
    all_passed = bool(checks) and passed == len(checks)
    return {
        "schema_version": "1.0",
        "validated_at": iso_utc_now(),
        "priors_path": relative_posix(priors_path, project_root),
        "priors_md5": md5_file(priors_path),
        "priors_bytes": os.path.getsize(priors_path),
        "all_passed": all_passed,
        "n_checks": len(checks),
        "n_passed": passed,
        "n_failed": len(checks) - passed,
        "checks": checks,
    }


def _print_summary(checks, payload):
    """Print per-check results and summary counts to the run log."""
    for item in checks:
        level = "PASS" if item.get("passed") else "FAIL"
        print("[{}] {}: {}".format(level, item.get("name"), item.get("detail")))
    print("priors_validation summary: n_checks={} passed={} failed={} all_passed={}".format(
        payload["n_checks"], payload["n_passed"], payload["n_failed"],
        payload["all_passed"],
    ))


def main():
    """Run all priors validation checks and write priors_validation.json."""
    project_root = require_env_dir("PROJECT_ROOT")
    run_dir = require_env_dir("RUN")
    paths_cfg, pipeline, _ = load_config(project_root)
    paths_info = resolve_project_dirs(project_root, paths_cfg)
    priors_path = os.path.join(paths_info["stage01_abs"], "priors.json")
    priors = _load_priors_strict(priors_path)
    inventory = _load_inventory(project_root, paths_info)
    patient_table_path, _, _ = resolve_inventory_file(
        project_root, paths_info, inventory,
        "nsclc_tracerx_2017", "data_clinical_patient.txt",
    )
    expected_patient_rel = relative_posix(patient_table_path, project_root)
    checks = []
    run_check(checks, "top_level_schema", lambda: check_top_level_schema(priors))
    run_check(checks, "json_no_nan_inf", lambda: check_json_finite(priors))
    run_check(
        checks, "sources_inventory_and_disk_md5",
        lambda: check_sources(priors, inventory, project_root, paths_info),
    )
    run_check(checks, "mutation_spectrum_6", lambda: check_spectrum_6(priors))
    run_check(checks, "mutation_spectrum_12", lambda: check_spectrum_12(priors))
    run_check(
        checks, "mutation_spectrum_by_study",
        lambda: check_spectrum_by_study(priors),
    )
    run_check(checks, "k_avail", lambda: check_k_avail(priors))
    run_check(
        checks, "clonal_fraction",
        lambda: check_clonal_fraction(priors, pipeline),
    )
    run_check(checks, "chip_vaf", lambda: check_chip_vaf(priors, pipeline))
    run_check(
        checks, "chip_gene_weights",
        lambda: check_chip_gene_weights(priors),
    )
    run_check(checks, "cfdna_input_ng", lambda: check_cfdna_input(priors))
    run_check(
        checks, "cfdna_input_ng_source",
        lambda: check_cfdna_input_source(
            priors, patient_table_path, expected_patient_rel
        ),
    )
    run_check(checks, "notes", lambda: check_notes(priors))
    run_check(checks, "filter_audit", lambda: check_filter_audit(priors))
    payload = _build_payload(priors_path, project_root, checks)
    target_abs = os.path.join(paths_info["stage01_abs"], "priors_validation.json")
    atomic_write_json(target_abs, payload, paths_info["temp_abs"])
    write_artifacts(run_dir, [relative_posix(target_abs, project_root)])
    _print_summary(checks, payload)
    if not payload["all_passed"]:
        failed = [item["name"] for item in checks if not item.get("passed")]
        raise PriorsError(
            "priors validation failed checks: {}".format(", ".join(failed))
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PriorsError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
