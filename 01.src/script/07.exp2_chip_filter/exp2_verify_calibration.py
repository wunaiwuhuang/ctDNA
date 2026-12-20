#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_calibration.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent verification of exp2_calibration_fpr.csv rows,
#            threshold/uncalibrated FPR arithmetic, honest band status,
#            metadata calibration evidence and links to main-table all and
#            gene_group rows.
# Inputs   : Exp2 config, metadata dict, raw main rows and raw calibration rows.
# Outputs  : Evidence dict; raises Exp2Error on any mismatch.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_verify_calibration import check_calibration_and_links
# Notes    : Band membership is checked for correct arithmetic, not forced to
#            be True (out-of-band sampling results are reported honestly).
# ============================================================================

from __future__ import annotations

from lib.evaluation import OBS_KEYS, THRESHOLD_RULE_DESCRIPTION

from exp2_common import GENE_GROUP_ORDER
from exp2_verify_tables import require, to_bool, to_float, to_int

RATIO_TOL = 1e-12


def _parse_calibration_row(row, config):
    """Parse and validate one calibration CSV row arithmetically."""
    name = row["strategy"]
    label = "calibration row {}".format(name)
    fpr = to_float(row["target_fpr"], label + " target_fpr")
    band_low = to_float(row["validation_band_low"], label + " band_low")
    band_high = to_float(row["validation_band_high"], label + " band_high")
    require(abs(fpr - config["target_fpr"]) <= RATIO_TOL, "target_fpr mismatch")
    require(abs(band_low - config["fpr_validation_band"][0]) <= RATIO_TOL
            and abs(band_high - config["fpr_validation_band"][1]) <= RATIO_TOL,
            "validation band mismatch for " + name)
    n_cal = to_int(row["n_cal_chip"], label + " n_cal_chip")
    n_test = to_int(row["n_test_chip"], label + " n_test_chip")
    n_nocal = to_int(row["n_cal_nochip"], label + " n_cal_nochip")
    threshold = to_float(row["threshold_recalibrated"], label + " threshold")
    cal_fp = to_int(row["cal_fp_chip"], label + " cal_fp")
    cal_fpr = to_float(row["cal_fpr_chip"], label + " cal_fpr")
    test_fp = to_int(row["test_fp_chip"], label + " test_fp")
    test_fpr = to_float(row["test_fpr_chip"], label + " test_fpr")
    in_band = to_bool(row["test_in_band"], label + " test_in_band")
    cal_leq = to_bool(row["calibration_leq_target"], label + " cal_leq")
    pred_ok = to_bool(row["predict_equals_score_gt_threshold"], label + " pred_ok")
    recomputed_ok = to_bool(row["threshold_recomputed_from_cal_scores"],
                            label + " recomputed")
    thr_nc = to_float(row["threshold_nochip"], label + " threshold_nochip")
    thr_diff = to_float(row["threshold_nochip_minus_chip"], label + " threshold_diff")
    cal_nc_fp = to_int(row["cal_nochip_fp"], label + " cal_nochip_fp")
    cal_nc_fpr = to_float(row["cal_nochip_fpr"], label + " cal_nochip_fpr")
    uncal_fp = to_int(row["test_fp_uncalibrated"], label + " uncal_fp")
    uncal_fpr = to_float(row["uncalibrated_fpr"], label + " uncal_fpr")
    uncal_delta = to_float(row["uncalibrated_fpr_delta"], label + " uncal_delta")
    require(abs(cal_fpr - float(cal_fp) / n_cal) <= RATIO_TOL, "cal_fpr mismatch " + name)
    require(abs(test_fpr - float(test_fp) / n_test) <= RATIO_TOL, "test_fpr mismatch " + name)
    require(in_band == (band_low <= test_fpr <= band_high), "in_band mismatch " + name)
    require(cal_leq == (cal_fpr <= fpr + RATIO_TOL), "cal_leq mismatch " + name)
    require(pred_ok, "predict==score>threshold must be true for " + name)
    require(row["threshold_source"] == "calibration_null_only",
            "threshold source mismatch")
    require(recomputed_ok, "threshold rule recompute flag must be true")
    require(abs(thr_diff - (thr_nc - threshold)) <= RATIO_TOL,
            "threshold diff mismatch " + name)
    require(abs(cal_nc_fpr - float(cal_nc_fp) / n_nocal) <= RATIO_TOL,
            "nochip fpr mismatch")
    require(abs(uncal_fpr - float(uncal_fp) / n_test) <= RATIO_TOL,
            "uncal fpr mismatch")
    require(abs(uncal_delta - (uncal_fpr - test_fpr)) <= RATIO_TOL,
            "uncal delta mismatch")
    for value in (cal_fpr, test_fpr, cal_nc_fpr, uncal_fpr):
        require(0.0 <= value <= 1.0, "fpr bounds")
    return {
        "strategy": name, "n_cal_chip": n_cal, "n_test_chip": n_test,
        "n_cal_nochip": n_nocal, "threshold_recalibrated": threshold,
        "threshold_nochip": thr_nc, "threshold_nochip_minus_chip": thr_diff,
        "cal_fp_chip": cal_fp, "cal_fpr_chip": cal_fpr,
        "test_fp_chip": test_fp, "test_fpr_chip": test_fpr,
        "test_in_band": in_band, "uncalibrated_fpr": uncal_fpr,
        "uncalibrated_fpr_delta": uncal_delta, "validation_band": [band_low, band_high],
        "target_fpr": fpr,
    }


