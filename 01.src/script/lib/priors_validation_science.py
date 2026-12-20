#!/usr/bin/env python3
# ============================================================================
# File     : priors_validation_science.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Scientific consistency checks for chip_vaf, chip_gene_weights
#            and cfdna_input_ng in priors.json.
# Inputs   : Loaded priors.json, pipeline.yaml mapping, source patient table.
# Outputs  : (passed, detail) tuples appended to validation checks by caller.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 01.src/script/01.priors/02.validate_priors.py
# Notes    : Python 3.6.8 compatible; validates without hardcoding result values.
# ============================================================================

from __future__ import print_function

from lib.priors_common import parse_number, read_clinical_table, require_columns
from lib.priors_stats import mean, sorted_quantile
from lib.priors_validation_meta import close_enough, is_number

CHIP_SUBSET_KEYS = (
    "cfdna_msk_2019_cfdna_nsclc_not_in_tumor",
    "cfdna_msk_2019_cfdna_nsclc_all",
    "cfdna_msk_2019_cfdna_all_cancers_not_in_tumor",
    "cfdna_msk_2019_cfdna_all_cancers_all",
)
MAIN_CHIP_SUBSET = CHIP_SUBSET_KEYS[0]
VAF_SUMMARY_FIELDS = (
    "n", "min", "p25", "median", "p75", "max", "mean",
    "low_vaf_share", "log10_vaf_mean", "log10_vaf_sd",
)


def _is_int(value):
    """Return True for plain ints excluding booleans."""
    return isinstance(value, int) and not isinstance(value, bool)


def _vaf_summary_errors(summary, label):
    """Return a list of structural/monotonicity errors for one VAF summary."""
    if not isinstance(summary, dict):
        return ["{} is not an object".format(label)]
    missing = [key for key in VAF_SUMMARY_FIELDS if key not in summary]
    if missing:
        return ["{} missing {}".format(label, ", ".join(missing))]
    errors = []
    n_value = summary.get("n")
    if not _is_int(n_value) or n_value <= 0:
        errors.append("{} n invalid".format(label))
    for key in VAF_SUMMARY_FIELDS[1:]:
        if not is_number(summary.get(key)):
            errors.append("{} {} not finite".format(label, key))
    if errors:
        return errors
    if summary["min"] <= 0.0:
        errors.append("{} min must be positive".format(label))
    if not (summary["min"] <= summary["p25"] <= summary["median"]
            <= summary["p75"] <= summary["max"]):
        errors.append("{} quantile order invalid".format(label))
    if summary["low_vaf_share"] < 0.0 or summary["low_vaf_share"] > 1.0:
        errors.append("{} low_vaf_share out of range".format(label))
    if summary["log10_vaf_sd"] < 0.0:
        errors.append("{} log10_vaf_sd negative".format(label))
    return errors


def check_chip_vaf(priors, pipeline):
    """Validate chip_vaf required fields, pipeline alignment and 4 subsets."""
    chip = priors.get("chip_vaf")
    if not isinstance(chip, dict):
        return False, "chip_vaf is not an object"
    required = ("distribution", "params", "bounds", "n_obs", "low_vaf_share",
                "low_vaf_threshold", "subset", "by_subset", "source_study",
                "proxy_definition", "fit_note")
    missing = [key for key in required if key not in chip]
    if missing:
        return False, "chip_vaf missing {}".format(", ".join(missing))
    errors = []
    pipe_dist = pipeline.get("chip", {}).get("vaf_distribution")
    if chip["distribution"] != pipe_dist:
        errors.append("distribution != pipeline chip.vaf_distribution")
    params = chip["params"]
    if not isinstance(params, dict):
        errors.append("params is not an object")
        return False, "; ".join(errors)
    for key in ("log_uniform_min", "log_uniform_max", "log10_vaf_mean", "log10_vaf_sd"):
        if not is_number(params.get(key)):
            errors.append("params.{} not finite".format(key))
    if not errors:
        if params["log_uniform_min"] <= 0.0:
            errors.append("log_uniform_min must be positive")
        if params["log_uniform_max"] < params["log_uniform_min"]:
            errors.append("log_uniform_max < log_uniform_min")
        if params["log10_vaf_sd"] < 0.0:
            errors.append("log10_vaf_sd negative")
    bounds = chip["bounds"]
    if (not isinstance(bounds, list) or len(bounds) != 2
            or not all(is_number(v) for v in bounds) or bounds[0] <= 0.0
            or bounds[0] > bounds[1]):
        errors.append("bounds must be two positive ordered numbers")
    if not _is_int(chip["n_obs"]) or chip["n_obs"] <= 0:
        errors.append("n_obs invalid")
    if not is_number(chip["low_vaf_share"]) or not (0.0 <= chip["low_vaf_share"] <= 1.0):
        errors.append("low_vaf_share out of range")
    if chip["low_vaf_threshold"] != 0.01:
        errors.append("low_vaf_threshold != 0.01")
    if not isinstance(chip["subset"], str) or MAIN_CHIP_SUBSET not in chip["subset"]:
        errors.append("subset description missing main subset key")
    if chip["source_study"] != "cfdna_msk_2019":
        errors.append("source_study != cfdna_msk_2019")
    for key in ("proxy_definition", "fit_note"):
        if not isinstance(chip[key], str) or not chip[key].strip():
            errors.append("{} must be non-empty string".format(key))
    proxy = str(chip["proxy_definition"]).lower()
    if "not_in_tumor" not in proxy or "wbc" not in proxy:
        errors.append("proxy_definition lacks not_in_tumor/WBC statement")
    fit = str(chip["fit_note"]).lower()
    if "log-uniform" not in fit or "log-normal" not in fit or "log10" not in fit:
        errors.append("fit_note lacks log-uniform/log-normal statement")
    errors = _chip_vaf_subset_errors(chip, params, bounds, errors)
    if errors:
        return False, "; ".join(errors[:5])
    return True, "chip_vaf distribution matches pipeline; n_obs={} matches main subset; params finite".format(
        chip["n_obs"]
    )


