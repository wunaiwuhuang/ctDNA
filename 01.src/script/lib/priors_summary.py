#!/usr/bin/env python3
# ============================================================================
# File     : priors_summary.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Build mutation spectrum (6/12 channels), k_avail summaries and
#            cfdna_input_ng distribution for 01.priors.
# Inputs   : Per-study spectrum counts, k_avail count maps and TRACERx clinical
#            patient table path/metadata.
# Outputs  : Spectrum, k_avail and cfDNA input dictionaries for priors.json.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/01.extract_priors.py
# Notes    : Python 3.6.8 compatible; no hardcoded result values.
# ============================================================================

from __future__ import print_function

from lib.priors_common import (
    DIRECT_12_KEYS,
    DIRECT_12_TO_6,
    PYRIMIDINE_6_KEYS,
    PriorsError,
    parse_number,
    read_clinical_table,
    require_columns,
)
from lib.priors_stats import mean, sample_skewness, sorted_quantile
from lib.priors_tissue import TISSUE_STUDIES, TRACERX_ID

HISTOGRAM_LABELS = (
    "0", "1-50", "51-100", "101-250", "251-500", "501-1000", ">1000",
)
HISTOGRAM_BINS = {
    "0": "count == 0",
    "1-50": "1 <= count <= 50",
    "51-100": "51 <= count <= 100",
    "101-250": "101 <= count <= 250",
    "251-500": "251 <= count <= 500",
    "501-1000": "501 <= count <= 1000",
    ">1000": "count > 1000",
}
QUANTILE_METHOD = (
    "linear interpolation at p*(n-1) on sorted values "
    "(equivalent to numpy default / Hyndman-Fan type 7)"
)
TRACERX_DEFINITION = (
    "Filtered single-base SNPs from all non-ctDNA TRACERx tissue samples "
    "(primary multi-region -R plus lymph node -LN); ctDNA rows excluded."
)
TCGA_DEFINITION = (
    "Filtered single-base SNPs from primary {study} tissue samples; "
    "patient universe from data_clinical_sample.txt."
)


def _spectrum_proportions(counts, keys, label):
    """Validate count keys and return ordered counts, proportions and total."""
    ordered = {key: int(counts.get(key, 0)) for key in keys}
    total = sum(ordered.values())
    if total <= 0:
        raise PriorsError("{} has no counted variants".format(label))
    proportions = {key: ordered[key] / float(total) for key in keys}
    if abs(sum(proportions.values()) - 1.0) > 1e-12:
        raise PriorsError("{} proportions do not sum to 1".format(label))
    return ordered, proportions, total


def build_spectrum_outputs(combined6, combined12, study_data):
    """Build 6-channel, 12-channel and per-study spectrum outputs."""
    counts6, prop6, total6 = _spectrum_proportions(
        combined6, PYRIMIDINE_6_KEYS, "mutation_spectrum_6"
    )
    counts12, prop12, total12 = _spectrum_proportions(
        combined12, DIRECT_12_KEYS, "mutation_spectrum_12"
    )
    if total6 != total12:
        raise PriorsError("6-channel and 12-channel totals differ")
    mapped = {key: 0 for key in PYRIMIDINE_6_KEYS}
    for key in DIRECT_12_KEYS:
        mapped[DIRECT_12_TO_6[key]] += counts12[key]
    if mapped != counts6:
        raise PriorsError("12-channel projection does not reproduce 6-channel counts")
    by_study = {}
    for study_id in TISSUE_STUDIES:
        if study_id not in study_data:
            raise PriorsError("missing spectrum input for {}".format(study_id))
        record = study_data[study_id]
        s6_counts, s6_prop, s6_total = _spectrum_proportions(
            record["spec6"], PYRIMIDINE_6_KEYS, study_id
        )
        _, _, s12_total = _spectrum_proportions(
            record["spec12"], DIRECT_12_KEYS, study_id + "_12"
        )
        if s6_total != int(record["n_kept"]) or s12_total != s6_total:
            raise PriorsError("{} spectrum total mismatch".format(study_id))
        by_study[study_id] = {
            "n_kept": s6_total,
            "counts": s6_counts,
            "spectrum_6": s6_prop,
            "definition": record["definition"],
        }
    for key in PYRIMIDINE_6_KEYS:
        if sum(by_study[sid]["counts"][key] for sid in TISSUE_STUDIES) != counts6[key]:
            raise PriorsError("per-study counts do not sum to combined {}".format(key))
    if sum(by_study[sid]["n_kept"] for sid in TISSUE_STUDIES) != total6:
        raise PriorsError("per-study n_kept does not sum to combined total")
    block12 = {
        "proportions": prop12,
        "counts": counts12,
        "mapping_to_6": {key: DIRECT_12_TO_6[key] for key in DIRECT_12_KEYS},
        "normalization": (
            "Pyrimidine-standard 6-channel projection: purine-reference (A/G) "
            "variants are reverse-complemented to the pyrimidine strand and the "
            "12 directed ref>alt classes are summed into the 6 channels; both "
            "mutation_spectrum_12 proportions and mutation_spectrum_6 sum to 1."
        ),
    }
    return {
        "mutation_spectrum_6": prop6,
        "mutation_spectrum_6_counts": counts6,
        "mutation_spectrum_12": block12,
        "mutation_spectrum_by_study": by_study,
    }


