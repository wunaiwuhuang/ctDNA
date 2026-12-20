# 08.exp3_fn_attribution

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.3.3、§2.4、§1.5 第 5 条、附录 B.5
最近更新：2026-12-17（T-EXP3-001，已完成）

## 目的

运行实验三：在 clean 肿瘤知情（`tracking_mode=tumor_informed`, `regime=clean`, `wbc_depth=0`, `overdispersion_kappa=None`, CHIP prevalence=0，排除 CHIP 干扰）场景下，对 TF=100 ppm 主窗口、TF 相图扫描、K 网格、SSCS/Duplex 和 input 敏感性（10–50 ng）条件，量化假阴性的物理零分子脱落（`FN_phys`）与算法背景噪声淹没（`FN_algo`）双源归因；输出主模型 **M3a** 与参考模型 **M1b/M3b/M3c/M4b** 的完整双源归因表、TF* 相变临界表与双源相图、独立 10,000 例理论物理零概率校验，以及独立校准/测试阴性队列 FPR 记录。

## 输入

- 上游只读阶段接口：`02.simulator`（`load_simulator`, `Simulator.simulate`，obs 五键 `D,n,e_hat,c,keep`，truth 含 `tf`/`physical_zero`/`f_tumor`/`theoretical_zero_prob[_pre_filter]` 等）；`03.callers`（`build_statistical_caller`, `BaseMRDCaller.predict` 严格 `score > threshold`）；`04.features_ml`（`load_trained_m4_callers(kappa=None)` 仅返回 M4b；clean B8 特征绑定 `kappa=None`）；`05.evaluation`（`evaluate_calibration_and_test`, `attribute_false_negatives`, `check_theoretical_zero`, `compute_tf_star`）。
- 配置与治理（只读，md5 核对）：`paths_hku-sbms-spgpu.yaml` `4594b9f9b03b00a017d561d5a97e8623`、`pipeline.yaml` `972b5590a4537c1166b98d1e0caacfca`、workflow v1 `44e5e1930de3419668e700f597146728`、`05.results/01.priors/priors.json` `e3f7bd694df2d0b14adb172853525410`。
- 上游只读产物（md5 记录于 metadata/verification）：`03.callers/callers_validation.json` `2ef8ba823862c58c4396bd1824f88bfc`、`callers_verification.json` `687de27a5d03872f0913b6e98f4aa631`；`04.features_ml/model_metadata.json` `c9acc2624f41bb9ee1f33b8967d314b8`、`m4a_logreg.pkl` `2f28af5ec79905f9076c89932ddb93aa`、`m4b_xgb.json` `1b30ec57c4454eaca494de424d6efbe4`、`features_ml_validation.json` `3e24d129f63733c16b1477dc4a11dac6`；`05.evaluation/evaluation_validation.json` `967da1b5fcc58a48908af70126c69a86`、`evaluation_verification.json` `9ed6d1a88e09969ed3cc2d197059ba68`。

## 场景与配置（来自 pipeline `experiments.exp3`/`global`）

- 固定场景：`tracking_mode="tumor_informed"`, `regime="clean"`, `wbc_depth=0`, `overdispersion_kappa=None`, clean `kappa=None`（M3b 为 Binomial）, `chip.tumor_informed_clean_prevalence=0.0`。
- 主网格：`tf_phase_diagram_ppm=[10,20,35,50,75,100,200,400,800]`、`K_grid=[1,5,16,32,64]`、`umi_modes=[sscs,duplex]`、main `input_ng=30.0` ng、`primary_tf=0.0001`（100 ppm）、`primary_model=M3a`、模型清单 `[M3a,M1b,M3b,M3c,M4b]`（5 个）。
- 队列与验收参数：`n_eval_per_grid=2000`（每个 TF×K×UMI 条件独立模拟一次，5 模型共享同批样本）、`n_calibration_null=10000`、`n_test_null=5000`、`target_fpr=0.01`、`fpr_validation_band=[0.0075,0.0125]`、`n_theory_validation=10000`、`theory_tolerance=0.008`；每个条件/模型独立校准阴性队列拟合阈值、独立测试阴性队列核对 FPR。
- 输入敏感性：`input_ng_grid=[10.0,20.0,30.0,50.0]`，在 `tf_ppm=100`、`K=16`、两 UMI 下对 5 个模型全部覆盖（40 行），4 个 input 各自独立校准/测试阴性队列与独立阳性队列（包括 input=30 ng 也独立于主网格种子与样本）。

