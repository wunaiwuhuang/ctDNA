# 08.exp3_fn_attribution（结果）

对应 `01.src/script/08.exp3_fn_attribution/`。状态（2026-12-17）：**已完成**（T-EXP3-001）。

## 场景与覆盖

- clean 肿瘤知情场景：`tracking_mode="tumor_informed"`、`regime="clean"`、`wbc_depth=0`、`overdispersion_kappa=None`、CHIP prevalence=0、M3b Binomial（`kappa=None`）、M4b 由 `load_trained_m4_callers(kappa=None)` 加载。
- 主表：`tf_phase_diagram_ppm=[10,20,35,50,75,100,200,400,800]`、`K_grid=[1,5,16,32,64]`、`umi_modes=[sscs,duplex]`、main `input_ng=30.0`、`n_eval_per_grid=2000`、模型 `[M3a,M1b,M3b,M3c,M4b]`（主模型 M3a）=450 行；每个 TF×K×UMI 条件独立模拟一次，所有模型共享同批阳性样本。
- 校准/测试：每个 `(scope,K,input_ng,umi_mode,model)` 独立校准阴性队列（`n=10000`）拟合阈值、独立测试阴性队列（`n=5000`）核对 FPR，共 90 条记录（main 50 + input sensitivity 40）；`target_fpr=0.01`、验收带 `[0.0075,0.0125]`。
- 理论校验：TF=100 ppm、K=16、两 UMI 各独立 10,000 例（5 模型共享同 UMI 队列，共 10 行）；验收 `|empirical_zero_prob - theoretical_zero_prob| <= 0.008`。
- 输入敏感性：`input_ng_grid=[10,20,30,50]` 在 TF=100 ppm、K=16、两 UMI 下覆盖全部 5 模型=40 行，4 个 input 各自独立校准/测试与独立阳性队列（含 input=30 ng 独立于主网格样本/种子）。
- 种子：`project.seed=202604` + 固定生产偏移 8000–8499（校准 8000–8089、测试 8100–8189、主阳性 8200–8289、输入阳性 8300–8307、理论 8400–8401；共 280 个互异 seed，与 02–05 偏移不重叠），完整表见 `exp3_metadata.json`；生产后未换种/未回调阈值。

## 稳定产物

| 文件 | 内容 | 行数 | md5 | 字节 |
|---|---|---:|---|---:|
| `exp3_fn_attribution.csv` | 主表（严格附录 B.5 21 列）：双源归因计数/比例/份额、理论/经验零概率、`tf_star_flag`、`notes` | 450 | `598e6238ab0f644f03c54e65ea056470` | 72,148 |
| `exp3_tf_star.csv` | 50 组（5 K×2 UMI×5 模型）TF* 值/状态/区间/`n_points`/`n_valid_points`/`n_dropped`/note | 50 | `0cd9b4f72d8c9e1d1a9be3768c5eae39` | 4,068 |
| `exp3_input_sensitivity.csv` | 输入敏感性 4 input×2 UMI×5 模型=40 行（含 `threshold`） | 40 | `9363e9a4c024155799551329c78aac13` | 7,126 |
| `exp3_theory_validation.csv` | 独立 10k 理论校验 2 UMI×5 模型=10 行（empirical/theoretical/pre-filter/abs diff/tolerance/passed/check/seed） | 10 | `34f43e2df83640bfc5685a434a0aac91` | 1,844 |
| `exp3_calibration_fpr.csv` | 90 条独立校准/测试 FPR 记录（阈值/FPR/band/flags/seeds/耗时/notes） | 90 | `a178cfc3a412998909b626e70d1bbc6b` | 17,540 |
| `exp3_metadata.json` | 配置/环境/上游产物 md5、场景网格、种子全表、产物摘要、运行耗时、理论/TF*/输入/校准摘要与全部违规清单 | — | `aa391dacdc9c9c74ffa6e2cf2ad9f7c1` | 101,880 |
| `exp3_verification.json` | 独立核验 8/8 checks passed、`all_passed=true`、metadata/产物 md5/bytes/rows 与复算证据 | — | `131dbcd56111d909bd6491e3a7a05a36` | 23,455 |
| `exp3_fn_phase.png` | M3a 双源占比 TF 相图（2 UMI×5 K 分面，标 TF*/状态，日期+config md5 标识） | — | `ce75fad15d74f26d69d3cabf035192b4` | 326,994 |
| `exp3_fn_phase.pdf` | 同上 PDF | — | `4e3ccca5b3571afa3219084308011fc1` | 34,072 |
| `exp3_tf_star.png` | 全 5 模型 TF* vs K（SSCS/Duplex 两面板，log-log，标注 ok 计数与越界组） | — | `cbc170041e9461f04e7a56e4f144206e` | 286,492 |
| `exp3_tf_star.pdf` | 同上 PDF | — | `ed745da110916990e0f4ad92dbb44f77` | 27,814 |

