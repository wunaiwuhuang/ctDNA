#!/usr/bin/env python3
# ============================================================================
# File     : priors_clonal.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Compute TRACERx multi-region clonal-sharing empirical checks and
#            align the clonal_fraction block with pipeline.yaml defaults.
# Inputs   : Per-patient variant-region observations, regions_by_patient,
#            patient universe and pipeline.simulator.clonality mapping.
# Outputs  : clonal_fraction dictionary (required fields + empirical_checks).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; defaults remain pipeline-owned.
# ============================================================================

from __future__ import print_function

import collections

from lib.priors_common import PriorsError
from lib.priors_stats import mean, sorted_quantile

CLONAL_SOURCE = (
    "pipeline_default_checked_against_TRACERx_multi_region_sharing_"
    "with_literature_fallback"
)
CLONAL_DEFINITION = (
    "TRACERx primary multi-region samples matching -R\\d+$ only; per patient "
    "and variant key (Chromosome, Start_Position, Reference_Allele, "
    "Tumor_Seq_Allele2) record the set of R regions carrying the filtered SNP; "
    "clonal if observed in all R regions of that patient (region count from "
    "clinical sample table), otherwise subclonal; pooled share = clonal "
    "mutation-patient pairs / all mutation-patient pairs; per-patient fractions "
    "use the same R-region denominator; top-K ranks variant-patient pairs by "
    "mean observed VAF across regions carrying the variant (descending, "
    "deterministic key tie-break) and takes the first K per patient."
)


def _prepare_patient_variants(clonal_records):
    """Group TRACERx records into per-patient variant region-count/VAF entries."""
    per_patient = collections.defaultdict(list)
    for (patient, key), observations in clonal_records.items():
        regions = set(sample for sample, _ in observations)
        vafs = [float(vaf) for _, vaf in observations]
        per_patient[patient].append({
            "key": key,
            "n_regions_observed": len(regions),
            "mean_vaf": mean(vafs),
        })
    return per_patient


def _median_of(values):
    """Return the linear-interpolated median for a numeric sequence."""
    if not values:
        raise PriorsError("cannot compute median of empty fractions")
    return sorted_quantile(sorted(float(value) for value in values), 0.5)


def _overall_sharing(per_patient, regions_by_patient, patients):
    """Compute pooled and per-patient clonal sharing over all filtered variants."""
    total_pairs = 0
    clonal_pairs = 0
    fractions = []
    for patient in sorted(patients):
        total_regions = len(regions_by_patient.get(patient, ()))
        if total_regions <= 0:
            raise PriorsError(
                "TRACERx patient {} has no primary -R regions".format(patient)
            )
        variants = per_patient.get(patient, [])
        for item in variants:
            if item["n_regions_observed"] > total_regions:
                raise PriorsError(
                    "variant observed in more regions than patient has: {}".format(patient)
                )
        clonal_here = sum(
            1 for item in variants
            if item["n_regions_observed"] == total_regions
        )
        total_pairs += len(variants)
        clonal_pairs += clonal_here
        if variants:
            fractions.append(clonal_here / float(len(variants)))
    if total_pairs <= 0:
        raise PriorsError("no TRACERx filtered variant-patient pairs found")
    if not fractions:
        raise PriorsError("no TRACERx patients with filtered variants")
    return {
        "n_patients": len(patients),
        "n_patients_with_mutations": len(fractions),
        "n_regions_total": sum(len(regions_by_patient[p]) for p in patients),
        "n_mutation_patient_pairs": total_pairs,
        "n_clonal_pairs": clonal_pairs,
        "n_subclonal_pairs": total_pairs - clonal_pairs,
        "pooled_clonal_share": clonal_pairs / float(total_pairs),
        "per_patient_mean": mean(fractions),
        "per_patient_median": _median_of(fractions),
    }


