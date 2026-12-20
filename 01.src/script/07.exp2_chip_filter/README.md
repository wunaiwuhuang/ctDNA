# 07.exp2_chip_filter

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.3.1/§2.3.2/§2.4/附录 B.4
最近更新：2026-12-17（T-EXP2-001，已完成）

## 目的

在 Tumor-naive 固定 50 热点肺癌 Panel（`tracking_mode="fixed_panel"`, K=50；`myeloid_chip` 15 / `chip_driver_overlap` 15 / `lung_specific` 20）下，用主判读器 **M3a** 比较五种 CHIP 过滤策略（`S0_none`、`S1a_myeloid_blacklist`、`S1b_aggressive_blacklist`、`S2_wbc_300x`、`S3_wbc_3000x`）在 TF=0.2%（0.002）与 0.4%（0.004）时的敏感性、特异性、Youden 指数、未校准特异性冲击与重校准敏感性代价（LoD95 变化/边界状态）。

## 输入与配置

- 上游（只读）：`02.simulator` 的 `Simulator`、`build_fixed_panel_metadata`、`load_evaluation_config` 读取的配置上下文；`03.callers` 的 `build_statistical_caller("M3a")`、`fit_threshold_from_scores`；`05.evaluation` 的 `evaluate_calibration_and_test`、`probit_lod95`、`LOD_STATUSES`、`OBS_KEYS`、`THRESHOLD_RULE_DESCRIPTION`；`01.src/script/lib/run_wrapper.sh`。
- 配置与治理 md5（实测）：workflow `44e5e1930de3419668e700f597146728`、pipeline `972b5590a4537c1166b98d1e0caacfca`、paths `4594b9f9b03b00a017d561d5a97e8623`、priors `e3f7bd694df2d0b14adb172853525410`。`project.seed=202604`、`target_fpr=0.01`、`n_calibration_null=10000`、`n_test_null=5000`、`n_eval_per_grid=2000`、`bootstrap_iters=500`、`fpr_validation_band=[0.0075,0.0125]`、`lod_grid_primary_ppm=[10,20,35,50,75,100,150,200,400,800]`、`experiments.exp2.tf_grid=[0.002,0.004]`。
- 主模型：`experiments.exp3.primary_model="M3a"`（读取自 `pipeline.yaml`，并在 Exp2 中强制校验为 `M3a`）。因 workflow 附录 B.4 无 `model` 列，主表只使用 M3a 作为主判读器；未额外运行其他模型，不改变主表 schema。
- 场景：`tracking_mode="fixed_panel"`、`regime="clean"`（`overdispersion_kappa=None`，binomial SSCS）、`umi_mode="sscs"`、`input_ng=30.0`（`simulator.default_input_ng`）、`channel_mode="auto"`、`depth_gamma_shape=None`、`wbc_mode="mechanistic"`、`beta_escape=0.0`；各策略的 WBC 深度见下表。

## Panel 与 CHIP 设计（写入设计与结果记录）

- Panel：`build_fixed_panel_metadata(pipeline)`，K=50；连续索引块 `myeloid_chip`=0–14（15）、`chip_driver_overlap`=15–29（15）、`lung_specific`=30–49（20）；元数据（labels/group_indices/group_sizes/example_genes）完整保存在 `exp2_metadata.json["panel"]`。
- CHIP 样本先验：`chip_sample_prevalence=0.45`、`chip.exp2_max_clones_per_sample=2`（每阳性样本 1–2 个克隆，克隆位点按权重无放回抽取）、`chip.vaf_range_exp2=[0.0008, 0.08]`、`chip.vaf_distribution="log_uniform"`。
- **CHIP 位点分布设计（显式文档化，非静默修改）**：固定 Panel 的克隆位点使用 `chip_locus_weights`：每 locus 原始权重 `myeloid_chip=4.0`、`chip_driver_overlap=2.0`、`lung_specific=1.0`；simulator 归一化后组总质量 `60/110=54.5455%`、`30/110=27.2727%`、`20/110=18.1818%`；逐位点概率分别为 `4/110`、`2/110`、`1/110`。原始向量、归一化质量、设计说明保存在 `exp2_metadata.json["chip_design"]`，每策略测试阴性队列观测份额记录于 `diagnostics`（均接近设计值）。

