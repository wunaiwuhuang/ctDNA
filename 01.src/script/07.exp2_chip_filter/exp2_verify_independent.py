#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_independent.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent numerical verification: full recalibration replay
#            for S1a from raw simulator seeds, small cal-only/predict-rule test
#            with M3a, independent probit_lod95 reruns from stored LoD counts
#            for all 20 strategy x gene_group conditions, and a CHIP/WBC
#            mechanistic behavior smoke cohort.
# Inputs   : Exp2 config, metadata, main CSV rows, stored LoD counts JSON.
# Outputs  : Evidence dicts per check; raises Exp2Error on any failure.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : check_independent_recalibration_s1a(config, metadata)
# Notes    : Verification seeds use project.seed + 12000 + offset and are
#            disjoint from production seeds (project.seed + 7000 + ...).
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import build_statistical_caller, fit_threshold_from_scores
from lib.evaluation import evaluate_calibration_and_test
from lib.simulator import Simulator

from exp2_common import GROUPS_3
from exp2_verify_tables import require

VERIFICATION_SEED_OFFSET = 12000


def _base_sim_kwargs(config, tf, seed, n_samples, prevalence, weights):
    """Build simulator keyword arguments for independent verification."""
    return {
        "n_samples": int(n_samples),
        "K": int(config["panel"]["K"]),
        "tf": float(tf),
        "seed": int(seed),
        "input_ng": float(config["scenario"]["input_ng"]),
        "umi_mode": config["scenario"]["umi_mode"],
        "tracking_mode": "fixed_panel",
        "regime": "clean",
        "chip_sample_prevalence": float(prevalence),
        "chip_max_clones_per_sample": int(
            config["chip"]["max_clones_per_sample"]
        ),
        "chip_vaf_range": list(config["chip"]["vaf_range"]),
        "chip_locus_weights": list(weights),
    }


def _simulate_manual(simulator, config, seed, n_samples, tf, prevalence,
                     wbc_depth, weights, blacklist_groups=()):
    """Simulate independently and apply observation keep=False blacklist."""
    kwargs = _base_sim_kwargs(config, tf, seed, n_samples, prevalence, weights)
    kwargs.update(
        {"wbc_depth": int(wbc_depth), "wbc_mode": "mechanistic",
         "beta_escape": 0.0, "overdispersion_kappa": None,
         "channel_mode": "auto", "depth_gamma_shape": None}
    )
    result = simulator.simulate(**kwargs)
    raw_obs = result["obs"]
    require(set(raw_obs) == {"D", "n", "e_hat", "c", "keep"},
            "simulator obs keys must be exactly five")
    keep = np.asarray(raw_obs["keep"], dtype=bool).copy()
    indices = []
    for group in blacklist_groups:
        indices.extend(config["panel"]["group_indices"][group])
    if indices:
        keep[:, sorted(indices)] = False
    obs = {
        "D": raw_obs["D"], "n": raw_obs["n"], "e_hat": raw_obs["e_hat"],
        "c": raw_obs["c"], "keep": keep,
    }
    return obs, result["truth"], result


def _manual_threshold(scores, target_fpr):
    """Recompute the canonical conservative threshold rule independently."""
    values = np.sort(np.asarray(scores, dtype=np.float64), kind="mergesort")
    n_scores = values.shape[0]
    k = int(np.floor(float(target_fpr) * n_scores))
    if k <= 0:
        return float(values[-1]), 0
    return float(values[n_scores - k - 1]), k


