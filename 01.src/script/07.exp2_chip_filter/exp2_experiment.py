#!/usr/bin/env python3
# ============================================================================
# File     : exp2_experiment.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Run the Exp2 production loop for the five CHIP strategies:
#            independent CHIP-containing calibration/test negatives, no-CHIP
#            baseline calibration for uncalibrated FPR, positive TF test
#            cohorts, TF-grid LoD counts and Probit LoD95 per gene_group.
# Inputs   : Exp2 config, shared Simulator, M3a caller, lib.evaluation APIs.
# Outputs  : Structured experiment results (calibration / positive / LoD /
#            diagnostics) ready for CSV, figure and metadata assembly.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : results = run_exp2_experiment(config)
# Notes    : Thresholds come only from each strategy's CHIP calibration null
#            cohort (recalibrated) or no-CHIP calibration null cohort (for the
#            uncalibrated specificity-impact diagnostic). Test cohorts never
#            affect thresholds.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import build_statistical_caller, fit_threshold_from_scores
from lib.evaluation import (
    LOD_STATUSES,
    evaluate_calibration_and_test,
    probit_lod95,
)
from lib.simulator import Simulator

from exp2_cohorts import (
    assign_negative_chip_groups,
    assign_positive_groups,
    cohort_diagnostics,
    simulate_strategy_cohort,
)
from exp2_common import (
    GENE_GROUP_ORDER,
    GROUPS_3,
    Exp2Error,
    tf_seed_key,
)


def _negative_group_metrics(test_result, test_scores, threshold_chip,
                            threshold_nochip, config):
    """Compute strategy-level and gene_group negative FPR/specificity."""
    truth = test_result["truth"]
    panel = config["panel"]
    n_test = int(test_scores.shape[0])
    pred_recal = np.asarray(test_scores, dtype=np.float64) > float(threshold_chip)
    pred_uncal = np.asarray(test_scores, dtype=np.float64) > float(threshold_nochip)
    groups = assign_negative_chip_groups(truth, panel)
    out = {}
    for group in GENE_GROUP_ORDER:
        if group == "all":
            mask = np.ones(n_test, dtype=bool)
        else:
            mask = groups == GROUPS_3.index(group)
        n_neg = int(mask.sum())
        if n_neg <= 0:
            raise Exp2Error(
                "negative test subset empty for gene_group {}".format(group)
            )
        fp_recal = int(pred_recal[mask].sum())
        fp_uncal = int(pred_uncal[mask].sum())
        fpr_recal = float(fp_recal) / float(n_neg)
        fpr_uncal = float(fp_uncal) / float(n_neg)
        out[group] = {
            "n_neg": n_neg,
            "fp_recalibrated": fp_recal,
            "tn_recalibrated": n_neg - fp_recal,
            "fpr_recalibrated": fpr_recal,
            "specificity_recalibrated": 1.0 - fpr_recal,
            "fp_uncalibrated": fp_uncal,
            "tn_uncalibrated": n_neg - fp_uncal,
            "uncalibrated_fpr": fpr_uncal,
            "uncalibrated_fpr_delta": fpr_uncal - fpr_recal,
        }
    return out


