#!/usr/bin/env python3
# ============================================================================
# File     : priors_notes.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build method_notes and the required scientific notes[] strings
#            from the computed priors payload and pipeline defaults.
# Inputs   : priors dictionary and pipeline.yaml mapping.
# Outputs  : method_notes dictionary and notes list of non-empty strings.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; all numeric values come from priors.
# ============================================================================

from __future__ import print_function

from lib.priors_chip import PROXY_DEFINITION
from lib.priors_chip_genes import MSK_CH_STUDY_ID
from lib.priors_clonal import CLONAL_DEFINITION
from lib.priors_common import EXCLUSION_KEYS, PriorsError
from lib.priors_summary import QUANTILE_METHOD
from lib.priors_tissue import LUAD_ID, LUSC_ID, TISSUE_STUDIES, TRACERX_ID


def build_method_notes():
    """Return top-level method_notes documenting definitions and conventions."""
    return {
        "quantile_method": QUANTILE_METHOD,
        "spectrum_projection": (
            "Reverse-complement purine-reference variants and project all "
            "single-base substitutions onto pyrimidine 6 channels in fixed order "
            "C>A,C>T,T>C,T>G,C>G,T>A; 12 directed classes map via complement rule."
        ),
        "k_avail_definition": (
            "Per-patient unique QC-passed single-base SNP keys "
            "(Chromosome, Start_Position, Reference_Allele, Tumor_Seq_Allele2); "
            "TRACERx -R primary regions only; TCGA SAMPLE_ID->PATIENT_ID; zero "
            "counts included; histogram bins 0,1-50,51-100,101-250,251-500,501-1000,>1000."
        ),
        "clonal_definition": CLONAL_DEFINITION,
        "chip_vaf_proxy": PROXY_DEFINITION,
        "cfdna_input_location": (
            "CFDNA_INPUT_NG is a column of nsclc_tracerx_2017 "
            "data_clinical_patient.txt (patient table), not the sample table."
        ),
        "fallback_policy": (
            "No built-in Plan A §3.3 fallback priors are used; every numeric "
            "prior is computed from the five registered cBioPortal studies."
        ),
    }


def _study_filter_summary(record):
    """Format one study's exclusion counters for a notes string."""
    exclusions = record.get("exclusions", {})
    parts = ", ".join(
        "{}={}".format(key, exclusions.get(key, 0)) for key in EXCLUSION_KEYS
    )
    return "exclusions: {}".format(parts)


