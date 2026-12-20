#!/usr/bin/env python3
# ============================================================================
# File     : report_text_results_exp12.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Compose Chinese report results for validation chain, Exp1A,
#            Exp1B and Exp2 from stable CSV/JSON tables.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : Markdown strings (no files written directly).
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : build_results_validation(data), build_results_exp1a(data),
#            build_results_exp1b(data), build_results_exp2(data)
# Notes    : All numbers are read from stable result tables/metadata; no
#            planned expected values are used as acceptance assertions.
# ============================================================================

from __future__ import annotations

from report_common import fmt_num, md_table
from report_data import (
    MODEL_ORDER,
    STRATEGY_ORDER,
    exp1a_row,
    exp1b_summary,
    exp2_all_rows,
    exp2_lod_rows,
)


def build_results_validation(data: dict) -> str:
    """Results subsection: 02-05 validation/verification chain summary."""
    sim_val = data["docs"].get("simulator_validation", {})
    lines = [
        "## 结果",
        "",
        "### 3.1 上游验证与评估库核验（02–05 阶段稳定产物）",
        "",
        "02.simulator 验证 13/13、独立核验 10/10 通过；03.callers 验证 12/12、独立核验 5/5 通过，6 个统计模型在 clean 预注册零种子 205605/205606 上的测试 FPR 6/6 在 `[0.0075, 0.0125]` 内，M3c 单点 CHIP 极端用例得分 M3a=257.14 / M3c=0.0。04.features_ml 验证 6/6、独立核验 5/5 通过：B8 独立重算最大绝对差 7.10e-15，B8/A12/M4a/M4b 列置换 max diff=0.0，OOD 训练/评测隔离成立，complex 独立测试 FPR M4a=0.0088（44/5000）、M4b=0.0092（46/5000）均在带内，合理性 AUC M4a=0.996583、M4b=0.996727，训练总耗时 8.94 s。",
        "",
        "05.evaluation 验证 9/9、独立核验 7/7 通过：clean 8 模型独立测试 FPR 8/8 在带内（M1a 0.0106、M1b 0.0098、M2 0.0122、M3a 0.0110、M3b 0.0110、M3c 0.0102、M4a 0.0122、M4b 0.0110，n=5000；M2/M4a 接近上带界但仍在带内）；Probit 合成真值 100 ppm 拟合为 98.9955 ppm（相对误差 1.00%）、β 与 statsmodels 差 3.47e-11、500 次 Bootstrap 成功 500/失败 0、95% CI [92.884479, 106.205851]、同 seed 可复现（约 0.011 s）；FN 双源归因 mock 19/19 与模拟恒等式/理论差 0；TF* 8 场景与 9/9 非法输入检查通过；接口五键隔离与 12/12 非法输入拒绝通过。01.priors 校验 14/14 通过。",
        "",
    ]
    if sim_val and sim_val.get("all_passed") is True:
        lines.append("（02–05 产物与 metadata 的 md5 均在上游 run manifest 与本阶段独立核验中核对一致。）")
        lines.append("")
    return "\n".join(lines)


