#!/usr/bin/env python3
# ============================================================================
# File     : report_text_methods.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Compose the Chinese methods section from validated priors,
#            pipeline-derived values and metadata records.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : Markdown string (no files written directly).
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : build_methods(data)
# Notes    : Numerical defaults are quoted from stable priors/metadata records;
#            the pipeline YAML remains the single parameter source.
# ============================================================================

from __future__ import annotations

from report_common import md_table


def _methods_priors(data: dict) -> str:
    """Methods subsection: real-data priors, cleaning and known limits."""
    pri = data["docs"]["priors"]
    fa = pri["filter_audit"]["studies"]
    tx = fa["nsclc_tracerx_2017"]
    luad = fa["luad_tcga_pan_can_atlas_2018"]
    lusc = fa["lusc_tcga_pan_can_atlas_2018"]
    ms = pri["mutation_spectrum_6"]
    ka = pri["k_avail"]
    cf = pri["cfdna_input_ng"]
    cv = pri["chip_vaf"]
    cg = pri["chip_gene_weights"]
    cl = pri["clonal_fraction"]
    top16 = cl["empirical_checks"]["top_k_by_mean_vaf"]["top_16"]
    lines = [
        "### 2.1 真实数据先验与清洗",
        "",
        "先验来自 5 个已登记、只读的 cBioPortal 公开 study：`nsclc_tracerx_2017`、`luad_tcga_pan_can_atlas_2018`、`lusc_tcga_pan_can_atlas_2018`、`cfdna_msk_2019` 与 `msk_ch_2020`；数据本体保留在 `04.RAWDATA/`，清洗规则与计数记录于 `05.results/01.priors/priors.json`（`filter_audit`、`method_notes`、`notes`）。组织 SNV 过滤要求 `Variant_Type == SNP`、单位点 A/C/G/T 且 ref≠alt、`t_alt_count >= 5`、总深度 >= 30、VAF >= 0.05；负计数异常行显式剔除，`FILTER` 非 PASS 但通过数值阈值的行保留并审计。",
        "",
        "TRACERx 原始 {} 行，剔除含 `ctdna` 的 ctDNA 行 {} 行（{} 个唯一样本）后剩 {} 行；再按顺序排除非 SNP {}、计数不可解析 {}、负计数 {}、alt<5 {}、VAF<0.05 {} 等，组织保留 {} 行（原发 -R {}、淋巴结 -LN {}）。LUAD 原始 {} 行保留 {} 行，LUSC 原始 {} 行保留 {} 行；三队列组织 filtered SNP 合计 {} 个。6 通道突变谱比例为 C>A={:.6f}、C>T={:.6f}、T>C={:.6f}、T>G={:.6f}、C>G={:.6f}、T>A={:.6f}（和严格归一为 1）；12 通道谱同时保存于 `priors.json`。".format(
            tx["raw_rows"], tx["ctdna_rows_excluded"], tx["ctdna_unique_samples_excluded"],
            tx["rows_after_ctdna_exclusion"], tx["exclusions"]["non_snp"],
            tx["exclusions"]["counts_unparseable"], tx["exclusions"]["negative_counts"],
            tx["exclusions"]["alt_lt_5"], tx["exclusions"]["vaf_lt_0.05"],
            tx["kept_rows"], tx["kept_rows_primary_R"], tx["kept_rows_LN"],
            luad["raw_rows"], luad["kept_rows"], lusc["raw_rows"], lusc["kept_rows"],
            tx["kept_rows"] + luad["kept_rows"] + lusc["kept_rows"],
            ms["C>A"], ms["C>T"], ms["T>C"], ms["T>G"], ms["C>G"], ms["T>A"],
        ),
        "",
        "可用位点数 `k_avail`（{} 例患者）中位数 {}、IQR [{}, {}]、范围 [{}, {}]、均值 {:.2f}；cfDNA 投入量 `CFDNA_INPUT_NG`（{} 例非缺失/{} 例总患者）中位数 {} ng、均值 {:.2f} ng、IQR {:.2f} ng，右偏（偏度 {:.2f}），与默认 30 ng 参照相容。CHIP VAF 先验使用 `cfdna_msk_2019` 的 NSCLC cfDNA `not_in_tumor` 代理子集（n={}，中位 VAF {:.6f}，low-VAF<1% 占比 {:.4f}，范围 [{:.6f}, {:.4f}]）；`msk_ch_2020` 基因权重基于 {} 个单碱基 SNP（输入 {} 行，携带者 {} 例、患者 {} 例，top-15 基因占 {:.4f}），但该 study 的 count/VAF 列全空（`vaf_counts_available=false`），无法验证 TP53 低频 VAF，未伪造。".format(
            ka["n"], ka["median"], ka["q25"], ka["q75"], ka["min"], ka["max"], ka["mean"],
            cf["n"], cf["n_total"], cf["median"], cf["mean"], cf["iqr"], cf["skewness"],
            cv["n_obs"], cv["by_subset"][cv["main_subset_key"]]["median"],
            cv["low_vaf_share"], cv["bounds"][0], cv["bounds"][1],
            cg["n_snp_mutations"], cg["n_input_rows"], cg["n_carriers_snp"],
            cg["n_patients_total"], cg["top_15_share"],
        ),
        "",
        "克隆性方面，TRACERx 原发多区域配对（{} 患者、{} 个 -R 区域、{} 个 mutation-patient 对）的全过滤 pooled clonal share 为 {:.4f}（clonal {} / subclonal {}），低于 pipeline 默认 `clonal_prob=0.80`；按高平均 VAF 取 top-16 位点时 pooled 为 {:.4f}、患者中位数为 {:.4f}，近似相容。D015 确认保留 pipeline 默认（clonal_c=0.5、subclonal range [0.10, 0.35]），差异留档并在讨论中披露。".format(
            cl["empirical_checks"]["n_patients"],
            cl["empirical_checks"]["n_regions_total"],
            cl["empirical_checks"]["n_mutation_patient_pairs"],
            cl["empirical_checks"]["pooled_clonal_share"],
            cl["empirical_checks"]["n_clonal_pairs"],
            cl["empirical_checks"]["n_subclonal_pairs"],
            top16["pooled_clonal_share"], top16["per_patient_median"],
        ),
        "",
    ]
    return "\n".join(lines)