## 输出（`05.results/08.exp3_fn_attribution/`）

| 产物 | 内容 | 行数 | md5 | 字节 |
|---|---|---:|---|---:|
| `exp3_fn_attribution.csv` | 主表，严格附录 B.5 21 列顺序：`tf_ppm,K,umi_mode,model,n_pos,n_physical_zero,n_molecule_present,fn_phys,fn_algo,tp_true,lucky_fp,fnr_total,fnr_phys,fnr_algo,sens_cond,theoretical_zero_prob,empirical_zero_prob,share_phys,share_algo,tf_star_flag,notes`；9 TF×5 K×2 UMI×5 模型=450 行 | 450 | `598e6238ab0f644f03c54e65ea056470` | 72,148 |
| `exp3_tf_star.csv` | 每 `(K,umi_mode,model)` 的 `tf_star_ppm`/`tf_star_status`/`n_points`/`n_valid_points`/`n_dropped`/crossing interval/`note`；5 K×2 UMI×5 模型=50 行 | 50 | `0cd9b4f72d8c9e1d1a9be3768c5eae39` | 4,068 |
| `exp3_input_sensitivity.csv` | 输入敏感性 4 input×2 UMI×5 模型=40 行；含 `tf_ppm,K,umi_mode,input_ng,model,n_pos,n_physical_zero,n_molecule_present,fn_phys,fn_algo,tp_true,lucky_fp,fnr_total,fnr_phys,fnr_algo,sens_cond,theoretical_zero_prob,empirical_zero_prob,share_phys,share_algo,threshold,notes` | 40 | `9363e9a4c024155799551329c78aac13` | 7,126 |
| `exp3_theory_validation.csv` | 独立 10,000 例理论校验（TF=100 ppm、K=16、两 UMI×5 模型=10 行，共享每 UMI 的 10k 队列），含 empirical/theoretical/pre-filter/abs_diff/tolerance/passed/check_*/seed | 10 | `34f43e2df83640bfc5685a434a0aac91` | 1,844 |
| `exp3_calibration_fpr.csv` | 全部 `(scope,K,input_ng,umi_mode,model)` 独立校准/测试 FPR 记录（main 50 + input_sensitivity 40=90 行），含 threshold/cal_fp/cal_fpr/test_fp/test_fpr/band/flags/cal_seed/test_seed/elapsed_s/notes | 90 | `a178cfc3a412998909b626e70d1bbc6b` | 17,540 |
| `exp3_metadata.json` | 配置/环境/上游产物 md5、场景/网格/模型、280 个种子完整表、产物 md5/bytes/rows、运行耗时、主表/TF*/理论/输入/校准摘要（严格 JSON，无 NaN/Inf） | — | `aa391dacdc9c9c74ffa6e2cf2ad9f7c1` | 101,880 |
| `exp3_verification.json` | 独立核验 8/8 checks passed、`all_passed=true`、metadata/verified artifacts md5/bytes、核验指标与复算证据 | — | `131dbcd56111d909bd6491e3a7a05a36` | 23,455 |
| `exp3_fn_phase.png` | M3a 双源占比 TF 相图（2 UMI×5 K 分面，share_phys 实线/share_algo 虚线，0.5 线，TF* 或状态标注，日期及 config md5 标识） | — | `ce75fad15d74f26d69d3cabf035192b4` | 326,994 |
| `exp3_fn_phase.pdf` | 同上 PDF | — | `4e3ccca5b3571afa3219084308011fc1` | 34,072 |
| `exp3_tf_star.png` | 全 5 模型 TF* vs K（SSCS/Duplex 两面板，log-log；标注 ok 计数与 out-of-range 组，日期及 config md5 标识） | — | `cbc170041e9461f04e7a56e4f144206e` | 286,492 |
| `exp3_tf_star.pdf` | 同上 PDF | — | `ed745da110916990e0f4ad92dbb44f77` | 27,814 |