## 五种策略定义（统一五键 obs + keep 掩码）

所有模拟均为固定 Panel `fixed_panel` 模式、clean SSCS；黑名单策略在观测层将对应组 loci 的 `keep` 置为 `False`（传给 caller 的 obs 严格保持 `D,n,e_hat,c,keep` 五键，阈值与得分经同一 `M3a` caller 接口）；WBC 策略由 simulator 机制化生成 `keep`（`n_wbc~Binomial(wbc_depth, f_chip)`，`keep=False` 当 `n_wbc>=min_support`）。被屏蔽/剔除位点的肿瘤信号同时丢失，形成敏感性代价。

| 策略 | 黑名单组（keep=False） | 保留 loci | wbc_depth | wbc_min_support | 说明 |
|---|---|---:|---:|---:|---|
| `S0_none` | 无 | 50 | 0 | 0 | 全 loci 保留，无 WBC 过滤 |
| `S1a_myeloid_blacklist` | `myeloid_chip`（15 loci） | 35 | 0 | 0 | 仅剔除髓系 CHIP 组 |
| `S1b_aggressive_blacklist` | `myeloid_chip` + `chip_driver_overlap`（30 loci） | 20 | 0 | 0 | 仅保留 `lung_specific` 20 loci |
| `S2_wbc_300x` | 无 | 50 | 300 | 2 | 机制化 300x WBC，支持数阈值来自 `wbc_filter.min_support_by_depth` |
| `S3_wbc_3000x` | 无 | 50 | 3000 | 3 | 机制化 3000x WBC，支持数阈值来自 `wbc_filter.min_support_by_depth` |

## gene_group 行定义（自洽分层方案）

- `all` 行：完整 50-locus Panel 的总体指标；阳性样本使用该 TF 的全部 2000 例阳性测试样本，阴性样本使用该策略独立 CHIP-containing 测试阴性队列全部 5000 例（含 CHIP 与无 CHIP 阴性）。`all` 行为主结论。
- 三个分组行：
  - **阳性样本分组规则**：按样本主导肿瘤信号组归类——对每组计算该样本 `truth["f_tumor"]` 在组内 loci 上的均值（因同一队列 TF 相同，等价于平均克隆乘子 `c`），取均值最大的组；并列时按配置组顺序 `myeloid_chip, chip_driver_overlap, lung_specific` 取先者。每个阳性样本恰属一个组。
  - **阴性样本分组规则**：仅对 CHIP 阳性阴性样本分组——对每组计算 `truth["f_chip"]` 在组内 loci 上的和，取最大组（并列按配置组顺序）；无 CHIP 的阴性样本（`chip_present=False`）不归入任何分组行，只计入 `all` 行。
  - 分组行 `myeloid_chip`/`chip_driver_overlap`/`lung_specific` 的 `n_pos` = 主导肿瘤组为该组的阳性样本数，`n_neg` = 主导 CHIP 组为该组的 CHIP 阳性阴性样本数；因此每个分组行的 `n_samples = n_pos + n_neg = tp+fn+fp+tn`，阴性子集特异性为该组条件特异性（非总体策略特异性；策略级总体 FPR/band 判定在 `all` 行与 `exp2_calibration_fpr.csv`）。