def _histogram_count_bin(count):
    """Return the fixed k_avail histogram label for one patient count."""
    if count == 0:
        return "0"
    if count <= 50:
        return "1-50"
    if count <= 100:
        return "51-100"
    if count <= 250:
        return "101-250"
    if count <= 500:
        return "251-500"
    if count <= 1000:
        return "501-1000"
    return ">1000"


def summarize_k_avail_values(values):
    """Summarize a sequence of non-negative per-patient k_avail counts."""
    if not values:
        raise PriorsError("cannot summarize empty k_avail values")
    ints = sorted(int(value) for value in values)
    if any(float(orig) != float(int(orig)) or int(orig) < 0 for orig in values):
        raise PriorsError("k_avail values must be non-negative integers")
    floats = [float(value) for value in ints]
    count = len(floats)
    histogram = {label: 0 for label in HISTOGRAM_LABELS}
    for value in ints:
        histogram[_histogram_count_bin(value)] += 1
    if sum(histogram.values()) != count:
        raise PriorsError("k_avail histogram does not sum to n")
    q25 = sorted_quantile(floats, 0.25)
    median = sorted_quantile(floats, 0.5)
    q75 = sorted_quantile(floats, 0.75)
    return {
        "n": count,
        "median": median,
        "iqr": q75 - q25,
        "histogram": histogram,
        "q25": q25,
        "q75": q75,
        "min": ints[0],
        "max": ints[-1],
        "mean": mean(floats),
        "histogram_bins": dict(HISTOGRAM_BINS),
        "quantile_method": QUANTILE_METHOD,
    }


def build_k_avail(k_counts_by_study):
    """Build combined and per-study k_avail summaries from patient count maps."""
    by_study = {}
    combined = []
    for study_id in TISSUE_STUDIES:
        if study_id not in k_counts_by_study:
            raise PriorsError("missing k_avail counts for {}".format(study_id))
        counts = list(k_counts_by_study[study_id].values())
        combined.extend(counts)
        by_study[study_id] = summarize_k_avail_values(counts)
    summary = summarize_k_avail_values(combined)
    if sum(by_study[study_id]["n"] for study_id in TISSUE_STUDIES) != summary["n"]:
        raise PriorsError("k_avail by_study n does not sum to combined n")
    parts = ", ".join(
        "{}={}".format(study_id, by_study[study_id]["n"]) for study_id in TISSUE_STUDIES
    )
    summary["by_study"] = by_study
    summary["definition"] = (
        "Per-patient count of unique QC-passed single-base SNP keys "
        "(Chromosome, Start_Position, Reference_Allele, Tumor_Seq_Allele2); "
        "TRACERx uses primary multi-region -R samples only; TCGA uses "
        "SAMPLE_ID->PATIENT_ID from data_clinical_sample.txt; patient universe "
        "includes zero-count patients ({}; total n={}).".format(parts, summary["n"])
    )
    return summary


def compute_cfdna_input(patient_table_path, source_file_rel, default_input_ng):
    """Compute the cfDNA input (ng) distribution from TRACERx patient clinical."""
    header, rows = read_clinical_table(patient_table_path)
    index = require_columns(
        header, ("CFDNA_INPUT_NG",), "TRACERx clinical patient table"
    )
    values = []
    for row in rows:
        parsed = parse_number(row[index["CFDNA_INPUT_NG"]])
        if parsed is not None:
            values.append(parsed)
    if not values:
        raise PriorsError("no numeric CFDNA_INPUT_NG values found")
    default_value = parse_number(str(default_input_ng))
    if default_value is None:
        raise PriorsError("pipeline default_input_ng is not numeric")
    sorted_values = sorted(values)
    count = len(sorted_values)
    probs = (("p05", 0.05), ("p10", 0.10), ("p25", 0.25), ("p50", 0.50),
             ("p75", 0.75), ("p90", 0.90), ("p95", 0.95))
    quantiles = {
        label: sorted_quantile(sorted_values, prob) for label, prob in probs
    }
    min_value = sorted_values[0]
    max_value = sorted_values[-1]
    mean_value = mean(sorted_values)
    median_value = quantiles["p50"]
    q25 = quantiles["p25"]
    q75 = quantiles["p75"]
    return {
        "source_study": TRACERX_ID,
        "source_file": source_file_rel,
        "source_column": "CFDNA_INPUT_NG",
        "unit": "ng",
        "n": count,
        "n_total": len(rows),
        "n_missing": len(rows) - count,
        "min": min_value,
        "max": max_value,
        "range": [min_value, max_value],
        "median": median_value,
        "mean": mean_value,
        "q25": q25,
        "q75": q75,
        "iqr": q75 - q25,
        "quantiles": quantiles,
        "quantile_method": QUANTILE_METHOD,
        "right_skewed": bool(mean_value > median_value),
        "skewness": sample_skewness(sorted_values),
        "skewness_method": (
            "Bias-corrected sample skewness G1 = n/((n-1)(n-2)) * "
            "sum(((x-mean)/s)^3), with s = sample standard deviation (n-1)."
        ),
        "pipeline_default_input_ng": default_value,
    }