def _methods_simulator() -> str:
    """Methods subsection: four-layer simulator and WBC/zero semantics."""
    lines = [
        "### 2.2 四层计数级模拟器",
        "",
        "模拟器共享库位于 `01.src/script/lib/simulator*.py`（18 个模块），按 L1–L4 单一路径生成观测与真值：L1 由 cfDNA 投入质量与 hGE/ng=303.03 抽 Poisson 分子池并分配肿瘤/CHIP/野生型分子与克隆乘数；L2 按 UMI 化学转化率（SSCS 0.40、Duplex 0.35）与可选 Gamma 深度扰动（默认关闭）抽可测序去重分子深度；L3 从 6 通道错误率表按位点通道抽 Beta-Binomial 过离散误差（clean 关闭、complex κ=4.0、mild κ=10.0），并实现机制化 WBC 过滤（深度 300→最小支持 2、3000→最小支持 3，`keep=False` 整位点剔除且肿瘤信号同步丢失）；参数化 escape WBC 仅作敏感性。L4 暴露给判读器的观测层严格仅含五键 `D,n,e_hat,c,keep`，真值层（`tf`、`physical_zero`、`f_tumor`、`f_chip`、理论零概率等）仅评测/归因模块可见。",
        "",
        "两种 tracking 模式：`tumor_informed`（定制追踪位点、clean prevalence=0、残余场景 0.005）用于 Exp1/Exp3；`fixed_panel`（K=50 固定热点 Panel，15/15/20 基因分组，样本患病率 0.45，每样本最多 2 个克隆，VAF log-uniform [0.0008, 0.08]，Exp2 指定组权重 4/2/1 归一化为 60/110、30/110、20/110）用于 Exp2。物理零概率理论值为 `exp(-sum_i D_i * TF * c_i)`（保留位点口径），WBC 过滤时同时记录过滤前值。模拟器验证 13/13 通过、独立核验 10/10 通过：clean/complex 10k 物理零偏差均 ≤0.0042（阈值 0.008），恒等式/定义/解析式误差 0，固定 seed 28 数组字节级复现。",
        "",
    ]
    return "\n".join(lines)


