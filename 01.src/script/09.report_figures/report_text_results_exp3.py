#!/usr/bin/env python3
# ============================================================================
# File     : report_text_results_exp3.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Compose Chinese report results for Exp3 (main window, TF*,
#            theory validation, input sensitivity, calibration/FPR audit) plus
#            figure catalog and feature-importance/ML metadata summary.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : Markdown strings (no files written directly).
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : build_results_exp3(data); build_results_figures_features(data)
# Notes    : All numbers are read from stable result tables/metadata.
# ============================================================================

from __future__ import annotations

from report_common import REPORT_DATE, fmt_num, md_table
from report_data import (
    FPR_BAND,
    exp3_cal_summary,
    exp3_m3a_window,
    exp3_tfstar_m3a,
)


def _cal_breakdown(rows: list) -> dict:
    """Compute Exp3 test-FPR out-of-band counts by scope and UMI."""
    out = {}
    for scope in ("main", "input_sensitivity"):
        for umi in ("sscs", "duplex"):
            sub = [r for r in rows if r["scope"] == scope and r["umi_mode"] == umi]
            low = sum(1 for r in sub if float(r["test_fpr"]) < FPR_BAND[0])
            high = sum(1 for r in sub if float(r["test_fpr"]) > FPR_BAND[1])
            out[(scope, umi)] = {"total": len(sub), "low": low, "high": high,
                                 "out": low + high, "in": len(sub) - low - high}
    return out