- 阈值口径：每个策略的**重校准阈值**仅由其独立 CHIP-containing 校准阴性队列（TF=0，prevalence=0.45，n=10000，对应策略过滤/WBC）在 target FPR=1% 上拟合；该阈值在策略内所有 TF、gene_group 行共享；测试集不参与阈值。阈值规则复用 03 库：`k=floor(target_fpr*N)`，`threshold=sorted_ascending[N-k-1]`，预测严格 `score > threshold`。
- `uncalibrated_fpr`：每个策略另用独立**无 CHIP 阴性基线队列**（TF=0，prevalence=0，n=10000，同策略过滤/WBC，独立 seed）拟合无 CHIP 阈值，再应用到同一批 CHIP-containing 测试阴性队列；主表行值按该行阴性子集计算（`all` 行为全部 5000 例 CHIP-containing 测试阴性的实际 FPR；分组行为该组 CHIP 主导阴性子集的实际 FPR）。策略级阈值差异记录于 `exp2_calibration_fpr.csv`（`threshold_nochip - threshold_recalibrated`）。
- `recalibrated_lod95_ppm` / `recalibrated_lod95_status`：策略级重校准阈值下，在阳性 TF 梯度 `lod_grid_primary_ppm`（10–800 ppm，10 点，每点 n=2000，独立 seed）上按上述阳性主导肿瘤组规则分层计算检出数 `k_g` 与 `n_g`，调用 `lib.evaluation.probit_lod95(..., target_response=0.95, bootstrap_iters=500, seed=派生固定 seed)`；`all` 与三个分组各拟合一条 Probit。LoD95 是 **策略 × gene_group 级**量，在 TF=0.2% 与 0.4% 两行重复同一值；所有 20 组 counts/n/Probit 完整结果存于 `exp2_lod_counts.json`。边界状态沿用 05 定义 `ok`/`boundary_gt_max`/`boundary_lt_min`/`not_estimable`；空值在 CSV 写空字符串。

## 队列规模与种子协议

- 每策略独立种子（互不重叠，且不与上游 03/04/05 种子范围重叠）：`base = project.seed + 7000 = 209604`，策略索引 `s_idx=0..4` 按 pipeline 策略顺序，`strategy_base = base + 200*s_idx`；偏移：
  - `cal_null_chip = +1`（n=10000，prevalence=0.45）；
  - `test_null_chip = +2`（n=5000，prevalence=0.45）；
  - `cal_null_nochip = +3`（n=10000，prevalence=0）；
  - 阳性分类队列按 `tf_grid` 索引 `+4,+5`（TF=0.002/0.004，各 n=2000，prevalence=0.45）；
  - LoD 梯度队列按 `lod_grid_primary_ppm` 索引 `+10..+19`（各 n=2000，prevalence=0.45；TF 为 `tf_ppm * 1e-6`）；
  - Probit bootstrap 种子按 `GENE_GROUP_ORDER` 索引 `+30..+33`（`myeloid_chip, chip_driver_overlap, lung_specific, all`）。

| 策略 | s_idx | cal_chip | test_chip | cal_nochip | pos 0.2% | pos 0.4% | probit(myeloid/overlap/lung/all) |
|---|---:|---:|---:|---:|---:|---:|---|
| `S0_none` | 0 | 209605 | 209606 | 209607 | 209608 | 209609 | 209634/209635/209636/209637 |
| `S1a_myeloid_blacklist` | 1 | 209805 | 209806 | 209807 | 209808 | 209809 | 209834/209835/209836/209837 |
| `S1b_aggressive_blacklist` | 2 | 210005 | 210006 | 210007 | 210008 | 210009 | 210034/210035/210036/210037 |
| `S2_wbc_300x` | 3 | 210205 | 210206 | 210207 | 210208 | 210209 | 210234/210235/210236/210237 |
| `S3_wbc_3000x` | 4 | 210405 | 210406 | 210407 | 210408 | 210409 | 210434/210435/210436/210437 |

- LoD 梯度 seeds = strategy_base + 10..19（对应 10/20/35/50/75/100/150/200/400/800 ppm）；完整 95 项种子表见 `exp2_metadata.json["seeds"]["table"]`。验证专用种子为 `project.seed + 12000 + offset`（214605/214606/214624/214625，独立于生产种子），记录于 `exp2_verification.json["verification_seeds"]`。
- 阳性队列允许按 prevalence=0.45 含 CHIP 克隆并在同一策略下过滤；各策略队列相互独立（包括校准/测试/阳性/LoD 梯度均独立 seed），跨策略 `delta_sensitivity_vs_S0` 因此含独立抽样噪声；未换种、未用测试集回调阈值。