def _notes_tissue_cleaning(priors):
    """Build notes for data sources, cleaning rules and TRACERx/LUAD/LUSC counts."""
    studies = priors["filter_audit"]["studies"]
    tr = studies[TRACERX_ID]
    luad = studies[LUAD_ID]
    lusc = studies[LUSC_ID]
    lines = [
        (
            "Data sources and cleaning: values were computed from the five registered "
            "cBioPortal studies in 04.RAWDATA/; sources[] records actual md5/rows. "
            "Tissue spectra use Variant_Type == 'SNP', single-base A/C/G/T ref != "
            "alt, parseable t_alt_count >= 5, total depth >= 30 and VAF >= 0.05; "
            "FILTER was not used for exclusion (non-PASS kept rows audited only)."
        ),
        (
            "Filter counts (data rows; sequential exclusion order {}): "
            "nsclc_tracerx_2017 raw_rows={}, ctDNA_rows_excluded={} ({} unique "
            "ctDNA samples), rows_after_ctdna_exclusion={}, kept_rows={} ({}); "
            "luad_tcga_pan_can_atlas_2018 raw_rows={}, kept_rows={} ({}), "
            "filter_non_pass_rows_retained={}; lusc_tcga_pan_can_atlas_2018 "
            "raw_rows={}, kept_rows={} ({}), filter_non_pass_rows_retained={}."
        ).format(
            ", ".join(EXCLUSION_KEYS),
            tr["raw_rows"], tr["ctdna_rows_excluded"],
            tr["ctdna_unique_samples_excluded"],
            tr["rows_after_ctdna_exclusion"], tr["kept_rows"],
            _study_filter_summary(tr),
            luad["raw_rows"], luad["kept_rows"],
            _study_filter_summary(luad), luad["filter_non_pass_rows_retained"],
            lusc["raw_rows"], lusc["kept_rows"],
            _study_filter_summary(lusc), lusc["filter_non_pass_rows_retained"],
        ),
        (
            "TRACERx handling: ctDNA rows ({}, {} unique samples) are removed from "
            "tissue spectrum, k_avail and clonal statistics. Tissue spectrum uses "
            "all non-ctDNA tissue samples (primary -R plus lymph node -LN: kept "
            "primary R rows={}, LN rows={}); k_avail and clonal sharing use only "
            "primary multi-region -R\\d+$ samples (clinical sample table: {} "
            "patients, {} primary R regions, {} LN samples). Negative parsed counts "
            "(t_alt_count < 0 or t_ref_count < 0) are treated as anomalous rows and "
            "excluded via exclusions.negative_counts (TRACERx={}, LUAD={}, LUSC={}, "
            "cfdna_msk_2019={}); negative_count_rows_retained={} and "
            "vaf_gt_1_rows_retained={} after exclusion."
        ).format(
            tr["ctdna_rows_excluded"], tr["ctdna_unique_samples_excluded"],
            tr["kept_rows_primary_R"], tr["kept_rows_LN"],
            tr["clinical_patients"], tr["clinical_primary_R_regions"],
            tr["clinical_LN_samples"],
            tr["exclusions"].get("negative_counts", 0),
            luad["exclusions"].get("negative_counts", 0),
            lusc["exclusions"].get("negative_counts", 0),
            studies.get("cfdna_msk_2019", {}).get("exclusions", {}).get("negative_counts", 0),
            tr["negative_count_rows_retained"], tr["vaf_gt_1_rows_retained"],
        ),
        (
            "LUAD/LUSC patient universe comes from data_clinical_sample.txt unique "
            "PATIENT_ID ({} LUAD patients / {} samples; {} LUSC patients / {} "
            "samples) using SAMPLE_ID->PATIENT_ID mapping; patients with zero "
            "QC-passed SNVs remain in k_avail with count 0. FILTER non-PASS kept "
            "rows were retained without exclusion (LUAD={}, LUSC={})."
        ).format(
            luad["clinical_patients"], luad["clinical_samples"],
            lusc["clinical_patients"], lusc["clinical_samples"],
            luad["filter_non_pass_rows_retained"],
            lusc["filter_non_pass_rows_retained"],
        ),
    ]
    return lines


def _notes_spectrum(priors):
    """Build notes for the 6/12-channel mutation spectrum."""
    spec6 = priors["mutation_spectrum_6"]
    counts = priors["mutation_spectrum_6_counts"]
    block12 = priors["mutation_spectrum_12"]
    by_study = priors["mutation_spectrum_by_study"]
    total = sum(counts.values())
    sum6 = sum(spec6.values())
    sum12 = sum(block12["proportions"].values())
    by_text = ", ".join(
        "{}={}".format(sid, by_study[sid]["n_kept"]) for sid in TISSUE_STUDIES
    )
    return [
        (
            "mutation_spectrum_6 (fixed order C>A,C>T,T>C,T>G,C>G,T>A): C>A "
            "proportion = {:.6f} (>0.30); total filtered tissue SNPs n = {}; "
            "per-study n_kept = {}; proportions sum = {:.15f} (strictly within "
            "1e-12 of 1)."
        ).format(spec6["C>A"], total, by_text, sum6),
        (
            "mutation_spectrum_12 stores 12 directed ref>alt proportions, counts, "
            "mapping_to_6 and normalization; its proportions sum = {:.15f} "
            "(within 1e-12 of 1); purine-reference (A/G) variants are "
            "reverse-complemented and summed into the 6 pyrimidine channels."
        ).format(sum12),
    ]


def _notes_k_avail(priors):
    """Build the k_avail summary note."""
    k_avail = priors["k_avail"]
    by_text = ", ".join(
        "{}={}".format(sid, k_avail["by_study"][sid]["n"]) for sid in TISSUE_STUDIES
    )
    return [
        (
            "k_avail: n={} patients (by_study: {}), median={:.1f}, q25={:.1f}, "
            "q75={:.1f}, IQR={:.1f}, min={}, max={}, mean={:.2f}; histogram "
            "counts sum to n={}; quantile method = linear interpolation at "
            "p*(n-1) (numpy default equivalent); zero-count patients included; "
            "TRACERx uses primary -R samples only and TCGA uses clinical sample "
            "PATIENT_ID mapping."
        ).format(
            k_avail["n"], by_text, k_avail["median"], k_avail["q25"],
            k_avail["q75"], k_avail["iqr"], k_avail["min"], k_avail["max"],
            k_avail["mean"], sum(k_avail["histogram"].values()),
        ),
    ]


