#!/usr/bin/env python3
# ============================================================================
# File     : simulator_verification_scenarios.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Independent verification of WBC behavior, tracking-mode scenarios
#            and parameter/performance metrics inside simulator_validation.json.
# Inputs   : indexed validation checks map and current pipeline mapping.
# Outputs  : verification check records {name, passed, metrics}.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_verification_scenarios import wbc_check,
#            modes_check, param_perf_check_records
# Notes    : Recomputes comparisons against pipeline.yaml and built metadata.
# ============================================================================

from __future__ import annotations

from lib.simulator import OBS_FIELD_NAMES
from lib.simulator_config import build_fixed_panel_metadata


def _record(name, passed, metrics):
    """Create one verification check record."""
    return {"name": str(name), "passed": bool(passed), "metrics": metrics}


def wbc_check(by_name, pipeline):
    """Verify WBC config mapping and mechanistic/parametric behavior checks."""
    check = by_name["wbc_mechanistic_behavior"]
    m = check["metrics"]
    cfg = m.get("config", {})
    actual_map = {
        str(key): int(val)
        for key, val in pipeline["wbc_filter"]["min_support_by_depth"].items()
    }
    actual_depths = [int(x) for x in pipeline["wbc_filter"]["mechanistic_depths"]]
    depth0 = m.get("depth0", {})
    high = m.get("depth300_high_vaf", {})
    low = m.get("depth300_low_vaf", {})
    thr = m.get("threshold3_vs_2", {})
    param = m.get("parametric_mode", {})
    cfg_ok = bool(
        cfg.get("config_min_support_by_depth") == actual_map
        and cfg.get("config_mechanistic_depths") == actual_depths
        and actual_map.get("300") == 2 and actual_map.get("3000") == 3
        and depth0.get("passed") is True and depth0.get("keep_all_true") is True
        and depth0.get("n_wbc_all_zero") is True
        and depth0.get("m_chip_res_equals_M_prime_chip") is True
        and high.get("rule_keep_equals_not_ge_min_support") is True
        and high.get("passed") is True
        and high.get("filtered_chip_fraction", 0.0) >= 0.99
        and high.get("filtered_chip_loci", 0) > 0
        and low.get("rule_keep_equals_not_ge_min_support") is True
        and low.get("passed") is True
        and low.get("kept_chip_fraction", 0.0) >= 0.99
    )
    thr_ok = bool(
        thr.get("passed") is True
        and thr.get("depth3000_rule_keep_equals_not_ge_3") is True
        and thr.get("depth300_rule_keep_equals_not_ge_2") is True
        and thr.get("depth3000_n_wbc_eq2_count", 0) > 0
        and thr.get("depth3000_n_wbc_ge3_count", 0) > 0
        and thr.get("depth3000_n_wbc_eq2_kept_count")
        == thr.get("depth3000_n_wbc_eq2_count")
        and thr.get("depth3000_n_wbc_ge3_filtered_count")
        == thr.get("depth3000_n_wbc_ge3_count")
        and thr.get("depth300_n_wbc_eq2_count", 0) > 0
        and thr.get("depth300_n_wbc_eq2_filtered_count")
        == thr.get("depth300_n_wbc_eq2_count")
    )
    beta = param.get("beta_escape")
    escape = param.get("empirical_escape_fraction")
    tol = param.get("escape_tolerance", 0.0)
    param_ok = bool(
        param.get("passed") is True
        and param.get("m_chip_res_binary_subset_of_M_prime_chip") is True
        and param.get("keep_all_true_in_parametric_mode") is True
        and param.get("n_identity_holds") is True
        and isinstance(beta, (int, float)) and isinstance(escape, (int, float))
        and tol > 0 and abs(escape - beta) <= tol
    )
    passed = bool(check["passed"] is True and cfg_ok and thr_ok and param_ok)
    metrics = {
        "config_min_support_by_depth": actual_map,
        "config_mechanistic_depths": actual_depths,
        "config_behavior_ok": cfg_ok,
        "depth300_high_vaf_filtered_fraction": high.get("filtered_chip_fraction"),
        "depth300_low_vaf_kept_fraction": low.get("kept_chip_fraction"),
        "depth0_keep_all_true": depth0.get("keep_all_true"),
        "threshold3_vs_2_ok": thr_ok,
        "depth3000_eq2_kept": thr.get("depth3000_n_wbc_eq2_kept_count"),
        "depth3000_eq2_total": thr.get("depth3000_n_wbc_eq2_count"),
        "depth3000_ge3_filtered": thr.get("depth3000_n_wbc_ge3_filtered_count"),
        "depth300_eq2_filtered": thr.get("depth300_n_wbc_eq2_filtered_count"),
        "parametric_escape_fraction": escape,
        "parametric_beta_escape": beta,
        "parametric_ok": param_ok,
        "passed": passed,
    }
    return _record("wbc_filter_config_and_behavior", passed, metrics)