run 记录（`run_wrapper.sh` 六件套 + artifacts.txt + manifest）：`runs/20261217_192523-01.run_exp3/`（765 s，finished / exit 0，日志 `01.src/logs/20261217_192523-08.exp3_fn_attribution-01.run_exp3.log`，artifacts 10 项）与 `runs/20261217_193830-02.verify_exp3/`（3 s，finished / exit 0，日志 `01.src/logs/20261217_193830-08.exp3_fn_attribution-02.verify_exp3.log`，artifacts 1 项）。

## 脚本与共享 helper（本阶段目录内；全部 ≤400 行、函数/`main` ≤80 行、公开接口 docstring、无裸 assert/无硬编码绝对路径）

| 文件 | 行数 | 作用 |
|---|---:|---|
| `01.run_exp3.py` | 118 | 生产入口：解析上下文→运行各阶段→原子写 CSV/图/metadata→`artifacts.txt`→日志摘要；失败非零退出 |
| `02.verify_exp3.py` | 249 | 独立核验入口：读取稳定产物并运行 8 项 checks→写 `exp3_verification.json`→失败非零退出 |
| `exp3_config.py` | 369 | 配置/场景/网格/模型校验、280 个预注册种子表、stage08 路径解析 |
| `exp3_phase_utils.py` | 59 | 阈值 key、5 模型 caller 构建（M4b `load_trained_m4_callers(kappa=None)`）、固定场景模拟封装 |
| `exp3_runner.py` | 293 | 校准/测试 FPR 阶段、主阳性归因阶段、输入敏感性阶段与总编排 |
| `exp3_theory_tfstar.py` | 151 | TF* 表与主表 flag 回填、10k 理论校验队列阶段 |
| `exp3_io.py` | 198 | B.5 及辅助表列定义、精确 CSV 原子写（float repr/None 空/布尔小写）、产物/上游 md5 与版本 |
| `exp3_summaries.py` | 374 | 主表/TF*/理论/输入/校准摘要、metadata 组装与生产日志打印 |
| `exp3_plots.py` | 239 | M3a 双源相图与全模型 TF* 图的 PNG/PDF 绘制 |
| `exp3_verify_common.py` | 327 | 独立 CSV 解析、期望配置抽取、FN 行恒等式校验、check 记录 |
| `exp3_verify_metadata.py` | 266 | metadata schema/config md5/exp3 spec/种子覆盖唯一与互斥/产物 md5/上游产物核对 |
| `exp3_verify_main.py` | 144 | 主表 21 列精确顺序、450 行覆盖、全部恒等式与摘要一致性 |
| `exp3_verify_tfstar.py` | 207 | 50 组 TF* 独立 `compute_tf_star` 复算、status/区间/主表 flag 一致性 |
| `exp3_verify_input.py` | 198 | 输入敏感性 40 行覆盖/恒等式/校准阈值一致性/摘要 |
| `exp3_verify_theory.py` | 226 | 10k 理论校验覆盖/种子/容差/passed 规则/摘要；至少 M3a 两 UMI 通过 |
| `exp3_verify_calibration.py` | 294 | 90 校准记录覆盖/协议 flags/种子匹配/in-band 一致性/违规逐条审计与摘要 |
| `exp3_verify_plots.py` | 73 | 图文件 PNG/PDF 魔数/非空/md5/bytes 与稳定文件存在 |
| `exp3_verify_independent.py` | 387 | 独立复算：按保存 seed/阈值重放主网格 TF=100,K=16,SSCS 全 5 模型并与主表逐项一致；全新种子 10001–10003 校准/规则/归因冒烟；重放 10k SSCS 理论队列 |

