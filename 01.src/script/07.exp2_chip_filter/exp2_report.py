#!/usr/bin/env python3
# ============================================================================
# File     : exp2_report.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Assemble Exp2 main-table rows (workflow appendix B.4 schema),
#            auxiliary calibration/FPR rows and the recalibrated LoD counts
#            payload from raw experiment results.
# Inputs   : Validated Exp2 config and structured results from
#            exp2_experiment.run_exp2_experiment.
# Outputs  : Row lists for the two CSV tables and JSON-safe LoD counts payload.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : rows = build_main_rows(config, experiment)
# Notes    : Counts and rates are computed from integer TP/FP/TN/FN so the
#            main table is self-consistent; recalibrated LoD95 is a strategy x
#            gene_group quantity repeated across the two TF rows.
# ============================================================================

from __future__ import annotations

from exp2_common import GENE_GROUP_ORDER, GROUPS_3, Exp2Error, tf_seed_key


def _blacklist_label(strategy_def):
    """Return a compact semicolon-safe blacklist group label."""
    groups = strategy_def["blacklist_groups"]
    if not groups:
        return "none"
    return "+".join(groups)


def _row_notes(config, state, tf, group, n_pos, n_neg, neg_item, probit):
    """Build compact notes with seed/FPR/boundary/key parameter evidence."""
    name = state["strategy"]
    strategy_def = state["strategy_def"]
    cal = state["calibration"]
    fpr = cal["fpr_result"]
    seeds = config["seeds"][name]
    lod = state["lod"]
    probit_seed = lod["probit_seeds"][group]
    lod_seeds = "|".join(
        str(item["seed"]) for item in lod["seeds_used"]
    )
    tf = float(tf)
    tf_ppm = tf * 1.0e6
    return (
        "model={model};panel_K={panel_k};TF={tf:g};TF_ppm={tf_ppm:g};"
        "strategy={strategy};blacklist={blacklist};wbc_depth={wbc_depth};"
        "wbc_min_support={wbc_min_support};n_pos={n_pos};n_neg={n_neg};"
        "n_samples={n_samples};seed_cal_chip={seed_cal};"
        "seed_test_chip={seed_test};seed_cal_nochip={seed_nochip};"
        "seed_pos_tf={seed_pos};seed_lod_grid={seed_lod};"
        "seed_probit={seed_probit};threshold_recal={thr:.12g};"
        "threshold_nochip={thr_nc:.12g};cal_fpr={cal_fpr:.6g};"
        "test_fp_all={test_fp};test_fpr_all={test_fpr:.6g};"
        "test_fpr_in_band={in_band};row_fpr_scope={group};"
        "row_fp_uncalibrated={fp_uncal};chip_prev={chip_prev:g};"
        "chip_weights=4/2/1;gene_group_rule=dominant_tumor_or_chip;"
        "lod95_scope=strategy_x_gene_group;lod95_status={status};"
        "lod95_note={lod_note}"
    ).format(
        model=config["model_id"],
        panel_k=int(config["panel"]["K"]),
        tf=tf,
        tf_ppm=tf_ppm,
        strategy=name,
        blacklist=_blacklist_label(strategy_def),
        wbc_depth=int(strategy_def["wbc_depth"]),
        wbc_min_support=int(strategy_def["wbc_min_support"]),
        n_pos=int(n_pos),
        n_neg=int(n_neg),
        n_samples=int(n_pos) + int(n_neg),
        seed_cal=int(seeds["cal_null_chip"]),
        seed_test=int(seeds["test_null_chip"]),
        seed_nochip=int(seeds["cal_null_nochip"]),
        seed_pos=int(seeds[tf_seed_key(tf)]),
        seed_lod=lod_seeds,
        seed_probit=int(probit_seed),
        thr=float(cal["threshold_chip"]),
        thr_nc=float(cal["threshold_nochip"]),
        cal_fpr=float(fpr["cal_fpr"]),
        test_fp=int(fpr["test_fp"]),
        test_fpr=float(fpr["test_fpr"]),
        in_band=bool(fpr["test_in_band"]),
        group=group,
        fp_uncal=int(neg_item["fp_uncalibrated"]),
        chip_prev=float(config["chip"]["sample_prevalence"]),
        status=probit["lod95_status"],
        lod_note=str(probit.get("lod95_status_note", "")).replace(";", ":"),
    )