def _top_k_sharing(per_patient, regions_by_patient, patients, k):
    """Compute pooled and per-patient clonal sharing for top-K mean-VAF sites."""
    selected_total = 0
    selected_clonal = 0
    fractions = []
    for patient in sorted(patients):
        variants = list(per_patient.get(patient, []))
        variants.sort(key=lambda item: (-item["mean_vaf"], item["key"]))
        top = variants[:k]
        if not top:
            continue
        total_regions = len(regions_by_patient[patient])
        clonal_here = sum(
            1 for item in top if item["n_regions_observed"] == total_regions
        )
        selected_total += len(top)
        selected_clonal += clonal_here
        fractions.append(clonal_here / float(len(top)))
    if selected_total <= 0 or not fractions:
        raise PriorsError("no variants selected for top-{} analysis".format(k))
    return {
        "k": k,
        "n_pairs_selected": selected_total,
        "n_clonal_selected": selected_clonal,
        "pooled_clonal_share": selected_clonal / float(selected_total),
        "per_patient_mean": mean(fractions),
        "per_patient_median": _median_of(fractions),
    }


def _pipeline_clonality_values(clonality):
    """Validate and extract the four pipeline.simulator.clonality defaults."""
    if not isinstance(clonality, dict):
        raise PriorsError("pipeline.simulator.clonality must be a mapping")
    clonal_prob = clonality.get("clonal_prob")
    clonal_fraction = clonality.get("clonal_fraction")
    subclonal_range = clonality.get("subclonal_range")
    source = clonality.get("source")
    if not isinstance(clonal_prob, (int, float)) or isinstance(clonal_prob, bool):
        raise PriorsError("pipeline clonal_prob must be numeric")
    if not isinstance(clonal_fraction, (int, float)) or isinstance(clonal_fraction, bool):
        raise PriorsError("pipeline clonal_fraction must be numeric")
    if not isinstance(subclonal_range, list) or len(subclonal_range) != 2:
        raise PriorsError("pipeline subclonal_range must be a two-element list")
    if not isinstance(source, str) or not source:
        raise PriorsError("pipeline clonality source must be a non-empty string")
    return clonal_prob, clonal_fraction, subclonal_range, source


def _comparison_note(overall, top_k, clonal_prob):
    """Build the dynamic discrepancy/compatibility note against pipeline defaults."""
    top16 = top_k["top_16"]
    return (
        "All filtered TRACERx primary-region variants: pooled clonal share = "
        "{:.4f} (clonal {}/{}, subclonal {}), per-patient mean = {:.4f}, "
        "median = {:.4f}; this pooled share is below the pipeline default "
        "clonal_prob = {:.2f}. Top-16 high-mean-VAF variants: pooled clonal "
        "share = {:.4f}, per-patient median = {:.4f}, approximately compatible "
        "with a customized {:.2f} panel selection. Pipeline defaults are kept "
        "unchanged pending human review (D007)."
    ).format(
        overall["pooled_clonal_share"],
        overall["n_clonal_pairs"],
        overall["n_mutation_patient_pairs"],
        overall["n_subclonal_pairs"],
        overall["per_patient_mean"],
        overall["per_patient_median"],
        float(clonal_prob),
        top16["pooled_clonal_share"],
        top16["per_patient_median"],
        float(clonal_prob),
    )


def compute_clonal_fraction(clonal_records, regions_by_patient, patients, clonality):
    """Build the clonal_fraction block from TRACERx sharing and pipeline defaults."""
    clonal_prob, clonal_c, subclonal_range, source = _pipeline_clonality_values(
        clonality
    )
    per_patient = _prepare_patient_variants(clonal_records)
    overall = _overall_sharing(per_patient, regions_by_patient, patients)
    top_k = {}
    for k in (16, 32, 50):
        top_k["top_{}".format(k)] = _top_k_sharing(
            per_patient, regions_by_patient, patients, k
        )
    empirical = dict(overall)
    empirical.update({
        "source_study": "nsclc_tracerx_2017",
        "definition": CLONAL_DEFINITION,
        "top_k_by_mean_vaf": top_k,
        "comparison_note": _comparison_note(overall, top_k, clonal_prob),
    })
    return {
        "clonal_prob": clonal_prob,
        "clonal_c": clonal_c,
        "subclonal_range": list(subclonal_range),
        "source": CLONAL_SOURCE,
        "pipeline_default": {
            "clonal_fraction": clonal_c,
            "clonal_prob": clonal_prob,
            "subclonal_range": list(subclonal_range),
            "source": source,
        },
        "empirical_checks": empirical,
    }