合计 18 个 `.py` 文件、4,172 行；未修改任何既有 `lib/*`、`run_wrapper.sh` 或上游脚本/产物。

## 种子协议

- `project.seed=202604`；生产种子全部使用固定偏移 8000–8499（与 02–05 已用偏移 `0-24/3001-3011/4001-4021/5003-5014/9001-9003` 不重叠），共 280 个互异 seed：校准 90（main 8000–8049；input sensitivity 8050–8089，逐 `(scope,K,input_ng,umi,model)` 独立）、测试 90（8100–8149 / 8150–8189）、主阳性 90（8200–8289，逐 TF×K×UMI）、输入敏感性阳性 8（8300–8307，逐 input×UMI）、理论校验 10k 2（8400–8401，逐 UMI）。完整映射与 offset 范围见 `exp3_metadata.json` 的 `seeds`；`exp3_calibration_fpr.csv` 每行含 `cal_seed`/`test_seed`。
- 独立核验使用新的验证种子 `project.seed+10001..10003 = 212605..212607`（仅 verification JSON 记录，与生产种子和上游种子不重叠）；核验还按 metadata 中保存的生产 seed 重放 TF=100 ppm/K=16/SSCS 条件（seed `210858`）与 10k SSCS 理论队列（seed `211004`），5 模型计数/比例与主表 `max_abs_float_diff=0.0`，理论 empirical/theory 完全一致。
- 生产后未重抽种子、未用测试集回调阈值；测试 FPR 越界仅如实记录，详见下节。

## 核心结果摘要

### 主表与双源归因（450 行）

- 覆盖 9 TF × 5 K × 2 UMI × 5 模型=450 行，`tf_ppm` 与 `K`、UMI、模型组合完整唯一；每行 `n_pos=2000`（所有 5 模型共享同一 TF×K×UMI 阳性样本）。全部行计数/比例恒等式自洽：`fn_phys+fn_algo == fn_total`（与 `n_pos` 拆分一致）、`fnr_phys+fnr_algo == fnr_total`、`share_phys+share_algo == 1`，核验最大恒等式误差 **2.22e-16**（容差 1e-12）；`empirical_zero_prob = n_physical_zero/n_pos`、`sens_cond = tp_true/n_molecule_present` 均校验通过。
- `fn_total=0` 的 46 行 `share_phys/share_algo` 为空（None）且 `notes` 标注 `no_false_negatives_share_undefined`（M3a/M3b/M4b 各 11 行、M3c 10 行、M1b 3 行，均在较高 TF/K 几乎全部检出条件）；`tf_star` 对这些点按 `compute_tf_star` 规则丢弃（`n_dropped` 记录于 TF* 表）。
- 主模型 M3a 在 TF=100 ppm、K=16 主窗口：
  - SSCS：`n_physical_zero=141`、`fn_phys=140`、`fn_algo=1287`、`tp_true=572`、`lucky_fp=1`、`fnr_total=0.7135`（`fnr_phys=0.07`, `fnr_algo=0.6435`）、`sens_cond=0.307692`、`theoretical_zero_prob=0.0760733`、`empirical_zero_prob=0.0705`、`share_phys=0.098108`/`share_algo=0.901892`、`tf_star=27.547934 ppm`。算法背景噪声淹没占 FN 约 90.2%。
  - Duplex：`n_physical_zero=190`、`fn_phys=188`、`fn_algo=284`、`tp_true=1526`、`lucky_fp=2`、`fnr_total=0.236`（`fnr_phys=0.094`, `fnr_algo=0.142`）、`sens_cond=0.843094`、`theoretical_zero_prob=0.104361`、`empirical_zero_prob=0.095`、`share_phys=0.398305`/`share_algo=0.601695`、`tf_star=400.0 ppm`。Duplex 将总 FNR 大幅压低，物理零占比上升，算法占比降至约 60.2%。