def _fixed_modes_metrics(fixed, panel_metrics, metadata, pipeline):
    """Verify fixed-panel scenario metrics against pipeline and metadata."""
    exp2 = pipeline["experiments"]["exp2"]
    chip_cfg = pipeline["chip"]
    expected_prev = float(
        exp2.get("chip_sample_prevalence", chip_cfg["exp2_sample_prevalence"])
    )
    expected_max = int(chip_cfg["exp2_max_clones_per_sample"])
    expected_range = [float(x) for x in chip_cfg["vaf_range_exp2"]]
    group_sizes = metadata["group_sizes"]
    expected_groups = {str(k): int(v) for k, v in exp2["gene_groups"].items()}
    metadata_ok = bool(
        panel_metrics.get("passed") is True
        and panel_metrics.get("group_sizes") == group_sizes
        and group_sizes == expected_groups
        and panel_metrics.get("K") == int(exp2["panel_K"])
        and metadata["K"] == int(exp2["panel_K"])
        and panel_metrics.get("label_counts") == expected_groups
        and panel_metrics.get("group_indices_partition_complete") is True
        and abs(panel_metrics.get("equal_group_locus_weights_sum", 0.0) - 1.0)
        <= 1e-12
    )
    fixed_ok = bool(
        fixed.get("passed") is True
        and fixed.get("config_matches_pipeline") is True
        and fixed.get("chip_sample_prevalence_configured") == expected_prev
        and abs(fixed.get("chip_sample_prevalence_empirical", 0.0) - expected_prev)
        <= fixed.get("prevalence_ci95_halfwidth", 0.0)
        and fixed.get("prevalence_within_ci95") is True
        and fixed.get("chip_max_clones_configured") == expected_max
        and fixed.get("chip_clone_rule_ok") is True
        and fixed.get("chip_max_clones_observed", 99) <= expected_max
        and fixed.get("f_chip_range_configured") == expected_range
        and fixed.get("f_chip_within_range") is True
        and fixed.get("wbc_keep_dtype") == "bool"
        and fixed.get("wbc_keep_shape")
        == [fixed.get("n_samples"), fixed.get("K")]
        and fixed.get("wbc_keep_rule_holds") is True
        and fixed.get("channel_ok") is True
        and fixed.get("channel_mode_effective") == "per_locus"
        and sum(fixed.get("chip_locus_group_counts", {}).values())
        == fixed.get("chip_locus_count")
    )
    return metadata_ok, fixed_ok


def _clean_complex_verification(clean, complex_m, pipeline):
    """Verify clean/complex tumor_informed metrics against pipeline values."""
    chip_cfg = pipeline["chip"]
    clean_expected = float(chip_cfg["tumor_informed_clean_prevalence"])
    complex_expected = float(chip_cfg["exp1_complex_sample_prevalence"])
    clean_ok = bool(
        clean.get("passed") is True
        and clean.get("config_matches_pipeline") is True
        and clean.get("chip_sample_prevalence_configured") == clean_expected
        and clean.get("chip_present_count") == 0
        and clean.get("chip_locus_count") == 0
        and clean.get("keep_all_true") is True
        and clean.get("channel_mode_effective") == "per_sample"
        and clean.get("unique_e_hat_rows", 0) > 1
    )
    complex_ok = bool(
        complex_m.get("passed") is True
        and complex_m.get("config_matches_pipeline") is True
        and complex_m.get("chip_sample_prevalence_configured") == complex_expected
        and abs(
            complex_m.get("chip_sample_prevalence_empirical", 0.0) - complex_expected
        ) <= complex_m.get("prevalence_ci95_halfwidth", 0.0)
        and complex_m.get("prevalence_within_ci95") is True
        and complex_m.get("one_chip_locus_per_present_sample") is True
        and complex_m.get("f_chip_range_configured")
        == [float(x) for x in chip_cfg["vaf_range_exp1"]]
        and complex_m.get("f_chip_within_range") is True
        and complex_m.get("wbc_keep_rule_holds") is True
        and complex_m.get("wbc_filtered_chip_loci", 0) > 0
        and complex_m.get("wbc_filtered_nonchip_loci") == 0
    )
    return clean_ok, complex_ok


def _residual_ok(residual, pipeline):
    """Verify residual prevalence/kappa/VAF consistency with pipeline."""
    expected = float(pipeline["chip"]["tumor_informed_residual_prevalence"])
    return bool(
        residual.get("passed") is True
        and residual.get("configured_prevalence") == expected
        and abs(residual.get("empirical_prevalence", 0.0) - expected)
        <= residual.get("prevalence_tolerance_3.5sd", 0.0)
        and residual.get("overdispersion_kappa") is None
        and residual.get("vaf_range_ok") is True
    )