def _chip_vaf_subset_errors(chip, params, bounds, errors):
    """Check chip_vaf by_subset summaries and main-subset parameter alignment."""
    by_subset = chip["by_subset"]
    if not isinstance(by_subset, dict) or set(by_subset.keys()) != set(CHIP_SUBSET_KEYS):
        errors.append("by_subset must contain the four required subsets")
        return errors
    for key in CHIP_SUBSET_KEYS:
        errors.extend(_vaf_summary_errors(by_subset.get(key), key))
    if errors:
        return errors
    main = by_subset[MAIN_CHIP_SUBSET]
    if chip["n_obs"] != main["n"]:
        errors.append("n_obs != main subset n")
    if not close_enough(chip["low_vaf_share"], main["low_vaf_share"], 1e-12):
        errors.append("low_vaf_share != main subset share")
    if not close_enough(params["log_uniform_min"], main["min"], 1e-12):
        errors.append("log_uniform_min != main min")
    if not close_enough(params["log_uniform_max"], main["max"], 1e-12):
        errors.append("log_uniform_max != main max")
    if not close_enough(params["log10_vaf_mean"], main["log10_vaf_mean"], 1e-12):
        errors.append("log10_vaf_mean != main subset")
    if not close_enough(params["log10_vaf_sd"], main["log10_vaf_sd"], 1e-12):
        errors.append("log10_vaf_sd != main subset")
    if not (close_enough(bounds[0], main["min"], 1e-12)
            and close_enough(bounds[1], main["max"], 1e-12)):
        errors.append("bounds != main [min,max]")
    return errors


def check_chip_gene_weights(priors):
    """Validate chip_gene_weights top15, weights/counts, TP53 and carrier stats."""
    block = priors.get("chip_gene_weights")
    if not isinstance(block, dict):
        return False, "chip_gene_weights is not an object"
    required = ("source_study", "denominator", "n_snp_mutations", "n_input_rows",
                "n_carriers_snp", "n_carriers_any_variant", "n_patients_total",
                "carrier_prevalence_snp", "carrier_prevalence_any_variant",
                "mutations_per_carrier_snp", "top_15", "weights", "counts",
                "top_15_share", "tp53_snp_mutations", "tp53_snp_carriers",
                "tp53_note")
    missing = [key for key in required if key not in block]
    if missing:
        return False, "chip_gene_weights missing {}".format(", ".join(missing))
    errors = []
    if block["source_study"] != "msk_ch_2020":
        errors.append("source_study != msk_ch_2020")
    if not isinstance(block["denominator"], str) or not block["denominator"].strip():
        errors.append("denominator missing")
    n_snp = block["n_snp_mutations"]
    n_input = block["n_input_rows"]
    n_patients = block["n_patients_total"]
    n_carriers = block["n_carriers_snp"]
    n_any = block["n_carriers_any_variant"]
    ints = (n_snp, n_input, n_patients, n_carriers, n_any,
            block["tp53_snp_mutations"], block["tp53_snp_carriers"])
    if any(not _is_int(v) for v in ints) or n_snp <= 0 or n_patients <= 0 or n_input < n_snp:
        errors.append("integer counts invalid")
    elif not (0 <= n_carriers <= n_any <= n_patients):
        errors.append("carrier ordering invalid")
    if not errors:
        if not close_enough(block["carrier_prevalence_snp"], n_carriers / float(n_patients), 1e-12):
            errors.append("carrier_prevalence_snp mismatch")
        if not close_enough(block["carrier_prevalence_any_variant"], n_any / float(n_patients), 1e-12):
            errors.append("carrier_prevalence_any_variant mismatch")
    errors = _gene_top15_errors(block, n_snp, errors)
    errors = _gene_carrier_errors(block, n_carriers, errors)
    if errors:
        return False, "; ".join(errors[:5])
    return True, "top_15 15 genes; weights=counts/n_snp; sum weights<=1; TP53 present; note documents no VAF"