- M3a 随 TF 升高 `share_phys` 单调下降（如 SSCS K=16 从 TF=10 的 0.782 降至 TF=400 的 0.0；Duplex K=16 从 0.855 降至 TF=200 的 0.184，TF=400 恰为 0.5）；更高 K 显著降低 TF*，Duplex 在同一 K 下 TF* 高于 SSCS（除 K=1 行为差异，见 TF* 表与越界）。
- 主表 2000 样本单行理论零概率偏差：`|empirical_zero_prob - theoretical_zero_prob| > 0.008` 共 110/450 行（max 0.022254，mean 0.004838，median 0.002453），属 n=2000 抽样波动；实际偏差逐行列于主表与 metadata `main_table_summary.rows_theory_abs_diff_gt_tolerance`，未删改；正式验收以独立 10k 校验为准（通过）。

### TF* 相图（`exp3_tf_star.csv`，50 组；`OOR` = `crossing_out_of_range`）

状态统计：`ok=38`、`crossing_out_of_range=12`、`insufficient_points=0`。精确值/区间/`n_dropped`/note 见 CSV；下表为 `tf_star_ppm`（ppm，3 位小数展示）：

| K | UMI | M3a | M1b | M3b | M3c | M4b |
|---:|---|---:|---:|---:|---:|---:|
| 1 | sscs | 656.124 | 430.774 | 615.336 | 430.774 | 532.304 |
| 1 | duplex | OOR | 487.082 | OOR | 487.082 | OOR |
| 5 | sscs | 101.850 | 84.106 | 100.301 | 92.230 | 94.603 |
| 5 | duplex | 311.811 | 95.583 | 319.118 | 131.981 | 261.995 |
| 16 | sscs | 27.548 | 25.967 | 27.244 | 27.201 | 27.443 |
| 16 | duplex | 400.000 | 30.739 | 400.000 | 48.869 | 400.000 |
| 32 | sscs | 13.731 | 13.426 | 13.701 | 13.719 | 13.682 |
| 32 | duplex | 23.206 | 15.256 | 22.704 | 21.459 | 20.487 |
| 64 | sscs | OOR | OOR | OOR | OOR | OOR |
| 64 | duplex | 10.067 | OOR | OOR | OOR | OOR |

- `M3a` 各组：K=1 SSCS 656.124 ppm（区间 [400,800]）、K=1 Duplex `crossing_out_of_range`（全部有效点 `share_phys=1.0`，无算法 FN）、K=5 SSCS 101.850 / Duplex 311.811、K=16 SSCS 27.548 / Duplex **400.000**（精确命中 `share_phys=0.5`，`crossing_interval=[400,400]`，`note=exact_hit_share_phys_0.5`，TF=800 因 `fn_total=0` 丢弃 1 点）、K=32 SSCS 13.731 / Duplex 23.206、K=64 SSCS `crossing_out_of_range`（`share_phys` 从 10 ppm 的 0.369 单调降至 <0.5，有效范围无交点）、K=64 Duplex 10.067 ppm。
- 12 个 `crossing_out_of_range` 组：`(K=1,duplex)` 的 M3a/M3b/M4b（`share_phys=1.0` 全区间，交点在扫描范围外）；`(K=64,sscs)` 全部 5 模型（`share_phys<0.5` 全区间，交点应在 <10 ppm 范围外）；`(K=64,duplex)` 的 M1b/M3b/M3c/M4b（全部 `share_phys<0.5`）。均未外推、未手填 TF*；主表 `tf_star_flag` 对 `ok` 写 `tf_star=<repr(float)>`，对越界写 `crossing_out_of_range`，与 TF* 表逐行一致（450 行 flag 全部检查通过）。