def _check_calibration_metadata(name, parsed, metadata):
    """Validate calibration row against metadata threshold/FPR evidence."""
    meta_thr = metadata["thresholds"][name]
    require(abs(meta_thr["threshold_recalibrated"] - parsed["threshold_recalibrated"])
            <= RATIO_TOL, "meta threshold")
    require(abs(meta_thr["threshold_nochip"] - parsed["threshold_nochip"])
            <= RATIO_TOL, "meta nochip threshold")
    require(abs(meta_thr["threshold_nochip_minus_chip"]
                - parsed["threshold_nochip_minus_chip"]) <= RATIO_TOL,
            "meta nochip delta")
    require(meta_thr["test_fp_chip"] == parsed["test_fp_chip"], "meta test_fp")
    require(abs(meta_thr["cal_fpr_chip"] - parsed["cal_fpr_chip"]) <= RATIO_TOL,
            "meta cal_fpr")
    require(abs(meta_thr["test_fpr_chip"] - parsed["test_fpr_chip"]) <= RATIO_TOL,
            "meta test_fpr")
    require(meta_thr["test_in_band"] == parsed["test_in_band"], "meta in_band")
    require(abs(meta_thr["uncalibrated_fpr"] - parsed["uncalibrated_fpr"])
            <= RATIO_TOL, "meta uncal")
    require(meta_thr["calibration_leq_target"] is True, "meta cal_leq")
    require(meta_thr["predict_equals_score_gt_threshold"] is True, "meta pred")
    require(meta_thr["threshold_source"] == "calibration_null_only", "meta source")
    require(meta_thr["threshold_recomputed_from_cal_scores"] is True, "meta recompute")
    fpr_result = meta_thr["calibration_fpr_result"]
    require(fpr_result["threshold_source"] == "calibration_null_only", "meta source")
    require(fpr_result["test_scores_used_for_threshold"] is False, "meta test use")
    require(fpr_result["threshold_rule"] == THRESHOLD_RULE_DESCRIPTION, "meta rule")
    require(list(fpr_result["obs_keys_forwarded"]) == list(OBS_KEYS), "meta obs keys")
    require(abs(fpr_result["threshold"] - parsed["threshold_recalibrated"])
            <= RATIO_TOL, "meta fpr threshold")
    require(
        meta_thr["calibration_leq_target"]
        == (parsed["cal_fpr_chip"] <= parsed["target_fpr"] + RATIO_TOL),
        "meta cal_leq flag",
    )


