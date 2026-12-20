# 07.exp2_chip_filter · AUDIT

- 流程版本：v1（2026-12-16 confirmed；D015 全部批准）
- 状态：**已完成（T-EXP2-001）**
- 最近审计：2026-12-17

## 脚本

| 脚本/helper | 行数 | 用途 | 最近 run | 状态 |
|---|---:|---|---|---|
| `01.run_exp2.py` | 179 | Exp2 五策略生产入口：表/图/metadata/artifact | `20261217_192205-01.run_exp2` | finished / exit 0（75 s） |
| `02.verify_exp2.py` | 280 | 独立核验 13 项检查，写 `exp2_verification.json` | `20261217_192449-02.verify_exp2` | finished / exit 0（7 s；13/13 passed） |
| `exp2_common.py` | 202 | 常量/错误/env/种子公式 | — | 通过 |
| `exp2_config.py` | 331 | 配置/Panel/M3a/场景/CHIP 权重/策略掩码 | — | 通过 |
| `exp2_cohorts.py` | 308 | 模拟封装/主导组/诊断/CSV/JSON/artifact | — | 通过 |
| `exp2_experiment.py` | 339 | 五策略校准/测试/无 CHIP 阈值、阳性、LoD、probit | — | 通过 |
| `exp2_report.py` | 272 | 主表 40 行/校准表 5 行/LoD payload | — | 通过 |
| `exp2_metadata.py` | 381 | metadata payload | — | 通过 |
| `exp2_plots.py` | 291 | 六面板 PNG/PDF 图 | — | 通过 |
| `exp2_verify_tables.py` | 294 | 主表 schema/计数/比例/delta/notes 检查 | — | 通过 |
| `exp2_verify_calibration.py` | 201 | 校准表/阈值证据/主表链接检查 | — | 通过 |
| `exp2_verify_design.py` | 220 | metadata 设计/配置/Panel/策略检查 | — | 通过 |
| `exp2_verify_cohorts.py` | 332 | 种子/队列/分组/诊断/产物 md5 检查 | — | 通过 |
| `exp2_verify_independent.py` | 302 | S1a 独立重放/cal-only/predict/WBC 冒烟 | — | 通过 |
| `exp2_verify_probit.py` | 137 | 20 组 `probit_lod95` 独立重跑与回链 | — | 通过 |

## 输入/输出核对

| 项 | 期望 | 实际 | 结论 |
|---|---|---|---|
| 配置 md5 | workflow `44e5e1930de3419668e700f597146728`、pipeline `972b5590a4537c1166b98d1e0caacfca`、paths `4594b9f9b03b00a017d561d5a97e8623` | 与 run `meta.txt`、`exp2_metadata.json` 完全一致；未修改配置 | 通过 |
| 上游只读 | 02/03/04/05 与 priors 不变 | `priors.json` `e3f7bd69...`、`evaluation_validation.json` `967da1b5...`、`evaluation_verification.json` `9ed6d1a8...`、`model_metadata.json` `c9acc262...` 均保持不变；共享库/受保护文件未改 | 通过 |
| 主模型/场景 | M3a；fixed_panel K=50；clean κ=None SSCS；30 ng | `pipeline.experiments.exp3.primary_model=M3a`；`exp2_metadata.json` 记录；无其他模型主表列 | 通过 |
| Panel/CHIP 设计 | 15/15/20；weights 4/2/1（60/110, 30/110, 20/110）；prevalence 0.45；max 2 clones；VAF [0.0008,0.08] | metadata 记录完整并经独立重算；训练/测试/校准实测 prevalence 0.4378–0.4660、clones≤2、VAF 在范围内、观测组份额接近设计 | 通过 |
| 策略定义 | 5 策略（黑名单/ WBC 300/3000）；keep=False 掩码 | metadata 五策略掩码、保留 loci 50/35/20/50/50、min_support 0/0/0/2/3；S1a 重放 keep 掩码验证 | 通过 |
| 主表 | B.4 精确 17 列；5×2×4=40 行；无 NaN/空值规则正确 | `exp2_chip_benefit.csv` 41 行（含表头），40 数据行完整；重算比例误差 0.0、delta 误差 0.0；`not_estimable` 无（全为 boundary_gt_max/ok；CSV 空值规则核验） | 通过 |
| 校准/冲击 | 独立 CHIP 校准 n=10000、测试 n=5000、无 CHIP 校准 n=10000；band 如实记录 | `exp2_calibration_fpr.csv` 5 行；阈值仅校准集证据；4/5 test FPR 在带内，S0 0.0050 低于带下界（如实记录，未换种/未回调）；未校准 FPR 0.0200–0.3898 | 通过（含已知越界记录） |
| LoD95 | 10–800 ppm×2000/点，500 bootstrap，派生 seed；20 策略×组 | `exp2_lod_counts.json` 完整保存；独立重跑 20 组结果最大数值差 0.0；S3 四组 ok（CI 非空），S0/S1a/S1b/S2 四组均 boundary_gt_max（CI 空，note 区分前置/外推） | 通过 |
| 产物 md5/bytes | 与磁盘一致 | metadata 5 项 artifact md5/bytes 与磁盘一致；verification JSON 记录 6 项（含 metadata 自身）md5/bytes 一致；wrapper manifest 一致 | 通过 |
| 图件 | PNG/PDF 存在非空、带日期/config md5 | `exp2_chip_benefit.png` 290,791 B（PNG 魔数通过）、`.pdf` 33,680 B（`%PDF-` 通过），标题含 2026-12-17 / pipeline+workflow md5 | 通过 |
| 独立核验 | CSV/比率/计数/种子/阈值/probit/图/产物 | `exp2_verification.json` 13/13 passed、`all_passed=true`；S1a 重放阈值/FPR 完全一致；cal-only 改 test obs 阈值不变；`predict==score>threshold` 通过 | 通过 |
| 代码质量 | ≤400 行、函数 ≤80 行、docstring、无 assert/分号/硬编码绝对路径 | 15 个源码文件 4,069 行；max 文件 381 行；函数均 ≤80 行；validator 0 failed / 0 warnings | 通过 |

