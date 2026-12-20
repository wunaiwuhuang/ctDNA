#!/usr/bin/env python3
# ============================================================================
# File     : priors_tissue.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Scan TRACERx/LUAD/LUSC MAFs, build tissue spectrum, k_avail,
#            TRACERx clonal-sharing inputs and cfdna_input_ng distribution.
# Inputs   : MAF/clinical sample/clinical patient tables from 04.RAWDATA/.
# Outputs  : In-memory audit/spectrum/k_avail/cloning/input structures.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; streaming MAF reads; no hardcoded results.
# ============================================================================

from __future__ import print_function

import collections
import re

from lib.priors_common import (
    DIRECT_12_KEYS,
    EXCLUSION_KEYS,
    MafReader,
    PYRIMIDINE_6_KEYS,
    PriorsError,
    classify_snp_row,
    direct_12_channel,
    pyrimidine_6_channel,
    read_clinical_table,
    require_columns,
)

TRACERX_ID = "nsclc_tracerx_2017"
LUAD_ID = "luad_tcga_pan_can_atlas_2018"
LUSC_ID = "lusc_tcga_pan_can_atlas_2018"
TISSUE_STUDIES = (TRACERX_ID, LUAD_ID, LUSC_ID)
TISSUE_REQUIRED_COLUMNS = (
    "Chromosome",
    "Start_Position",
    "Reference_Allele",
    "Tumor_Seq_Allele2",
    "Tumor_Sample_Barcode",
    "Variant_Type",
    "t_alt_count",
    "t_ref_count",
)

def _empty_exclusions():
    """Return a zeroed exclusion counter dictionary for one study."""
    return {key: 0 for key in EXCLUSION_KEYS}


def _empty_spectrum_counts(keys):
    """Return a zeroed ordered dictionary for spectrum channel keys."""
    return {key: 0 for key in keys}


def _new_tissue_audit():
    """Return the base filter-audit structure for a tissue MAF scan."""
    return {
        "raw_rows": 0,
        "exclusions": _empty_exclusions(),
        "kept_rows": 0,
        "filter_column_present": False,
        "filter_non_pass_rows_retained": 0,
        "negative_count_rows_retained": 0,
        "vaf_gt_1_rows_retained": 0,
    }


def load_tracerx_clinical(sample_table_path):
    """Load TRACERx sample->patient maps, -R/-LN sets and R regions per patient."""
    header, rows = read_clinical_table(sample_table_path)
    index = require_columns(
        header, ("SAMPLE_ID", "PATIENT_ID"), "TRACERx clinical sample table"
    )
    sample_to_patient = {}
    patients = set()
    r_samples = set()
    ln_samples = set()
    ctdna_samples = set()
    regions_by_patient = collections.defaultdict(set)
    for row in rows:
        sample = row[index["SAMPLE_ID"]].strip()
        patient = row[index["PATIENT_ID"]].strip()
        if not sample or not patient:
            raise PriorsError("TRACERx clinical row lacks SAMPLE_ID or PATIENT_ID")
        if sample in sample_to_patient and sample_to_patient[sample] != patient:
            raise PriorsError("conflicting patient for TRACERx sample {}".format(sample))
        sample_to_patient[sample] = patient
        patients.add(patient)
        if "ctdna" in sample.lower():
            ctdna_samples.add(sample)
        elif re.search(r"-R\d+$", sample):
            r_samples.add(sample)
            regions_by_patient[patient].add(sample)
        elif re.search(r"-LN\d+$", sample):
            ln_samples.add(sample)
    stats = {
        "n_samples": len(sample_to_patient),
        "n_patients": len(patients),
        "n_r_samples": len(r_samples),
        "n_ln_samples": len(ln_samples),
        "n_ctdna_samples": len(ctdna_samples),
    }
    return {
        "sample_to_patient": sample_to_patient,
        "patients": patients,
        "r_samples": r_samples,
        "ln_samples": ln_samples,
        "ctdna_samples": ctdna_samples,
        "regions_by_patient": regions_by_patient,
        "stats": stats,
    }


