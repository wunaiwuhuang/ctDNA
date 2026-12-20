#!/usr/bin/env python3
# ============================================================================
# File     : priors_chip.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build chip_vaf from cfdna_msk_2019 cfDNA/paired-tumor MAF data
#            using the not_in_tumor CHIP-enrichment proxy and VAF summaries.
# Inputs   : cfdna_msk_2019 MAF/data_clinical_sample.txt and pipeline.chip.
# Outputs  : chip_vaf dictionary and structured cfdna filter audit.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; no WBC variant labels exist in this MAF.
# ============================================================================

from __future__ import print_function

import collections
import math

from lib.priors_common import (
    MafReader,
    PriorsError,
    classify_snp_row,
    read_clinical_table,
    require_columns,
)
from lib.priors_stats import mean, sample_sd, sorted_quantile

CFDNA_STUDY_ID = "cfdna_msk_2019"
CHIP_REQUIRED_COLUMNS = (
    "Chromosome",
    "Start_Position",
    "Reference_Allele",
    "Tumor_Seq_Allele2",
    "Tumor_Sample_Barcode",
    "Variant_Type",
    "t_alt_count",
    "t_ref_count",
)
MAIN_CHIP_SUBSET = "cfdna_msk_2019_cfdna_nsclc_not_in_tumor"
CHIP_SUBSET_KEYS = (
    MAIN_CHIP_SUBSET,
    "cfdna_msk_2019_cfdna_nsclc_all",
    "cfdna_msk_2019_cfdna_all_cancers_not_in_tumor",
    "cfdna_msk_2019_cfdna_all_cancers_all",
)
LOW_VAF_THRESHOLD = 0.01
PROXY_DEFINITION = (
    "not_in_tumor marks a cfDNA single-base SNP key (Chromosome, Start_Position, "
    "Reference_Allele, Tumor_Seq_Allele2) absent from the same patient's paired "
    "tumor sample filtered variant key set (same single-base SNP, t_alt_count >= 5 "
    "and t_alt_count+t_ref_count >= 30 rules, without the tissue VAF >= 0.05 "
    "threshold). cfdna_msk_2019 MAF has no WBC variant labels; "
    "Matched_Norm_Sample_Barcode points to _wbc only, so not_in_tumor is a "
    "CHIP-enrichment proxy rather than a WBC gold standard."
)


def load_cfdna_clinical(sample_table_path):
    """Load cfdna_msk_2019 clinical sample metadata and cfDNA/tumor pairing stats."""
    header, rows = read_clinical_table(sample_table_path)
    index = require_columns(
        header,
        ("PATIENT_ID", "SAMPLE_ID", "SAMPLE_CLASS", "CANCER_TYPE"),
        "cfdna_msk_2019 clinical sample table",
    )
    sample_info = {}
    patients = set()
    cfdna_samples = set()
    tumor_samples = set()
    for row in rows:
        sample_id = row[index["SAMPLE_ID"]].strip()
        patient_id = row[index["PATIENT_ID"]].strip()
        sample_class = row[index["SAMPLE_CLASS"]].strip()
        cancer_type = row[index["CANCER_TYPE"]].strip()
        if not sample_id or not patient_id:
            raise PriorsError("cfdna_msk_2019 clinical row lacks SAMPLE_ID/PATIENT_ID")
        is_cfdna = (sample_class == "cfDNA") or ("cfdna" in sample_id.lower())
        is_tumor = (sample_class == "Tumor") or sample_id.lower().endswith("_tumor")
        if sample_id in sample_info:
            raise PriorsError("duplicate cfdna_msk_2019 sample id: {}".format(sample_id))
        sample_info[sample_id] = {
            "patient_id": patient_id,
            "sample_class": sample_class,
            "cancer_type": cancer_type,
            "is_cfdna": bool(is_cfdna),
            "is_tumor": bool(is_tumor),
        }
        patients.add(patient_id)
        if is_cfdna:
            cfdna_samples.add(sample_id)
        if is_tumor:
            tumor_samples.add(sample_id)
    cfdna_patients = set(
        info["patient_id"] for info in sample_info.values() if info["is_cfdna"]
    )
    tumor_patients = set(
        info["patient_id"] for info in sample_info.values() if info["is_tumor"]
    )
    stats = {
        "n_samples": len(sample_info),
        "n_patients": len(patients),
        "n_cfdna_samples": len(cfdna_samples),
        "n_tumor_samples": len(tumor_samples),
        "n_patients_with_cfdna": len(cfdna_patients),
        "n_patients_with_tumor": len(tumor_patients),
        "n_paired_patients": len(cfdna_patients & tumor_patients),
    }
    return {"sample_info": sample_info, "stats": stats}