def modes_check(by_name, pipeline):
    """Verify fixed-panel grouping/prevalence and clean/complex/residual metrics."""
    check = by_name["tracking_modes_and_scenarios"]
    m = check["metrics"]
    panel = m.get("fixed_panel_metadata", {})
    fixed = m.get("fixed_panel_scenario", {})
    clean = m.get("tumor_informed_clean_and_complex", {}).get("clean", {})
    complex_m = m.get("tumor_informed_clean_and_complex", {}).get("complex", {})
    residual = m.get("residual_scenario", {})
    metadata = build_fixed_panel_metadata(pipeline)
    metadata_ok, fixed_ok = _fixed_modes_metrics(fixed, panel, metadata, pipeline)
    clean_ok, complex_ok = _clean_complex_verification(
        clean, complex_m, pipeline
    )
    residual_ok = _residual_ok(residual, pipeline)
    passed = bool(
        check["passed"] is True and metadata_ok and fixed_ok
        and clean_ok and complex_ok and residual_ok
    )
    metrics = {
        "fixed_panel_group_sizes": metadata["group_sizes"],
        "fixed_panel_K": metadata["K"],
        "panel_metadata_ok": metadata_ok, "fixed_panel_ok": fixed_ok,
        "fixed_panel_empirical_prevalence": fixed.get("chip_sample_prevalence_empirical"),
        "fixed_panel_max_clones_observed": fixed.get("chip_max_clones_observed"),
        "fixed_panel_wbc_filtered_loci": fixed.get("wbc_filtered_loci"),
        "clean_ok": clean_ok, "complex_ok": complex_ok,
        "complex_empirical_prevalence": complex_m.get("chip_sample_prevalence_empirical"),
        "residual_ok": residual_ok,
        "residual_empirical_prevalence": residual.get("empirical_prevalence"),
        "passed": passed,
    }
    return _record("tracking_modes_and_fixed_panel", passed, metrics)


def _performance_check_record(by_name):
    """Verify performance metric values, shapes and memory footprint fields."""
    perf_check = by_name["performance_benchmark"]
    perf = perf_check["metrics"]
    shapes = perf.get("array_shapes", {})
    obs_shapes = shapes.get("obs", {})
    truth_shapes = shapes.get("truth", {})
    n_s, K = perf.get("n_samples"), perf.get("K")
    sample_fields = (
        "physical_zero", "physical_zero_pre_filter", "chip_present",
        "M_tumor_total", "M_prime_tumor_kept_total", "theoretical_zero_prob",
        "theoretical_zero_prob_pre_filter", "tf", "chip_clone_count",
    )
    matrix_fields = (
        "M_tumor", "M_prime_tumor", "f_tumor", "f_chip", "e_true",
        "M_prime_chip", "M_prime_wt", "m_chip_res", "m_err", "n_wbc",
        "chip_locus", "M_chip", "M_wt", "N_pool",
    )
    shapes_ok = bool(
        set(obs_shapes.keys()) == set(OBS_FIELD_NAMES)
        and all(shape == [n_s, K] for shape in obs_shapes.values())
        and all(truth_shapes.get(key) == [n_s] for key in sample_fields)
        and all(truth_shapes.get(key) == [n_s, K] for key in matrix_fields)
    )
    bytes_ok = bool(
        perf.get("obs_bytes", 0) > 0 and perf.get("truth_bytes", 0) > 0
        and perf.get("total_result_bytes")
        == perf.get("obs_bytes", 0) + perf.get("truth_bytes", 0)
        and perf.get("peak_rss_kb", 0) > 0
    )
    passed = bool(
        perf_check["passed"] is True
        and isinstance(perf.get("clean_10k_k16_elapsed_s"), (int, float))
        and 0.0 <= perf["clean_10k_k16_elapsed_s"] <= perf.get("budget_s", 0.0)
        and perf.get("within_10min_budget") is True
        and shapes_ok and bytes_ok
    )
    return _record("performance_benchmark", passed, {
        "clean_10k_k16_elapsed_s": perf.get("clean_10k_k16_elapsed_s"),
        "budget_s": perf.get("budget_s"),
        "total_result_bytes": perf.get("total_result_bytes"),
        "peak_rss_kb": perf.get("peak_rss_kb"),
        "shapes_ok": shapes_ok, "bytes_ok": bytes_ok, "passed": passed,
    })


def param_perf_check_records(by_name):
    """Verify parameter validation and performance check records."""
    param_check = by_name["input_and_parameter_validation"]
    pm = param_check["metrics"]
    invalid = pm.get("invalid_cases", {})
    features = pm.get("feature_cases", {})
    param_passed = bool(
        param_check["passed"] is True and pm.get("pass") is True
        and len(invalid) == pm.get("n_invalid_cases", -1)
        and pm.get("n_invalid_raised") == len(invalid)
        and pm.get("failed_invalid_cases") == []
        and all(value is True for value in invalid.values())
        and all(value is True for value in features.values())
    )
    param_rec = _record("input_parameter_validation", param_passed, {
        "n_invalid_cases": len(invalid),
        "all_invalid_raised": param_passed,
        "feature_cases": features,
        "passed": param_passed,
    })
    return [param_rec, _performance_check_record(by_name)]
