#!/usr/bin/env python3
# ============================================================================
# File     : priors_chip_genes.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build chip_gene_weights and carrier statistics from msk_ch_2020
#            single-base SNPs without applying a fabricated VAF threshold.
# Inputs   : msk_ch_2020 MAF and data_clinical_sample.txt.
# Outputs  : chip_gene_weights dictionary and structured msk_ch_2020 audit.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; count columns are empty in this extract.
# ============================================================================

from __future__ import print_function

import collections

from lib.priors_common import (
    MafReader,
    PriorsError,
    classify_snp_row,
    read_clinical_table,
    require_columns,
)
from lib.priors_stats import mean, sorted_quantile

MSK_CH_STUDY_ID = "msk_ch_2020"
MSK_CH_REQUIRED_COLUMNS = (
    "Hugo_Symbol",
    "Variant_Type",
    "Reference_Allele",
    "Tumor_Seq_Allele2",
    "Tumor_Sample_Barcode",
)
MSK_CH_COUNT_COLUMNS = ("t_alt_count", "t_ref_count")


def load_msk_ch_clinical(sample_table_path):
    """Load msk_ch_2020 sample->patient map and unique patient universe."""
    header, rows = read_clinical_table(sample_table_path)
    index = require_columns(
        header, ("PATIENT_ID", "SAMPLE_ID"), "msk_ch_2020 clinical sample table"
    )
    sample_to_patient = {}
    patients = set()
    for row in rows:
        patient = row[index["PATIENT_ID"]].strip()
        sample = row[index["SAMPLE_ID"]].strip()
        if not sample or not patient:
            raise PriorsError("msk_ch_2020 clinical row lacks PATIENT_ID/SAMPLE_ID")
        if sample in sample_to_patient and sample_to_patient[sample] != patient:
            raise PriorsError("conflicting patient for msk_ch_2020 sample {}".format(sample))
        sample_to_patient[sample] = patient
        patients.add(patient)
    stats = {"n_samples": len(sample_to_patient), "n_patients": len(patients)}
    return {
        "sample_to_patient": sample_to_patient,
        "patients": patients,
        "stats": stats,
    }


def _counts_empty_flags(audit, alt_present, ref_present):
    """Fill count-column presence/emptiness audit flags without inventing values."""
    audit["t_alt_count_present"] = bool(alt_present)
    audit["t_ref_count_present"] = bool(ref_present)
    audit["t_alt_count_all_empty"] = bool(
        alt_present and audit["t_alt_count_nonempty_rows"] == 0
    )
    audit["t_ref_count_all_empty"] = bool(
        ref_present and audit["t_ref_count_nonempty_rows"] == 0
    )
    audit["counts_columns_all_empty"] = bool(
        audit["t_alt_count_all_empty"] and audit["t_ref_count_all_empty"]
    )
    audit["vaf_filter_applied"] = False


def _record_msk_ch_row(reader, row, audit, state, sample_to_patient, patients):
    """Accumulate one msk_ch_2020 MAF row into scan state and audit counters."""
    if audit["t_alt_count_present"] and reader.get(row, "t_alt_count").strip() != "":
        audit["t_alt_count_nonempty_rows"] += 1
    if audit["t_ref_count_present"] and reader.get(row, "t_ref_count").strip() != "":
        audit["t_ref_count_nonempty_rows"] += 1
    variant_type = reader.get(row, "Variant_Type").strip() or "<empty>"
    state["variant_type_counts"][variant_type] += 1
    sample = reader.get(row, "Tumor_Sample_Barcode").strip()
    patient = sample_to_patient.get(sample)
    if patient is None or patient not in patients:
        raise PriorsError("unmapped msk_ch_2020 sample barcode: {}".format(sample))
    state["any_carriers"].add(patient)
    status, _, _, _, _ = classify_snp_row(row, reader.index, False, False)
    if status != "kept":
        audit["exclusions"][status] += 1
        return
    audit["kept_rows"] += 1
    gene = reader.get(row, "Hugo_Symbol").strip()
    if not gene:
        raise PriorsError("empty Hugo_Symbol in msk_ch_2020 SNP row")
    state["gene_counts"][gene] += 1
    state["snp_carriers"].add(patient)
    state["per_carrier"][patient] += 1
    if gene == "TP53":
        state["tp53_snp_mutations"] += 1
        state["tp53_carriers"].add(patient)


