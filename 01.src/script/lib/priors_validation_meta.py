#!/usr/bin/env python3
# ============================================================================
# File     : priors_validation_meta.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Schema, provenance, source-md5, notes and filter-audit checks
#            for 02.validate_priors.py.
# Inputs   : Loaded priors.json, rawdata_inventory.json, project paths.
# Outputs  : (passed, detail) tuples appended to validation checks by caller.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/02.validate_priors.py
# Notes    : Python 3.6.8 compatible; md5 uses chunked reads.
# ============================================================================

from __future__ import print_function

import datetime
import math
import os
import re

from lib.priors_common import PriorsError, project_path
from lib.priors_stats import find_nonfinite, md5_file

EXPECTED_STUDY_FILES = {
    "nsclc_tracerx_2017": (
        "data_mutations.txt",
        "data_clinical_sample.txt",
        "data_clinical_patient.txt",
    ),
    "luad_tcga_pan_can_atlas_2018": (
        "data_mutations.txt",
        "data_clinical_sample.txt",
    ),
    "lusc_tcga_pan_can_atlas_2018": (
        "data_mutations.txt",
        "data_clinical_sample.txt",
    ),
    "cfdna_msk_2019": ("data_mutations.txt", "data_clinical_sample.txt"),
    "msk_ch_2020": ("data_mutations.txt", "data_clinical_sample.txt"),
}
TISSUE_IDS = (
    "nsclc_tracerx_2017",
    "luad_tcga_pan_can_atlas_2018",
    "lusc_tcga_pan_can_atlas_2018",
)
REQUIRED_TOP_LEVEL = (
    "schema_version",
    "generated_at",
    "sources",
    "mutation_spectrum_6",
    "k_avail",
    "clonal_fraction",
    "chip_vaf",
    "chip_gene_weights",
    "cfdna_input_ng",
    "notes",
)