### 理论零概率校验（10,000 例，clean 无 WBC）

`exp3_theory_validation.csv` 2 UMI×5 模型=10 行（每 UMI 共享独立 10k 队列，truth 一致）；正式验收口径 `|empirical_zero_prob - mean(theoretical_zero_prob)| <= 0.008`：

| UMI | n_pos | n_physical_zero | empirical | theoretical retained | theoretical pre-filter | abs_diff | tolerance | passed | seed |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| sscs | 10000 | 729 | 0.072900 | 0.07606150069056578 | 0.07606150069056578 | 0.003161500690565769 | 0.008 | true | 211004 |
| duplex | 10000 | 1035 | 0.103500 | 0.1049576448272067 | 0.1049576448272067 | 0.0014576448272067 | 0.008 | true | 211005 |

- 两 UMI 偏差均 ≤0.003162 ≤0.008；`truth_vs_recomputed_max_abs_diff=0.0`，`check_theoretical_abs_diff` 与 attribution 一致，全部模型行 `passed=true`。因 clean `wbc_depth=0` 且 `keep` 全 True，保留位点与过滤前理论值逐位相同（WBC 过滤前后重算函数已由 05 在 complex WBC300 场景验证）。
- 独立核验重放 SSCS 10k 队列（seed `211004`）得 `empirical=0.0729`, `theoretical=0.07606150069056578`, `abs_diff=0.003161500690565769`，与表完全一致。

### 输入敏感性（40 行完整覆盖）

4 input（10/20/30/50 ng）×2 UMI×5 模型全部覆盖，独立校准/测试与阳性队列；每行满足与主表相同的计数/比例/份额恒等式（核验最大误差 2.22e-16）。M3a 关键值（TF=100 ppm、K=16；精确值见 CSV）：

| input_ng | UMI | empirical | theoretical | FNR_total | FNR_phys | FNR_algo | sens_cond | share_phys | share_algo | threshold |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10.0 | sscs | 0.4205 | 0.42193 | 0.8610 | 0.4150 | 0.4460 | 0.2304 | 0.4820 | 0.5180 | 4.8031 |
| 10.0 | duplex | 0.4560 | 0.47074 | 0.6125 | 0.4505 | 0.1620 | 0.7022 | 0.7355 | 0.2645 | 4.5483 |
| 20.0 | sscs | 0.1775 | 0.17887 | 0.8055 | 0.1750 | 0.6305 | 0.2334 | 0.2173 | 0.7827 | 4.9676 |
| 20.0 | duplex | 0.2285 | 0.22162 | 0.4305 | 0.2265 | 0.2040 | 0.7356 | 0.5261 | 0.4739 | 4.6937 |
| 30.0 | sscs | 0.0845 | 0.07653 | 0.7210 | 0.0840 | 0.6370 | 0.3042 | 0.1165 | 0.8835 | 5.0501 |
| 30.0 | duplex | 0.1010 | 0.10555 | 0.2530 | 0.0995 | 0.1535 | 0.8293 | 0.3933 | 0.6067 | 4.4272 |
| 50.0 | sscs | 0.0150 | 0.01383 | 0.5585 | 0.0150 | 0.5435 | 0.4482 | 0.0269 | 0.9731 | 4.6796 |
| 50.0 | duplex | 0.0275 | 0.02360 | 0.1100 | 0.0275 | 0.0825 | 0.9152 | 0.2500 | 0.7500 | 4.9337 |

- 随 input 从 10→50 ng：理论/经验物理零概率同步下降（SSCS 0.4219→0.0138；Duplex 0.4707→0.0236），总 FNR 下降（SSCS 0.861→0.5585；Duplex 0.6125→0.11），`share_phys` 下降（算法归因占比上升），`sens_cond` 上升；Duplex 在各 input 下均显著优于 SSCS；参考 4 模型结果完整保存在 `exp3_input_sensitivity.csv`。