## 脚本（均位于本目录，阶段局部 helper；不修改任何共享库或受保护文件）

| 脚本/helper | 行数 | 作用 |
|---|---:|---|
| `01.run_exp2.py` | 179 | 生产入口：加载配置、运行五策略、写主表/辅助表/LoD counts/metadata/图并登记 `$RUN/artifacts.txt` |
| `02.verify_exp2.py` | 280 | 独立核验入口：13 项检查、写 `exp2_verification.json` 并登记 artifact；失败非零退出 |
| `exp2_common.py` | 202 | 常量、`Exp2Error`、env 目录校验、种子派生协议 |
| `exp2_config.py` | 331 | 配置/主模型/场景/Panel/CHIP 权重/五策略 keep 掩码校验与加载 |
| `exp2_cohorts.py` | 308 | simulator 策略队列封装、主导组分配、CHIP/WBC 诊断、严格原子 CSV/JSON 与 artifact 记录 |
| `exp2_experiment.py` | 339 | 五策略校准/测试/无 CHIP 阈值、阳性分类计数、LoD 梯度计数与 20 组 probit |
| `exp2_report.py` | 272 | 主表 40 行、辅助校准表 5 行、LoD counts payload 组装 |
| `exp2_metadata.py` | 381 | metadata payload（配置 md5/策略/group 规则/种子/队列/诊断/阈值/产物 md5/耗时） |
| `exp2_plots.py` | 291 | 六面板策略对比图 PNG/PDF（Agg，日期/config md5 标题） |
| `exp2_verify_tables.py` | 294 | 主表 schema/40 行/计数与比例重算/delta/notes token 核验 |
| `exp2_verify_calibration.py` | 201 | 校准表算术、band 如实判定、metadata 阈值证据与主表行链接核验 |
| `exp2_verify_design.py` | 220 | metadata schema/config md5/模型/场景/Panel/CHIP 权重/策略掩码核验 |
| `exp2_verify_cohorts.py` | 332 | 种子公式/队列与分组计数/诊断/WBC 行为/产物 md5/bytes/图 magic 核验 |
| `exp2_verify_independent.py` | 302 | S1a 独立重放校准/测试/无 CHIP 阈值、cal-only+predict 规则小测、WBC/CHIP 冒烟 |
| `exp2_verify_probit.py` | 137 | 从 `exp2_lod_counts.json` 对 20 个条件独立重跑 `probit_lod95` 并回链主表 |

所有源码 ≤400 行、函数/main ≤80 行、公开接口有 docstring、无裸 assert/分号/硬编码绝对路径。

## 运行方式与 run 记录

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter 01.run_exp2.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter 02.verify_exp2.py
```

| run_id | 脚本 | wrapper 耗时 | 脚本耗时 | 状态 | 产物/日志 |
|---|---|---:|---:|---|---|
| `20261217_192205-01.run_exp2` | `01.run_exp2.py` | 75 s | 72.26 s | finished / exit 0 | 六个稳定产物；日志 `01.src/logs/20261217_192205-07.exp2_chip_filter-01.run_exp2.log` |
| `20261217_192449-02.verify_exp2` | `02.verify_exp2.py` | 7 s | — | finished / exit 0 | `exp2_verification.json` 13/13 passed；日志 `01.src/logs/20261217_192449-07.exp2_chip_filter-02.verify_exp2.log` |
| `20261217_192406-02.verify_exp2`（历史失败，保留） | `02.verify_exp2.py` | 1 s | — | failed / exit 1 | 模块拆分后 verifier 缺 `check_independent_wbc_prevalence_smoke` 导入；已补回 |
| `20261217_192432-02.verify_exp2`（历史失败，保留） | `02.verify_exp2.py` | 6 s | — | failed / exit 1 | 12/13 passed；verifier 读取 metadata 路径键映射错误（应用 `config["paths_rel"]`）；已修正 |

- 生产 env：`PYTHONDONTWRITEBYTECODE=1`、`MPLCONFIGDIR=$PWD/99.temp/mpl_exp2`、`PYTHON=02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18）。脚本结束时清理 `99.temp/mpl_exp2`；未产生 `__pycache__`/`.pyc`/`.part`。
- 生产 run `meta.txt` 记录 `paths_md5=4594b9f9...`、`pipeline_md5=972b5590...`、`workflow_md5=44e5e193...`、`seed=202604`。