def load_tcga_clinical(sample_table_path, label):
    """Load a TCGA sample->patient map and patient universe from clinical sample."""
    header, rows = read_clinical_table(sample_table_path)
    index = require_columns(header, ("SAMPLE_ID", "PATIENT_ID"), label)
    sample_to_patient = {}
    patients = set()
    for row in rows:
        sample = row[index["SAMPLE_ID"]].strip()
        patient = row[index["PATIENT_ID"]].strip()
        if not sample or not patient:
            raise PriorsError("{} clinical row lacks SAMPLE_ID or PATIENT_ID".format(label))
        if sample in sample_to_patient and sample_to_patient[sample] != patient:
            raise PriorsError("conflicting patient for {} sample {}".format(label, sample))
        sample_to_patient[sample] = patient
        patients.add(patient)
    stats = {"n_samples": len(sample_to_patient), "n_patients": len(patients)}
    return {
        "sample_to_patient": sample_to_patient,
        "patients": patients,
        "stats": stats,
    }


def _k_counts_from_sets(k_keys, patient_universe):
    """Return per-patient unique key counts including zero-count patients."""
    extra = set(k_keys.keys()) - set(patient_universe)
    if extra:
        raise PriorsError(
            "variant keys mapped to patients outside clinical universe: {}".format(
                ", ".join(sorted(extra)[:3])
            )
        )
    return {patient: len(k_keys.get(patient, ())) for patient in patient_universe}


def _scan_tracerx_maf(maf_path, clinical):
    """Stream TRACERx MAF and collect tissue spectrum, k_avail and clonal records."""
    audit = _new_tissue_audit()
    audit["ctdna_rows_excluded"] = 0
    audit["kept_rows_primary_R"] = 0
    audit["kept_rows_LN"] = 0
    ctdna_samples = set()
    spec6 = _empty_spectrum_counts(PYRIMIDINE_6_KEYS)
    spec12 = _empty_spectrum_counts(DIRECT_12_KEYS)
    k_keys = collections.defaultdict(set)
    clonal_records = collections.defaultdict(list)
    sample_to_patient = clinical["sample_to_patient"]
    patients = clinical["patients"]
    r_samples = clinical["r_samples"]
    with MafReader(maf_path, TISSUE_REQUIRED_COLUMNS) as reader:
        filter_present = reader.has_column("FILTER")
        audit["filter_column_present"] = filter_present
        for row in reader:
            audit["raw_rows"] += 1
            sample = reader.get(row, "Tumor_Sample_Barcode").strip()
            if "ctdna" in sample.lower():
                audit["ctdna_rows_excluded"] += 1
                ctdna_samples.add(sample)
                continue
            status, ref, alt, vaf, negative = classify_snp_row(
                row, reader.index, True, True
            )
            if status != "kept":
                audit["exclusions"][status] += 1
                continue
            patient = sample_to_patient.get(sample)
            if patient is None or patient not in patients:
                raise PriorsError("unmapped TRACERx tumor sample: {}".format(sample))
            audit["kept_rows"] += 1
            if negative:
                audit["negative_count_rows_retained"] += 1
            if vaf > 1.0:
                audit["vaf_gt_1_rows_retained"] += 1
            spec6[pyrimidine_6_channel(ref, alt)] += 1
            spec12[direct_12_channel(ref, alt)] += 1
            key = (
                reader.get(row, "Chromosome").strip(),
                reader.get(row, "Start_Position").strip(),
                ref,
                alt,
            )
            if sample in r_samples:
                audit["kept_rows_primary_R"] += 1
                k_keys[patient].add(key)
                clonal_records[(patient, key)].append((sample, vaf))
            else:
                audit["kept_rows_LN"] += 1
            if filter_present:
                filter_value = reader.get(row, "FILTER").strip()
                if filter_value not in ("PASS", ".", ""):
                    audit["filter_non_pass_rows_retained"] += 1
    audit["ctdna_unique_samples_excluded"] = len(ctdna_samples)
    audit["rows_after_ctdna_exclusion"] = (
        audit["raw_rows"] - audit["ctdna_rows_excluded"]
    )
    expected = (
        audit["rows_after_ctdna_exclusion"]
        - sum(audit["exclusions"].values())
        - audit["kept_rows"]
    )
    if expected != 0:
        raise PriorsError("TRACERx filter audit does not reconcile: {}".format(expected))
    return {
        "audit": audit,
        "spec6": spec6,
        "spec12": spec12,
        "k_keys": k_keys,
        "clonal_records": clonal_records,
    }