def is_number(value):
    """Return True for finite int/float values excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def close_enough(left, right, tolerance=1e-12):
    """Return True if two numeric values differ by at most tolerance."""
    return abs(float(left) - float(right)) <= float(tolerance)


def run_check(checks, name, func):
    """Run one check callable, catch exceptions, and append a check record."""
    try:
        passed, detail = func()
    except Exception as exc:
        passed = False
        detail = "exception {}: {}".format(type(exc).__name__, exc)
    checks.append({
        "name": name,
        "passed": bool(passed),
        "detail": str(detail),
    })


def resolve_inventory_file(project_root, paths_info, inventory, study_id, basename):
    """Resolve one inventory-registered file under rawdata and verify its path."""
    studies = {}
    for study in inventory.get("studies", []):
        if isinstance(study, dict) and isinstance(study.get("study_id"), str):
            studies[study["study_id"]] = study
    study = studies.get(study_id)
    if study is None:
        raise PriorsError("inventory lacks study {}".format(study_id))
    local_dir = study.get("local_dir")
    rawdata_rel = paths_info["rawdata_rel"].rstrip("/")
    if not isinstance(local_dir, str) or not local_dir.startswith(rawdata_rel + "/"):
        raise PriorsError("inventory local_dir outside rawdata for {}".format(study_id))
    entry = None
    for item in study.get("files", []):
        if isinstance(item, dict) and item.get("basename") == basename:
            entry = item
            break
    if entry is None:
        raise PriorsError("inventory lacks {}/{}".format(study_id, basename))
    expected_rel = os.path.join(local_dir, basename)
    if entry.get("path") != expected_rel:
        raise PriorsError("inventory path mismatch for {}/{}".format(study_id, basename))
    abs_path = project_path(project_root, expected_rel)
    if not os.path.isfile(abs_path):
        raise PriorsError("inventory file missing on disk: {}".format(expected_rel))
    return abs_path, entry, study


def check_top_level_schema(priors):
    """Check required top-level keys, schema_version and ISO-8601 generated_at."""
    if not isinstance(priors, dict):
        return False, "priors.json root is not an object"
    missing = [key for key in REQUIRED_TOP_LEVEL if key not in priors]
    if missing:
        return False, "missing top-level keys: {}".format(", ".join(missing))
    version = priors.get("schema_version")
    if not isinstance(version, str) or not version.strip():
        return False, "schema_version must be a non-empty string"
    stamp = priors.get("generated_at")
    pattern = r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2})$"
    match = re.match(pattern, stamp) if isinstance(stamp, str) else None
    if match is None:
        return False, "generated_at is not ISO-8601 UTC-like: {!r}".format(stamp)
    parts = [int(match.group(idx)) for idx in range(1, 7)]
    datetime.datetime(parts[0], parts[1], parts[2], parts[3], parts[4], parts[5])
    return True, "required top-level keys present; schema_version={}; generated_at={}".format(
        version, stamp
    )


def check_json_finite(priors):
    """Recursively verify that no float in the payload is NaN or Inf."""
    bad = find_nonfinite(priors)
    if bad:
        return False, "non-finite values at: {}".format(", ".join(bad[:5]))
    return True, "recursive scan found no NaN/Inf values"


def check_sources(priors, inventory, project_root, paths_info):
    """Validate 5 sources and file md5/rows against inventory and disk md5."""
    sources = priors.get("sources")
    if not isinstance(sources, list) or len(sources) != 5:
        return False, "sources must be a list of 5 study entries"
    inventory_studies = {}
    for study in inventory.get("studies", []):
        if isinstance(study, dict) and isinstance(study.get("study_id"), str):
            inventory_studies[study["study_id"]] = study
    if set(inventory_studies.keys()) != set(EXPECTED_STUDY_FILES.keys()):
        return False, "inventory study set does not match expected five studies"
    errors = []
    hashed = 0
    seen_studies = set()
    for source in sources:
        if not isinstance(source, dict):
            errors.append("source entry is not an object")
            continue
        study_id = source.get("study_id")
        if study_id not in inventory_studies:
            errors.append("unknown source study_id={!r}".format(study_id))
            continue
        if study_id in seen_studies:
            errors.append("duplicate source study_id={}".format(study_id))
            continue
        seen_studies.add(study_id)
        inv_study = inventory_studies[study_id]
        if source.get("url") != inv_study.get("url"):
            errors.append("{} url differs from inventory".format(study_id))
        if source.get("retained") is not True:
            errors.append("{} retained is not True".format(study_id))
        files = source.get("files")
        if not isinstance(files, list):
            errors.append("{} files is not a list".format(study_id))
            continue
        expected_names = set(EXPECTED_STUDY_FILES[study_id])
        file_names = set(
            item.get("name") for item in files if isinstance(item, dict)
        )
        if file_names != expected_names or len(files) != len(expected_names):
            errors.append("{} source file names mismatch".format(study_id))
        inv_files = {
            item.get("basename"): item for item in inv_study.get("files", [])
            if isinstance(item, dict)
        }
        for item in files:
            if not isinstance(item, dict):
                errors.append("{} file entry is not an object".format(study_id))
                continue
            name = item.get("name")
            inv_entry = inv_files.get(name)
            if inv_entry is None:
                errors.append("{}:{} absent from inventory".format(study_id, name))
                continue
            if item.get("md5") != inv_entry.get("md5"):
                errors.append("{}:{} md5 differs from inventory".format(study_id, name))
            if item.get("rows") != inv_entry.get("rows"):
                errors.append("{}:{} rows differs from inventory".format(study_id, name))
            if "bytes" in item and item.get("bytes") != inv_entry.get("bytes"):
                errors.append("{}:{} bytes differs from inventory".format(study_id, name))
            abs_path, _, _ = resolve_inventory_file(
                project_root, paths_info, inventory, study_id, name
            )
            disk_md5 = md5_file(abs_path)
            hashed += 1
            if disk_md5 != item.get("md5"):
                errors.append("{}:{} disk md5 mismatch".format(study_id, name))
    if seen_studies != set(EXPECTED_STUDY_FILES.keys()):
        errors.append("sources do not cover the five expected studies")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "5 studies / {} files match inventory md5/rows and disk md5".format(hashed)


def check_notes(priors):
    """Validate notes[] is non-empty and contains required scientific facts."""
    notes = priors.get("notes")
    if not isinstance(notes, list) or not notes:
        return False, "notes must be a non-empty list"
    if any(not isinstance(item, str) or not item.strip() for item in notes):
        return False, "every notes item must be a non-empty string"
    text = " ".join(notes).lower()
    required = (
        "ctdna",
        "tp53",
        "chip",
        "not_in_tumor",
        "clonal",
        "fallback",
        "msk_ch_2020",
        "vaf",
        "2%",
        "nan/inf",
        "log_uniform",
        "cannot be verified",
        "negative_counts",
    )
    missing = [token for token in required if token not in text]
    if "not the sample table" not in text:
        missing.append("patient-table cfDNA input location")
    if missing:
        return False, "notes missing required facts: {}".format(", ".join(missing))
    return True, "{} notes strings cover ctDNA/TP53/CHIP-proxy/clonal/fallback facts".format(
        len(notes)
    )


def check_filter_audit(priors):
    """Check filter_audit per-study counts reconcile with raw/kept rows."""
    audit = priors.get("filter_audit")
    if not isinstance(audit, dict):
        return False, "filter_audit missing"
    studies = audit.get("studies")
    if not isinstance(studies, dict):
        return False, "filter_audit.studies missing"
    if set(studies.keys()) != set(EXPECTED_STUDY_FILES.keys()):
        return False, "filter_audit.studies does not cover five studies"
    errors = []
    spectrum_by_study = priors.get("mutation_spectrum_by_study", {})
    for study_id in EXPECTED_STUDY_FILES:
        record = studies.get(study_id)
        if not isinstance(record, dict):
            errors.append("{} audit is not an object".format(study_id))
            continue
        raw_rows = record.get("raw_rows")
        kept_rows = record.get("kept_rows")
        exclusions = record.get("exclusions")
        if not isinstance(raw_rows, int) or not isinstance(kept_rows, int):
            errors.append("{} raw_rows/kept_rows not ints".format(study_id))
            continue
        if not isinstance(exclusions, dict):
            errors.append("{} exclusions missing".format(study_id))
            continue
        if any(not isinstance(v, int) or v < 0 for v in exclusions.values()):
            errors.append("{} exclusion counts not non-negative ints".format(study_id))
            continue
        excluded = sum(exclusions.values())
        if study_id == "nsclc_tracerx_2017":
            ctdna_rows = record.get("ctdna_rows_excluded", 0)
            if raw_rows - ctdna_rows - excluded != kept_rows:
                errors.append("{} ctdna+exclusion+kept != raw".format(study_id))
            if not isinstance(ctdna_rows, int) or ctdna_rows <= 0:
                errors.append("{} ctDNA exclusion count missing".format(study_id))
            if not isinstance(record.get("ctdna_unique_samples_excluded"), int):
                errors.append("{} ctDNA unique sample count missing".format(study_id))
        elif raw_rows - excluded != kept_rows:
            errors.append("{} exclusion+kept != raw".format(study_id))
        if study_id in TISSUE_IDS:
            n_kept = spectrum_by_study.get(study_id, {}).get("n_kept")
            if n_kept != kept_rows:
                errors.append("{} kept_rows != spectrum n_kept".format(study_id))
            if "negative_counts" not in exclusions:
                errors.append("{} exclusions lacks negative_counts".format(study_id))
        if study_id == "cfdna_msk_2019":
            if record.get("kept_rows_cfdna", -1) + record.get("kept_rows_paired_tumor", -1) != kept_rows:
                errors.append("cfdna kept breakdown mismatch")
            if record.get("vaf_threshold_0.05_applied") is not False:
                errors.append("cfdna vaf_threshold flag not False")
            if "negative_counts" not in exclusions:
                errors.append("cfdna exclusions lacks negative_counts")
        if record.get("negative_count_rows_retained", 0) != 0:
            errors.append("{} negative_count_rows_retained != 0".format(study_id))
        if record.get("vaf_gt_1_rows_retained", 0) != 0:
            errors.append("{} vaf_gt_1_rows_retained != 0".format(study_id))
        if study_id == "msk_ch_2020":
            vtypes = record.get("variant_type_counts")
            if not isinstance(vtypes, dict) or sum(vtypes.values()) != raw_rows:
                errors.append("msk_ch variant_type_counts sum mismatch")
            if record.get("t_alt_count_all_empty") is not True or record.get("t_ref_count_all_empty") is not True:
                errors.append("msk_ch count columns not confirmed all-empty")
            if record.get("vaf_filter_applied") is not False:
                errors.append("msk_ch vaf_filter_applied not False")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "filter_audit reconciles for all 5 studies"