## 稳定产物（`05.results/07.exp2_chip_filter/`）

| 产物 | 内容 | 行数/大小 | md5 | bytes |
|---|---|---|---:|---:|
| `exp2_chip_benefit.csv` | 主表（5 策略 × 2 TF × 4 gene_group = 40 数据行；列顺序严格按附录 B.4） | 41 行（含表头） | `643b006119a852f278a3c7d472637800` | 35,364 |
| `exp2_metadata.json` | 配置 md5/模型/场景/Panel/CHIP 设计/策略/group 规则/种子/队列计数/诊断/阈值证据/产物 md5/耗时 | — | `a04ec8025e27dd3eaf5a167b7196a3b8` | 81,633 |
| `exp2_calibration_fpr.csv` | 策略级阈值/校准测试 FPR/band/无 CHIP 阈值/未校准 FPR 辅助表（5 行） | 6 行（含表头） | `3bcbeedd3d258755b07d2e6ba921d988` | 4,382 |
| `exp2_lod_counts.json` | 20 个策略×group 的 LoD 梯度 counts/n/rates/Probit 完整结果与种子 | — | `2a48e4912431d7ebee2f9d0e05f48343` | 59,271 |
| `exp2_chip_benefit.png` | 六面板策略对比图（PNG） | 290,791 B | `9060b8dd865acf641ffba66956293a01` | 290,791 |
| `exp2_chip_benefit.pdf` | 六面板策略对比图（PDF） | 33,680 B | `092e9936abb9486392d538d641c7175c` | 33,680 |
| `exp2_verification.json` | 独立核验 13/13 passed、`all_passed=true`、产物 md5/bytes、20 组 probit 重跑与 S1a 重放证据 | — | `a34c35ec31716dab4c6adde2cc47bc89` | 13,151 |

`exp2_metadata.json` 自身 md5/bytes 记录在 run `manifest.tsv` 与 `exp2_verification.json`（自哈希不入自身）。主表 `notes` 每行包含模型/Panel/TF/n_pos/n_neg/各类 seed/threshold/cal_fpr/test_fpr_in_band/row_fpr_scope/uncalibrated fp/chip 设计/group 规则/LoD95 scope 与状态/边界 note；主表 40 行计数与比例经核验重算误差 0.0。

## 实际关键结果（2026-12-17 生产 run）

### 策略级独立校准/测试与未校准冲击（`all` 行为主）

| 策略 | thr_recal | thr_nochip | thr_nochip − thr_recal | cal FPR | test FPR (fp/5000) | 在 band | uncal FPR (fp/5000) |
|---|---:|---:|---:|---:|---:|---|---:|
| `S0_none` | 2305.380762 | 5.169815 | -2300.210946 | 0.0100 | **0.0050** (25) | **False**（低于下界，如实记录，不换种/不回调） | 0.3898 (1949) |
| `S1a_myeloid_blacklist` | 1632.693512 | 4.946517 | -1627.746995 | 0.0100 | 0.0124 (62) | True | 0.2232 (1116) |
| `S1b_aggressive_blacklist` | 1449.457417 | 5.063765 | -1444.393652 | 0.0100 | 0.0078 (39) | True | 0.1074 (537) |
| `S2_wbc_300x` | 136.957709 | 5.133952 | -131.823757 | 0.0100 | 0.0088 (44) | True | 0.1544 (772) |
| `S3_wbc_3000x` | 7.872143 | 5.088264 | -2.783879 | 0.0100 | 0.0094 (47) | True | 0.0200 (100) |