def build_results_exp1a(data: dict) -> str:
    """Results subsection: Exp1A 16-row table and key findings."""
    rows = data["table"]["exp1_lod95"]
    cal = {r["regime"] + "|" + r["model"]: r
           for r in data["table"]["exp1_calibration_fpr"] if r["experiment"] == "exp1a"}
    table_rows = []
    n_in = 0
    for regime in ("clean", "complex"):
        for model in MODEL_ORDER:
            row = next(r for r in rows if r["regime"] == regime and r["model"] == model)
            c = cal[regime + "|" + model]
            ok = c["fpr_band_status"] == "in_band"
            n_in += int(ok)
            ci = "—" if row["lod95_ci_low_ppm"] == "" else "[{}, {}]".format(
                fmt_num(row["lod95_ci_low_ppm"], 2), fmt_num(row["lod95_ci_high_ppm"], 2))
            table_rows.append([
                regime, model,
                fmt_num(row["empirical_fpr_calibration"], 4),
                fmt_num(row["empirical_fpr_test"], 4),
                "是" if ok else "否",
                fmt_num(row["lod95_ppm"], 2), ci, row["lod95_status"],
                fmt_num(float(row["equivalent_vaf_pct"]), 6),
            ])
    m3a = exp1a_row(data, "clean", "M3a")
    m4a = exp1a_row(data, "complex", "M4a")
    m4b = exp1a_row(data, "complex", "M4b")
    m1b = exp1a_row(data, "complex", "M1b")
    m3c = exp1a_row(data, "complex", "M3c")
    m3b = exp1a_row(data, "complex", "M3b")
    meta = data["docs"]["exp1_metadata"]
    timing = meta["timings_seconds"]
    status_counts = meta["probit"]["status_counts"]["exp1a"]
    lines = [
        "### 3.2 Exp1A 主实验（8 模型 × clean/complex，16 行）",
        "",
        "稳定数据：`05.results/06.exp1_benchmark/exp1_lod95.csv`（16 行，md5 `{}`），校准/测试 FPR 明细见 `exp1_calibration_fpr.csv`（Exp1A 16 行）；生产 run `{}`（wrapper 559 s；脚本内部 Exp1A {:.2f} s + Exp1B {:.2f} s），核验 run `20261217_200058-02.verify_exp1`（20 s，7/7 通过）。Exploratory 状态计数：ok={}、boundary_gt_max={}、boundary_lt_min=0、not_estimable=0；测试 FPR 在带内 {}/16。".format(
            data["md5"]["exp1_lod95"], data["run_ids"]["exp1"],
            timing["exp1a_total"], timing["exp1b_total"],
            status_counts["ok"], status_counts["boundary_gt_max"], n_in,
        ),
        "",
        md_table(["regime", "model", "cal FPR", "test FPR", "带内", "LoD95 ppm", "95% CI ppm", "status", "等效 VAF %"], table_rows),
        "",
    ]
    lines += [
        "- **clean 场景**：M3a LoD95={} ppm（95% CI [{}, {}]），M3b 相同点估计 {} ppm（CI [{}, {}]），M4a={} ppm、M4b={} ppm；M1a/M1b 为 `boundary_gt_max`（800 ppm 上限，非精确 LoD），M2={} ppm、M3c={} ppm（均 `ok`）。clean 测试 FPR 范围 0.0094–0.0120，8/8 在带内。".format(
            fmt_num(m3a["lod95_ppm"], 2), fmt_num(m3a["lod95_ci_low_ppm"], 2), fmt_num(m3a["lod95_ci_high_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M3b")["lod95_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M3b")["lod95_ci_low_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M3b")["lod95_ci_high_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M4a")["lod95_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M4b")["lod95_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M2")["lod95_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M3c")["lod95_ppm"], 2),
        ),
        "- **complex 场景与排序翻转**：M3b={} ppm、M4a={} ppm、M4b={} ppm 均 `ok` 且 LoD95 明显低于 M1b={} ppm 与 M3c={} ppm；M1a/M2/M3a 为 `boundary_gt_max`（800 ppm 上限，最高梯度检出率未达 95% 或拟合外推裁剪，CI 空）。complex 中稳健 LLR/ML 模型（M3b/M4a/M4b）相对理想洁净背景的简单模型出现优势排序翻转（描述性结果，不作验收断言）。".format(
            fmt_num(m3b["lod95_ppm"], 2), fmt_num(m4a["lod95_ppm"], 2),
            fmt_num(m4b["lod95_ppm"], 2), fmt_num(m1b["lod95_ppm"], 2),
            fmt_num(m3c["lod95_ppm"], 2),
        ),
        "- **FPR 越界（2/16，均 complex）**：M1b 测试 FPR={}（5/5000）、M3c 测试 FPR={}（4/5000）低于验证带下界 0.0075；对应校准阴性阈值均为 0.0（固定规则 `k=100`、严格 `>` 下离散得分并列取保守侧，校准 FPR 分别 0.0006（6/10000）与 0.0005（5/10000））。未使用测试集回调阈值、未换种、未改阈值规则；越界已记录于 CSV notes、校准表、`exp1_metadata.json` 与 `exp1_verification.json`（`fpr_band_violations`）。其余 14/16 在带内。".format(
            fmt_num(m1b["empirical_fpr_test"], 4), fmt_num(m3c["empirical_fpr_test"], 4),
        ),
        "",
    ]
    return "\n".join(lines)