### 独立校准/测试 FPR 审计（90 条记录）与越界

- `exp3_calibration_fpr.csv` 共 90 条：main 50 + input_sensitivity 40。**协议全部合规**：所有记录 `n_cal=10000`、`n_test=5000`、`target_fpr=0.01`、`band=[0.0075,0.0125]`；阈值仅由校准阴性集 `score` 经 03 统一规则拟合（`threshold_recomputed_from_cal_scores=true`、`threshold_source="calibration_null_only"`、`test_scores_used_for_threshold=false`、`predict_equals_score_gt_threshold=true`、`calibration_leq_target=true`、`cal_fp <= floor(0.01*10000)=100`）；测试集只用于打分/核对，未参与阈值拟合。
- **测试 FPR 落带情况：53/90 在 `[0.0075,0.0125]` 内，37/90 越界（31 条低于下界、6 条高于上界）**，如实记录且未调阈值/未换种：
  - 24 条越界记录的校准 FPR 本身已低于下界（阈值离散并列/稀疏分数下严格 `>` 保守侧；M1b 12 条、M3c 7 条、M4b 4 条、M3b 1 条；含 22 条阈值为 0 的记录，如 K=1 时 M1b `min_loci=2`、M3c `min_k=5` 按模型定义得全 0 分数，以及 Duplex 稀疏位点/低 input 下的零阈值）。
  - 7 条校准 FPR 在带内但测试 FPR 低于下界（抽样波动）；6 条测试 FPR 高于上界（M3a 3 条：main K=5 SSCS 0.0128、input10 SSCS 0.0132、input50 SSCS 0.0130；M4b 3 条：main K=16 Duplex 0.0128、main K=64 SSCS 0.0142=最大越界、input20 Duplex 0.0130）。
  - 分层：main 23/50 越界（SSCS 7 条：5 低 2 高；Duplex 16 条：15 低 1 高），input_sensitivity 14/40 越界（SSCS 5 条：3 低 2 高；Duplex 9 条：8 低 1 高）；按 UMI `sscs` 33/45 在带内、`duplex` 20/45 在带内。逐条违规（scope/K/input/umi/model/test_fpr/test_fp/band/seed）见 metadata `calibration_fpr_summary.violations`、verification JSON metrics 与 CSV `notes`。
  - 该结果源于预注册独立种子下固定 03 阈值规则（严格 `>` + 离散/并列分数保守侧）与稀疏条件（K=1、Duplex、低 input）的阈值质量，以及 5000 例测试 FPR 的二项抽样波动；按治理要求未在测试集上回调阈值、未换种掩盖。核验 `calibration_fpr_protocol_and_audit` 在协议/flags/记录完整性/违规逐条透明记录层面通过，同时显式报告 `all_test_fpr_in_band=false` 与 37 条违规；下游报告必须如实披露（见 AUDIT 已知问题）。

## 图说明

- `exp3_fn_phase.png/pdf`：主模型 M3a 双源占比 TF 相图；2 行（UMI=sccs/duplex）×5 列（K=1/5/16/32/64）分面，横轴 TF(ppm)（log，10–800 网格刻度），纵轴 FN 占比 0–1；蓝色实线 `Share_phys`、红色虚线 `Share_algo`、灰色点线 y=0.5；每个分面标注该 (K,UMI) 的 M3a `TF*=<ppm>`（竖虚线+星标置 y=0.5）或 `TF*: crossing_out_of_range`；标题含 clean tumor-informed/wbc_depth=0/input=30 ng/n=2000、生成日期 2026-12-17、pipeline md5 前缀 `972b5590a453` 与 workflow md5 前缀 `44e5e1930de3`。
- `exp3_tf_star.png/pdf`：全 5 模型 TF* vs K；1×2 面板（sscs/duplex），横轴 K（log，刻度 1/5/16/32/64），纵轴 TF*(ppm)（log）；每模型折线仅连接 `ok` 组并标注 `(n_ok)`；面板内文本框列出未落入扫描范围的组及状态（`Kx:crossing_out_of_range`），标题含 in-range 组计数、场景/采样、生成日期与 config md5 前缀。

