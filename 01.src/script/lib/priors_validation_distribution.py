#!/usr/bin/env python3
# ============================================================================
# File     : priors_validation_distribution.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Validation checks for spectrum, k_avail and clonal_fraction
#            blocks in priors.json.
# Inputs   : Loaded priors.json and pipeline.yaml mapping.
# Outputs  : (passed, detail) tuples appended to validation checks by caller.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/02.validate_priors.py
# Notes    : Python 3.6.8 compatible; validates without hardcoding results.
# ============================================================================

from __future__ import print_function

from lib.priors_common import DIRECT_12_KEYS, DIRECT_12_TO_6, PYRIMIDINE_6_KEYS
from lib.priors_validation_meta import TISSUE_IDS, close_enough, is_number

HISTOGRAM_LABELS = (
    "0", "1-50", "51-100", "101-250", "251-500", "501-1000", ">1000",
)


def _is_int(value):
    """Return True for plain ints excluding booleans."""
    return isinstance(value, int) and not isinstance(value, bool)


def check_spectrum_6(priors):
    """Validate 6-channel spectrum keys, range, sum-to-1 and counts consistency."""
    spec6 = priors.get("mutation_spectrum_6")
    if not isinstance(spec6, dict):
        return False, "mutation_spectrum_6 is not an object"
    errors = []
    if set(spec6.keys()) != set(PYRIMIDINE_6_KEYS):
        errors.append("6-channel keys mismatch")
    else:
        for key in PYRIMIDINE_6_KEYS:
            value = spec6[key]
            if not is_number(value) or value < 0.0 or value > 1.0:
                errors.append("invalid proportion {}".format(key))
        total = sum(float(spec6[key]) for key in PYRIMIDINE_6_KEYS)
        if not close_enough(total, 1.0, 1e-12):
            errors.append("proportions sum {:.17g} != 1".format(total))
    counts = priors.get("mutation_spectrum_6_counts")
    if not isinstance(counts, dict) or set(counts.keys()) != set(PYRIMIDINE_6_KEYS):
        errors.append("mutation_spectrum_6_counts missing or keys mismatch")
    else:
        if any(not _is_int(counts[key]) or counts[key] < 0 for key in PYRIMIDINE_6_KEYS):
            errors.append("6-channel counts must be non-negative ints")
        else:
            count_total = sum(counts[key] for key in PYRIMIDINE_6_KEYS)
            if count_total <= 0:
                errors.append("6-channel counts total is zero")
            elif not errors:
                for key in PYRIMIDINE_6_KEYS:
                    expected = counts[key] / float(count_total)
                    if not close_enough(spec6[key], expected, 1e-12):
                        errors.append("proportion/count mismatch at {}".format(key))
    if errors:
        return False, "; ".join(errors[:5])
    return True, "6 keys valid; sum=1 within 1e-12; counts total={}".format(
        sum(counts[key] for key in PYRIMIDINE_6_KEYS)
    )


def check_spectrum_12(priors):
    """Validate optional 12-channel block keys, sum, mapping and counts."""
    block = priors.get("mutation_spectrum_12")
    if block is None:
        return True, "mutation_spectrum_12 absent (optional)"
    if not isinstance(block, dict):
        return False, "mutation_spectrum_12 is not an object"
    errors = []
    props = block.get("proportions")
    counts = block.get("counts")
    mapping = block.get("mapping_to_6")
    if not isinstance(props, dict) or set(props.keys()) != set(DIRECT_12_KEYS):
        errors.append("12-channel proportions keys mismatch")
    else:
        if any(not is_number(props[k]) or props[k] < 0.0 or props[k] > 1.0 for k in DIRECT_12_KEYS):
            errors.append("12-channel proportions invalid")
        sum12 = sum(float(props[k]) for k in DIRECT_12_KEYS)
        if not close_enough(sum12, 1.0, 1e-12):
            errors.append("12-channel proportions sum {:.17g} != 1".format(sum12))
    if not isinstance(counts, dict) or set(counts.keys()) != set(DIRECT_12_KEYS):
        errors.append("12-channel counts keys mismatch")
    elif any(not _is_int(counts[k]) or counts[k] < 0 for k in DIRECT_12_KEYS):
        errors.append("12-channel counts invalid")
    if not isinstance(mapping, dict) or set(mapping.keys()) != set(DIRECT_12_KEYS):
        errors.append("mapping_to_6 keys mismatch")
    else:
        for key in DIRECT_12_KEYS:
            if mapping.get(key) != DIRECT_12_TO_6[key]:
                errors.append("mapping_to_6 mismatch at {}".format(key))
    if not isinstance(block.get("normalization"), str) or not block["normalization"].strip():
        errors.append("normalization note missing")
    counts6 = priors.get("mutation_spectrum_6_counts")
    if (isinstance(counts, dict) and isinstance(counts6, dict)
            and not errors and all(k in counts for k in DIRECT_12_KEYS)):
        mapped = {key: 0 for key in PYRIMIDINE_6_KEYS}
        for key in DIRECT_12_KEYS:
            mapped[DIRECT_12_TO_6[key]] += counts[key]
        if mapped != counts6:
            errors.append("12-channel counts do not aggregate to 6-channel counts")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "12 keys valid; sum=1 within 1e-12; mapping_to_6 matches rule"


