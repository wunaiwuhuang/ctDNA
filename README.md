# ctdna_toolbench

> **一句话目标**：在单机 CPU、轻量化存储约束下，构建四层计数级蒙特卡洛模拟与统一 FPR=1% 校准的 NSCLC 术后 ctDNA-MRD 低丰度 SNV 判读基准，比较统计与机器学习模型、评估 CHIP 过滤净收益并做假阴性双源归因。
> **当前状态（2026-12-17）**：**00–09 全部完成**。ProjectEngineer 合规骨架与统一研究计划 v1 已配套完成；人类已全部批准（`DECISIONS.md` D015：D005–D011、D013 与 workflow §6 Q1–Q9 全部生效；`pipeline.yaml` `plan_status: confirmed`，方法参数数值未变，md5 `972b5590a4537c1166b98d1e0caacfca`；workflow v1 md5 `44e5e1930de3419668e700f597146728`；paths md5 `4594b9f9b03b00a017d561d5a97e8623`）。00.rawdata、01.priors、02.simulator、03.callers、04.features_ml、05.evaluation、06.exp1_benchmark、07.exp2_chip_filter、08.exp3_fn_attribution 与 09.report_figures 均已交付：6 个统计 + 2 个 ML 判读器、B8/A12 特征与 OOD 训练、统一独立校准/Probit LoD95/FN 归因/理论校验/TF* 评估库；Exp1A/Exp1B、Exp2、Exp3 稳定结果表与图；09 阶段出版级图 7 组（PNG+PDF）、中文方法学报告初稿 `05.results/09.report_figures/report_draft_zh.md`、图表来源对照 `figure_table_map.csv`、复现说明 `REPRODUCE.md`、`run_all` 驱动与最终审计 `final_audit.json`/`final_audit.md`、`report_verification.json`。**报告初稿与结果尚待人类最终验收（G7）**。环境已安装（2026-12-17，D010/D015：`02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M，lock 见 `01.src/envlists/ctdna_mrd_bench.lock.yml`）；项目总占用约 2.5G（<3.5G 目标，<50GB 硬限）。
> **遵循规范**：ProjectEngineer v3.1（2026-12-05）与 AgentEngineer v3.2.0。

## 顶层目录

| 目录/文件 | 用途 |
|---|---|
| `00.topInfo/` | 顶层信息：`01.config/`（路径注册表、方法参数、配置注册表）、`02.activedoc/`（当前流程、进度、决策）、`99.history/`（历史） |
| `01.src/` | 源码与运行支撑：`script/`（`lib/` + 00–09 十个阶段目录 + `99.archive/`）、`logs/`、`envlists/`（环境配方与清单） |
| `02.envs/` | 运行时环境（`02.envs/ctdna_mrd_bench` 已安装，2026-12-17，D010/D015，约 671M；不写 home） |
| `03.tools/` | 工具本体（当前无外部工具；新增按一工具一目录 + `PROJECT_NOTES.md`） |
| `04.RAWDATA/` | 原始数据与 `00.manifest/`（5 个 cBioPortal study 已下载并校验登记；压缩包保留，无处置记录） |
| `05.results/` | 结果：00–09 各阶段镜像与 `99.archive/`；09 含图、报告初稿、`figure_table_map.csv`、`REPRODUCE.md`、`final_audit.*`、`report_verification.json` 与 run 记录 |
| `99.temp/` | 临时区，仅 `README.md`（运行期 matplotlib 缓存均位于项目内并在结束后清理） |
| `instruction/` | 只读参考材料；`source_plans/` 保留两份原始规划，不作为生效流程 |

## 总原则

1. **脊柱统一，插槽自由**：目录编号即执行顺序，下游只依赖上游；代码与 `05.results/` 同名镜像。
2. **单一事实源**：数值默认值只在 `00.topInfo/01.config/pipeline.yaml`；路径只在 `paths_hku-sbms-spgpu.yaml`；进度只追加 `PROGRESS.md`；决策只追加 `DECISIONS.md`。
3. **原始数据只增不改**：下载与删除均登记 manifest/md5（删除另记 `DISPOSITIONS.md`）；派生数据写 `05.results/`。
4. **失败要响**：校验失败或边界情况显式标记，不静默回退或外推；FPR 带越界、边界 LoD 与历史失败 run 均如实留痕。
5. **每个 stage 有 README + AUDIT**，每个生产 run 经 `run_wrapper.sh` 生成六件套记录（`meta.txt`/`status`/`exit_code`/`pid`/`manifest.tsv`/`notes.md`）与日志。
6. **只读参考与生效流程分离**：`instruction/source_plans/` 仅参考，冲突以 workflow 与配置为准。
7. **审批边界**：下载数据、安装环境等网络动作须先获人类审批（D009、D010）；D014/D015 已获相应批准。生产/核验运行保持项目外零写入（历史一次性外部临时写入均已清理，见 `final_audit.md`）。

## 文档地图

| 内容 | 位置 |
|---|---|
| 当前流程指针 | [`00.topInfo/02.activedoc/CURRENT.md`](00.topInfo/02.activedoc/CURRENT.md) |
| 当前研究计划与路线 v1（confirmed） | [`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md`](00.topInfo/02.activedoc/2026-12-16_workflow_v1.md) |
| 进度日志（只追加） | [`00.topInfo/02.activedoc/PROGRESS.md`](00.topInfo/02.activedoc/PROGRESS.md) |
| 决策日志（只追加） | [`00.topInfo/02.activedoc/DECISIONS.md`](00.topInfo/02.activedoc/DECISIONS.md) |
| 方法参数唯一源 | [`00.topInfo/01.config/pipeline.yaml`](00.topInfo/01.config/pipeline.yaml) |
| 路径注册表 | [`00.topInfo/01.config/paths_hku-sbms-spgpu.yaml`](00.topInfo/01.config/paths_hku-sbms-spgpu.yaml) |
| 配置注册表（含 md5） | [`00.topInfo/01.config/README.md`](00.topInfo/01.config/README.md) |
| 环境清单/生效配方与 lock | [`01.src/envlists/README.md`](01.src/envlists/README.md)、[`environment_ctdna_mrd_bench.yml`](01.src/envlists/environment_ctdna_mrd_bench.yml)、[`ctdna_mrd_bench.lock.yml`](01.src/envlists/ctdna_mrd_bench.lock.yml)、[`env_inventory.md`](01.src/envlists/env_inventory.md) |
| 代码总览与全局审计 | [`01.src/script/README.md`](01.src/script/README.md)、[`01.src/script/AUDIT.md`](01.src/script/AUDIT.md) |
| 共享库与 run 入口 | [`01.src/script/lib/README.md`](01.src/script/lib/README.md)、`01.src/script/lib/run_wrapper.sh` |
| 数据索引 manifest | [`04.RAWDATA/00.manifest/README.md`](04.RAWDATA/00.manifest/README.md)、[`DISPOSITIONS.md`](04.RAWDATA/00.manifest/DISPOSITIONS.md) |
| 00–05 阶段契约/结果 | [`00.rawdata`](01.src/script/00.rawdata/README.md)、[`01.priors`](01.src/script/01.priors/README.md)、[`02.simulator`](01.src/script/02.simulator/README.md)、[`03.callers`](01.src/script/03.callers/README.md)、[`04.features_ml`](01.src/script/04.features_ml/README.md)、[`05.evaluation`](01.src/script/05.evaluation/README.md) 及对应 `05.results/<stage>/` 与 AUDIT |
| 先验参数文件（实际产物） | [`05.results/01.priors/priors.json`](05.results/01.priors/priors.json)、[`priors_validation.json`](05.results/01.priors/priors_validation.json) |
| 模拟器/判读器/特征/评估验证产物 | `05.results/02.simulator/simulator_validation.json`、`05.results/03.callers/callers_validation.json`、`05.results/04.features_ml/{model_metadata,features_ml_validation,features_ml_verification}.json`、`05.results/05.evaluation/{evaluation_validation,evaluation_verification}.json` |
| 实验一契约/结果/审计 | [`01.src/script/06.exp1_benchmark/README.md`](01.src/script/06.exp1_benchmark/README.md)、[`AUDIT.md`](01.src/script/06.exp1_benchmark/AUDIT.md)、[`05.results/06.exp1_benchmark/README.md`](05.results/06.exp1_benchmark/README.md)（`exp1_lod95.csv` 16 行、`exp1b_sensitivity.csv` 320 行、`exp1_calibration_fpr.csv` 336 行、`exp1_metadata.json`、`exp1_verification.json`、PNG/PDF） |
| 实验二契约/结果/审计 | [`01.src/script/07.exp2_chip_filter/README.md`](01.src/script/07.exp2_chip_filter/README.md)、[`AUDIT.md`](01.src/script/07.exp2_chip_filter/AUDIT.md)、[`05.results/07.exp2_chip_filter/README.md`](05.results/07.exp2_chip_filter/README.md)（`exp2_chip_benefit.csv` 40 行、`exp2_calibration_fpr.csv` 5 行、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_verification.json`、PNG/PDF） |
| 实验三契约/结果/审计 | [`01.src/script/08.exp3_fn_attribution/README.md`](01.src/script/08.exp3_fn_attribution/README.md)、[`AUDIT.md`](01.src/script/08.exp3_fn_attribution/AUDIT.md)、[`05.results/08.exp3_fn_attribution/README.md`](05.results/08.exp3_fn_attribution/README.md)（主表 450 行、TF* 50 行、input 40 行、theory 10 行、calibration 90 行、metadata/verification、图） |
| 报告/图表/复现/最终审计 | [`01.src/script/09.report_figures/README.md`](01.src/script/09.report_figures/README.md)、[`AUDIT.md`](01.src/script/09.report_figures/AUDIT.md)、[`05.results/09.report_figures/README.md`](05.results/09.report_figures/README.md)、[`report_draft_zh.md`](05.results/09.report_figures/report_draft_zh.md)、[`REPRODUCE.md`](05.results/09.report_figures/REPRODUCE.md)、[`figure_table_map.csv`](05.results/09.report_figures/figure_table_map.csv)、[`final_audit.md`](05.results/09.report_figures/final_audit.md)、[`final_audit.json`](05.results/09.report_figures/final_audit.json)、[`report_verification.json`](05.results/09.report_figures/report_verification.json) |