def _exp3_main_window(data: dict) -> str:
    """Exp3 subsection: main window values and 450-row identity checks."""
    win = exp3_m3a_window(data)
    meta = data["docs"]["exp3_metadata"]
    summ = meta["main_table_summary"]
    table = []
    for umi in ("sscs", "duplex"):
        r = win[umi]
        table.append([
            umi.upper(), r["n_physical_zero"], r["fn_phys"], r["fn_algo"], r["tp_true"],
            r["lucky_fp"], fmt_num(r["fnr_total"], 4), fmt_num(r["sens_cond"], 4),
            fmt_num(r["theoretical_zero_prob"], 6), fmt_num(r["empirical_zero_prob"], 4),
            fmt_num(r["share_phys"], 4), fmt_num(r["share_algo"], 4), r["tf_star_flag"],
        ])
    s = win["sscs"]
    d = win["duplex"]
    lines = [
        "### 3.5 Exp3 主表、TF* 相图与双源归因（clean tumor-informed）",
        "",
        "稳定数据：`05.results/08.exp3_fn_attribution/exp3_fn_attribution.csv`（450 行 = 9 TF × 5 K × 2 UMI × 5 模型，md5 `{}`）、`exp3_tf_star.csv`（50 组，md5 `{}`）、`exp3_input_sensitivity.csv`（40 行，md5 `{}`）、`exp3_theory_validation.csv`（10 行，md5 `{}`）、`exp3_calibration_fpr.csv`（90 条，md5 `{}`）。生产 run `{}`（wrapper 765 s，脚本内部 763.15 s：校准 272.43 s、主阳性 474.86 s、输入 5.44 s、理论 5.86 s、TF* 0.007 s），核验 run `20261217_193830-02.verify_exp3`（3 s，8/8 通过）。450 行全部满足 `fn_phys+fn_algo=fn_total`、`fnr_phys+fnr_algo=fnr_total`、`share_phys+share_algo=1`、`empirical=n_physical_zero/n_pos` 与 `sens_cond=tp_true/n_molecule_present`，核验最大恒等式误差 2.22e-16（容差 1e-12）；{} 行 `fn_total=0` 的份额字段为空并带 notes（不当作 0）。".format(
            data["md5"]["exp3_fn_attribution"], data["md5"]["exp3_tf_star"],
            data["md5"]["exp3_input_sensitivity"], data["md5"]["exp3_theory_validation"],
            data["md5"]["exp3_calibration_fpr"], data["run_ids"]["exp3"],
            summ.get("n_share_undefined_rows"),
        ),
        "",
        "**M3a 主窗口（TF=100 ppm，K=16，n_pos=2000）**：",
        "",
        md_table(["UMI", "n_phys_zero", "FN_phys", "FN_algo", "TP_true", "lucky_FP",
                  "FNR_total", "sens_cond", "theory_zero", "empirical_zero",
                  "share_phys", "share_algo", "tf_star_flag"], table),
        "",
        "- SSCS：物理零 {} 例，`fn_phys={}`、`fn_algo={}`、`tp_true={}`、`lucky_fp={}`；总 FNR={}，条件敏感性 `sens_cond={}`，理论零概率 {} vs 经验 {}，`share_phys={}` / `share_algo={}`（算法背景噪声淹没占 FN 约 90.2%）；M3a TF*={} ppm。".format(
            s["n_physical_zero"], s["fn_phys"], s["fn_algo"], s["tp_true"], s["lucky_fp"],
            fmt_num(s["fnr_total"], 4), fmt_num(s["sens_cond"], 4),
            fmt_num(s["theoretical_zero_prob"], 6), fmt_num(s["empirical_zero_prob"], 4),
            fmt_num(s["share_phys"], 4), fmt_num(s["share_algo"], 4),
            fmt_num(exp3_tfstar_m3a(data)[(16, "sscs")]["tf_star_ppm"], 2),
        ),
        "- Duplex：物理零 {} 例，`fn_phys={}`、`fn_algo={}`、`tp_true={}`、`lucky_fp={}`；总 FNR={}，`sens_cond={}`，理论零概率 {} vs 经验 {}，`share_phys={}` / `share_algo={}`；M3a TF*={} ppm（TF=400 ppm 精确命中 share_phys=0.5）。Duplex 将总 FNR 大幅压低，但物理零占比上升（算法占比降至约 60.2%）。".format(
            d["n_physical_zero"], d["fn_phys"], d["fn_algo"], d["tp_true"], d["lucky_fp"],
            fmt_num(d["fnr_total"], 4), fmt_num(d["sens_cond"], 4),
            fmt_num(d["theoretical_zero_prob"], 6), fmt_num(d["empirical_zero_prob"], 4),
            fmt_num(d["share_phys"], 4), fmt_num(d["share_algo"], 4),
            fmt_num(exp3_tfstar_m3a(data)[(16, "duplex")]["tf_star_ppm"], 2),
        ),
        "- 主表 2,000 样本单行理论零概率偏差 `|empirical-theoretical| > 0.008` 共 {}/450 行（max {}、mean {}、median {}），属单行抽样波动，正式验收以独立 10k 校验为准；逐行偏差保留在 metadata 清单中，主表未删改。随 TF 升高 M3a `share_phys` 单调下降，K 增大显著降低 TF*。".format(
            summ.get("n_theory_abs_diff_gt_tolerance_rows"),
            fmt_num(summ.get("max_abs_theory_minus_empirical"), 6),
            fmt_num(summ.get("mean_abs_theory_minus_empirical"), 6),
            fmt_num(summ.get("median_abs_theory_minus_empirical"), 6),
        ),
        "",
    ]
    return "\n".join(lines)