def _calibrate_strategy(config, caller, strategy, seeds, simulator):
    """Simulate negative cohorts and fit recalibrated/no-CHIP thresholds."""
    n_cal = int(config["n_calibration_null"])
    n_test = int(config["n_test_null"])
    prevalence = float(config["chip"]["sample_prevalence"])
    cal_chip = simulate_strategy_cohort(
        simulator, config, strategy, seeds["cal_null_chip"], n_cal, 0.0,
        prevalence,
    )
    test_chip = simulate_strategy_cohort(
        simulator, config, strategy, seeds["test_null_chip"], n_test, 0.0,
        prevalence,
    )
    cal_nochip = simulate_strategy_cohort(
        simulator, config, strategy, seeds["cal_null_nochip"], n_cal, 0.0,
        0.0,
    )
    fpr_result = evaluate_calibration_and_test(
        caller,
        cal_chip["obs"],
        test_chip["obs"],
        target_fpr=config["target_fpr"],
        validation_band=config["fpr_validation_band"],
        project_root=config["project_root"],
    )
    threshold_chip = float(fpr_result["threshold"])
    nochip_scores = caller.score(cal_nochip["obs"])
    threshold_nochip = float(
        caller.fit_threshold_from_scores(nochip_scores, config["target_fpr"])
    )
    canonical = float(
        fit_threshold_from_scores(nochip_scores, config["target_fpr"])
    )
    if threshold_nochip != canonical:
        raise Exp2Error("no-CHIP threshold does not match canonical rule")
    cal_nc_fp = int(np.sum(nochip_scores > threshold_nochip))
    cal_nc_fpr = float(cal_nc_fp) / float(n_cal)
    test_scores = caller.score(test_chip["obs"])
    neg_metrics = _negative_group_metrics(
        test_chip, test_scores, threshold_chip, threshold_nochip, config
    )
    if neg_metrics["all"]["fp_recalibrated"] != int(fpr_result["test_fp"]):
        raise Exp2Error("test FPR count inconsistent with evaluate_calibration_and_test")
    return {
        "strategy": strategy["strategy"],
        "seeds": {
            "cal_null_chip": int(seeds["cal_null_chip"]),
            "test_null_chip": int(seeds["test_null_chip"]),
            "cal_null_nochip": int(seeds["cal_null_nochip"]),
        },
        "n_cal_chip": n_cal,
        "n_test_chip": n_test,
        "n_cal_nochip": n_cal,
        "fpr_result": fpr_result,
        "threshold_chip": threshold_chip,
        "threshold_nochip": threshold_nochip,
        "threshold_nochip_minus_chip": threshold_nochip - threshold_chip,
        "cal_nochip_fp": cal_nc_fp,
        "cal_nochip_fpr": cal_nc_fpr,
        "negative_metrics": neg_metrics,
        "test_chip_diagnostics": cohort_diagnostics(
            test_chip, strategy, config
        ),
        "cal_chip_diagnostics": cohort_diagnostics(
            cal_chip, strategy, config
        ),
    }


def _positive_tf_counts(config, caller, strategy, seeds, simulator,
                        threshold_chip, tf):
    """Simulate one positive TF cohort and count detections per gene_group."""
    key = tf_seed_key(tf)
    seed = int(seeds[key])
    n_samples = int(config["n_eval_per_grid"])
    result = simulate_strategy_cohort(
        simulator, config, strategy, seed, n_samples, float(tf),
        float(config["chip"]["sample_prevalence"]),
    )
    raw_pred = np.asarray(caller.predict(result["obs"], float(threshold_chip)))
    if raw_pred.ndim != 1 or raw_pred.shape[0] != n_samples:
        raise Exp2Error("predict output shape mismatch in positive TF cohort")
    pred = raw_pred.astype(bool)
    group_idx = assign_positive_groups(result["truth"], config["panel"])
    n_pos = {"all": n_samples}
    tp = {"all": int(pred.sum())}
    for g_idx, group in enumerate(GROUPS_3):
        mask = group_idx == g_idx
        n_pos[group] = int(mask.sum())
        tp[group] = int(pred[mask].sum())
        if n_pos[group] <= 0:
            raise Exp2Error(
                "positive test subset empty for gene_group {}".format(group)
            )
    return {
        "tf": float(tf),
        "seed": seed,
        "n_samples": n_samples,
        "n_pos_by_group": n_pos,
        "tp_by_group": tp,
        "chip_present_fraction": float(
            np.asarray(result["truth"]["chip_present"], dtype=bool).mean()
        ),
    }


def _collect_lod_grid(config, caller, strategy, seeds, simulator,
                      threshold_chip):
    """Simulate positive TF grid and accumulate detections per gene_group."""
    panel = config["panel"]
    n_eval = int(config["n_eval_per_grid"])
    prevalence = float(config["chip"]["sample_prevalence"])
    detected = {group: [] for group in GENE_GROUP_ORDER}
    totals = {group: [] for group in GENE_GROUP_ORDER}
    seeds_used = []
    for tf_ppm in config["lod_grid_ppm"]:
        key = "lod_grid_{:g}ppm".format(float(tf_ppm))
        seed = int(seeds[key])
        seeds_used.append({"tf_ppm": float(tf_ppm), "seed": seed})
        result = simulate_strategy_cohort(
            simulator, config, strategy, seed, n_eval, float(tf_ppm) * 1e-6,
            prevalence,
        )
        raw_pred = np.asarray(caller.predict(result["obs"], float(threshold_chip)))
        if raw_pred.ndim != 1 or raw_pred.shape[0] != n_eval:
            raise Exp2Error("predict output shape mismatch in LoD grid cohort")
        pred = raw_pred.astype(bool)
        group_idx = assign_positive_groups(result["truth"], panel)
        detected["all"].append(int(pred.sum()))
        totals["all"].append(n_eval)
        for g_idx, group in enumerate(GROUPS_3):
            mask = group_idx == g_idx
            n_group = int(mask.sum())
            if n_group <= 0:
                raise Exp2Error(
                    "LoD grid positive subset empty for gene_group {}".format(group)
                )
            detected[group].append(int(pred[mask].sum()))
            totals[group].append(n_group)
    rates = {}
    for group in GENE_GROUP_ORDER:
        rates[group] = [
            float(k) / float(n)
            for k, n in zip(detected[group], totals[group])
        ]
    return {
        "seeds_used": seeds_used,
        "detected_counts": detected,
        "n_per_grid": totals,
        "response_rates": rates,
    }