def scan_msk_ch_maf(maf_path, sample_to_patient, patients):
    """Stream msk_ch_2020 MAF and aggregate single-base SNP gene/carrier stats."""
    audit = {
        "raw_rows": 0,
        "header_line": None,
        "exclusions": {"non_snp": 0, "invalid_alleles": 0},
        "kept_rows": 0,
        "variant_type_counts": {},
        "t_alt_count_nonempty_rows": 0,
        "t_ref_count_nonempty_rows": 0,
        "negative_count_rows_retained": 0,
        "vaf_gt_1_rows_retained": 0,
    }
    state = {
        "variant_type_counts": collections.Counter(),
        "gene_counts": collections.Counter(),
        "snp_carriers": set(),
        "any_carriers": set(),
        "per_carrier": collections.Counter(),
        "tp53_snp_mutations": 0,
        "tp53_carriers": set(),
    }
    with MafReader(maf_path, MSK_CH_REQUIRED_COLUMNS) as reader:
        audit["header_line"] = reader.header_line_number
        alt_present = reader.has_column("t_alt_count")
        ref_present = reader.has_column("t_ref_count")
        audit["t_alt_count_present"] = bool(alt_present)
        audit["t_ref_count_present"] = bool(ref_present)
        for row in reader:
            audit["raw_rows"] += 1
            _record_msk_ch_row(
                reader, row, audit, state, sample_to_patient, patients
            )
    _counts_empty_flags(audit, alt_present, ref_present)
    audit["variant_type_counts"] = dict(sorted(state["variant_type_counts"].items()))
    audit["n_patients_total"] = len(patients)
    audit["n_carriers_snp"] = len(state["snp_carriers"])
    audit["n_carriers_any_variant"] = len(state["any_carriers"])
    audit["tp53_snp_mutations"] = state["tp53_snp_mutations"]
    audit["tp53_snp_carriers"] = len(state["tp53_carriers"])
    reconciles = (
        audit["raw_rows"]
        == sum(audit["exclusions"].values()) + audit["kept_rows"]
    )
    if not reconciles:
        raise PriorsError("msk_ch_2020 filter audit does not reconcile")
    return {
        "audit": audit,
        "gene_counts": state["gene_counts"],
        "snp_carriers": state["snp_carriers"],
        "any_carriers": state["any_carriers"],
        "per_carrier": state["per_carrier"],
        "tp53_snp_mutations": state["tp53_snp_mutations"],
        "tp53_carriers": state["tp53_carriers"],
    }


def _summarize_carrier_counts(per_carrier):
    """Summarize SNP mutations per carrier patient."""
    values = sorted(int(value) for value in per_carrier.values())
    if not values:
        raise PriorsError("no msk_ch_2020 SNP carriers to summarize")
    floats = [float(value) for value in values]
    return {
        "n_carriers": len(values),
        "total_snp_mutations": sum(values),
        "mean": mean(floats),
        "min": values[0],
        "q25": sorted_quantile(floats, 0.25),
        "median": sorted_quantile(floats, 0.50),
        "q75": sorted_quantile(floats, 0.75),
        "max": values[-1],
    }


def _tp53_note(n_rows, alt_nonempty, ref_nonempty, tp53_count, tp53_carriers):
    """Build the explicit TP53/no-VAF extract limitation note."""
    return (
        "msk_ch_2020 MAF contains t_alt_count and t_ref_count header columns, "
        "but they are empty in all {n_rows} rows (non-empty: t_alt_count={alt}, "
        "t_ref_count={ref}); this cBioPortal extract has no VAF column. All "
        "single-base SNPs (Variant_Type == SNP, ref/alt single A/C/G/T, "
        "ref != alt) were retained without applying a 2% VAF filter; TP53 SNP "
        "observations = {tp53} across {carriers} carriers. The TP53 low-VAF "
        "(<2%) distribution cannot be verified from the msk_ch_2020 extract and "
        "is not fabricated; msk_ch_2020 informs gene weights and carrier "
        "prevalence only, while VAF distribution comes from cfdna_msk_2019."
    ).format(
        n_rows=n_rows,
        alt=alt_nonempty,
        ref=ref_nonempty,
        tp53=tp53_count,
        carriers=tp53_carriers,
    )