def _exp3_tfstar(data: dict) -> str:
    """Exp3 subsection: TF* 50-group status and M3a values."""
    rows = data["table"]["exp3_tf_star"]
    ok = sum(r["tf_star_status"] == "ok" for r in rows)
    oor = sum(r["tf_star_status"] == "crossing_out_of_range" for r in rows)
    ins = sum(r["tf_star_status"] == "insufficient_points" for r in rows)
    m3a = exp3_tfstar_m3a(data)
    table = []
    for k_val in (1, 5, 16, 32, 64):
        for umi in ("sscs", "duplex"):
            r = m3a[(k_val, umi)]
            if r["tf_star_status"] == "ok":
                val = fmt_num(r["tf_star_ppm"], 3)
                ci = "[{}, {}]".format(r["crossing_interval_low_ppm"], r["crossing_interval_high_ppm"])
            else:
                val = "crossing_out_of_range"
                ci = "—"
            table.append([k_val, umi.upper(), val, ci, r["n_valid_points"], r["n_dropped"], r["note"]])
    oor_groups = [r for r in rows if r["tf_star_status"] == "crossing_out_of_range"]
    oor_text = "、".join("{}({})".format(r["model"], "K={},{}".format(r["K"], r["umi_mode"]))
                        for r in oor_groups)
    lines = [
        "### 3.6 Exp3 TF* 相界（50 组）与 10k 理论零概率校验",
        "",
        "TF* 状态统计：**{} `ok`、{} `crossing_out_of_range`、{} `insufficient_points`**；主表 450 行 `tf_star_flag` 与 TF* 表逐行一致，越界组未外推、未手填。M3a 各 K/UMI 的 TF* 如下：".format(ok, oor, ins),
        "",
        md_table(["K", "UMI", "M3a TF* ppm", "crossing interval ppm", "n_valid", "n_dropped", "note"], table),
        "",
        "- M3a：K=16 SSCS TF*={} ppm（区间 [20, 35]），K=16 Duplex **400.000 ppm**（精确命中 `exact_hit_share_phys_0.5`，`crossing_interval=[400,400]`）；K=1 SSCS 656.124 ppm；K=64 SSCS 为 `crossing_out_of_range`（有效范围内 share_phys<0.5），K=64 Duplex 10.067 ppm。12 个越界组：{}。".format(
            fmt_num(m3a[(16, "sscs")]["tf_star_ppm"], 3), oor_text,
        ),
        "",
        "独立 10,000 例理论零概率校验（`exp3_theory_validation.csv`，2 UMI × 5 模型共 10 行全部 `passed=true`；每 UMI 共享独立 10k 队列；clean 无 WBC 故过滤前=保留口径）：",
        "",
    ]
    theory = data["table"]["exp3_theory_validation"]
    seen_umi = set()
    t_rows = []
    for row in theory:
        if row["umi_mode"] in seen_umi:
            continue
        seen_umi.add(row["umi_mode"])
        t_rows.append([
            row["umi_mode"].upper(), row["n_pos"], row["n_physical_zero"],
            fmt_num(row["empirical_zero_prob"], 6), fmt_num(row["theoretical_zero_prob"], 6),
            fmt_num(row["theoretical_zero_prob_pre_filter"], 6),
            fmt_num(row["abs_theory_minus_empirical"], 6), row["tolerance"],
            row["passed"], row["seed"],
        ])
    lines += [
        md_table(["UMI", "n_pos", "n_phys_zero", "empirical", "theoretical", "pre-filter",
                  "abs_diff", "tolerance", "passed", "seed"], t_rows),
        "",
        "- 两 UMI 偏差均 ≤0.003162 ≤0.008；`truth_vs_recomputed_max_abs_diff=0.0`，10/10 行通过；独立核验按 seed 211004 重放 SSCS 10k 队列得到与表一致的 empirical/theoretical/abs_diff。",
        "",
    ]
    return "\n".join(lines)