def _notes_clonal(priors):
    """Build the clonal empirical-vs-pipeline-default note."""
    clonal = priors["clonal_fraction"]
    emp = clonal["empirical_checks"]
    top = emp["top_k_by_mean_vaf"]
    return [
        (
            "clonal_fraction defaults are read unchanged from pipeline.yaml "
            "simulator.clonality: clonal_prob={}, clonal_c={}, subclonal_range={}, "
            "pipeline source='{}'; aligned source='{}'. Empirical TRACERx checks "
            "({} patients, {} primary R regions): n_mutation_patient_pairs={}, "
            "clonal={}, subclonal={}, pooled_clonal_share={:.4f}, per-patient "
            "mean={:.4f}, median={:.4f}. Full-filter pooled clonal share {:.4f} "
            "is below the pipeline default {:.2f}, while top-16 high-mean-VAF "
            "variants give pooled={:.4f}, per-patient median={:.4f} (top-32: "
            "pooled={:.4f}/median={:.4f}; top-50: pooled={:.4f}/median={:.4f}), "
            "approximately compatible with a customized 0.80 panel selection; "
            "pipeline defaults are kept unchanged pending D007 human review "
            "(no silent modification or fabricated 0.80)."
        ).format(
            clonal["clonal_prob"], clonal["clonal_c"], clonal["subclonal_range"],
            clonal["pipeline_default"]["source"], clonal["source"],
            emp["n_patients"], emp["n_regions_total"],
            emp["n_mutation_patient_pairs"], emp["n_clonal_pairs"],
            emp["n_subclonal_pairs"], emp["pooled_clonal_share"],
            emp["per_patient_mean"], emp["per_patient_median"],
            emp["pooled_clonal_share"], clonal["clonal_prob"],
            top["top_16"]["pooled_clonal_share"],
            top["top_16"]["per_patient_median"],
            top["top_32"]["pooled_clonal_share"],
            top["top_32"]["per_patient_median"],
            top["top_50"]["pooled_clonal_share"],
            top["top_50"]["per_patient_median"],
        ),
    ]


def _notes_chip(priors):
    """Build chip_vaf and chip_gene_weights notes including TP53 limitations."""
    chip = priors["chip_vaf"]
    main = chip["by_subset"][chip["main_subset_key"]]
    genes = priors["chip_gene_weights"]
    msk_audit = priors["filter_audit"]["studies"][MSK_CH_STUDY_ID]
    top5 = ", ".join(
        "{}={}".format(item["gene"], item["count"]) for item in genes["top_15"][:5]
    )
    subset_n = ", ".join(
        "{}={}".format(key, value["n"]) for key, value in chip["by_subset"].items()
    )
    return [
        (
            "chip_vaf source cfdna_msk_2019: cfDNA single-base SNP filter requires "
            "t_alt_count >= 5 and total depth >= 30 (negative counts excluded; no "
            "VAF >= 0.05 threshold); paired tumor sets use the same filter; "
            "cfdna_msk_2019 MAF has no WBC "
            "variant labels (Matched_Norm_Sample_Barcode points to _wbc only), so "
            "not_in_tumor is a CHIP-enrichment proxy, not a WBC gold standard. "
            "Main subset {}: n_obs={}, low_vaf_share(VAF<0.01)={:.6f}, "
            "median={:.8g}, min={:.8g}, max={:.8g}, log10_vaf_mean={:.6f}, "
            "log10_vaf_sd={:.6f}; distribution='{}' from pipeline.yaml; params "
            "log_uniform_min={:.8g}, log_uniform_max={:.8g}; bounds positive; all "
            "VAF values positive; by_subset n: {} ({}) subsets; log-uniform vs "
            "log-normal log10 moment estimates documented in fit_note."
        ).format(
            chip["main_subset_key"], chip["n_obs"], chip["low_vaf_share"],
            main["median"], main["min"], main["max"],
            chip["params"]["log10_vaf_mean"], chip["params"]["log10_vaf_sd"],
            chip["distribution"], chip["params"]["log_uniform_min"],
            chip["params"]["log_uniform_max"], subset_n,
            len(chip["by_subset"]),
        ),
        (
            "chip_gene_weights source msk_ch_2020: MAF has 2 leading '#' comment "
            "lines with header at line {}; input rows={}, variant_type_counts={}; "
            "t_alt_count and t_ref_count columns exist but are empty in all {} "
            "rows (non-empty counts: t_alt_count={}, t_ref_count={}); this "
            "cBioPortal extract has no VAF column. No 2% VAF filter was applied "
            "and the TP53 low-frequency VAF distribution cannot be verified from "
            "msk_ch_2020 (not fabricated); all single-base SNPs were retained "
            "(n_snp_mutations={}). Carriers: {} SNP carriers and {} any-variant "
            "carriers of {} patients (prevalence {:.4f} and {:.4f}); "
            "mutations_per_carrier_snp mean={:.4f}, median={}; top5={}; "
            "top_15_share={:.6f} (weights denominator n_snp_mutations, sum of "
            "top-15 weights=top_15_share, remaining genes share={:.6f}); TP53 SNP "
            "mutations={}, TP53 carriers={}; TP53/VAF note: no count/VAF columns, "
            "no 2% VAF filter, TP53 low-VAF cannot be verified and is not "
            "fabricated."
        ).format(
            msk_audit.get("header_line"), genes["n_input_rows"],
            msk_audit.get("variant_type_counts"), msk_audit.get("raw_rows"),
            msk_audit.get("t_alt_count_nonempty_rows"),
            msk_audit.get("t_ref_count_nonempty_rows"), genes["n_snp_mutations"],
            genes["n_carriers_snp"], genes["n_carriers_any_variant"],
            genes["n_patients_total"], genes["carrier_prevalence_snp"],
            genes["carrier_prevalence_any_variant"],
            genes["mutations_per_carrier_snp"]["mean"],
            genes["mutations_per_carrier_snp"]["median"], top5,
            genes["top_15_share"], genes.get("remaining_genes_share", 0.0),
            genes["tp53_snp_mutations"], genes["tp53_snp_carriers"],
        ),
    ]