def _fit_lod_probits(config, seeds, grid_state, threshold_chip, strategy):
    """Run probit_lod95 for each gene_group from stored grid count lists."""
    results = {}
    probit_seeds = {}
    for group in GENE_GROUP_ORDER:
        seed = int(seeds["probit_{}".format(group)])
        probit_seeds[group] = seed
        result = probit_lod95(
            config["lod_grid_ppm"],
            grid_state["detected_counts"][group],
            grid_state["n_per_grid"][group],
            target_response=0.95,
            bootstrap_iters=int(config["bootstrap_iters"]),
            seed=seed,
            project_root=config["project_root"],
        )
        if int(result["seed"]) != seed:
            raise Exp2Error("probit result seed mismatch")
        if result["lod95_status"] not in LOD_STATUSES:
            raise Exp2Error("unexpected lod95_status: {}".format(result["lod95_status"]))
        results[group] = result
    return {
        "strategy": strategy["strategy"],
        "threshold_chip": float(threshold_chip),
        "lod_grid_ppm": list(config["lod_grid_ppm"]),
        "seeds_used": grid_state["seeds_used"],
        "probit_seeds": probit_seeds,
        "detected_counts": grid_state["detected_counts"],
        "n_per_grid": grid_state["n_per_grid"],
        "response_rates": grid_state["response_rates"],
        "probit_results": results,
    }


def _print_strategy_summary(state):
    """Print concise strategy summary lines to the wrapper run log."""
    cal = state["calibration"]
    fpr = cal["fpr_result"]
    neg_all = cal["negative_metrics"]["all"]
    lod = state["lod"]["probit_results"]
    print(
        "[exp2] {} threshold_recal={:.10g} cal_fpr={:.5f} test_fpr={:.5f} "
        "in_band={} uncal_fpr={:.5f} dtau_nochip={:+.6g}".format(
            state["strategy"], cal["threshold_chip"], fpr["cal_fpr"],
            fpr["test_fpr"], fpr["test_in_band"],
            neg_all["uncalibrated_fpr"],
            cal["threshold_nochip_minus_chip"],
        ),
        flush=True,
    )
    for group in GENE_GROUP_ORDER:
        item = lod[group]
        print(
            "[exp2]   lod95[{}]={} status={} ci=[{},{}] boot={}/{}".format(
                group, item["lod95_ppm"], item["lod95_status"],
                item["lod95_ci_low_ppm"], item["lod95_ci_high_ppm"],
                item["bootstrap_success"], item["bootstrap_iters"],
            ),
            flush=True,
        )


def run_exp2_experiment(config):
    """Run all five strategies and return structured production results."""
    caller = build_statistical_caller(config["model_id"])
    simulator = Simulator(
        config["pipeline"], config["priors"],
        seed=int(config["params"]["seed"]),
    )
    states = {}
    ordered = []
    for strategy in config["strategy_defs"]:
        name = strategy["strategy"]
        seeds = config["seeds"][name]
        print(
            "[exp2] begin {} blacklist={} wbc_depth={}".format(
                name, strategy["blacklist_groups"], strategy["wbc_depth"]
            ),
            flush=True,
        )
        cal_state = _calibrate_strategy(config, caller, strategy, seeds, simulator)
        tf_results = {}
        for tf in config["tf_grid"]:
            tf_results[float(tf)] = _positive_tf_counts(
                config, caller, strategy, seeds, simulator,
                cal_state["threshold_chip"], float(tf),
            )
        grid_state = _collect_lod_grid(
            config, caller, strategy, seeds, simulator, cal_state["threshold_chip"]
        )
        lod_state = _fit_lod_probits(
            config, seeds, grid_state, cal_state["threshold_chip"], strategy
        )
        states[name] = {
            "strategy": name,
            "strategy_def": strategy,
            "calibration": cal_state,
            "tf_results": tf_results,
            "lod": lod_state,
        }
        ordered.append(name)
        _print_strategy_summary(states[name])
    return {"strategies": ordered, "states": states, "model_id": config["model_id"]}