def _scan_tcga_maf(study_id, maf_path, sample_to_patient, patients):
    """Stream a TCGA LUAD/LUSC MAF and collect spectrum and k_avail keys."""
    audit = _new_tissue_audit()
    spec6 = _empty_spectrum_counts(PYRIMIDINE_6_KEYS)
    spec12 = _empty_spectrum_counts(DIRECT_12_KEYS)
    k_keys = collections.defaultdict(set)
    with MafReader(maf_path, TISSUE_REQUIRED_COLUMNS) as reader:
        filter_present = reader.has_column("FILTER")
        audit["filter_column_present"] = filter_present
        for row in reader:
            audit["raw_rows"] += 1
            status, ref, alt, vaf, negative = classify_snp_row(
                row, reader.index, True, True
            )
            if status != "kept":
                audit["exclusions"][status] += 1
                continue
            sample = reader.get(row, "Tumor_Sample_Barcode").strip()
            patient = sample_to_patient.get(sample)
            if patient is None or patient not in patients:
                raise PriorsError(
                    "unmapped {} tumor sample: {}".format(study_id, sample)
                )
            audit["kept_rows"] += 1
            if negative:
                audit["negative_count_rows_retained"] += 1
            if vaf > 1.0:
                audit["vaf_gt_1_rows_retained"] += 1
            spec6[pyrimidine_6_channel(ref, alt)] += 1
            spec12[direct_12_channel(ref, alt)] += 1
            key = (
                reader.get(row, "Chromosome").strip(),
                reader.get(row, "Start_Position").strip(),
                ref,
                alt,
            )
            k_keys[patient].add(key)
            if filter_present:
                filter_value = reader.get(row, "FILTER").strip()
                if filter_value not in ("PASS", ".", ""):
                    audit["filter_non_pass_rows_retained"] += 1
    expected = audit["raw_rows"] - sum(audit["exclusions"].values()) - audit["kept_rows"]
    if expected != 0:
        raise PriorsError("{} filter audit does not reconcile: {}".format(study_id, expected))
    return {"audit": audit, "spec6": spec6, "spec12": spec12, "k_keys": k_keys}


def analyse_tracerx(maf_path, sample_table_path, patient_table_path):
    """Run all TRACERx tissue analyses and return structured results."""
    clinical = load_tracerx_clinical(sample_table_path)
    scan = _scan_tracerx_maf(maf_path, clinical)
    audit = scan["audit"]
    stats = clinical["stats"]
    audit.update({
        "clinical_samples": stats["n_samples"],
        "clinical_patients": stats["n_patients"],
        "clinical_primary_R_regions": stats["n_r_samples"],
        "clinical_LN_samples": stats["n_ln_samples"],
        "clinical_ctdna_samples": stats["n_ctdna_samples"],
        "n_patients": len(clinical["patients"]),
    })
    k_counts = _k_counts_from_sets(scan["k_keys"], clinical["patients"])
    return {
        "study_id": TRACERX_ID,
        "audit": audit,
        "spec6": scan["spec6"],
        "spec12": scan["spec12"],
        "n_kept": audit["kept_rows"],
        "k_counts": k_counts,
        "clonal_records": scan["clonal_records"],
        "regions_by_patient": clinical["regions_by_patient"],
        "patient_universe": clinical["patients"],
        "clinical": stats,
        "patient_table_path": patient_table_path,
    }


def analyse_tcga(study_id, maf_path, sample_table_path):
    """Run one TCGA tissue analysis (LUAD or LUSC) and return structured results."""
    clinical = load_tcga_clinical(sample_table_path, study_id)
    scan = _scan_tcga_maf(
        study_id, maf_path, clinical["sample_to_patient"], clinical["patients"]
    )
    audit = scan["audit"]
    stats = clinical["stats"]
    audit.update({
        "clinical_samples": stats["n_samples"],
        "clinical_patients": stats["n_patients"],
        "n_patients": stats["n_patients"],
    })
    k_counts = _k_counts_from_sets(scan["k_keys"], clinical["patients"])
    return {
        "study_id": study_id,
        "audit": audit,
        "spec6": scan["spec6"],
        "spec12": scan["spec12"],
        "n_kept": audit["kept_rows"],
        "k_counts": k_counts,
        "clinical": stats,
    }