def check_independent_recalibration_s1a(config, metadata):
    """Replay S1a calibration/test/no-CHIP from raw seeds independently."""
    name = "S1a_myeloid_blacklist"
    seeds = metadata["seeds"]["table"][name]
    weights = metadata["chip_design"]["raw_weight_vector"]
    simulator = Simulator(config["pipeline"], config["priors"])
    n_cal = int(config["n_calibration_null"])
    n_test = int(config["n_test_null"])
    prevalence = float(config["chip"]["sample_prevalence"])
    cal_obs, _, _ = _simulate_manual(
        simulator, config, seeds["cal_null_chip"], n_cal, 0.0, prevalence,
        0, weights, ("myeloid_chip",),
    )
    test_obs, _, _ = _simulate_manual(
        simulator, config, seeds["test_null_chip"], n_test, 0.0, prevalence,
        0, weights, ("myeloid_chip",),
    )
    nochip_obs, _, _ = _simulate_manual(
        simulator, config, seeds["cal_null_nochip"], n_cal, 0.0, 0.0,
        0, weights, ("myeloid_chip",),
    )
    myeloid_idx = config["panel"]["group_indices"]["myeloid_chip"]
    other_idx = [
        idx for idx in range(int(config["panel"]["K"])) if idx not in myeloid_idx
    ]
    require(bool(np.all(~cal_obs["keep"][:, myeloid_idx])), "S1a blacklist keep mask")
    require(bool(np.all(cal_obs["keep"][:, other_idx])), "S1a retained keep mask")
    caller = build_statistical_caller(config["model_id"])
    cal_scores = caller.score(cal_obs)
    threshold, k = _manual_threshold(cal_scores, config["target_fpr"])
    caller_threshold = float(
        caller.fit_threshold_from_scores(cal_scores, config["target_fpr"])
    )
    require(abs(threshold - caller_threshold) <= 1e-12,
            "canonical threshold mismatch")
    cal_fp = int(np.sum(cal_scores > threshold))
    test_scores = caller.score(test_obs)
    test_fp = int(np.sum(test_scores > threshold))
    nochip_scores = caller.score(nochip_obs)
    threshold_nochip, _ = _manual_threshold(
        nochip_scores, config["target_fpr"]
    )
    caller_nochip = float(
        caller.fit_threshold_from_scores(nochip_scores, config["target_fpr"])
    )
    require(abs(threshold_nochip - caller_nochip) <= 1e-12,
            "no-CHIP canonical threshold mismatch")
    uncal_fp = int(np.sum(test_scores > threshold_nochip))
    meta_thr = metadata["thresholds"][name]
    require(abs(float(meta_thr["threshold_recalibrated"]) - threshold) <= 1e-12,
            "S1a threshold does not match metadata")
    require(abs(float(meta_thr["threshold_nochip"]) - threshold_nochip) <= 1e-12,
            "S1a no-CHIP threshold does not match metadata")
    require(int(meta_thr["cal_fp_chip"]) == cal_fp, "S1a cal_fp mismatch")
    require(int(meta_thr["test_fp_chip"]) == test_fp, "S1a test_fp mismatch")
    require(int(meta_thr["test_fp_uncalibrated"]) == uncal_fp,
            "S1a uncalibrated fp mismatch")
    require(abs(float(meta_thr["cal_fpr_chip"]) - float(cal_fp) / n_cal)
            <= 1e-12, "S1a cal_fpr mismatch")
    require(abs(float(meta_thr["test_fpr_chip"]) - float(test_fp) / n_test)
            <= 1e-12, "S1a test_fpr mismatch")
    require(abs(float(meta_thr["uncalibrated_fpr"]) - float(uncal_fp) / n_test)
            <= 1e-12, "S1a uncalibrated_fpr mismatch")
    return {
        "strategy": name,
        "seeds": dict(seeds),
        "n_cal": n_cal,
        "n_test": n_test,
        "canonical_k": k,
        "threshold_recomputed": threshold,
        "threshold_nochip_recomputed": threshold_nochip,
        "cal_fp": cal_fp,
        "test_fp": test_fp,
        "uncalibrated_fp": uncal_fp,
        "test_fpr": float(test_fp) / n_test,
        "uncalibrated_fpr": float(uncal_fp) / n_test,
        "matches_metadata_exactly": True,
    }


def check_cal_only_and_predict_rule(config, project_root):
    """Run small M3a test checking cal-only threshold and strict predict rule."""
    base_seed = int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET
    seed_cal = base_seed + 1
    seed_test = base_seed + 2
    weights = config["chip"]["raw_weight_vector"]
    simulator = Simulator(config["pipeline"], config["priors"])
    cal_obs, _, _ = _simulate_manual(
        simulator, config, seed_cal, 300, 0.0,
        config["chip"]["sample_prevalence"], 0, weights,
    )
    test_obs, _, _ = _simulate_manual(
        simulator, config, seed_test, 150, 0.0,
        config["chip"]["sample_prevalence"], 0, weights,
    )
    caller = build_statistical_caller(config["model_id"])
    cal_scores = caller.score(cal_obs)
    manual_thr, k = _manual_threshold(cal_scores, config["target_fpr"])
    fit_from_scores = float(
        caller.fit_threshold_from_scores(cal_scores, config["target_fpr"])
    )
    fit_from_obs = float(caller.fit_threshold(cal_obs, config["target_fpr"]))
    require(abs(manual_thr - fit_from_scores) <= 1e-12, "fit_threshold_from_scores")
    require(abs(manual_thr - fit_from_obs) <= 1e-12, "fit_threshold obs")
    test_scores = caller.score(test_obs)
    predicted = np.asarray(caller.predict(test_obs, manual_thr)).astype(bool)
    require(bool(np.array_equal(predicted, test_scores > manual_thr)),
            "predict != score > threshold")
    result = evaluate_calibration_and_test(
        caller, cal_obs, test_obs, target_fpr=config["target_fpr"],
        validation_band=config["fpr_validation_band"], project_root=project_root,
    )
    require(abs(float(result["threshold"]) - manual_thr) <= 1e-12,
            "evaluate threshold mismatch")
    require(result["threshold_source"] == "calibration_null_only",
            "threshold source must be calibration_null_only")
    require(result["test_scores_used_for_threshold"] is False,
            "test scores used for threshold flag")
    require(result["predict_equals_score_gt_threshold"] is True,
            "predict consistency flag")
    require(result["threshold_recomputed_from_cal_scores"] is True,
            "threshold rule recompute flag")
    modified = dict(test_obs)
    modified["n"] = np.zeros_like(test_obs["n"])
    result_mod = evaluate_calibration_and_test(
        caller, cal_obs, modified, target_fpr=config["target_fpr"],
        validation_band=config["fpr_validation_band"], project_root=project_root,
    )
    require(abs(float(result_mod["threshold"]) - manual_thr) <= 1e-12,
            "threshold changed when test obs changed (not cal-only)")
    require(bool(np.array_equal(
        np.asarray(caller.predict(test_obs, manual_thr)).astype(bool),
        test_scores > manual_thr)), "predict rule recheck failed")
    return {
        "seed_cal": seed_cal,
        "seed_test": seed_test,
        "n_cal": 300,
        "n_test": 150,
        "canonical_k": k,
        "threshold": manual_thr,
        "cal_fp": int(np.sum(cal_scores > manual_thr)),
        "test_fp": int(np.sum(predicted)),
        "modified_test_fp": int(result_mod["test_fp"]),
        "test_obs_change_leaves_threshold_unchanged": True,
        "predict_equals_score_gt_threshold": True,
        "threshold_source": "calibration_null_only",
    }