## 环境调用方式

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp3" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 08.exp3_fn_attribution 01.run_exp3.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp3" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 08.exp3_fn_attribution 02.verify_exp3.py
```

生产解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18；numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / xgboost 3.4.2 / matplotlib 3.11.2 / yaml 6.0.5），经 `run_wrapper.sh` 留痕；耗时 765 s（compute 758.78 s：校准 272.43 s、主阳性 474.86 s、输入敏感性 5.44 s、TF* 0.007 s、理论 5.86 s；context 0.038 s；IO/图 4.34 s）；`99.temp/mpl_exp3` 运行后清理，无 `__pycache__`/`.pyc`/`.part`。

## 已知问题与边界

1. 测试 FPR 37/90 越界（31 低 6 高；24 条源于校准阈值本身低于下界，含 22 条阈值为 0 的离散/全零或稀疏条件）——严格遵守“不回调阈值/不换种”，逐条记录于 CSV/metadata/verification；报告不得把“53/90 在带内”写成全部通过。
2. 主表 2000 样本单行理论零概率与解析均值差 >0.008 共 110/450 行（max 0.022254），为 n=2000 抽样波动；正式 10k 校验两 UMI 偏差 0.003162/0.001458 均通过；单行仍保留原值并在 metadata 列出。
3. 46 行 `fn_total=0` 时 `share_phys/share_algo` 为空（None），`tf_star` 对应点被 `compute_tf_star` 丢弃（`n_dropped` 1–3 个点），未手填份额；主表 `notes` 标注 `no_false_negatives_share_undefined`。
4. 12 组 TF* 为 `crossing_out_of_range`（`insufficient_points=0`），未静默外推；其中 `(K=1,duplex)` M3a/M3b/M4b 全区间 `share_phys=1`（无算法 FN）；`(K=64,sscs)` 全模型与 `(K=64,duplex)` 4 模型全区间 `share_phys<0.5`。
5. 结果仅适用于 clean tumor-informed、wbc_depth=0、CHIP prevalence=0、clean κ=None、无 Gamma 深度扰动、M3b Binomial 口径；complex/WBC/过离散需使用独立重校准，不可直接套用本阈值。输入敏感性仅在 TF=100 ppm、K=16 下覆盖 4 个 input；TF*/相图仅对 main input=30 ng 主网格计算。
6. 仅运行指定的 5 模型（M3a + M1b/M3b/M3c/M4b），未运行 M1a/M2/M4a/A12 或复杂场景；无大矩阵/逐样本得分落盘（仅聚合表、图、metadata 与核验 JSON）。
7. 上游只读产物/旧 run/受保护配置均未修改；本阶段文档未修改任何共享 README/PROGRESS/全局 AUDIT（由主 Agent 统一汇总）。

## 当前状态（2026-12-17）

**已完成**（T-EXP3-001）：生产 run `20261217_192523-01.run_exp3`（765 s，finished / exit 0）与独立核验 run `20261217_193830-02.verify_exp3`（3 s，finished / exit 0）；`exp3_verification.json` 8/8 checks passed、`all_passed=true`；主表 450 行完整 21 列且恒等式逐行成立；TF* 50 组（38 ok / 12 crossing_out_of_range）与主表 flag 一致；理论 10k 两 UMI 偏差 0.003162/0.001458 ≤0.008 全部通过；输入敏感性 40 行完整覆盖；校准 90 条协议全合规、测试 FPR 53/90 在带内且 37 条越界已逐条留痕；图与 metadata/verification JSON 已落盘并登记 `artifacts.txt`；`99.temp/mpl_exp3` 已清理，前序产物 md5 未变；`validate_project.py` 0 failed / 0 warnings。