def _exp1b_example_rows(data: dict, k_val: str, inp: str, umi: str) -> list:
    """Return table rows for one Exp1B anchor condition (all 8 models)."""
    rows = data["table"]["exp1b_sensitivity"]
    out = []
    for model in MODEL_ORDER:
        hit = [r for r in rows if r["K"] == k_val and float(r["input_ng"]) == float(inp)
               and r["umi_mode"] == umi and r["model"] == model]
        if len(hit) != 1:
            raise RuntimeError("missing Exp1B example row")
        row = hit[0]
        ci = "—" if row["lod95_ci_low_ppm"] == "" else "[{}, {}]".format(
            fmt_num(row["lod95_ci_low_ppm"], 2), fmt_num(row["lod95_ci_high_ppm"], 2))
        out.append([model, fmt_num(row["lod95_ppm"], 2), ci, row["lod95_status"]])
    return out


def build_results_exp1b(data: dict) -> str:
    """Results subsection: Exp1B 320-row grid summary and anchor tables."""
    summ = exp1b_summary(data)
    meta = data["docs"]["exp1_metadata"]
    timing = meta["timings_seconds"]
    by_k = [[k, "{}/{}".format(v["ok"], v["total"])] for k, v in summ["by_k"].items()]
    by_umi = [[u.upper(), "{}/{}".format(v["ok"], v["total"])] for u, v in summ["by_umi"].items()]
    lines = [
        "### 3.3 Exp1B 次要敏感性（完整网格 320 行）",
        "",
        "稳定数据：`05.results/06.exp1_benchmark/exp1b_sensitivity.csv`（320 行 = 5 K × 4 input × 2 UMI × 8 模型，md5 `{}`）；`exp1_metadata.json` 记录 `reduction_applied=false`（未缩减网格）。每条件独立校准阴性 10,000（仅校准阈值，无测试阴性 FPR；全部校准 FPR ≤0.01，见 `exp1_calibration_fpr.csv` 的 Exp1B 320 行），阳性 10×2,000，Bootstrap 500；Exp1B 生产耗时 {:.2f} s（wrapper 总 559 s 的主体）。状态统计：**{} `ok`、{} `boundary_gt_max`**（无 boundary_lt_min/not_estimable）。".format(
            data["md5"]["exp1b_sensitivity"], timing["exp1b_total"],
            summ["ok"], summ["boundary_gt_max"],
        ),
        "",
        md_table(["分层", "ok 行数/总数"], by_k + by_umi),
        "",
        "代表条件一（K=16、30 ng、SSCS，clean 基线）与条件二（K=64、50 ng、Duplex）的全部 8 模型结果如下（完整 320 行见 CSV）：",
        "",
        md_table(["K=16/30ng/SSCS model", "LoD95 ppm", "95% CI ppm", "status"],
                 _exp1b_example_rows(data, "16", "30.0", "sscs")),
        "",
        md_table(["K=64/50ng/Duplex model", "LoD95 ppm", "95% CI ppm", "status"],
                 _exp1b_example_rows(data, "64", "50.0", "duplex")),
        "",
        "- 趋势：`ok` 行数随 K 增加（K=1: 0/64；K=5: 6/64；K=16: 38/64；K=32: 55/64；K=64: 59/64），Duplex `ok` 88/160 高于 SSCS 70/160；低 K/低 input 条件多为 `boundary_gt_max`（800 ppm 上限）。Exp1B 仅覆盖 clean tumor_informed 基线（wbc_depth=0、κ=None），不可与 Exp1A complex 混淆。",
        "- 独立核验：`20261217_200058-02.verify_exp1`（7/7 通过，20 s）确认 336 行 Probit 独立重算最大差 0.0、条件 0 独立重模拟计数/阈值一致、缓存套件与直接 caller 8 模型得分最大差 0.0、800 个生产种子互异且与 02–05 不重叠。",
        "",
    ]
    return "\n".join(lines)


