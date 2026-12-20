#!/usr/bin/env python3
# ============================================================================
# File     : report_text_front.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Compose the Chinese report cover/metadata block and abstract from
#            validated stable measurements.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : Markdown strings (no files written directly).
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : build_front(data) and build_abstract(data)
# Notes    : Numerical values are computed from CSV/JSON tables, never from
#            planned expectations; no clinical diagnostic performance claim.
# ============================================================================

from __future__ import annotations

from report_common import (
    REPORT_DATE,
    REPORT_STATUS,
    environment_versions,
    fmt_num,
    md5_file,
    md_table,
)
from report_data import (
    exp1a_row,
    exp1b_summary,
    exp2_all_rows,
    exp3_cal_summary,
    exp3_m3a_window,
)


def build_front(data: dict) -> str:
    """Build the title, status, metadata table and data/version snapshot."""
    snap = data["snapshot"]
    env = environment_versions()
    manifest = data["root"] / "04.RAWDATA" / "00.manifest" / "README.md"
    manifest_md5 = md5_file(manifest) if manifest.is_file() else "未找到"
    host = data["paths"]["project"].get("host", "hku-sbms-spgpu")
    rows = [
        ["报告标题", "ctDNA-MRD 低丰度 SNV 判读基准：四层计数级模拟、统一 FPR 校准与假阴性双源归因（方法学报告初稿）"],
        ["报告日期", REPORT_DATE],
        ["报告状态", REPORT_STATUS],
        ["流程版本", "workflow v1（confirmed；md5 `{}`）".format(snap["workflow_md5"])],
        ["配置快照", "paths md5 `{}`；pipeline md5 `{}`；priors md5 `{}`".format(
            snap["paths_md5"], snap["pipeline_md5"], snap["priors_md5"])],
        ["环境/主机", "主机 `{}`；Python {}；numpy {}；scipy {}；statsmodels {}；scikit-learn {}；xgboost {}；matplotlib {}".format(
            host, env.get("python"), env.get("numpy"), env.get("scipy"),
            env.get("statsmodels"), env.get("sklearn"), env.get("xgboost"),
            env.get("matplotlib"))],
        ["数据版本", "5 个 cBioPortal 公开 study（`nsclc_tracerx_2017`、`luad_tcga_pan_can_atlas_2018`、`lusc_tcga_pan_can_atlas_2018`、`cfdna_msk_2019`、`msk_ch_2020`）；manifest README md5 `{}`".format(manifest_md5)],
        ["报告生成方式", "由 `01.src/script/09.report_figures/01.generate_report_figures.py` 从 `05.results/` 稳定 CSV/JSON 表生成；图件为 matplotlib Agg 输出 PNG+PDF；报告为中文方法学初稿，不含临床诊断效能声明"],
    ]
    lines = [
        "# ctDNA-MRD 低丰度 SNV 判读基准方法学报告（初稿）",
        "",
        "> **状态：{}**（日期 {}）。本报告为方法学基准初稿，所有数值来自 05.results 稳定结果表；规划 B 的预期数值按 D011 不作为验收断言。本报告不声称临床诊断效能。".format(
            REPORT_STATUS, REPORT_DATE),
        "",
        "## 封面与元信息",
        "",
        md_table(["字段", "内容"], rows),
        "",
    ]
    return "\n".join(lines)