def _denominator_text(n_snp, n_input, top_share, remaining):
    """Build the chip_gene_weights denominator explanation."""
    return (
        "n_snp_mutations={} single-base SNPs retained from {} input rows "
        "(Variant_Type == SNP, ref/alt single A/C/G/T, ref != alt; no VAF "
        "filter because count/VAF columns are empty). weights = gene_count / "
        "n_snp_mutations; sum(top_15 weights) = top_15_share = {:.6f}; the "
        "non-top-15 genes account for 1 - top_15_share = {:.6f}."
    ).format(n_snp, n_input, top_share, remaining)


def build_chip_gene_weights(maf_path, sample_table_path):
    """Build the chip_gene_weights block and msk_ch_2020 filter audit."""
    clinical = load_msk_ch_clinical(sample_table_path)
    scan = scan_msk_ch_maf(
        maf_path, clinical["sample_to_patient"], clinical["patients"]
    )
    audit = scan["audit"]
    n_snp = audit["kept_rows"]
    if n_snp <= 0:
        raise PriorsError("no msk_ch_2020 single-base SNPs retained")
    gene_counts = scan["gene_counts"]
    top_items = sorted(gene_counts.items(), key=lambda item: (-item[1], item[0]))[:15]
    if len(top_items) != 15:
        raise PriorsError("msk_ch_2020 has fewer than 15 SNP genes")
    weights = {gene: count / float(n_snp) for gene, count in top_items}
    counts = {gene: int(count) for gene, count in top_items}
    top_15 = [
        {"gene": gene, "count": int(count), "weight": weights[gene]}
        for gene, count in top_items
    ]
    top_15_share = sum(count for _, count in top_items) / float(n_snp)
    remaining_share = 1.0 - top_15_share
    n_patients = clinical["stats"]["n_patients"]
    if n_patients <= 0:
        raise PriorsError("msk_ch_2020 clinical table has no patients")
    n_carriers_snp = len(scan["snp_carriers"])
    n_carriers_any = len(scan["any_carriers"])
    weights_block = {
        "source_study": MSK_CH_STUDY_ID,
        "denominator": _denominator_text(n_snp, audit["raw_rows"], top_15_share,
                                         remaining_share),
        "n_snp_mutations": n_snp,
        "n_input_rows": audit["raw_rows"],
        "n_carriers_snp": n_carriers_snp,
        "n_carriers_any_variant": n_carriers_any,
        "n_patients_total": n_patients,
        "carrier_prevalence_snp": n_carriers_snp / float(n_patients),
        "carrier_prevalence_any_variant": n_carriers_any / float(n_patients),
        "mutations_per_carrier_snp": _summarize_carrier_counts(scan["per_carrier"]),
        "top_15": top_15,
        "weights": weights,
        "counts": counts,
        "top_15_share": top_15_share,
        "remaining_genes_share": remaining_share,
        "n_genes_total": len(gene_counts),
        "tp53_snp_mutations": scan["tp53_snp_mutations"],
        "tp53_snp_carriers": len(scan["tp53_carriers"]),
        "tp53_note": _tp53_note(
            audit["raw_rows"],
            audit["t_alt_count_nonempty_rows"],
            audit["t_ref_count_nonempty_rows"],
            scan["tp53_snp_mutations"],
            len(scan["tp53_carriers"]),
        ),
        "vaf_counts_available": False,
    }
    audit.update({
        "n_samples": clinical["stats"]["n_samples"],
        "n_patients_total": n_patients,
    })
    return {"chip_gene_weights": weights_block, "filter_audit": audit}