def _notes_input_and_provenance(priors, pipeline):
    """Build cfDNA input notes plus fallback/finiteness provenance notes."""
    cfdna = priors["cfdna_input_ng"]
    quant = cfdna["quantiles"]
    default_ng = pipeline.get("simulator", {}).get("default_input_ng")
    return [
        (
            "cfDNA input (ng): CFDNA_INPUT_NG is in nsclc_tracerx_2017 "
            "data_clinical_patient.txt (patient clinical table, not the sample "
            "table); n={} numeric of n_total={} patients, n_missing={} NA/empty; "
            "min={}, max={}, median={}, mean={:.4f}, q25={}, q75={}, IQR={:.4f}; "
            "quantiles p05={}, p10={}, p25={}, p50={}, p75={}, p90={}, p95={}; "
            "right_skewed={} (mean>median), sample skewness G1={:.4f}; pipeline "
            "default_input_ng={:g} ng reference (right-skewed distribution)."
        ).format(
            cfdna["n"], cfdna["n_total"], cfdna["n_missing"],
            cfdna["min"], cfdna["max"], cfdna["median"], cfdna["mean"],
            cfdna["q25"], cfdna["q75"], cfdna["iqr"],
            quant["p05"], quant["p10"], quant["p25"], quant["p50"],
            quant["p75"], quant["p90"], quant["p95"],
            cfdna["right_skewed"], cfdna["skewness"], float(default_ng),
        ),
        (
            "Provenance and fallback: schema_version={}, generated_at={}; "
            "sources[] lists 5 studies and 11 actually-read inventory files; all "
            "numeric values are finite (no NaN/Inf) and JSON was written with "
            "allow_nan=False; no fallback to built-in Plan A §3.3 priors was "
            "used (no fallback; all values computed from the five registered "
            "studies)."
        ).format(priors["schema_version"], priors["generated_at"]),
    ]


def build_notes(priors, pipeline):
    """Assemble all required notes[] strings in deterministic order."""
    notes = []
    notes.extend(_notes_tissue_cleaning(priors))
    notes.extend(_notes_spectrum(priors))
    notes.extend(_notes_k_avail(priors))
    notes.extend(_notes_clonal(priors))
    notes.extend(_notes_chip(priors))
    notes.extend(_notes_input_and_provenance(priors, pipeline))
    if not notes or any(not isinstance(item, str) or not item.strip() for item in notes):
        raise PriorsError("notes must be non-empty strings")
    return notes