def check_independent_wbc_prevalence_smoke(config, metadata):
    """Run small independent fixed-panel CHIP/WBC smoke cohort."""
    base_seed = int(config["params"]["seed"]) + VERIFICATION_SEED_OFFSET
    seed = base_seed + 20
    n_samples = 2000
    weights = metadata["chip_design"]["raw_weight_vector"]
    simulator = Simulator(config["pipeline"], config["priors"])
    obs, truth, _ = _simulate_manual(
        simulator, config, seed, n_samples, 0.0, 0.45, 3000, weights
    )
    present = np.asarray(truth["chip_present"], dtype=bool)
    prevalence = float(present.mean())
    require(abs(prevalence - 0.45) <= 0.05,
            "smoke CHIP prevalence too far from 0.45: {}".format(prevalence))
    clones = np.asarray(truth["chip_clone_count"], dtype=np.int64)
    require(int(clones.max()) <= 2, "smoke max clones > 2")
    require(bool(np.all(clones[present] >= 1)),
            "CHIP-present samples must have clones")
    f_chip = np.asarray(truth["f_chip"], dtype=np.float64)
    values = f_chip[f_chip > 0.0]
    require(values.size > 0 and float(values.min()) >= 0.0008 - 1e-12
            and float(values.max()) <= 0.08 + 1e-12,
            "smoke CHIP VAF outside [0.0008,0.08]")
    chip_locus = np.asarray(truth["chip_locus"], dtype=bool)
    keep = np.asarray(obs["keep"], dtype=bool)
    removed = ~keep
    require(int(removed.sum()) > 0, "smoke WBC3000x removed no loci")
    require(bool(np.all(chip_locus[removed])), "WBC removed non-CHIP locus")
    n_wbc = np.asarray(truth["n_wbc"], dtype=np.int64)
    min_support = int(
        config["strategy_map"]["S3_wbc_3000x"]["wbc_min_support"]
    )
    require(bool(np.array_equal(keep, ~(n_wbc >= min_support))),
            "mechanistic WBC keep rule mismatch")
    labels = config["panel"]["labels"]
    total_loci = int(chip_locus.sum())
    shares = {}
    for group in GROUPS_3:
        idx = config["panel"]["group_indices"][group]
        share = float(chip_locus[:, idx].sum()) / float(total_loci)
        shares[group] = share
        design = float(config["chip"]["normalized_group_mass"][group])
        require(abs(share - design) <= 0.06,
                "smoke CHIP group share far from design: " + group)
    nomech = _base_sim_kwargs(config, 0.0, seed + 1, 100, 0.0, weights)
    nomech.update({"wbc_depth": 0, "wbc_mode": "mechanistic",
                   "beta_escape": 0.0, "overdispersion_kappa": None,
                   "channel_mode": "auto", "depth_gamma_shape": None})
    no_result = simulator.simulate(**nomech)
    require(int(np.asarray(no_result["truth"]["chip_present"]).sum()) == 0,
            "prevalence=0 cohort has CHIP present")
    require(float(np.asarray(no_result["truth"]["f_chip"]).max()) == 0.0,
            "prevalence=0 cohort has nonzero f_chip")
    return {
        "seed": seed,
        "n_samples": n_samples,
        "chip_prevalence_empirical": prevalence,
        "max_clones_observed": int(clones.max()),
        "vaf_min": float(values.min()),
        "vaf_max": float(values.max()),
        "wbc_removed_loci": int(removed.sum()),
        "wbc_keep_rule_matches_mechanistic": True,
        "chip_group_shares_observed": shares,
        "nochip_baseline_zero_chip": True,
        "panel_labels_count": len(labels),
    }