def check_spectrum_by_study(priors):
    """Validate per-study spectrum blocks and their sums against combined counts."""
    by_study = priors.get("mutation_spectrum_by_study")
    if not isinstance(by_study, dict) or set(by_study.keys()) != set(TISSUE_IDS):
        return False, "mutation_spectrum_by_study must cover 3 tissue studies"
    errors = []
    total_n = 0
    summed_counts = {key: 0 for key in PYRIMIDINE_6_KEYS}
    for study_id in TISSUE_IDS:
        block = by_study.get(study_id)
        if not isinstance(block, dict):
            errors.append("{} block not object".format(study_id))
            continue
        n_kept = block.get("n_kept")
        counts = block.get("counts")
        spectrum = block.get("spectrum_6")
        if not _is_int(n_kept) or n_kept <= 0:
            errors.append("{} n_kept invalid".format(study_id))
            continue
        if not isinstance(counts, dict) or set(counts.keys()) != set(PYRIMIDINE_6_KEYS):
            errors.append("{} counts keys mismatch".format(study_id))
            continue
        if sum(counts.values()) != n_kept:
            errors.append("{} counts sum != n_kept".format(study_id))
        for key in PYRIMIDINE_6_KEYS:
            summed_counts[key] += int(counts.get(key, 0))
        if not isinstance(spectrum, dict) or set(spectrum.keys()) != set(PYRIMIDINE_6_KEYS):
            errors.append("{} spectrum_6 keys mismatch".format(study_id))
        elif not close_enough(sum(float(spectrum[k]) for k in PYRIMIDINE_6_KEYS), 1.0, 1e-12):
            errors.append("{} spectrum sum != 1".format(study_id))
        total_n += n_kept
    counts6 = priors.get("mutation_spectrum_6_counts")
    if isinstance(counts6, dict):
        if total_n != sum(counts6.get(key, 0) for key in PYRIMIDINE_6_KEYS):
            errors.append("by-study n_kept total != combined counts")
        for key in PYRIMIDINE_6_KEYS:
            if summed_counts[key] != counts6.get(key):
                errors.append("by-study counts sum mismatch at {}".format(key))
                break
    else:
        errors.append("combined counts unavailable for cross-check")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "3 study blocks valid; n_kept and counts sum to combined totals"


def _k_summary_errors(summary, label):
    """Return a list of structural/quantile errors for one k_avail summary."""
    if not isinstance(summary, dict):
        return ["{} is not an object".format(label)]
    required = ("n", "median", "iqr", "histogram", "q25", "q75", "min", "max",
                "mean", "histogram_bins")
    missing = [key for key in required if key not in summary]
    if missing:
        return ["{} missing {}".format(label, ", ".join(missing))]
    errors = []
    n_value = summary.get("n")
    if not _is_int(n_value) or n_value <= 0:
        errors.append("{} n invalid".format(label))
    histogram = summary.get("histogram")
    if not isinstance(histogram, dict) or set(histogram.keys()) != set(HISTOGRAM_LABELS):
        errors.append("{} histogram labels mismatch".format(label))
    elif any(not _is_int(histogram[k]) or histogram[k] < 0 for k in HISTOGRAM_LABELS):
        errors.append("{} histogram counts invalid".format(label))
    elif _is_int(n_value) and sum(histogram.values()) != n_value:
        errors.append("{} histogram sum != n".format(label))
    bins = summary.get("histogram_bins")
    if not isinstance(bins, dict) or set(bins.keys()) != set(HISTOGRAM_LABELS):
        errors.append("{} histogram_bins mismatch".format(label))
    for key in ("median", "iqr", "q25", "q75", "min", "max", "mean"):
        if not is_number(summary.get(key)):
            errors.append("{} {} not finite number".format(label, key))
    if not errors:
        q25, median, q75 = summary["q25"], summary["median"], summary["q75"]
        low, high = summary["min"], summary["max"]
        if not (low <= q25 <= median <= q75 <= high):
            errors.append("{} quantile ordering invalid".format(label))
        if not close_enough(summary["iqr"], float(q75) - float(q25), 1e-9):
            errors.append("{} iqr != q75-q25".format(label))
        if not (low <= summary["mean"] <= high):
            errors.append("{} mean outside min/max".format(label))
    return errors


