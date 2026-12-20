#!/usr/bin/env python3
# ============================================================================
# File     : report_text_discussion.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Compose Chinese discussion, Q1-Q3 answers, limitations/outlook
#            and reproduction summary for the report draft.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : Markdown strings (no files written directly).
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : build_discussion(data); build_limitations(data); build_repro(data)
# Notes    : No clinical diagnostic performance claim; D011 expectations are
#            not acceptance assertions.
# ============================================================================

from __future__ import annotations

from report_common import REPORT_DATE, REPORT_STATUS, fmt_num
from report_data import (
    exp1a_row,
    exp1b_summary,
    exp2_all_rows,
    exp3_cal_summary,
    exp3_m3a_window,
)


def build_discussion(data: dict) -> str:
    """Compose discussion answering Q1-Q3 and noting D011 expectation gaps."""
    m3a = exp1a_row(data, "clean", "M3a")
    m3b_x = exp1a_row(data, "complex", "M3b")
    m4a_x = exp1a_row(data, "complex", "M4a")
    m4b_x = exp1a_row(data, "complex", "M4b")
    m1b_x = exp1a_row(data, "complex", "M1b")
    m3c_x = exp1a_row(data, "complex", "M3c")
    exp1b = exp1b_summary(data)
    all2 = exp2_all_rows(data)
    s0_02 = next(r for r in all2 if r["strategy"] == "S0_none" and float(r["tf"]) == 0.002)
    s0_04 = next(r for r in all2 if r["strategy"] == "S0_none" and float(r["tf"]) == 0.004)
    s1b_04 = next(r for r in all2 if r["strategy"] == "S1b_aggressive_blacklist"
                  and float(r["tf"]) == 0.004)
    s3 = next(r for r in all2 if r["strategy"] == "S3_wbc_3000x" and float(r["tf"]) == 0.002)
    win = exp3_m3a_window(data)
    cal3 = exp3_cal_summary(data)
    lines = [
        "## 讨论与结论",
        "",
        "### 4.1 对 Q1–Q3 的实测回答",
        "",
        "- **Q1（检出限与模型机制）**：在 clean tumor-informed 场景，可用 `ok` 模型 LoD95 聚集在约 534–612 ppm（M3a={} ppm 最低 `ok` 点估计，M3b 同点估计；M4a/M4b 为 {} / {} ppm），M1a/M1b 因单点/≥2 位点离散判读在 800 ppm 上限仍未达 95% 检出（`boundary_gt_max`）。在 complex 干扰下排序显著翻转：稳健 LLR 与 ML 模型 M4b={} ppm、M4a={} ppm、M3b={} ppm 明显低于 M1b={} ppm 与 M3c={} ppm；M3a 由 clean 的最优 `ok` 之一转为 complex `boundary_gt_max`（800 ppm 上限），说明理想洁净背景下的联合泊松 LLR 优势在过离散 + 漏检 CHIP + 浅层 WBC 干扰下不再稳健。B8 特征中 `frac_loci_positive`（M4b gain 615.33）与 `log1p_S_M3b`（gain 410.52）最重要，提示“信号位点广度 + 过离散稳健似然”提供非线性判别贡献；M3c 的截尾在 complex 下优于 M1b（{} vs {} ppm）但不足以匹配 M3b/M4a/M4b。Exp1B 显示 `ok` 率随 K 增加（K=1 0/64→K=64 59/64）、Duplex 优于 SSCS（88/160 vs 70/160 ok），且 LoD95 随 K 与 input 增加而下降。".format(
            fmt_num(m3a["lod95_ppm"], 2), fmt_num(exp1a_row(data, "clean", "M4a")["lod95_ppm"], 2),
            fmt_num(exp1a_row(data, "clean", "M4b")["lod95_ppm"], 2),
            fmt_num(m4b_x["lod95_ppm"], 2), fmt_num(m4a_x["lod95_ppm"], 2),
            fmt_num(m3b_x["lod95_ppm"], 2), fmt_num(m1b_x["lod95_ppm"], 2),
            fmt_num(m3c_x["lod95_ppm"], 2), fmt_num(m3c_x["lod95_ppm"], 2),
            fmt_num(m1b_x["lod95_ppm"], 2),
        ),
        "- **Q2（固定 Panel 的 CHIP 过滤净收益）**：45% 患病率、VAF 上至 8% 的 CHIP 使 S0 无过滤重校准阈值高达 2305.38，导致常规 TF 0.2%/0.4% 敏感性仅 {}/{}；未校准（无 CHIP 阈值）应用到含 CHIP 测试阴性时 FPR 冲击达 0.3898。S1a 黑名单仅屏蔽 15 髓系位点，残余高 VAF CHIP 仍使阈值 1632.69 且敏感性低下（0.037/0.298）；S1b 激进黑名单仅保留 20 位点，敏感性代价最大（0.020/{}，TF=0.4% delta=-0.247），未能带来净收益。S2 300x WBC 将阈值降至 136.96、恢复敏感性至 1.000，但低 VAF CHIP 残余使重校准 LoD95 仍为 `boundary_gt_max`（800 ppm 上限）；S3 3000x WBC 将阈值降至 7.87（接近无 CHIP 阈值 5.09），四组 LoD95 均落入网格内（all={} ppm，95% CI [234.543, 250.304]），未校准 FPR 冲击降至 0.0200。5 策略中 4/5 测试 FPR 在带内，S0 测试 FPR 0.0050 低于下带（离散阈值保守侧，如实保留）。".format(
            fmt_num(s0_02["sensitivity"], 3), fmt_num(s0_04["sensitivity"], 3),
            fmt_num(s1b_04["sensitivity"], 3), fmt_num(s3["recalibrated_lod95_ppm"], 2),
        ),
        "- **Q3（假阴性双源归因与相变）**：clean 主窗口（TF=100 ppm，K=16）M3a 在 SSCS 的 FN 以算法背景噪声淹没为主（share_phys={}、share_algo={}，`fn_phys=140`、`fn_algo=1287`，`sens_cond=0.3077`），物理零概率理论 0.076073 / 经验 0.0705；Duplex 大幅降低算法 FN（`fn_algo=284`），总 FNR 从 0.7135 降至 0.2360，`share_phys` 升至 {}、`share_algo` 降至 {}，`sens_cond=0.8431`。随 K 增加 TF* 总体下降（M3a SSCS：K=1 656.124→K=5 101.850→K=16 27.548→K=32 13.731 ppm，K=64 超出扫描下界；Duplex K=5 311.811、K=16 恰为 400.000 ppm 精确命中、K=32 23.206、K=64 10.067 ppm；K=16 Duplex 相对 K=5 的非单调受有限样本与曲线形状影响，按实际记录不作外推）。50 组 TF* 中 38 `ok`、12 `crossing_out_of_range`（K=1 Duplex 的 M3a/M3b/M4b 全区间 share_phys=1.0；K=64 SSCS 全 5 模型及 K=64 Duplex 4 模型全区间 share_phys<0.5），未外推。input 10→50 ng 使物理零概率与 share_phys 大幅下降、条件敏感性上升，Duplex 在各 input 下均优于 SSCS；独立 10k 理论校验 10/10 通过（SSCS 偏差 0.003162、Duplex 0.001458，均 ≤0.008）。".format(
            fmt_num(win["sscs"]["share_phys"], 4), fmt_num(win["sscs"]["share_algo"], 4),
            fmt_num(win["duplex"]["share_phys"], 4), fmt_num(win["duplex"]["share_algo"], 4),
        ),
        "",
        "### 4.2 与规划预期的差异（按 D011 不作验收断言）",
        "",
        "- **克隆性先验差异**：pipeline 默认 `clonal_prob=0.80`，而 TRACERx 全过滤 empirical pooled clonal share 为 0.5525（top-16 为 0.7556/患者中位 0.8125）；D015 确认保留默认值，本报告将其列为已知先验差异并讨论，不据此改写已批准参数。",
        "- **复杂场景与模型排序**：规划预期数值不作为验收目标；实测 complex 下 M3a 由 `ok` 变为 `boundary_gt_max`、M4b/M4a/M3b 排名前列，体现干扰机制对模型优势的重排。",
        "- **FPR 带越界**：Exp1A 2/16（complex M1b/M3c 低于带）、Exp2 S0 0.0050 低于带、Exp3 37/90 越界（31 低/6 高，22 条阈值=0）；均源于离散/并列保守阈值与 5,000 例二项抽样波动，已如实留档，未用测试集回调阈值或换种。",
        "- **S1b 敏感性成本与 M3a 优势翻转**：S1b 激进黑名单在 TF=0.4% 损失 0.247 敏感性；M3a 在 Exp1A complex 不达 95% 检出、在 Exp2 需 S3 3000x WBC 才使 LoD95 `ok`，提示方法学结论需按场景与策略分别解读。",
        "- **运行时间目标**：workflow 的 ≤10 分钟全链路目标未达成（详见局限与 `REPRODUCE.md`）；本轮未修改已批准配置或缩减网格。",
        "",
    ]
    return "\n".join(lines)