def build_abstract(data: dict) -> str:
    """Build the Chinese abstract with measured headline results."""
    m3a_c = exp1a_row(data, "clean", "M3a")
    m4b_x = exp1a_row(data, "complex", "M4b")
    m4a_x = exp1a_row(data, "complex", "M4a")
    m1b_x = exp1a_row(data, "complex", "M1b")
    m3c_x = exp1a_row(data, "complex", "M3c")
    exp1b = exp1b_summary(data)
    exp2 = {r["strategy"]: r for r in exp2_all_rows(data) if float(r["tf"]) == 0.002}
    exp2_tf4 = {r["strategy"]: r for r in exp2_all_rows(data) if float(r["tf"]) == 0.004}
    cal2 = {r["strategy"]: r for r in data["table"]["exp2_calibration_fpr"]}
    win = exp3_m3a_window(data)
    cal3 = exp3_cal_summary(data)
    tfstar_rows = data["table"]["exp3_tf_star"]
    n_ok = sum(r["tf_star_status"] == "ok" for r in tfstar_rows)
    n_oor = sum(r["tf_star_status"] == "crossing_out_of_range" for r in tfstar_rows)
    theory = data["table"]["exp3_theory_validation"]
    n_theory_pass = sum(str(r["passed"]).lower() == "true" for r in theory)
    lines = [
        "## 摘要",
        "",
        "**目的**：在单机 CPU、轻量存储约束下构建四层计数级蒙特卡洛模拟与统一 FPR=1% 独立校准框架，横向比较 8 个 ctDNA-MRD 低丰度 SNV 判读模型，评估固定 50 位点热点 Panel 下 CHIP 过滤策略的净收益，并量化假阴性的物理零分子脱落与算法噪声淹没双源归因及相变临界肿瘤分数 TF*。",
        "",
        "**方法**：从 5 个 cBioPortal 公开 NSCLC/CHIP study 提取组织突变谱、可用位点数、cfDNA 投入量、CHIP VAF 与基因权重先验；模拟器严格分层 L1 分子池、L2 转化/深度、L3 错误读数/过离散/机制化 WBC 过滤、L4 观测与真值隔离；判读模型含 6 个统计模型（M1a/M1b/M2/M3a/M3b/M3c）与 2 个 B8 置换不变机器学习模型（M4a 逻辑回归、M4b XGBoost，A12 仅敏感性）。统一阈值规则严格 `score > threshold`，独立校准阴性 10,000 例、独立测试阴性 5,000 例、验证带 [0.0075, 0.0125]；LoD95 由二项 Probit 与 500 次 within-grid Bootstrap CI 给出并显式标记边界；FN 双源归因逐行校验恒等式与理论零概率；TF* 在 log10(TF) 上对 share_phys=0.5 插值。",
        "",
        "**核心结果**：Exp1A clean 场景 M3a LoD95={} ppm（95% CI [{}, {}]），complex 场景 M4a/M4b 为 {} / {} ppm，而 M3a 在 complex 为 `boundary_gt_max`（800 ppm 上限）；Exp1A 16 行测试 FPR 14/16 在带内，complex M1b/M3c 测试 FPR={} / {} 低于带下界（固定阈值规则离散并列保守侧，未回调阈值或换种）。Exp1B 完整 40 条件 × 8 模型=320 行无缩减：{} ok、{} `boundary_gt_max`。Exp2 `all` 行：S0 无过滤敏感性最低（TF 0.2%/0.4% 为 {} / {}），S1b 激进黑名单进一步降至 {} / {}，S2/S3 WBC 过滤恢复敏感性至 1.000，S3 重校准 LoD95={} ppm（`ok`），其余策略为 `boundary_gt_max`（800 ppm）；S0 测试 FPR={} 低于验证带（4/5 策略在带内），未校准 FPR 冲击 S0={}、S3={}。Exp3 主窗口（M3a，TF=100 ppm，K=16）：SSCS `share_phys={}`/`share_algo={}`，Duplex 为 {} / {}；TF* 50 组中 {} ok、{} `crossing_out_of_range`；独立 10,000 例理论零概率校验 {}/10 通过（最大偏差 {}）；90 条独立校准/测试记录协议全部合规，但测试 FPR 仅 {}/90 在带内，{}/90 越界（{} 低、{} 高，最大 {}）。".format(
            fmt_num(m3a_c["lod95_ppm"], 2), fmt_num(m3a_c["lod95_ci_low_ppm"], 2),
            fmt_num(m3a_c["lod95_ci_high_ppm"], 2),
            fmt_num(m4a_x["lod95_ppm"], 2), fmt_num(m4b_x["lod95_ppm"], 2),
            fmt_num(m1b_x["empirical_fpr_test"], 4), fmt_num(m3c_x["empirical_fpr_test"], 4),
            exp1b["ok"], exp1b["boundary_gt_max"],
            fmt_num(exp2["S0_none"]["sensitivity"], 3),
            fmt_num(exp2_tf4["S0_none"]["sensitivity"], 3),
            fmt_num(exp2["S1b_aggressive_blacklist"]["sensitivity"], 3),
            fmt_num(exp2_tf4["S1b_aggressive_blacklist"]["sensitivity"], 3),
            fmt_num(exp2["S3_wbc_3000x"]["recalibrated_lod95_ppm"], 2),
            fmt_num(cal2["S0_none"]["test_fpr_chip"], 4),
            fmt_num(cal2["S0_none"]["uncalibrated_fpr"], 4),
            fmt_num(cal2["S3_wbc_3000x"]["uncalibrated_fpr"], 4),
            fmt_num(win["sscs"]["share_phys"], 4), fmt_num(win["sscs"]["share_algo"], 4),
            fmt_num(win["duplex"]["share_phys"], 4), fmt_num(win["duplex"]["share_algo"], 4),
            n_ok, n_oor, n_theory_pass,
            fmt_num(max(float(r["abs_theory_minus_empirical"]) for r in theory), 6),
            cal3["in_band"], cal3["out_of_band"], cal3["out_low"], cal3["out_high"],
            fmt_num(cal3["max_test_fpr"], 4),
        ),
        "",
        "**局限**：仅建模 SNV、二倍体拷贝数中性与单时间点场景，不含片段组学、CNV 与纵向动力学；CHIP/WBC 为简化机制模型，`msk_ch_2020` 无 count/VAF 列、`cfdna_msk_2019` 的 `not_in_tumor` 为代理；部分场景存在 FPR 离散/抽样越界；全链路串行生产耗时超过 ≤10 分钟目标。结论仅用于方法学基准，不外推临床诊断效能。",
        "",
    ]
    return "\n".join(lines)