## 输出产物（`05.results/07.exp2_chip_filter/`）

| 产物 | 行数 | md5 | bytes |
|---|---:|---|---:|
| `exp2_chip_benefit.csv` | 41（含表头；40 数据行） | `643b006119a852f278a3c7d472637800` | 35,364 |
| `exp2_metadata.json` | — | `a04ec8025e27dd3eaf5a167b7196a3b8` | 81,633 |
| `exp2_calibration_fpr.csv` | 6（含表头；5 数据行） | `3bcbeedd3d258755b07d2e6ba921d988` | 4,382 |
| `exp2_lod_counts.json` | — | `2a48e4912431d7ebee2f9d0e05f48343` | 59,271 |
| `exp2_chip_benefit.png` | — | `9060b8dd865acf641ffba66956293a01` | 290,791 |
| `exp2_chip_benefit.pdf` | — | `092e9936abb9486392d538d641c7175c` | 33,680 |
| `exp2_verification.json` | — | `a34c35ec31716dab4c6adde2cc47bc89` | 13,151 |

## run 记录与命令

- 生产：`PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter 01.run_exp2.py`
  - `20261217_192205-01.run_exp2`：finished / exit 0，wrapper 75 s，脚本内部 72.26 s；六件套 + artifacts/manifest 齐全；日志 `01.src/logs/20261217_192205-07.exp2_chip_filter-01.run_exp2.log`。
- 最终核验：同 env 运行 `02.verify_exp2.py`
  - `20261217_192449-02.verify_exp2`：finished / exit 0，7 s，13/13 checks passed，`exp2_verification.json` 写作并登记 artifacts；日志 `01.src/logs/20261217_192449-07.exp2_chip_filter-02.verify_exp2.log`。
- 历史失败 run（保留留痕，不删）：
  - `20261217_192406-02.verify_exp2`（1 s，failed/exit 1）：拆分 verification 模块时漏移 `check_independent_wbc_prevalence_smoke` 导致 ImportError；已补回该函数。
  - `20261217_192432-02.verify_exp2`（6 s，failed/exit 1，12/13 passed）：verifier 将 metadata 的 `paths_file` 与 config 键名直接对齐（config 实际键为 `paths_rel` 等）触发 KeyError；已在 `exp2_verify_design.py` 改为显式 `paths_file→paths_rel`、`pipeline_file→pipeline_rel`、`priors_file→priors_rel` 映射后重跑通过。
- 生产 run 一次成功（无失败生产 run）；`verify` 的 `exp2_verification.json` 在失败 run 中先写入失败状态、最终被最终 run 覆盖，历史失败证据保留在日志与运行目录。