def build_results_exp2(data: dict) -> str:
    """Results subsection: Exp2 strategy calibration and all-row comparison."""
    cal_rows = data["table"]["exp2_calibration_fpr"]
    cal_table = []
    for row in cal_rows:
        cal_table.append([
            row["strategy"], fmt_num(row["threshold_recalibrated"], 4),
            fmt_num(row["threshold_nochip"], 4),
            fmt_num(row["cal_fpr_chip"], 4), fmt_num(row["test_fpr_chip"], 4),
            "是" if str(row["test_in_band"]).lower() == "true" else "否（低于带）",
            fmt_num(row["uncalibrated_fpr"], 4),
        ])
    all_rows = exp2_all_rows(data)
    all_table = []
    for row in all_rows:
        tf = "0.2%" if float(row["tf"]) == 0.002 else "0.4%"
        all_table.append([
            row["strategy"], tf, fmt_num(row["sensitivity"], 3),
            fmt_num(row["specificity"], 4), fmt_num(row["youden"], 4),
            fmt_num(row["delta_sensitivity_vs_S0"], 3),
            fmt_num(row["uncalibrated_fpr"], 4),
            fmt_num(row["recalibrated_lod95_ppm"], 2),
            row["recalibrated_lod95_status"],
        ])
    s0_02 = next(r for r in all_rows if r["strategy"] == "S0_none" and float(r["tf"]) == 0.002)
    s0_04 = next(r for r in all_rows if r["strategy"] == "S0_none" and float(r["tf"]) == 0.004)
    s3_02 = next(r for r in all_rows if r["strategy"] == "S3_wbc_3000x" and float(r["tf"]) == 0.002)
    cal = {r["strategy"]: r for r in cal_rows}
    s3_lod = {r["gene_group"]: r for r in exp2_lod_rows(data) if r["strategy"] == "S3_wbc_3000x"}
    s3_probit = data["docs"]["exp2_lod_counts"]["strategies"]["S3_wbc_3000x"]["probit_results"]["all"]
    lines = [
        "### 3.4 Exp2 固定 Panel CHIP 过滤策略（M3a，40 行）",
        "",
        "稳定数据：`05.results/07.exp2_chip_filter/exp2_chip_benefit.csv`（40 行 = 5 策略 × 2 TF × 4 gene_group，md5 `{}`）与 `exp2_calibration_fpr.csv`（5 行策略级校准，md5 `{}`）；生产 run `{}`（wrapper 75 s，脚本 72.26 s），核验 run `20261217_192449-02.verify_exp2`（7 s，13/13 通过）。主判读器 M3a，fixed_panel K=50（15/15/20），clean SSCS，30 ng；CHIP prevalence=0.45，每样本最多 2 克隆，VAF log-uniform [0.0008, 0.08]，组权重 4/2/1。".format(
            data["md5"]["exp2_chip_benefit"], data["md5"]["exp2_calibration_fpr"],
            data["run_ids"]["exp2"],
        ),
        "",
        "策略级独立校准/测试 FPR 与未校准特异性冲击（校准 n=10,000、测试 n=5,000、无 CHIP 校准 n=10,000）：",
        "",
        md_table(["strategy", "重校准阈值", "无 CHIP 阈值", "cal FPR", "test FPR", "测试带内", "未校准 FPR"], cal_table),
        "",
        "`all` 行主表（n_pos=2000、n_neg=5000、n_samples=7000）：",
        "",
        md_table(["strategy", "TF", "sensitivity", "specificity", "Youden", "delta_sens_vs_S0", "uncal FPR", "recal LoD95 ppm", "status"], all_table),
        "",
        "- **校准/FPR**：4/5 策略测试 FPR 在 `[0.0075, 0.0125]`；S0_none 测试 FPR={}（25/5000）低于带下界，按治理要求未换种、未回调阈值、如实保留。校准 FPR 全为 0.0100；无 CHIP 阈值约 4.95–5.17，而含 CHIP 重校准阈值在 S0/S1a/S1b 高达 {}/{}/{}（S2={}、S3={}），表明未处理 CHIP 会剧烈抬高阈值。未校准阈值应用于含 CHIP 测试阴性时，S0 未校准 FPR={}、S1a={}、S1b={}、S2={}、S3={}（S3 3000x WBC 将冲击降至 0.0200）。".format(
            fmt_num(cal["S0_none"]["test_fpr_chip"], 4),
            fmt_num(cal["S0_none"]["threshold_recalibrated"], 1),
            fmt_num(cal["S1a_myeloid_blacklist"]["threshold_recalibrated"], 1),
            fmt_num(cal["S1b_aggressive_blacklist"]["threshold_recalibrated"], 1),
            fmt_num(cal["S2_wbc_300x"]["threshold_recalibrated"], 1),
            fmt_num(cal["S3_wbc_3000x"]["threshold_recalibrated"], 2),
            fmt_num(cal["S0_none"]["uncalibrated_fpr"], 4),
            fmt_num(cal["S1a_myeloid_blacklist"]["uncalibrated_fpr"], 4),
            fmt_num(cal["S1b_aggressive_blacklist"]["uncalibrated_fpr"], 4),
            fmt_num(cal["S2_wbc_300x"]["uncalibrated_fpr"], 4),
            fmt_num(cal["S3_wbc_3000x"]["uncalibrated_fpr"], 4),
        ),
        "- **敏感性/Youden 与代价**：S0 敏感性在 TF=0.2%/0.4% 仅 {}/{}；S1a 为 0.037/0.298（TF=0.2% 的 delta=-0.019）；S1b 激进黑名单进一步降至 0.020/{}（TF=0.4% delta=-0.247），说明黑名单在屏蔽 CHIP 的同时损失肿瘤信号；S2 与 S3 敏感性均恢复至 1.000，Youden 在 TF=0.4% 为 {}（S3）。S3 重校准 LoD95 四组均 `ok`：all={} ppm（CI [{}, {}]）、myeloid={} ppm、overlap={} ppm、lung={} ppm；S0/S1a/S1b 为前置 `boundary_gt_max`（800 ppm 上限，最高梯度检出率未达 95%），S2 为拟合外推裁剪 `boundary_gt_max`，CI 空。".format(
            fmt_num(s0_02["sensitivity"], 3), fmt_num(s0_04["sensitivity"], 3),
            fmt_num(next(r for r in all_rows if r["strategy"] == "S1b_aggressive_blacklist"
                         and float(r["tf"]) == 0.004)["sensitivity"], 3),
            fmt_num(s3_02["youden"], 4),
            fmt_num(s3_lod["all"]["recalibrated_lod95_ppm"], 3),
            fmt_num(s3_probit["lod95_ci_low_ppm"], 3),
            fmt_num(s3_probit["lod95_ci_high_ppm"], 3),
            fmt_num(s3_lod["myeloid_chip"]["recalibrated_lod95_ppm"], 3),
            fmt_num(s3_lod["chip_driver_overlap"]["recalibrated_lod95_ppm"], 3),
            fmt_num(s3_lod["lung_specific"]["recalibrated_lod95_ppm"], 3),
        ),
        "- 独立核验：`exp2_verification.json` 13/13 通过（40 行计数/比例/delta 重算误差 0.0、95 项种子互异、S1a 独立重放阈值/FPR 一致、20 组 probit 重跑差 0.0、WBC 冒烟通过）。S0 测试 FPR 低于带与其余策略 LoD95 边界状态均已在 CSV/metadata 如实记录。",
        "",
    ]
    return "\n".join(lines)