def build_main_rows(config, experiment):
    """Build the 40-row Exp2 main table following appendix B.4 order."""
    states = experiment["states"]
    strategy_names = experiment["strategies"]
    if "S0_none" not in states:
        raise Exp2Error("S0_none missing; cannot compute delta_sensitivity_vs_S0")
    s0_sens = {}
    for tf in config["tf_grid"]:
        s0_tf = states["S0_none"]["tf_results"][float(tf)]
        for group in GENE_GROUP_ORDER:
            n_pos = int(s0_tf["n_pos_by_group"][group])
            tp = int(s0_tf["tp_by_group"][group])
            s0_sens[(float(tf), group)] = float(tp) / float(n_pos)
    rows = []
    for name in strategy_names:
        state = states[name]
        cal = state["calibration"]
        for tf in config["tf_grid"]:
            tf = float(tf)
            tf_res = state["tf_results"][tf]
            for group in GENE_GROUP_ORDER:
                n_pos = int(tf_res["n_pos_by_group"][group])
                tp = int(tf_res["tp_by_group"][group])
                fn = n_pos - tp
                neg_item = cal["negative_metrics"][group]
                n_neg = int(neg_item["n_neg"])
                fp = int(neg_item["fp_recalibrated"])
                tn = n_neg - fp
                n_samples = n_pos + n_neg
                if n_samples != tp + fp + tn + fn:
                    raise Exp2Error("main row count identity failed")
                sensitivity = float(tp) / float(n_pos)
                specificity = float(tn) / float(n_neg)
                fpr = float(fp) / float(n_neg)
                youden = sensitivity + specificity - 1.0
                delta = sensitivity - s0_sens[(tf, group)]
                probit = state["lod"]["probit_results"][group]
                rows.append(
                    {
                        "strategy": name,
                        "tf": tf,
                        "gene_group": group,
                        "n_samples": n_samples,
                        "tp": tp,
                        "fp": fp,
                        "tn": tn,
                        "fn": fn,
                        "sensitivity": sensitivity,
                        "specificity": specificity,
                        "fpr": fpr,
                        "youden": youden,
                        "delta_sensitivity_vs_S0": delta,
                        "uncalibrated_fpr": float(neg_item["uncalibrated_fpr"]),
                        "recalibrated_lod95_ppm": probit["lod95_ppm"],
                        "recalibrated_lod95_status": probit["lod95_status"],
                        "notes": _row_notes(
                            config, state, tf, group, n_pos, n_neg, neg_item,
                            probit,
                        ),
                    }
                )
    return rows


def _calibration_notes(config, strategy_def, cal):
    """Build compact calibration/FPR notes with threshold and band evidence."""
    fpr = cal["fpr_result"]
    neg_all = cal["negative_metrics"]["all"]
    band = config["fpr_validation_band"]
    return (
        "threshold_rule={rule};threshold_source={source};"
        "band=[{low:g},{high:g}];test_fpr_in_band={in_band};"
        "calibration_leq_target={cal_leq};predict_rule_ok={pred_ok};"
        "chip_prev={chip_prev:g};chip_weights=4/2/1;"
        "blacklist={blacklist};wbc_depth={wbc_depth};"
        "wbc_min_support={wbc_min_support};uncalibrated_test_fpr={uncal:.6g};"
        "threshold_note=fitted_only_on_calibration_null_scores;"
        "cohort_note=cases_with_chip_use_prevalence_0.45;nochip_baseline=prevalence_0"
    ).format(
        rule=fpr["threshold_rule"],
        source=fpr["threshold_source"],
        low=float(band[0]),
        high=float(band[1]),
        in_band=bool(fpr["test_in_band"]),
        cal_leq=bool(fpr["calibration_leq_target"]),
        pred_ok=bool(fpr["predict_equals_score_gt_threshold"]),
        chip_prev=float(config["chip"]["sample_prevalence"]),
        blacklist=_blacklist_label(strategy_def),
        wbc_depth=int(strategy_def["wbc_depth"]),
        wbc_min_support=int(strategy_def["wbc_min_support"]),
        uncal=float(neg_all["uncalibrated_fpr"]),
    )