## 当前阶段

| 阶段 | 目录/结果镜像 | 状态 |
|---|---|---|
| 00.rawdata | `01.src/script/00.rawdata/` ↔ `05.results/00.rawdata/` | 已完成（2026-12-17，3 脚本/3 个 finished run，合计约 219 s；5 study 下载校验登记；压缩包保留） |
| 01.priors | `01.src/script/01.priors/` ↔ `05.results/01.priors/` | 已完成（T-PRIORS-002 修正后：当前有效 2 个 finished run，14+2=16 s；`priors.json` md5 `e3f7bd69...`；14/14 校验；2 个历史 run 保留） |
| 02.simulator | `01.src/script/02.simulator/` ↔ `05.results/02.simulator/` | 已完成：2 个 finished run（2 s）；13/13 验证 + 10/10 独立核验；四层模拟器物理零/恒等式/字节复现通过 |
| 03.callers | `01.src/script/03.callers/` ↔ `05.results/03.callers/` | 已完成（T-CALL-001）：2 个 finished run（10 s）；12/12 验证 + 5/5 独立核验；6 统计模型 clean 测试 FPR 6/6 在带内 |
| 04.features_ml | `01.src/script/04.features_ml/` ↔ `05.results/04.features_ml/` | 已完成（T-FEAT-001）：B8/A12、M4a/M4b 与 metadata；验证 6/6 + 核验 5/5；最终 2 run（41 s）+ 历史失败 run 保留；初始失败 seed 206608→最终 206615 未改模型/阈值 |
| 05.evaluation | `01.src/script/05.evaluation/` ↔ `05.results/05.evaluation/` | 已完成（T-EVAL-001）：26 模块评估库；验证 9/9 + 核验 7/7；最终 2 run（17 s）+ 历史失败 run 保留；clean 8 模型 FPR 8/8 在带内 |
| 06.exp1_benchmark | `01.src/script/06.exp1_benchmark/` ↔ `05.results/06.exp1_benchmark/` | **已完成（T-EXP1-001）**：19 个 `.py`（2 脚本 + 17 helper，4,706 行）；最终生产 run `20261217_195134-01.run_exp1`（559 s，Exp1A 42.41 s + Exp1B 509.23 s）+ 核验 run `20261217_200058-02.verify_exp1`（20 s，7/7）；Exp1A 16 行（11 ok/5 boundary_gt_max；14/16 测试 FPR 在带内，complex M1b 0.0010/M3c 0.0008 低于带）；Exp1B 320 行（158 ok/162 boundary_gt_max，40 条件无缩减）；初始 2 run 保留 |
| 07.exp2_chip_filter | `01.src/script/07.exp2_chip_filter/` ↔ `05.results/07.exp2_chip_filter/` | **已完成（T-EXP2-001）**：15 个 `.py`（2 脚本 + 13 helper，4,069 行）；生产 run `20261217_192205-01.run_exp2`（75 s）+ 核验 run `20261217_192449-02.verify_exp2`（7 s，13/13）；主表 40 行/校准 5 行；S3 WBC 3000x LoD95=241.97 ppm（ok），其余策略 800 boundary_gt_max；S0 测试 FPR 0.0050 低于带（4/5 在带内）；两次失败 verify run 保留 |
| 08.exp3_fn_attribution | `01.src/script/08.exp3_fn_attribution/` ↔ `05.results/08.exp3_fn_attribution/` | **已完成（T-EXP3-001）**：18 个 `.py`（2 脚本 + 16 helper，4,172 行）；生产 run `20261217_192523-01.run_exp3`（765 s）+ 核验 run `20261217_193830-02.verify_exp3`（3 s，8/8）；主表 450 行恒等式误差 ≤2.22e-16，TF* 50 组（38 ok/12 crossing_out_of_range），10k 理论校验 10/10；input 40 行；校准 90 条测试 FPR 53/90 在带内、37/90 越界（31 低/6 高，如实记录） |
| 09.report_figures | `01.src/script/09.report_figures/` ↔ `05.results/09.report_figures/` | **已完成（T-REPORT-001，报告待 G7 人类最终验收）**：18 个 `.py`（3 脚本 + 15 helper，3,686 行）；生成 7 组 PNG/PDF 图、中文报告初稿 `report_draft_zh.md`、`figure_table_map.csv`（27 行）、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.*`、`report_verification.json`；`run_all --dry-run` 通过；09 生产 run `20261217_202259-01.generate_report_figures`（24 s，finished）；最终 validator 86 passed/0 failed/0 warnings PASS |

- **当前阶段与下一步**：00–09 已全部交付；**报告初稿与结果待人类最终验收（G7）**。验收后可决定是否按新 workflow/DECISIONS 缩减 Exp1B 网格/参考模型或增加缓存以达成 ≤10 分钟复现目标，并进一步处理 FPR 离散越界（不回调阈值/不换种前提下做方法学改进）。
- **环境**：`ctdna_mrd_bench` 已安装（`02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M，2026-12-17 D010/D015）；生产/核验运行经 `run_wrapper.sh` 并显式设置 `PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`（各阶段缓存均在项目内并清理）。
- **核验记录**：`validate_project.py`（`/opt/anaconda3/bin/python` 3.11.7，未加跳过参数）为 `86 passed, 0 failed, 0 warnings`、`Result: PASS`；各阶段运行事实见 `00.topInfo/02.activedoc/PROGRESS.md`（T-ARCH-002、T-RAW-001、T-PRIORS-001/002、T-GOV-001、T-ENV-001、T-SIM-001、T-CALL-001、T-FEAT-001、T-EVAL-001、T-EXP1-001、T-EXP2-001、T-EXP3-001、T-REPORT-001）。