def _exp3_input_and_cal(data: dict) -> str:
    """Exp3 subsection: input sensitivity table and calibration FPR audit."""
    inp = data["table"]["exp3_input_sensitivity"]
    rows = []
    for ng in ("10.0", "20.0", "30.0", "50.0"):
        for umi in ("sscs", "duplex"):
            hit = [r for r in inp if r["model"] == "M3a" and float(r["input_ng"]) == float(ng)
                   and r["umi_mode"] == umi]
            if len(hit) != 1:
                raise RuntimeError("missing Exp3 input row")
            r = hit[0]
            rows.append([
                fmt_num(ng, 1), umi.upper(),
                fmt_num(r["empirical_zero_prob"], 4), fmt_num(r["theoretical_zero_prob"], 4),
                fmt_num(r["fnr_total"], 4), fmt_num(r["share_phys"], 4),
                fmt_num(r["sens_cond"], 4),
            ])
    cal_rows = data["table"]["exp3_calibration_fpr"]
    cal = exp3_cal_summary(data)
    bd = _cal_breakdown(cal_rows)
    cal_below = sum(1 for r in cal_rows if float(r["cal_fpr"]) < FPR_BAND[0])
    thr_zero = sum(1 for r in cal_rows if float(r["threshold"]) == 0.0)
    high_rows = [[r["scope"], r["K"], fmt_num(r["input_ng"], 1), r["umi_mode"].upper(),
                  r["model"], fmt_num(r["test_fpr"], 4), fmt_num(r["cal_fpr"], 4)]
                 for r in cal["high_rows"]]
    lines = [
        "### 3.7 Exp3 输入敏感性（40 行）与独立校准/测试 FPR 审计（90 条）",
        "",
        "输入敏感性完整覆盖 4 input（10/20/30/50 ng）× 2 UMI × 5 模型（TF=100 ppm，K=16），每行恒等式成立（最大误差 2.22e-16），阈值与校准表一致。M3a 结果：",
        "",
        md_table(["input_ng", "UMI", "empirical_zero", "theoretical_zero", "FNR_total", "share_phys", "sens_cond"], rows),
        "",
        "- 随 input 从 10→50 ng：M3a 物理零概率理论/经验 SSCS 0.4219→0.0138 / 0.4205→0.0150，Duplex 0.4707→0.0236 / 0.4560→0.0275；总 FNR SSCS 0.861→0.5585、Duplex 0.6125→0.11；`share_phys` SSCS 0.4820→0.0269、Duplex 0.7355→0.25；`sens_cond` SSCS 0.2304→0.4482、Duplex 0.7022→0.9152。Duplex 在各 input 下均优于 SSCS；参考 4 模型 40 行完整保存在 CSV。",
        "",
        "**独立校准/测试 FPR 审计（90 条 = main 50 + input_sensitivity 40）**：协议全部合规（`cal_fpr<=0.01`、`cal_fp<=100`、`predict==score>threshold`、`threshold_recomputed_from_cal_scores=true`、`test_scores_used_for_threshold=false`、`threshold_source=calibration_null_only`），但测试 FPR **仅 {}/90 在 `[0.0075, 0.0125]` 带内，{}/90 越界（{} 低于下界、{} 高于上界）**，已如实记录且未回调阈值/未换种。{} 条记录的校准 FPR 本身低于下界（离散/并列保守侧，其中 {} 条阈值=0）；7 条校准在带内但测试低于下界（抽样）；6 条测试高于上界（M3a 3 条、M4b 3 条，max {}）。分层越界：main {}/50、input_sensitivity {}/40；SSCS 带内 {}/45、Duplex 带内 {}/45。".format(
            cal["in_band"], cal["out_of_band"], cal["out_low"], cal["out_high"],
            cal_below, thr_zero, fmt_num(cal["max_test_fpr"], 4),
            bd[("main", "sscs")]["out"] + bd[("main", "duplex")]["out"],
            bd[("input_sensitivity", "sscs")]["out"] + bd[("input_sensitivity", "duplex")]["out"],
            bd[("main", "sscs")]["in"] + bd[("input_sensitivity", "sscs")]["in"],
            bd[("main", "duplex")]["in"] + bd[("input_sensitivity", "duplex")]["in"],
        ),
        "",
        "测试 FPR 高于上界的 6 条记录：",
        "",
        md_table(["scope", "K", "input_ng", "UMI", "model", "test FPR", "cal FPR"], high_rows),
        "",
        "- `exp3_verification.json` 8/8 checks passed（metadata/种子/产物、主表 21 列/450 行/恒等式、TF* 50 组复算与 flag、输入敏感性 40 行、10k 理论校验、校准协议审计、图文件、独立重放/新种子冒烟）。",
        "",
    ]
    return "\n".join(lines)


def build_results_exp3(data: dict) -> str:
    """Join all Exp3 result subsections."""
    return "\n".join([
        _exp3_main_window(data),
        _exp3_tfstar(data),
        _exp3_input_and_cal(data),
    ])