- 阈值仅由各策略独立 CHIP-containing 校准阴性队列拟合（校准 FPR=0.0100，`predict==score>threshold` 全一致，`test_scores_used_for_threshold=false`）；4/5 策略测试 FPR 在 `[0.0075,0.0125]`，S0 实测 25/5000=0.0050 低于带下界，按规则保留真实抽样结果、不更换种子、不回调阈值。
- 无 CHIP 阈值约 4.95–5.17；含 CHIP 重校准阈值显著抬高（S0 2305.4、S1a 1632.7、S1b 1449.5、S2 137.0、S3 7.87），说明 45% 患病率且 VAF 上至 8% 的 CHIP 会把未过滤/仅黑名单策略的 1% 阈值推至极高分位；3000x WBC 几乎把阈值恢复到无 CHIP 水平。未校准 FPR 冲击：S0 0.3898、S1a 0.2232、S1b 0.1074、S2 0.1544、S3 0.0200（均相对重校准阈值显示 CHIP 假阳性冲击；S1b 黑名单仅保留 20 loci 但仍受肺特异组 CHIP 残余影响）。

### 主表 `all` 策略级分类与重校准 LoD95（n_pos=2000，n_neg=5000，n_samples=7000）

| strategy | tf | sensitivity | specificity | fpr | youden | delta_sens_vs_S0 | uncal_fpr | recal LoD95 ppm | status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `S0_none` | 0.002 | 0.0560 | 0.9950 | 0.0050 | 0.0510 | +0.0000 | 0.3898 | 800.0 | `boundary_gt_max` |
| `S1a_myeloid_blacklist` | 0.002 | 0.0370 | 0.9876 | 0.0124 | 0.0246 | -0.0190 | 0.2232 | 800.0 | `boundary_gt_max` |
| `S1b_aggressive_blacklist` | 0.002 | 0.0200 | 0.9922 | 0.0078 | 0.0122 | -0.0360 | 0.1074 | 800.0 | `boundary_gt_max` |
| `S2_wbc_300x` | 0.002 | 1.0000 | 0.9912 | 0.0088 | 0.9912 | +0.9440 | 0.1544 | 800.0 | `boundary_gt_max` |
| `S3_wbc_3000x` | 0.002 | 1.0000 | 0.9906 | 0.0094 | 0.9906 | +0.9440 | 0.0200 | 241.973 | `ok` |
| `S0_none` | 0.004 | 0.2760 | 0.9950 | 0.0050 | 0.2710 | +0.0000 | 0.3898 | 800.0 | `boundary_gt_max` |
| `S1a_myeloid_blacklist` | 0.004 | 0.2980 | 0.9876 | 0.0124 | 0.2856 | +0.0220 | 0.2232 | 800.0 | `boundary_gt_max` |
| `S1b_aggressive_blacklist` | 0.004 | 0.0290 | 0.9922 | 0.0078 | 0.0212 | -0.2470 | 0.1074 | 800.0 | `boundary_gt_max` |
| `S2_wbc_300x` | 0.004 | 1.0000 | 0.9912 | 0.0088 | 0.9912 | +0.7240 | 0.1544 | 800.0 | `boundary_gt_max` |
| `S3_wbc_3000x` | 0.004 | 1.0000 | 0.9906 | 0.0094 | 0.9906 | +0.7240 | 0.0200 | 241.973 | `ok` |