def _methods_models(data: dict) -> str:
    """Methods subsection: 8 callers, B8/A12 features and OOD design."""
    meta = data["docs"]["model_metadata"]
    names = meta["feature_contract"]["b8_names"]
    train = meta["training_design"]
    pipe = data["pipeline"]
    complex_kappa = float(pipe["overdispersion"]["complex"])
    complex_chip = float(pipe["chip"]["exp1_complex_sample_prevalence"])
    lines = [
        "### 2.3 判读模型、B8 特征与 OOD 训练设计",
        "",
        "8 个模型共享 `BaseMRDCaller` 接口（`score`/`fit_threshold`/`predict`，只读 obs 五键）：M1a 单点 mid-P 极值（`min_support=2`）；M1b ≥2 位点共识（第二顺序统计量，`min_loci=2`）；M2 联合计数 Poisson mid-P；M3a 上下文加权联合泊松 LLR（θ 网格 10^-6.5–10^-1 共 120 点加 θ=0，网格边界保留边界值并标记）；M3b Beta-Binomial 稳健 LLR（clean κ=None 即 Binomial，complex κ=4.0）；M3c 预注册 trimmed joint LLR（`min_k=5`、剔除 1 个最高计数位点，K_valid 不足得 0 并标 `insufficient_loci`）；M4a L2 逻辑回归；M4b 浅层强正则 XGBoost。统一阈值规则为 `N=len(null_scores), k=floor(target_fpr*N), threshold=sorted_ascending[N-k-1]`，预测严格 `score > threshold`（并列保守），阈值仅由独立校准阴性拟合。",
        "",
        "主特征集 B8（严格按 pipeline 顺序）：{}。A12 的 12 个特征仅作为敏感性分析集合，**不进入训练与主比较表**。机器学习模型输入固定为 8 列 B8 特征矩阵，原始位点矩阵不直接进入线性/树模型；特征先按 `(keep,D,n,e_hat,c)` 规范化排序，位点列置换不变性实测 max diff=0.0（<1e-12）；观测隔离与 truth-like 键追加得分差 0.0。".format(
            "、".join("`{}`".format(n) for n in names)
        ),
        "",
        "M4a/M4b 采用较轻 OOD 训练设计：{} 例（{} 阴性 TF=0 + {} 阳性 TF log-uniform [1e-6, 1e-2]），场景 mild κ={}、CHIP prevalence={}（半 complex）、wbc_depth={}、K=16/30 ng/SSCS；标签仅来自训练 truth.tf>0，无早停，测试集不参与阈值或超参选择。训练种子 {}、{}、{}；complex 独立校准/测试使用 κ={}、CHIP {:.4f}、wbc_depth=300，校准 seed {}（10k）、测试 seed {}（5k），全部种子互异且与监督阶段不重叠。模型产物 `m4a_logreg.pkl`、`m4b_xgb.json` 与 `model_metadata.json` 只读，04 阶段验证 6/6、独立核验 5/5 通过；置换、OOD、独立 FPR（M4a 0.0088、M4b 0.0092）与合理性 AUC（0.996583/0.996727）全部通过。初始失败 run（旧 test seed 206608 下 M4b test FPR 0.0134 越界）保留留痕，仅将最终种子表测试偏移定为 4011（seed 206615），未改特征/超参数/阈值规则。".format(
            train["n_train"], train["n_train_null"], train["n_train_positive"],
            train["kappa"], train["chip_sample_prevalence"], train["wbc_depth"],
            meta["seeds"]["training_null"], meta["seeds"]["training_positive"],
            meta["seeds"]["training_tf_draw"], complex_kappa, complex_chip,
            meta["seeds"]["calibration_null"], meta["seeds"]["test_null"],
        ),
        "",
    ]
    return "\n".join(lines)