def _new_chip_audit():
    """Return the base filter-audit structure for the cfdna_msk_2019 scan."""
    return {
        "raw_rows": 0,
        "raw_rows_cfdna": 0,
        "raw_rows_tumor": 0,
        "exclusions": {
            "non_snp": 0,
            "invalid_alleles": 0,
            "counts_unparseable": 0,
            "negative_counts": 0,
            "alt_lt_5": 0,
            "depth_lt_30": 0,
        },
        "kept_rows": 0,
        "kept_rows_cfdna": 0,
        "kept_rows_paired_tumor": 0,
        "filter_column_present": False,
        "filter_non_pass_rows_retained": 0,
        "negative_count_rows_retained": 0,
        "vaf_gt_1_rows_retained": 0,
        "vaf_threshold_0.05_applied": False,
    }


def _scan_cfdna_maf(maf_path, sample_info):
    """Stream cfdna_msk_2019 MAF into cfDNA records, tumor key sets and audit."""
    audit = _new_chip_audit()
    cf_records = []
    tumor_sets = collections.defaultdict(set)
    with MafReader(maf_path, CHIP_REQUIRED_COLUMNS) as reader:
        filter_present = reader.has_column("FILTER")
        audit["filter_column_present"] = filter_present
        for row in reader:
            audit["raw_rows"] += 1
            sample = reader.get(row, "Tumor_Sample_Barcode").strip()
            info = sample_info.get(sample)
            if info is None:
                raise PriorsError("unknown cfdna_msk_2019 sample barcode: {}".format(sample))
            if info["is_cfdna"]:
                audit["raw_rows_cfdna"] += 1
            elif info["is_tumor"]:
                audit["raw_rows_tumor"] += 1
            else:
                raise PriorsError("unclassified cfdna_msk_2019 sample: {}".format(sample))
            status, ref, alt, vaf, negative = classify_snp_row(
                row, reader.index, True, False
            )
            if status != "kept":
                audit["exclusions"][status] += 1
                continue
            audit["kept_rows"] += 1
            if negative:
                audit["negative_count_rows_retained"] += 1
            if vaf > 1.0:
                audit["vaf_gt_1_rows_retained"] += 1
            key = (
                reader.get(row, "Chromosome").strip(),
                reader.get(row, "Start_Position").strip(),
                ref,
                alt,
            )
            patient = info["patient_id"]
            if info["is_cfdna"]:
                audit["kept_rows_cfdna"] += 1
                cf_records.append(
                    (sample, patient, info["cancer_type"], key, vaf)
                )
            else:
                audit["kept_rows_paired_tumor"] += 1
                tumor_sets[patient].add(key)
            if filter_present:
                filter_value = reader.get(row, "FILTER").strip()
                if filter_value not in ("PASS", ".", ""):
                    audit["filter_non_pass_rows_retained"] += 1
    reconciles = (
        audit["raw_rows"]
        == sum(audit["exclusions"].values()) + audit["kept_rows"]
    )
    if not reconciles:
        raise PriorsError("cfdna_msk_2019 filter audit does not reconcile")
    if audit["raw_rows"] != audit["raw_rows_cfdna"] + audit["raw_rows_tumor"]:
        raise PriorsError("cfdna_msk_2019 raw row class counts do not reconcile")
    if audit["kept_rows"] != audit["kept_rows_cfdna"] + audit["kept_rows_paired_tumor"]:
        raise PriorsError("cfdna_msk_2019 kept row class counts do not reconcile")
    return cf_records, tumor_sets, audit


def summarize_vaf_values(values):
    """Summarize positive VAF observations with quantiles and log10 moments."""
    if not values:
        raise PriorsError("cannot summarize an empty VAF subset")
    floats = [float(value) for value in values]
    if any((not math.isfinite(value)) or value <= 0.0 for value in floats):
        raise PriorsError("VAF values must be finite and positive")
    sorted_values = sorted(floats)
    logs = [math.log10(value) for value in sorted_values]
    sd_log = sample_sd(logs)
    if sd_log is None:
        raise PriorsError("VAF subset requires at least 2 observations for log10 sd")
    count = len(sorted_values)
    low_count = sum(1 for value in sorted_values if value < LOW_VAF_THRESHOLD)
    return {
        "n": count,
        "min": sorted_values[0],
        "p25": sorted_quantile(sorted_values, 0.25),
        "median": sorted_quantile(sorted_values, 0.50),
        "p75": sorted_quantile(sorted_values, 0.75),
        "max": sorted_values[-1],
        "mean": mean(sorted_values),
        "low_vaf_share": low_count / float(count),
        "log10_vaf_mean": mean(logs),
        "log10_vaf_sd": sd_log,
    }