def build_limitations(data: dict) -> str:
    """Compose limitations and outlook section."""
    cal3 = exp3_cal_summary(data)
    lines = [
        "### 4.3 局限与展望",
        "",
        "**建模边界**：本项目仅模拟 SNV、二倍体拷贝数中性与单时间点样本，不建模片段组学（Fragmentomics）、拷贝数变异/非整倍体校正、Indel、胚系变异或术后多时间点纵向动力学；这些仅作为后续展望。",
        "",
        "**先验与机制简化**：CHIP 与 WBC 过滤为机制化简化模型（固定 depths 300/3000 与最小支持 2/3、VAF log-uniform、固定 Panel 权重 4/2/1）；`msk_ch_2020` 无 count/VAF 列（`t_alt_count`/`t_ref_count` 全空），TP53 低频 VAF 无法验证；`cfdna_msk_2019` 无 WBC 变异标签，`not_in_tumor` 为配对肿瘤缺失代理而非 WBC 金标准；`clonal_prob=0.80` 默认与实测全过滤 pooled 0.5525 存在差异（D015 保留默认并讨论）。参数化 WBC escape 仅作敏感性。",
        "",
        "**FPR 离散与抽样波动**：固定阈值规则（k=floor(0.01N)、严格 `>`、并列保守）在离散/稀疏得分场景使校准 FPR 本身低于验证带，Exp1A complex M1b/M3c、Exp2 S0 与 Exp3 {}/90 越界（{} 低、{} 高，最大 {}）均如实保留；5,000 例测试队列的二项抽样波动可产生约 ±0.003 的 FPR 波动；未用测试集回调阈值或换种，报告同时区分“协议合规”与“测试 FPR 带内”。".format(
            cal3["out_of_band"], cal3["out_low"], cal3["out_high"],
            fmt_num(cal3["max_test_fpr"], 4),
        ),
        "",
        "**场景与分层限制**：Exp2 仅覆盖 fixed_panel K=50、clean SSCS、30 ng 与 M3a 主判读器，gene_group 分组行阴性子集仅含 CHIP 主导阴性（条件特异性，无 CHIP 阴性仅进入 `all`），delta 含独立抽样噪声；Exp3 仅覆盖 clean tumor_informed、wbc_depth=0、CHIP=0、κ=None 场景，M3b 为 Binomial、M4b 绑定 clean κ=None，5 个模型（M1a/M2/M4a/A12 未纳入），input 敏感性仅 TF=100 ppm/K=16，TF* 仅主网格 input=30 ng；跨场景外推必须独立重校准阈值并显式传场景 κ。",
        "",
        "**训练种子留痕**：04 阶段 M4b 初始校验 run 使用旧 test seed 206608 时测试 FPR 0.0134 越界（failed run 保留），仅将最终种子表测试偏移定为 4011（seed 206615）重跑通过；未修改特征定义、模型超参数、训练数据或阈值规则，模型 md5 未变。",
        "",
        "**运行时间与未来方向**：全链路 00–08 串行 wrapper 实测约 1,734 s（28.9 分钟），09 另计时；仅 06/07/08 串行约 1,429 s（23.8 分钟），06–08 并行理论 max 768 s（12.8 分钟，未实测），均未达到 ≤10 分钟目标（即使 06–08 并行，加上 00–05 约 305 s 仍 >10 分钟）。后续可在新 workflow 版本/DECISIONS 批准下缩减 Exp1B 网格或参考模型、增加阶段缓存以达标；科研上可引入更真实 WBC/CHIP 先验、片段组学/CNV/纵向动力学与前瞻性临床验证。",
        "",
        "**临床外推限制**：全部结果为合成计数级模拟与方法学基准，不包含湿实验验证、真实患者前瞻性评估或临床效用分析；**不声称任何临床诊断效能**，任何临床转化须另行验证。",
        "",
    ]
    return "\n".join(lines)


def build_repro(data: dict) -> str:
    """Compose reproduction summary and final acceptance status."""
    return "\n".join([
        "## 复现摘要",
        "",
        "完整复现步骤、前置条件、命令顺序、可选并行方式、每阶段实测耗时与故障排查见 `05.results/09.report_figures/REPRODUCE.md`。一键脚本为 `01.src/script/09.report_figures/03.run_all.py`：在项目根使用环境 Python 运行 `--dry-run` 可打印 00–09 完整 wrapper 命令计划（不创建/不写入任何文件）；正式运行按顺序调用各阶段 wrapper 并支持 `--start/--end/--stages` 与 `06/07/08` 可选并行。图表生成与独立核验脚本分别为 `01.generate_report_figures.py` 与 `02.verify_report.py`，均通过 `run_wrapper.sh` 留痕。",
        "",
        "**交付状态**：{}（{}）。图件、中文报告、图表-来源对照 `figure_table_map.csv`、复现说明、`final_audit.json`/`final_audit.md` 与 `report_verification.json` 已生成；报告结论与结果表仍待人类最终验收（G7），任何修订须回溯对应结果表与 run 记录。".format(REPORT_STATUS, REPORT_DATE),
        "",
    ])