无逐样本得分/大矩阵落盘；仅表、图、metadata、核验 JSON、README 与 `runs/`。

## run 记录

- `runs/20261217_192523-01.run_exp3/`（765 s，start 19:25:23 / end 19:38:08 +08:00，finished / exit 0；日志 `01.src/logs/20261217_192523-08.exp3_fn_attribution-01.run_exp3.log`；artifacts 10 项：5 CSV + 4 图 + metadata；compute 758.78 s：校准 272.43 s、主阳性 474.86 s、输入 5.44 s、TF* 0.007 s、理论 5.86 s；IO/图 4.34 s；context 0.038 s）。
- `runs/20261217_193830-02.verify_exp3/`（3 s，finished / exit 0；日志 `01.src/logs/20261217_193830-08.exp3_fn_attribution-02.verify_exp3.log`；artifacts 1 项：`exp3_verification.json`）。
- 两 run 的 `meta.txt` 均记录 `paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、`seed=202604`、`status=finished`、`exit_code=0`；manifest md5/bytes/rows 与磁盘一致；无失败 run。

## 关键结果摘要（实际）

- **主表完整性**：450 行覆盖 9 TF×5 K×2 UMI×5 模型，每行 `n_pos=2000`；全部行 `fn_phys+fn_algo == fn_total`、`fnr_phys+fnr_algo == fnr_total`、`share_phys+share_algo == 1`、`empirical=n_physical_zero/n_pos`、`sens_cond=tp_true/n_molecule_present` 成立，核验最大恒等式误差 2.22e-16（容差 1e-12）。46 行 `fn_total=0` 的 `share_phys/share_algo` 为空、`notes` 标注 `no_false_negatives_share_undefined`。
- **M3a 主窗口（TF=100 ppm，K=16）**：
  - SSCS：`n_physical_zero=141`、`fn_phys=140`、`fn_algo=1287`、`tp_true=572`、`lucky_fp=1`、`fnr_total=0.7135`（`fnr_phys=0.07`, `fnr_algo=0.6435`）、`sens_cond=0.307692`、`theoretical_zero_prob=0.0760733`、`empirical_zero_prob=0.0705`、`share_phys=0.098108`/`share_algo=0.901892`、`tf_star=27.547934 ppm`。
  - Duplex：`n_physical_zero=190`、`fn_phys=188`、`fn_algo=284`、`tp_true=1526`、`lucky_fp=2`、`fnr_total=0.236`（`fnr_phys=0.094`, `fnr_algo=0.142`）、`sens_cond=0.843094`、`theoretical_zero_prob=0.104361`、`empirical_zero_prob=0.095`、`share_phys=0.398305`/`share_algo=0.601695`、`tf_star=400.0 ppm`（精确命中 `share_phys=0.5`）。
- **TF*（50 组）**：`ok=38`、`crossing_out_of_range=12`、`insufficient_points=0`。M3a 的 `tf_star_ppm`（ppm；OOR=越界）：K=1 SSCS 656.124 / Duplex OOR（全区间 share_phys=1.0）；K=5 SSCS 101.850 / Duplex 311.811；K=16 SSCS 27.548 / Duplex 400.000（精确命中，`crossing_interval=[400,400]`，`n_valid=8`/`n_dropped=1`）；K=32 SSCS 13.731 / Duplex 23.206；K=64 SSCS OOR（share_phys<0.5 全区间）/ Duplex 10.067（`n_valid=6`/`n_dropped=3`）。12 个越界组为 `(K=1,duplex)` 的 M3a/M3b/M4b、`(K=64,sscs)` 全 5 模型、`(K=64,duplex)` 的 M1b/M3b/M3c/M4b；均未外推，主表 `tf_star_flag` 与 `exp3_tf_star.csv` 逐行一致（`ok`→`tf_star=<repr>`，越界→`crossing_out_of_range`）。全模型 50 组精确值见 CSV。
- **理论零概率 10k 校验**：SSCS `n=10000`、`n_physical_zero=729`、`empirical=0.072900`、`theoretical retained=0.07606150069056578`、pre-filter 同值、`abs_diff=0.003161500690565769 ≤0.008`、`passed=true`（seed 211004）；Duplex `n_physical_zero=1035`、`empirical=0.103500`、`theoretical=0.1049576448272067`、pre-filter 同值、`abs_diff=0.0014576448272067 ≤0.008`、`passed=true`（seed 211005）。`exp3_theory_validation.csv` 10 行全部 `passed=true`，`truth_vs_recomputed_max_abs_diff=0.0`。主表 2000 样本单行偏差 >0.008 共 110/450 行（max 0.022254、mean 0.004838、median 0.002453），属抽样波动，逐行清单在 metadata，主表未删改。
- **输入敏感性（40 行）**：4 input×2 UMI×5 模型全覆盖（TF=100 ppm,K=16），独立校准/测试/阳性队列；每行恒等式成立（最大误差 2.22e-16）、阈值与校准表一致。M3a 随 input 10→50 ng：物理零概率理论/经验 SSCS `0.4219→0.0138`/`0.4205→0.0150`、Duplex `0.4707→0.0236`/`0.4560→0.0275`；`fnr_total` SSCS `0.861→0.5585`、Duplex `0.6125→0.11`；`share_phys` SSCS `0.4820→0.0269`、Duplex `0.7355→0.25`。参考 4 模型结果见 CSV。
- **独立校准/测试 FPR 审计（90 条）**：协议全部合规（`cal_fpr<=0.01`、`cal_fp<=100`、`predict==score>threshold`、`threshold_recomputed_from_cal_scores=true`、`test_scores_used_for_threshold=false`、`threshold_source=calibration_null_only`）。**测试 FPR 在带内 53/90，越界 37/90（31 低于下界、6 高于上界）**：其中 24 条越界记录校准 FPR 本身低于下界（阈值离散并列/全零保守侧，M1b 12/M3c 7/M4b 4/M3b 1；22 条阈值=0），7 条校准在带内但测试低于下界（抽样），6 条测试高于上界（M3a 3 条、M4b 3 条，max 0.0142）。逐条违规（scope/K/input/UMI/model/test_fpr/test_fp/band/cal_seed/test_seed）见 `exp3_calibration_fpr.csv` `notes`、`exp3_metadata.json` 与 `exp3_verification.json`；未回调阈值/未换种，属明确已知问题。
- **核验**：`exp3_verification.json` 8/8 checks passed、`all_passed=true`（metadata/config/种子/产物、主表 21 列/450 行/恒等式、TF* 50 组复算与 flag、输入敏感性 40 行、10k 理论校验、校准协议审计、图文件、独立重放与新种子冒烟）；精确重放 main TF=100,K=16,SSCS 全 5 模型与主表 `max_abs_float_diff=0.0`，新验证种子 212605–212607 校准/规则/归因冒烟通过，重放 10k SSCS 理论队列一致。

## 图说明

- `exp3_fn_phase.png/pdf`：主模型 M3a 双源占比 TF 相图，2 UMI×5 K 分面，横轴 TF(ppm) log 网格 10–800，纵轴 FN 占比 0–1；实线 `Share_phys`、虚线 `Share_algo`、y=0.5 点线，分面标注 M3a `TF*=<ppm>`（竖虚线+星标）或 `TF*: crossing_out_of_range`；标题含 clean 场景/wbc_depth=0/input=30 ng/n=2000、日期 2026-12-17、pipeline md5 前缀与 workflow md5 前缀。
- `exp3_tf_star.png/pdf`：全 5 模型 TF* vs K，SSCS/Duplex 两面板（x=K log 刻度 1/5/16/32/64，y=TF* ppm log），每模型仅连接 `ok` 组并标注 ok 计数，文本框列出未落入扫描范围的组与状态；标题含场景/采样、生成日期与 config md5 前缀。

## 下游使用与注意

- 09 报告读取本节稳定路径的表/图/metadata；勿依赖 `runs/` 临时文件。`tf_star_flag` 解析：`ok` 行为 `tf_star=<repr(float)>`，越界为 `crossing_out_of_range`（本数据无 `insufficient_points`）；不得对越界组外推或手填 `tf_star_ppm`。`share_phys/share_algo` 空字符串表示 `fn_total=0` 未定义，不得当作 0。
- 必须如实披露测试 FPR 仅 53/90 在带内、37/90 越界（含 22 条阈值为 0 的离散/全零保守侧与 6 条上界抽样越界），不得写成全部达标；阈值/种子未回改。
- 结果仅适用于 clean tumor-informed/wbc_depth=0/CHIP=0/clean κ=None/M3b Binomial/M4b clean `kappa=None` 绑定、无 Gamma 深度扰动；其它场景需按 03/04/05 契约独立重校准与对应 κ。
- 原始产物与旧 run 保持只读；完整方法、种子、表 schema 与核验细节见 `01.src/script/08.exp3_fn_attribution/README.md` 与 `AUDIT.md`。