def _is_nsclc_cancer(cancer_type):
    """Return True for NSCLC cancer labels used in cfdna_msk_2019."""
    text = cancer_type.lower()
    return ("non-small cell lung" in text) or ("nsclc" in text)


def classify_chip_subsets(cf_records, tumor_sets):
    """Split cfDNA records into the four required chip_vaf subsets and summarize."""
    buckets = {key: [] for key in CHIP_SUBSET_KEYS}
    for _, patient, cancer_type, key, vaf in cf_records:
        nsclc = _is_nsclc_cancer(cancer_type)
        not_in_tumor = key not in tumor_sets.get(patient, set())
        if nsclc and not_in_tumor:
            buckets[CHIP_SUBSET_KEYS[0]].append(vaf)
        if nsclc:
            buckets[CHIP_SUBSET_KEYS[1]].append(vaf)
        if not_in_tumor:
            buckets[CHIP_SUBSET_KEYS[2]].append(vaf)
        buckets[CHIP_SUBSET_KEYS[3]].append(vaf)
    return {
        key: summarize_vaf_values(buckets[key]) for key in CHIP_SUBSET_KEYS
    }


def _chip_fit_note(distribution, main):
    """Build the fit_note describing log-uniform and log-normal parameterization."""
    return (
        "Pipeline default chip.vaf_distribution is '{}'; log-uniform bounds are "
        "set to the observed main-subset VAF minimum/maximum [{:.8g}, {:.8g}]. "
        "Log-normal moment estimates on log10(VAF) are log10_vaf_mean = {:.6f} "
        "and log10_vaf_sd = {:.6f} (sample sd, n-1; equal to the sample sd of "
        "log10 VAF) for sensitivity comparison. Fitting uses the cfdna_msk_2019 "
        "main subset only because the msk_ch_2020 extract has no count/VAF columns."
    ).format(
        distribution,
        main["min"],
        main["max"],
        main["log10_vaf_mean"],
        main["log10_vaf_sd"],
    )


def build_chip_vaf(maf_path, sample_table_path, pipeline_chip):
    """Build the chip_vaf block and cfdna_msk_2019 filter audit."""
    if not isinstance(pipeline_chip, dict):
        raise PriorsError("pipeline.chip must be a mapping")
    distribution = pipeline_chip.get("vaf_distribution")
    if not isinstance(distribution, str) or not distribution:
        raise PriorsError("pipeline.chip.vaf_distribution must be a non-empty string")
    clinical = load_cfdna_clinical(sample_table_path)
    cf_records, tumor_sets, audit = _scan_cfdna_maf(
        maf_path, clinical["sample_info"]
    )
    by_subset = classify_chip_subsets(cf_records, tumor_sets)
    main = by_subset[MAIN_CHIP_SUBSET]
    chip_vaf = {
        "distribution": distribution,
        "params": {
            "log_uniform_min": main["min"],
            "log_uniform_max": main["max"],
            "log10_vaf_mean": main["log10_vaf_mean"],
            "log10_vaf_sd": main["log10_vaf_sd"],
        },
        "bounds": [main["min"], main["max"]],
        "n_obs": main["n"],
        "low_vaf_share": main["low_vaf_share"],
        "low_vaf_threshold": LOW_VAF_THRESHOLD,
        "subset": (
            MAIN_CHIP_SUBSET
            + " (NSCLC cfDNA variants not detected in paired tumor; "
            "CHIP-enrichment proxy)"
        ),
        "main_subset_key": MAIN_CHIP_SUBSET,
        "by_subset": by_subset,
        "source_study": CFDNA_STUDY_ID,
        "proxy_definition": PROXY_DEFINITION,
        "fit_note": _chip_fit_note(distribution, main),
    }
    audit.update(clinical["stats"])
    audit["main_subset_n"] = main["n"]
    return {"chip_vaf": chip_vaf, "filter_audit": audit}