def _check_main_links(config, metadata, raw_main_rows, raw_cal_by_strategy,
                      by_strategy):
    """Verify main-table all/group rows match calibration/metadata values."""
    main_by_key = {}
    for row in raw_main_rows:
        tf = round(to_float(row["tf"], "tf"), 9)
        main_by_key[(row["strategy"], tf, row["gene_group"])] = row
    for strategy, cal in by_strategy.items():
        meta_neg = metadata["thresholds"][strategy]["negative_metrics_by_group"]
        raw_cal = raw_cal_by_strategy[strategy]
        cal_test_fp = to_int(raw_cal["test_fp_chip"], "test_fp_chip")
        cal_test_fp_uncal = to_int(raw_cal["test_fp_uncalibrated"],
                                   "test_fp_uncalibrated")
        for tf in config["tf_grid"]:
            tf_key = round(float(tf), 9)
            all_row = main_by_key[(strategy, tf_key, "all")]
            require(to_int(all_row["fp"], "fp") == cal_test_fp,
                    "all fp mismatch")
            require(abs(to_float(all_row["fpr"], "fpr")
                        - cal["test_fpr_chip"]) <= RATIO_TOL, "all fpr mismatch")
            require(abs(to_float(all_row["specificity"], "spec")
                        - (1.0 - cal["test_fpr_chip"])) <= RATIO_TOL,
                    "all specificity mismatch")
            require(abs(to_float(all_row["uncalibrated_fpr"], "uncal")
                        - cal["uncalibrated_fpr"]) <= RATIO_TOL,
                    "all uncal fpr mismatch")
            require(to_int(all_row["tn"], "tn")
                    == cal["n_test_chip"] - cal_test_fp, "all tn mismatch")
            require(int(meta_neg["all"]["fp_uncalibrated"]) == cal_test_fp_uncal,
                    "meta all uncal fp")
            for group in GENE_GROUP_ORDER:
                row = main_by_key[(strategy, tf_key, group)]
                neg = meta_neg[group]
                require(to_int(row["fp"], "fp") == int(neg["fp_recalibrated"]),
                        "group fp mismatch")
                require(to_int(row["tn"], "tn") == int(neg["tn_recalibrated"]),
                        "group tn mismatch")
                require(abs(to_float(row["fpr"], "fpr")
                            - float(neg["fpr_recalibrated"])) <= RATIO_TOL,
                        "group fpr mismatch")
                require(abs(to_float(row["specificity"], "spec")
                            - float(neg["specificity_recalibrated"])) <= RATIO_TOL,
                        "group specificity mismatch")
                require(abs(to_float(row["uncalibrated_fpr"], "uncal")
                            - float(neg["uncalibrated_fpr"])) <= RATIO_TOL,
                        "group uncal mismatch")


def check_calibration_and_links(config, metadata, raw_main_rows, raw_cal_rows):
    """Verify calibration CSV, metadata evidence and main-table links."""
    require(len(raw_cal_rows) == 5, "calibration CSV must have 5 rows")
    strategies = [item["strategy"] for item in config["strategy_defs"]]
    raw_cal_by_strategy = {}
    by_strategy = {}
    for row in raw_cal_rows:
        name = row["strategy"]
        require(name in strategies and name not in raw_cal_by_strategy,
                "bad calibration strategy")
        raw_cal_by_strategy[name] = row
        parsed = _parse_calibration_row(row, config)
        _check_calibration_metadata(name, parsed, metadata)
        by_strategy[name] = parsed
    require(set(by_strategy) == set(strategies),
            "calibration strategy set mismatch")
    _check_main_links(
        config, metadata, raw_main_rows, raw_cal_by_strategy, by_strategy
    )
    in_band = {name: by_strategy[name]["test_in_band"] for name in strategies}
    return {
        "n_rows_checked": len(raw_cal_rows),
        "test_fpr_in_band_by_strategy": in_band,
        "n_strategies_in_band": int(sum(1 for value in in_band.values() if value)),
        "main_rows_linked_to_calibration": True,
        "threshold_source_calibration_null_only": True,
        "test_scores_used_for_threshold": False,
        "threshold_rule_matches_library": True,
        "band_status_reported_honestly": True,
    }