def _gene_top15_errors(block, n_snp, errors):
    """Validate top_15 ordering, weights/counts consistency and weight sum."""
    top_15 = block["top_15"]
    if not isinstance(top_15, list) or len(top_15) != 15:
        errors.append("top_15 must contain 15 entries")
        top_15 = []
    genes = []
    for item in top_15:
        if not isinstance(item, dict) or not isinstance(item.get("gene"), str):
            errors.append("top_15 entry invalid")
            continue
        genes.append(item["gene"])
        if not _is_int(item.get("count")) or item.get("count") <= 0 or not is_number(item.get("weight")):
            errors.append("top_15 count/weight invalid for {}".format(item.get("gene")))
            continue
        if not close_enough(item["weight"], item["count"] / float(n_snp), 1e-12):
            errors.append("top_15 weight != count/n_snp at {}".format(item["gene"]))
    if len(set(genes)) != len(genes):
        errors.append("top_15 genes not unique")
    if top_15 and not errors:
        expected_order = sorted(
            [(item["gene"], item["count"]) for item in top_15 if isinstance(item, dict)],
            key=lambda pair: (-pair[1], pair[0]),
        )
        if [item["gene"] for item in top_15] != [pair[0] for pair in expected_order]:
            errors.append("top_15 not sorted by count desc, gene asc")
    weights = block["weights"]
    counts = block["counts"]
    if not isinstance(weights, dict) or not isinstance(counts, dict):
        errors.append("weights/counts must be objects")
    elif set(weights.keys()) != set(genes) or set(counts.keys()) != set(genes):
        errors.append("weights/counts keys mismatch top_15")
    else:
        for item in top_15:
            if not isinstance(item, dict) or item.get("gene") not in weights:
                continue
            if weights[item["gene"]] != item["weight"] or counts[item["gene"]] != item["count"]:
                errors.append("weights/counts mismatch at {}".format(item["gene"]))
        if not errors:
            weight_sum = sum(float(weights[g]) for g in genes)
            if weight_sum > 1.0 + 1e-12:
                errors.append("sum weights > 1")
            if not close_enough(block["top_15_share"], weight_sum, 1e-12):
                errors.append("top_15_share != sum weights")
            if not close_enough(block["top_15_share"],
                                sum(counts[g] for g in genes) / float(n_snp), 1e-12):
                errors.append("top_15_share != sum counts/n_snp")
    return errors


def _gene_carrier_errors(block, n_carriers, errors):
    """Validate mutations_per_carrier_snp, TP53 fields and TP53/VAF note."""
    weights = block.get("weights", {})
    counts = block.get("counts", {})
    carrier_summary = block["mutations_per_carrier_snp"]
    if not isinstance(carrier_summary, dict) or not is_number(carrier_summary.get("mean")):
        errors.append("mutations_per_carrier_snp missing/mean invalid")
    elif carrier_summary.get("n_carriers") != n_carriers:
        errors.append("mutations_per_carrier_snp n_carriers mismatch")
    if not isinstance(counts, dict) or not isinstance(weights, dict):
        return errors
    if "TP53" not in counts or "TP53" not in weights:
        errors.append("TP53 absent from counts/weights")
    elif block["tp53_snp_mutations"] != counts["TP53"]:
        errors.append("tp53_snp_mutations != TP53 count")
    if _is_int(block["tp53_snp_carriers"]) and not (0 <= block["tp53_snp_carriers"] <= n_carriers):
        errors.append("tp53_snp_carriers out of range")
    note = str(block["tp53_note"]).lower()
    if not all(token in note for token in ("tp53", "vaf", "2%", "cannot be verified", "not fabricated")):
        errors.append("tp53_note lacks no-VAF/2%/cannot-verify statement")
    if "vaf_counts_available" in block and block["vaf_counts_available"] is not False:
        errors.append("vaf_counts_available not False")
    return errors