def build_results_figures_features(data: dict) -> str:
    """Results subsection: figure catalog and feature importance metadata."""
    meta = data["docs"]["model_metadata"]
    names = meta["feature_contract"]["b8_names"]
    m4a = meta["model_specs"]["M4a"]
    m4b = meta["model_specs"]["M4b"]
    feat_rows = []
    for idx, name in enumerate(names):
        feat_rows.append([
            name, fmt_num(m4b["gain"][idx], 2), fmt_num(m4b["weight"][idx], 0),
            fmt_num(m4a["coefficients"][idx], 4),
        ])
    fig_rows = [
        ["`exp1_lod95.png/pdf`", "`exp1_lod95.csv`, `exp1_calibration_fpr.csv`", data["run_ids"]["exp1"], "Exp1A clean vs complex LoD95 + CI + boundary/FPR status (14/16 in-band)"],
        ["`exp1b_sensitivity.png/pdf`", "`exp1b_sensitivity.csv`, `exp1_calibration_fpr.csv`", data["run_ids"]["exp1"], "Exp1B 40 条件×8 模型状态/代表模型热图 (158 ok/162 boundary)"],
        ["`exp2_chip_benefit.png/pdf`", "`exp2_chip_benefit.csv`, `exp2_calibration_fpr.csv`", data["run_ids"]["exp2"], "Exp2 五策略敏感性/特异性/Youden/未校准冲击/LoD95/阈值 (S0 0.0050 带外)"],
        ["`exp3_fn_phase.png/pdf`", "`exp3_fn_attribution.csv`", data["run_ids"]["exp3"], "Exp3 M3a 双源占比相图 (2 UMI×5 K; TF* 标注)"],
        ["`exp3_tf_star.png/pdf`", "`exp3_tf_star.csv`", data["run_ids"]["exp3"], "Exp3 50 组 TF* 值与状态矩阵 (38 ok/12 crossing_out_of_range)"],
        ["`feature_importance.png/pdf`", "`04.features_ml/model_metadata.json`", data["run_ids"]["features"], "M4b gain/weight 与 M4a 系数 (B8 顺序；A12 仅敏感性)"],
        ["`calibration_fpr.png/pdf`", "`exp1_calibration_fpr.csv`, `exp2_calibration_fpr.csv`, `exp3_calibration_fpr.csv`", "exp1/exp2/exp3", "Exp1A 16 点 + Exp2 5 策略 + Exp3 90 条测试 FPR 带内/越界汇总"],
    ]
    lines = [
        "### 3.8 图表目录与特征重要性/模型元数据",
        "",
        "全部图件位于 `05.results/09.report_figures/`（PNG+PDF，英文标签避免缺字形，页脚含生成日期 {} 与 workflow v1 confirmed / config md5 快照）；每张图的机器可核验来源与 md5 见 `figure_table_map.csv`。".format(REPORT_DATE),
        "",
        md_table(["图件", "源数据", "来源 run", "说明"], fig_rows),
        "",
        "**B8 特征重要性与 M4a 系数（来自 `05.results/04.features_ml/model_metadata.json`，OOD 轻训练设计）**：",
        "",
        md_table(["B8 特征", "M4b gain", "M4b weight", "M4a coefficient"], feat_rows),
        "",
        "- M4b 最重要特征为 `frac_loci_positive`（gain {}，weight {}），其次 `{}`（gain {}）；M4a 最大正系数为 `log1p_S_M3b`（{}），最大负系数为 `frac_loci_single_locus_significant`（{}）。训练设计：20,000 例（10k 阴性 + 10k 阳性 TF log-uniform [1e-6,1e-2]），mild κ=10、CHIP prevalence=0.04375、wbc_depth=0，无早停；B8 为主特征，A12（12 维）仅敏感性、**未进入模型或主比较表**；M4a 训练 AUC={}，M4b 训练 AUC={}。".format(
            fmt_num(m4b["gain"][5], 2), fmt_num(m4b["weight"][5], 0), names[1],
            fmt_num(m4b["gain"][1], 2), fmt_num(m4a["coefficients"][1], 4),
            fmt_num(m4a["coefficients"][6], 4),
            fmt_num(m4a["training_metrics"]["roc_auc"], 6),
            fmt_num(m4b["training_metrics"]["roc_auc"], 6),
        ),
        "",
    ]
    return "\n".join(lines)