## 结果摘要（详见 README 与 CSV）

- 阈值/校准：重校准阈值 S0 2305.38 / S1a 1632.69 / S1b 1449.46 / S2 136.96 / S3 7.87；无 CHIP 阈值 4.95–5.17；S0 test FPR 25/5000=0.0050（out of band，低，如实保留），S1a 0.0124、S1b 0.0078、S2 0.0088、S3 0.0094（均 in band）；校准 FPR 均 0.0100；未校准 FPR S0 0.3898、S1a 0.2232、S1b 0.1074、S2 0.1544、S3 0.0200。
- `all` 行 TF=0.2% 敏感性：S0 0.056、S1a 0.037、S1b 0.020、S2 1.000、S3 1.000；TF=0.4%：S0 0.276、S1a 0.298、S1b 0.029、S2 1.000、S3 1.000；Youden/特异性/FPR/delta 见 CSV。
- 重校准 LoD95：S3 四组 `ok`（all 241.973 ppm，CI [234.543,250.304]；myeloid 238.167、overlap 249.118、lung 238.400）；S0/S1a/S1b 为前置 `boundary_gt_max`（all 最高梯度率 2.45%/1.85%/1.25%），S2 为拟合外推裁剪 `boundary_gt_max`（note=`extrapolated_lod95_above_tf_max_clipped`），均截 800 ppm、CI 空。
- 独立核验：40 行计数/比例/delta 重算误差 0.0；95 个种子公式/互异/与上游不重叠；S1a 独立重放阈值 1632.6935121348506 与计数完全一致；20 组 probit 重跑最大数值差 0.0；WBC 冒烟（seed 214624，n=2000）prevalence 0.466、WBC3000x 剔除 1316 loci、keep 规则精确匹配；图/产物 md5/bytes 一致。

## 已知问题

- S0 的独立测试 FPR 25/5000=0.0050 低于验收带 `[0.0075,0.0125]`（非阈值回调，按规则保留原 seed/阈值如实记录）。
- S0/S1a/S1b/S2 的 LoD95 均处于 `boundary_gt_max`（前 3 者前置最大率 <95%，S2 为拟合后外推裁剪），CI 为空；不可当精确 LoD 解读，须附 status/note。
- 分组行阴性子集仅含 CHIP 阳性阴性样本（无 CHIP 阴性仅入 `all`），分组 FPR/特异性为条件量；策略级 band 判定以 `all` 行为准。
- 各策略独立 seed/队列，delta_sensitivity_vs_S0 含独立抽样噪声；CHIP 权重 4/2/1 为任务指定显式设计（非 pipeline 默认等组权重），已写入 metadata/README。
- 本阶段只清理 `99.temp/mpl_exp2`；审计时 `99.temp/` 还存在并行阶段创建的 `mpl_exp1`/`mpl_exp3` 目录（非本阶段文件，未触碰），由主 Agent 统一收尾清理。

## 修复记录

- 实现期间通过小型内存冒烟（非生产 run）修正 metadata 格式与报告组装。
- verification 模块拆分后缺少 WBC 冒烟函数导入、以及 metadata 路径键名映射错误，分别导致两次失败 verify run（保留）；修复后最终 verify 13/13 通过。
- 未修改任何共享库、wrapper、配置、README/DECISIONS/workflow/CURRENT/instruction/04.RAWDATA/05.results 共享文档或前序阶段文件。

## 下游注意

- `09.report_figures`/报告读取 `05.results/07.exp2_chip_filter/exp2_chip_benefit.csv`、`exp2_calibration_fpr.csv`、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_chip_benefit.png/pdf`；报告未校准 FPR 冲击与重校准 LoD95 代价须成对呈现，不可只展示敏感性净收益。
- 对边界 LoD95（boundary_gt_max）与 S0 测试 FPR 越界必须显式说明，不得改写为精确数值/在带内。
- 固定 Panel 为模拟抽象计数，不声称特定真实 Panel 的临床诊断性能；CHIP 权重/分组规则为显式设计假设，外推需谨慎。
- `/opt/anaconda3/bin/python` 运行 `validate_project.py` 结果 `Summary: 86 passed, 0 failed, 0 warnings`、`Result: PASS`（本阶段完成后复跑确认）。