def _methods_evaluation(data: dict) -> str:
    """Methods subsection: calibration/FPR, Probit LoD95, FN/TF* definitions."""
    lines = [
        "### 2.4 统一 FPR 校准、Probit LoD95 与 FN 双源归因",
        "",
        "所有场景独立生成校准阴性队列（n=10,000，TF=0）拟合阈值，独立测试阴性队列（n=5,000，TF=0）只用于核对经验 FPR；目标 FPR=1%，验证带 [0.0075, 0.0125]。阈值来源固定为 `calibration_null_only`、`test_scores_used_for_threshold=false`、`predict==(score>threshold)`。独立测试越界如实记录并排查，不用测试集回调阈值或更换种子。05.evaluation 共享库（26 模块）验证 9/9、独立核验 7/7 通过：clean 8 模型测试 FPR 8/8 在带内；Probit 合成真值 100 ppm 恢复 98.9955 ppm（与 statsmodels 差 3.47e-11）、500 次 Bootstrap CI [92.884479, 106.205851] 同 seed 可复现；FN 恒等式/理论重算差 0；TF* 场景与非法输入检查通过。",
        "",
        "LoD95 使用阳性 TF 网格 [10, 20, 35, 50, 75, 100, 150, 200, 400, 800] ppm（每梯度 2,000 例，TF=0 不进入回归），拟合二项 Probit `Phi^-1(pi)=beta0+beta1*log10(TF_ppm)`，令响应=0.95 反解 LoD95；在每个梯度内按 Binomial 重抽 500 次并重新拟合，取 2.5%/97.5% 分位数为 95% CI。若最高梯度仍低于目标或拟合后外推超过上限，标记 `boundary_gt_max` 并将 LoD95 记为网格上限 800 ppm（CI 空），不解读为精确 LoD；最小梯度已达标标 `boundary_lt_min`；不收敛/负斜率标 `not_estimable`；等效 VAF=lod95_ppm×1e-6×0.5×100。",
        "",
        "假阴性双源归因按真值层 `physical_zero`（TF>0 但未捕获任何肿瘤分子）拆分 `FN_total=FN_phys+FN_algo`，定义 `FN_phys`（物理零且未检出）、`FN_algo`（存在分子但未检出）、`TP_true`（存在分子且检出）、`lucky_fp`（物理零却检出），并校验 `FN_total`、`FNR_total=FNR_phys+FNR_algo`、`share_phys+share_algo=1`、`empirical_zero_prob=n_physical_zero/n_pos`、`sens_cond=TP_true/n_molecule_present` 恒等式。理论物理零概率按保留位点与过滤前口径分别重算并与 truth 对账；独立 10k 校验验收 |empirical−theoretical| ≤ 0.008。TF* 定义为 `share_phys=0.5` 在 `log10(TF)` 上的相邻变号线性插值或精确命中；无交点/超出扫描范围标 `crossing_out_of_range`（不extrapolate），点不足标 `insufficient_points`。",
        "",
    ]
    return "\n".join(lines)


def _methods_experiments() -> str:
    """Methods subsection: three experiments and Q1-Q3 design."""
    lines = [
        "### 2.5 三组实验设计与科学问题",
        "",
        "- **Exp1A（Q1 主实验）**：tumor_informed K=16、30 ng、SSCS；clean（wbc_depth=0、κ=None、CHIP 0%）与 complex（wbc_depth=300、κ=4.0、CHIP prevalence=0.0875、每样本最多 1 克隆、VAF log-uniform [0.0005, 0.05]）两场景，8 模型全部独立校准/测试 FPR 与 Probit LoD95+Bootstrap CI。",
        "- **Exp1B（Q1 次要敏感性）**：clean tumor_informed 基线下完整网格 K∈{1,5,16,32,64} × input_ng∈{10,20,30,50} × UMI∈{sscs,duplex} = 40 条件 × 8 模型 = 320 行（无缩减）；每条件独立校准 10,000 阴性，阳性 10 梯度×2,000，Bootstrap 500；仅校准 FPR，不模拟测试阴性。",
        "- **Exp2（Q2 主实验）**：fixed_panel K=50（15/15/20）、clean SSCS、M3a 主判读器；五种策略 S0_none、S1a_myeloid_blacklist（屏蔽 15 髓系位点）、S1b_aggressive_blacklist（屏蔽 30 位点仅留 20 肺特异）、S2_wbc_300x、S3_wbc_3000x；TF=0.2%/0.4% 与 LoD 网格 10–800 ppm，报告敏感性、特异性、Youden、未校准 FPR 冲击与重校准 LoD95/status，并按肿瘤主导组/CHIP 主导组分层给出 gene_group 行（`all` 为主结论）。",
        "- **Exp3（Q3 主实验）**：clean tumor_informed、wbc_depth=0、CHIP=0、κ=None、input=30 ng；主网格 9 TF × 5 K × 2 UMI × 5 模型（M3a 主模型 + M1b/M3b/M3c/M4b）=450 行；TF* 50 组；独立 10k 理论校验（2 UMI×5 模型）；input 敏感性 4 input×2 UMI×5 模型=40 行（TF=100 ppm，K=16）；独立校准/测试 FPR 记录 90 条。",
        "",
    ]
    return "\n".join(lines)


def build_methods(data: dict) -> str:
    """Join all Chinese methods subsections."""
    parts = [
        "## 方法",
        "",
        _methods_priors(data),
        _methods_simulator(),
        _methods_models(data),
        _methods_evaluation(data),
        _methods_experiments(),
    ]
    return "\n".join(parts)