- 注：`tf` 为小数分数（0.002=0.2%=2000 ppm；0.004=0.4%=4000 ppm）；`recalibrated_lod95_ppm/status` 为策略×gene_group 级量，在 TF=0.2%/0.4% 两行重复。
- 边界来源（均记录于 `exp2_lod_counts.json` 与每行 notes 的 `lod95_note`）：S0/S1a/S1b 为前置 `boundary_gt_max`（10–800 ppm 最高梯度检出率仍 <95%：`all` 分别为 2.45%、1.85%、1.25%，不拟合，LoD95 截到网格最大值 800 ppm，CI 为空，bootstrap 不运行）；S2 为拟合后外推 LoD95 > 网格最大值被裁剪（`lod95_status_note=extrapolated_lod95_above_tf_max_clipped`，800 ppm `all` 检出率 99.1%，status 仍 `boundary_gt_max`，CI 为空）；S3 为 `ok`（500/500 bootstrap 成功，CI 非空）。下游不得把边界值当作精确 LoD，需与 `status`/`lod95_note` 一并报告。
- 分组 LoD95：S3 四组均 `ok`：`myeloid_chip` 238.167 ppm（CI [224.057, 252.988]）、`chip_driver_overlap` 249.118（[236.030, 264.430]）、`lung_specific` 238.400（[224.469, 252.318]）、`all` 241.973（[234.543, 250.304]）；其余四策略所有分组均 `boundary_gt_max`（800 ppm，CI 空）。所有 20 个条件经独立 `probit_lod95` 从 counts 重跑完全一致（最大数值差 0.0）。
- 分组行要点（详表见 CSV）：TF=0.2% 时 S1a 三组敏感性 0.0391/0.0392/0.0323（相对 S0 三组 delta -0.0253/-0.0110/-0.0214），S1b 三组 0.0202/0.0117/0.0288（delta -0.0442/-0.0384/-0.0248），S2/S3 三组敏感性均 1.0（delta 约 +0.94～+0.95）；TF=0.4% 时 S1a 三组敏感性 0.2467/0.3009/0.3495（delta -0.0224/+0.0222/+0.0695），S1b 为 0.0243/0.0270/0.0361（delta -0.2448/-0.2517/-0.2439），S2/S3 均 1.0（delta 约 +0.72～+0.73）。独立策略队列下分组 delta 含抽样噪声，解释时应结合 `all` 行与阈值/冲击机制。
- 诊断核对（测试阴性队列 n=5000，各策略独立 seed）：经验 CHIP prevalence 0.4378–0.4566（设计 0.45）；校准阴性 0.4433–0.4554；克隆数仅 0/1/2（最大 2）；VAF 均落在 [0.0008,0.08]；观测 CHIP 位点组份额约 53.8–54.9%/26.7–28.6%/17.6–18.9%（设计 54.5/27.3/18.2%）；S2 WBC 300x 在测试阴性队列剔除 2024 个 loci、S3 WBC 3000x 剔除 3148 个 loci（均全部为 CHIP loci，非 CHIP 剔除 0）；S1a 黑名单剔除 5000×15=75,000 loci、S1b 剔除 5000×30=150,000 loci、S0 无剔除；平均保留 loci 50/35/20/49.5952/49.3704。独立验证小队列（seed 214624，n=2000）经验 prevalence 0.466、max clones 2、VAF [0.0008004,0.07983]、WBC3000x 剔除 1316 loci 且 `keep == ~(n_wbc>=3)` 完全一致、无 CHIP 基线 cohort CHIP=0。

### 核验结果（`exp2_verification.json`，最终 run `20261217_192449-02.verify_exp2`）

13/13 checks passed、`all_passed=true`：主表 B.4 列/40 行完整与计数比例重算误差 0.0（40 行 max ratio error 0.0、max delta error 0.0、S0 delta=0）；notes 种子/FPR/边界 token 全匹配；metadata 配置 md5/模型/场景/Panel/CHIP 权重/策略掩码/95 个种子公式与互异/队列与分组计数/诊断/产物 md5/bytes 全部一致；校准表 5 行算术与 band 判定自洽（4/5 in band，S0 如实 False），阈值仅校准集证据（`threshold_source=calibration_null_only`、`test_scores_used_for_threshold=false`、阈值规则与库一致）；S1a 从原始 seed 独立重放（cal 10k/test 5k/no-CHIP 10k）阈值 1632.6935121348506、无 CHIP 阈值 4.946517265848314、cal_fp=100、test_fp=62、uncal_fp=1116 与 metadata 完全一致；小规模 cal-only/predict 规则测试通过（改 test obs 后阈值不变，`predict==score>threshold`）；20 个 LoD counts 独立 `probit_lod95` 重跑状态/CI/β 最大数值差 0.0；WBC/CHIP 冒烟通过；图 PNG/PDF 魔数与非空、所有产物 md5/bytes 与磁盘一致。