def check_cfdna_input(priors):
    """Validate cfdna_input_ng counts, quantiles monotonicity and skewness fields."""
    block = priors.get("cfdna_input_ng")
    if not isinstance(block, dict):
        return False, "cfdna_input_ng is not an object"
    required = ("source_study", "source_file", "source_column", "n", "n_total",
                "n_missing", "min", "max", "range", "median", "mean", "q25",
                "q75", "iqr", "quantiles", "right_skewed", "skewness")
    missing = [key for key in required if key not in block]
    if missing:
        return False, "cfdna_input_ng missing {}".format(", ".join(missing))
    errors = []
    if block["n"] != 96 or block["n_total"] != 100 or block["n_missing"] != 4:
        errors.append("n/n_total/n_missing must be 96/100/4")
    if block["n"] + block["n_missing"] != block["n_total"]:
        errors.append("n + n_missing != n_total")
    if block["source_study"] != "nsclc_tracerx_2017":
        errors.append("source_study mismatch")
    if block["source_column"] != "CFDNA_INPUT_NG":
        errors.append("source_column mismatch")
    if not isinstance(block["source_file"], str) or "data_clinical_patient.txt" not in block["source_file"]:
        errors.append("source_file must name data_clinical_patient.txt")
    quant = block["quantiles"]
    labels = ("p05", "p10", "p25", "p50", "p75", "p90", "p95")
    if not isinstance(quant, dict) or any(label not in quant for label in labels):
        errors.append("quantiles missing p05..p95 keys")
        return False, "; ".join(errors)
    for key in ("min", "max", "median", "mean", "q25", "q75", "iqr", "skewness"):
        if not is_number(block.get(key)):
            errors.append("{} not finite".format(key))
    if any(not is_number(quant[label]) for label in labels):
        errors.append("quantile value not finite")
    if errors:
        return False, "; ".join(errors[:5])
    rng = block["range"]
    if not isinstance(rng, list) or len(rng) != 2 or not close_enough(rng[0], block["min"], 1e-12) or not close_enough(rng[1], block["max"], 1e-12):
        errors.append("range != [min,max]")
    sequence = [block["min"]] + [quant[label] for label in labels] + [block["max"]]
    if any(sequence[i] > sequence[i + 1] + 1e-12 for i in range(len(sequence) - 1)):
        errors.append("min/quantiles/max not monotonic")
    if not close_enough(block["median"], quant["p50"], 1e-12):
        errors.append("median != p50")
    if not close_enough(block["q25"], quant["p25"], 1e-12) or not close_enough(block["q75"], quant["p75"], 1e-12):
        errors.append("q25/q75 != p25/p75")
    if not close_enough(block["iqr"], block["q75"] - block["q25"], 1e-12):
        errors.append("iqr != q75-q25")
    if not isinstance(block["right_skewed"], bool) or block["right_skewed"] != (block["mean"] > block["median"]):
        errors.append("right_skewed inconsistent with mean>median")
    if errors:
        return False, "; ".join(errors[:5])
    return True, "n=96/100 missing=4; range/quantiles monotonic and self-consistent"


def check_cfdna_input_source(priors, patient_table_path, expected_rel):
    """Recompute cfdna_input_ng from the actual TRACERx clinical patient table."""
    block = priors.get("cfdna_input_ng")
    if not isinstance(block, dict):
        return False, "cfdna_input_ng is not an object"
    header, rows = read_clinical_table(patient_table_path)
    index = require_columns(header, ("CFDNA_INPUT_NG",), "TRACERx patient table")
    values = []
    for row in rows:
        parsed = parse_number(row[index["CFDNA_INPUT_NG"]])
        if parsed is not None:
            values.append(parsed)
    if not values:
        return False, "no numeric CFDNA_INPUT_NG values in source file"
    sorted_values = sorted(values)
    count = len(sorted_values)
    probs = {"p05": 0.05, "p10": 0.10, "p25": 0.25, "p50": 0.50,
             "p75": 0.75, "p90": 0.90, "p95": 0.95}
    recomputed = {label: sorted_quantile(sorted_values, prob) for label, prob in probs.items()}
    mean_value = mean(sorted_values)
    errors = []
    if block.get("n") != count or block.get("n_total") != len(rows) or block.get("n_missing") != len(rows) - count:
        errors.append("n/n_total/n_missing differ from source")
    if block.get("source_file") != expected_rel:
        errors.append("source_file != inventory relative path")
    pairs = [
        ("min", sorted_values[0]), ("max", sorted_values[-1]),
        ("median", recomputed["p50"]), ("mean", mean_value),
        ("q25", recomputed["p25"]), ("q75", recomputed["p75"]),
        ("iqr", recomputed["p75"] - recomputed["p25"]),
    ]
    for key, expected in pairs:
        if not is_number(block.get(key)) or not close_enough(block[key], expected, 1e-9):
            errors.append("{} differs from source recomputation".format(key))
    for label, expected in recomputed.items():
        if not is_number(block.get("quantiles", {}).get(label)) or not close_enough(block["quantiles"][label], expected, 1e-9):
            errors.append("quantiles.{} differs from source".format(label))
    if errors:
        return False, "; ".join(errors[:5])
    return True, "source recomputation matches n=96/100, median and quantiles"