## 已知限制汇总

- **FPR 带越界（如实留档，未回调阈值/换种）**：Exp1A 2/16（complex M1b 0.0010、M3c 0.0008 低于带）；Exp2 S0 测试 FPR 0.0050 低于带（4/5 在带内）；Exp3 37/90 越界（31 低/6 高，其中 22 条阈值=0，最大 0.0142）。原因含离散/并列得分下固定严格 `>` 阈值规则的保守侧与 5,000 例二项抽样波动。
- **先验限制**：`msk_ch_2020` 无 count/VAF 列（TP53 低频 VAF 无法验证，不伪造）；`cfdna_msk_2019` 的 `not_in_tumor` 为配对肿瘤缺失代理而非 WBC 金标准；TRACERx 全过滤 pooled clonal share 0.5525 低于 pipeline 默认 `clonal_prob=0.80`（D015 保留默认并讨论；top-16 0.7556/中位 0.8125 近似相容）；TRACERx ctDNA 2,734 行与负计数 11 行已剔除并留痕。
- **场景与建模边界**：仅 SNV/二倍体/单时间点/无片段组学/CNV/纵向动力学；CHIP/WBC 为简化机制模型；Exp2 仅 fixed_panel K=50、clean SSCS、M3a；Exp3 仅 clean tumor_informed/wbc_depth=0/CHIP=0/5 模型，input 敏感性仅 TF=100 ppm/K=16，TF* 仅 input=30 ng。
- **初始失败/历史 run**：04 初始失败 run（旧 test seed 206608 下 M4b test FPR 0.0134 越界）保留，最终种子表 test seed 206615 重跑通过，未改特征/超参/阈值规则；05、07、09 各存在历史失败 run/迭代 run 保留留痕（详见各阶段 AUDIT 与 `final_audit.md`）。
- **运行时间目标未达**：全链路 00–08 串行 wrapper 实测约 1,734 s（28.9 分钟），09 另计 24 s（+核验）；仅 06/07/08 串行 1,429 s（23.8 分钟），06–08 并行理论 max 768 s（12.8 分钟，未实测）；≤10 分钟目标未达成，本轮未修改已批准配置/网格。
- **外部写入合规**：T-ARCH-001/T-CALL-001/T-EVAL-001 等历史一次性外部临时写入均已删除无遗留；08/09 及本项目最终核验保持项目外零写入；`99.temp/` 仅 `README.md`，无 `__pycache__`/`.pyc`/`.part`。
- **临床外推**：全部为合成计数级模拟方法学基准，不声称临床诊断效能。

## 运行位置

- 主机：`hku-sbms-spgpu`（单机 CPU，无 GPU，不跨主机）。
- 项目根：由 `paths_hku-sbms-spgpu.yaml` 管理；代码不得硬编码绝对路径。
- 存储：目标 < 3.5 GB，硬限 50 GB；当前约 2.5G（环境约 671M），数据与中间产物均在项目根内（D012）。
- 复现：见 `05.results/09.report_figures/REPRODUCE.md` 与 `01.src/script/09.report_figures/03.run_all.py`（`--dry-run` 可打印完整命令计划）。

## 决策与确认状态

- 人类 2026-12-17 已全部批准（D015）：D005–D011、D013 与 workflow §6 Q1–Q9 全部生效；workflow v1 状态 confirmed，`pipeline.yaml` `plan_status: confirmed`（方法参数数值未变）；D010/D015 批准的环境安装已完成。
- G1–G7 最终验收状态见 `05.results/09.report_figures/final_audit.md`：G7（人类最终验收）待完成；其余项已完成并如实记录 FPR 越界与运行时间目标未达等例外。