## 图表说明

`exp2_chip_benefit.png` / `.pdf`（matplotlib Agg，6 面板）：A 敏感性（`all`，TF 0.2%/0.4% 分组柱）；B 特异性（`all`，重校准阈值，标注 test FPR 与 in_band）；C Youden（`all`，两 TF）；D 未校准 vs 重校准测试 FPR 冲击（`all`，含 1% 目标线）；E 重校准 LoD95（策略 × 4 gene_group，`*` 表示 status != ok）；F TF=0.2% 下各 gene_group 的 `delta_sensitivity_vs_S0`。图标题含生成日期 `2026-12-17`、pipeline md5 `972b5590a4537c1166b98d1e0caacfca` 与 workflow md5 `44e5e1930de3419668e700f597146728`，确保 config 标识可追溯。

## 已知问题/限制与下游注意

- **S0 测试 FPR 越界（低于带下界）**：S0 测试 FPR=25/5000=0.0050，不在 `[0.0075,0.0125]`；按任务与 workflow 规定如实记录，不换种、不回调阈值。其余 4/5 策略在带内。核验只要求 band 判定算术如实，不强制所有策略在带内。
- **LoD95 边界状态**：S0/S1a/S1b 的 `boundary_gt_max` 是前置最高网格检出率 <95%（800 ppm 仍低于 95%），S2 是拟合外推 LoD>800 被裁剪（`extrapolated_lod95_above_tf_max_clipped`），均无 CI；S3 为 `ok`（500/500 bootstrap）。边界与 `lod95_status_note` 已写入每行 notes 与 `exp2_lod_counts.json`；下游不得把边界值当作精确 LoD，需与 `status/note` 一并报告。
- 分组行特异性为该组 CHIP 主导阴性子集条件特异性（非总体策略特异性）；无 CHIP 阴性只计入 `all` 行；策略级总体 FPR/band 判定以 `all` 行与 `exp2_calibration_fpr.csv` 为准。
- CHIP 位点权重（4/2/1 每组 locus）是任务指定的显式设计，不是 pipeline.yaml 的默认 `equal_group_locus_weights`；本阶段按任务写入元数据与 README；下游若做敏感性比较应单独声明。
- 各策略使用独立模拟队列/种子，因此跨策略 `delta_sensitivity_vs_S0` 含独立抽样噪声；分组行样本量约 600–700 阳性/380–1250 CHIP 阳性阴性，比例估计有相应二项抽样误差。
- 固定 Panel 为模拟抽象计数，不声称特定真实 Panel 的临床诊断性能；CHIP 先验与 WBC 过滤为简化机制模型。
- 验证脚本历史两次失败 run 保留留痕（`20261217_192406` 与 `20261217_192432`），修复后最终 run `20261217_192449` 13/13 通过；最终 `validate_project.py`（`/opt/anaconda3/bin/python`）0 failed / 0 warnings。

## 当前状态（2026-12-17）

**已完成**（T-EXP2-001）：本阶段 15 个源码文件（2 脚本 + 13 阶段 helper）与 2 个稳定生产/核验入口；生产 run `20261217_192205-01.run_exp2`（75 s，finished）生成 6 个稳定产物；核验 run `20261217_192449-02.verify_exp2`（7 s，finished）13/13 passed；主表 40 行符合附录 B.4；`README.md`/`AUDIT.md`/结果 README 已更新；`99.temp/mpl_exp2` 已清理（未触碰并行阶段临时目录）；未修改任何共享库、受保护文件或前序产物。