def build_calibration_rows(config, experiment):
    """Build auxiliary strategy-level calibration/FPR CSV rows."""
    rows = []
    band = config["fpr_validation_band"]
    for name in experiment["strategies"]:
        state = experiment["states"][name]
        cal = state["calibration"]
        fpr = cal["fpr_result"]
        neg_all = cal["negative_metrics"]["all"]
        strategy_def = state["strategy_def"]
        rows.append(
            {
                "strategy": name,
                "model": config["model_id"],
                "blacklist_groups": _blacklist_label(strategy_def),
                "wbc_depth": int(strategy_def["wbc_depth"]),
                "wbc_min_support": int(strategy_def["wbc_min_support"]),
                "target_fpr": float(config["target_fpr"]),
                "validation_band_low": float(band[0]),
                "validation_band_high": float(band[1]),
                "seed_cal_chip": int(cal["seeds"]["cal_null_chip"]),
                "seed_test_chip": int(cal["seeds"]["test_null_chip"]),
                "seed_cal_nochip": int(cal["seeds"]["cal_null_nochip"]),
                "n_cal_chip": int(cal["n_cal_chip"]),
                "n_test_chip": int(cal["n_test_chip"]),
                "n_cal_nochip": int(cal["n_cal_nochip"]),
                "threshold_recalibrated": float(cal["threshold_chip"]),
                "cal_fp_chip": int(fpr["cal_fp"]),
                "cal_fpr_chip": float(fpr["cal_fpr"]),
                "test_fp_chip": int(fpr["test_fp"]),
                "test_fpr_chip": float(fpr["test_fpr"]),
                "test_in_band": bool(fpr["test_in_band"]),
                "calibration_leq_target": bool(fpr["calibration_leq_target"]),
                "predict_equals_score_gt_threshold": bool(
                    fpr["predict_equals_score_gt_threshold"]
                ),
                "threshold_source": fpr["threshold_source"],
                "threshold_recomputed_from_cal_scores": bool(
                    fpr["threshold_recomputed_from_cal_scores"]
                ),
                "threshold_nochip": float(cal["threshold_nochip"]),
                "threshold_nochip_minus_chip": float(
                    cal["threshold_nochip_minus_chip"]
                ),
                "cal_nochip_fp": int(cal["cal_nochip_fp"]),
                "cal_nochip_fpr": float(cal["cal_nochip_fpr"]),
                "test_fp_uncalibrated": int(neg_all["fp_uncalibrated"]),
                "uncalibrated_fpr": float(neg_all["uncalibrated_fpr"]),
                "uncalibrated_fpr_delta": float(
                    neg_all["uncalibrated_fpr_delta"]
                ),
                "notes": _calibration_notes(config, strategy_def, cal),
            }
        )
    return rows


def build_lod_payload(config, experiment):
    """Build JSON-safe recalibrated LoD counts payload for verification."""
    payload = {
        "schema_version": "1.0",
        "model": config["model_id"],
        "tf_grid_ppm": [float(value) for value in config["lod_grid_ppm"]],
        "n_eval_per_grid": int(config["n_eval_per_grid"]),
        "bootstrap_iters": int(config["bootstrap_iters"]),
        "target_response": 0.95,
        "gene_group_order": list(GENE_GROUP_ORDER),
        "gene_group_definition": (
            "Positive TF grid samples are stratified by dominant tumor gene "
            "group (largest mean truth f_tumor across loci in group; ties by "
            "configured group order); probit_lod95 uses strategy-level "
            "recalibrated threshold and gene_group-specific counts/n."
        ),
        "strategies": {},
    }
    for name in experiment["strategies"]:
        lod = experiment["states"][name]["lod"]
        payload["strategies"][name] = {
            "threshold_recalibrated": float(lod["threshold_chip"]),
            "seeds_used": lod["seeds_used"],
            "probit_seeds": lod["probit_seeds"],
            "detected_counts": lod["detected_counts"],
            "n_per_grid": lod["n_per_grid"],
            "response_rates": lod["response_rates"],
            "probit_results": lod["probit_results"],
        }
    return payload