def check_k_avail(priors):
    """Validate k_avail required keys, histogram sum, by_study sums and quantiles."""
    k_avail = priors.get("k_avail")
    errors = _k_summary_errors(k_avail, "k_avail")
    if not isinstance(k_avail, dict):
        return False, "; ".join(errors)
    if "by_study" not in k_avail:
        errors.append("k_avail missing by_study")
    by_study = k_avail.get("by_study")
    if not isinstance(by_study, dict) or set(by_study.keys()) != set(TISSUE_IDS):
        errors.append("k_avail by_study must cover 3 tissue studies")
    else:
        for study_id in TISSUE_IDS:
            errors.extend(_k_summary_errors(by_study.get(study_id), study_id))
        n_by = sum(by_study[s].get("n", 0) for s in TISSUE_IDS if isinstance(by_study.get(s), dict))
        if _is_int(k_avail.get("n")) and n_by != k_avail.get("n"):
            errors.append("by_study n sum != top n")
        if not errors:
            for label in HISTOGRAM_LABELS:
                combined_hist = sum(by_study[s]["histogram"][label] for s in TISSUE_IDS)
                if combined_hist != k_avail["histogram"][label]:
                    errors.append("combined histogram != sum by_study at {}".format(label))
                    break
    if errors:
        return False, "; ".join(errors[:5])
    return True, "k_avail n={} histogram sums to n; by_study 3 studies sum to n={}".format(
        k_avail["n"], k_avail["n"]
    )


def check_clonal_fraction(priors, pipeline):
    """Validate clonal_fraction defaults/pipeline alignment and empirical checks."""
    clonal = priors.get("clonal_fraction")
    if not isinstance(clonal, dict):
        return False, "clonal_fraction is not an object"
    required = ("clonal_prob", "clonal_c", "subclonal_range", "source",
                "empirical_checks", "pipeline_default")
    missing = [key for key in required if key not in clonal]
    if missing:
        return False, "clonal_fraction missing {}".format(", ".join(missing))
    errors = []
    pipe_cl = pipeline.get("simulator", {}).get("clonality", {})
    if clonal["clonal_prob"] != pipe_cl.get("clonal_prob"):
        errors.append("clonal_prob != pipeline default")
    if clonal["clonal_c"] != pipe_cl.get("clonal_fraction"):
        errors.append("clonal_c != pipeline clonal_fraction")
    if clonal["subclonal_range"] != pipe_cl.get("subclonal_range"):
        errors.append("subclonal_range != pipeline default")
    if not isinstance(clonal["source"], str) or not clonal["source"].strip():
        errors.append("source must be non-empty string")
    default_block = clonal["pipeline_default"]
    if not isinstance(default_block, dict):
        errors.append("pipeline_default missing")
    else:
        if default_block.get("clonal_prob") != pipe_cl.get("clonal_prob"):
            errors.append("pipeline_default clonal_prob mismatch")
        if default_block.get("clonal_fraction") != pipe_cl.get("clonal_fraction"):
            errors.append("pipeline_default clonal_fraction mismatch")
        if default_block.get("subclonal_range") != pipe_cl.get("subclonal_range"):
            errors.append("pipeline_default subclonal_range mismatch")
        if default_block.get("source") != pipe_cl.get("source"):
            errors.append("pipeline_default source mismatch")
    emp = clonal["empirical_checks"]
    if not isinstance(emp, dict):
        errors.append("empirical_checks missing")
    else:
        if emp.get("n_patients") != 100:
            errors.append("empirical n_patients != 100")
        if not _is_int(emp.get("n_regions_total")) or emp["n_regions_total"] <= 0:
            errors.append("empirical n_regions_total invalid")
        pairs = emp.get("n_mutation_patient_pairs")
        clonal_pairs = emp.get("n_clonal_pairs")
        sub_pairs = emp.get("n_subclonal_pairs")
        if not all(_is_int(v) for v in (pairs, clonal_pairs, sub_pairs)) or pairs <= 0:
            errors.append("empirical pair counts invalid")
        else:
            if clonal_pairs + sub_pairs != pairs:
                errors.append("clonal+subclonal != total pairs")
            if not close_enough(emp.get("pooled_clonal_share"), clonal_pairs / float(pairs), 1e-12):
                errors.append("pooled_clonal_share inconsistent with pair counts")
        for key in ("per_patient_mean", "per_patient_median"):
            value = emp.get(key)
            if not is_number(value) or value <= 0.0 or value > 1.0:
                errors.append("empirical {} out of range".format(key))
        top_k = emp.get("top_k_by_mean_vaf")
        if not isinstance(top_k, dict):
            errors.append("top_k_by_mean_vaf missing")
        else:
            for label, k_value in (("top_16", 16), ("top_32", 32), ("top_50", 50)):
                block = top_k.get(label)
                if not isinstance(block, dict) or block.get("k") != k_value:
                    errors.append("{} missing or wrong k".format(label))
                    continue
                selected = block.get("n_pairs_selected")
                selected_clonal = block.get("n_clonal_selected")
                if not _is_int(selected) or selected <= 0 or not _is_int(selected_clonal):
                    errors.append("{} selected counts invalid".format(label))
                elif not close_enough(block.get("pooled_clonal_share"),
                                      selected_clonal / float(selected), 1e-12):
                    errors.append("{} pooled share inconsistent".format(label))
                for field in ("pooled_clonal_share", "per_patient_median"):
                    value = block.get(field)
                    if not is_number(value) or value < 0.0 or value > 1.0:
                        errors.append("{} {} out of range".format(label, field))
        if not isinstance(emp.get("definition"), str) or not emp["definition"].strip():
            errors.append("empirical definition missing")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "clonal defaults match pipeline; empirical n_patients=100 and checks consistent"


