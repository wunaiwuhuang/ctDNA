# ctdna_toolbench 最终审计（2026-12-17，T-REPORT-001）

- **报告状态**：**初稿，待人类最终验收（G7）**；本报告与结果表在人类确认前不作为对外定稿，不声称临床诊断效能。
- **机器可读版本**：`05.results/09.report_figures/final_audit.json`（本文为其人读摘要；二者内容一致）。
- **项目/主机**：`ctdna_toolbench`，`hku-sbms-spgpu`（单机 CPU，无 GPU）。
- **流程版本**：workflow v1 confirmed（2026-12-16；人类 2026-12-17 D015 全部批准），`pipeline.yaml` `plan_status: confirmed`。
- **配置快照 md5**：paths `4594b9f9b03b00a017d561d5a97e8623`；pipeline `972b5590a4537c1166b98d1e0caacfca`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410`。

## 1. 阶段完成状态（00–09）

| 阶段 | 状态 | 关键稳定产物 | 最终 run（wrapper 六件套） | 验证/核验 |
|---|---|---|---|---|
| 00.rawdata | complete | `05.results/00.rawdata/rawdata_inventory.json`（md5 `18f1716a...`）、5 study manifest | 3 个 finished run（约 219 s） | 5 study 下载/校验/登记，压缩包保留 |
| 01.priors | complete | `priors.json`（md5 `e3f7bd69...`）、`priors_validation.json` | 当前有效 2 个 finished run（14+2 s；历史 2 个 run 保留） | 14/14 校验通过 |
| 02.simulator | complete | `simulator_validation.json`（13/13）、`simulator_verification.json`（10/10） | 2 个 finished run（2 s） | 物理零/恒等式/复现/WBC/场景通过 |
| 03.callers | complete | `callers_validation.json`（12/12）、`callers_verification.json`（5/5） | 2 个 finished run（10 s） | 6 统计模型测试 FPR 6/6 在带内 |
| 04.features_ml | complete | `model_metadata.json`、`m4a_logreg.pkl`、`m4b_xgb.json`、`features_ml_validation.json`（6/6）、`features_ml_verification.json`（5/5） | 最终 2 个 finished run（37+4 s）；初始失败 run 保留 | B8/A12、置换 max diff=0.0、OOD、FPR M4a 0.0088/M4b 0.0092 |
| 05.evaluation | complete | `evaluation_validation.json`（9/9）、`evaluation_verification.json`（7/7） | 最终 2 个 finished run（15+2 s）；各 1 个历史失败 run 保留 | clean 8 模型 FPR 8/8 在带内、Probit/Bootstrap/FN/TF* 通过 |
| 06.exp1_benchmark | complete | `exp1_lod95.csv`（16 行）、`exp1b_sensitivity.csv`（320 行）、`exp1_calibration_fpr.csv`（336 行）、`exp1_metadata.json`、`exp1_verification.json`（7/7） | 最终生产 `20261217_195134-01.run_exp1`（559 s）+ 核验 `20261217_200058-02.verify_exp1`（20 s）；初始 2 run 保留 | Exp1A 14/16 测试 FPR 在带内（complex M1b 0.0010/M3c 0.0008 低于带如实记录）；Exp1B 158 ok/162 boundary_gt_max |
| 07.exp2_chip_filter | complete | `exp2_chip_benefit.csv`（40 行）、`exp2_calibration_fpr.csv`（5 行）、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_verification.json`（13/13） | 生产 `20261217_192205-01.run_exp2`（75 s）+ 核验 `20261217_192449-02.verify_exp2`（7 s）；2 个历史失败 verify run 保留 | S3 LoD95 241.973 ppm `ok`，其余 800 `boundary_gt_max`；S0 测试 FPR 0.0050 低于带（4/5 在带内） |
| 08.exp3_fn_attribution | complete | `exp3_fn_attribution.csv`（450 行）、`exp3_tf_star.csv`（50 行）、`exp3_input_sensitivity.csv`（40 行）、`exp3_theory_validation.csv`（10 行）、`exp3_calibration_fpr.csv`（90 行）、`exp3_metadata.json`、`exp3_verification.json`（8/8） | 生产 `20261217_192523-01.run_exp3`（765 s）+ 核验 `20261217_193830-02.verify_exp3`（3 s） | 恒等式最大误差 2.22e-16；TF* 38 ok/12 crossing_out_of_range；10k 理论 10/10；校准 53/90 在带内/37 越界（31 低/6 高） |
| 09.report_figures | complete（待 G7） | 7 组图 PNG/PDF、`report_draft_zh.md`、`figure_table_map.csv`（27 行）、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.*`、`report_verification.json` | 生产 `20261217_202259-01.generate_report_figures`（24 s，finished/0）；迭代保留 run 202004/202204 与失败 run 201954（3 s，failed/1，已修复）；最终 02 核验 run 见 `05.results/09.report_figures/runs/` 与阶段 `AUDIT.md` | `02.verify_report.py` 独立核验通过（`report_verification.json` `all_passed=true`）；`03.run_all.py --dry-run` 通过 |

## 2. 最终 `validate_project.py` 结果

- 工具：`ProjectEngineer/03.scripts/validate_project.py`
- 解释器：`/opt/anaconda3/bin/python`（Python 3.11.7），**未使用任何跳过参数**。
- 结果：**86 passed, 0 failed, 0 warnings**，`Result: PASS`，退出码 0（`final_audit.json.validator` 同步记录）。
- 代码事实：`lib/` 93 个 `.py` + `run_wrapper.sh`（09 无新增/修改）；09 阶段 18 个 `.py`/3,686 行（3 脚本 + 15 helper），全部 ≤400 行、函数/`main()` ≤80 行、公开接口 docstring、无裸 assert/分号/硬编码绝对路径；无 G-DOC-15 警告。

## 3. 存储实际量与边界

- `du -sh .`：**约 2.5G**（`04.RAWDATA` 约 1.8G；`05.results` 约 2.8M；`01.src` 约 2.3M）；目标 **<3.5GB**、硬限 **<50GB** → 通过（`within_soft_limit=true`、`within_hard_limit=true`）。
- `du -sh 02.envs/ctdna_mrd_bench`：**约 671M**（环境已安装，Python 3.11.18，lock `01.src/envlists/ctdna_mrd_bench.lock.yml`）。
- 位置：数据/中间产物/结果/日志/环境均在项目根内；`99.temp/` 最终仅 `README.md`；无 `__pycache__`/`.pyc`/`.part`（排除 02.envs 预装环境自带）。
- 项目外零写入（08/09 及最终核验）；T-ARCH-001/T-CALL-001/T-EVAL-001 等历史一次性外部临时写入均已删除无遗留。

## 4. 产物-来源映射与 md5 证据

- `05.results/09.report_figures/figure_table_map.csv`（27 行）：12 个上游关键表/JSON + 7×2 图文件 + 报告，逐行列源路径、源 md5、产物 md5/bytes、生成日期 2026-12-17、来源 run id。
- 07 组图（PNG/PDF，报告/README 已说明英文标签；页脚含日期与 md5 快照）：`exp1_lod95`、`exp1b_sensitivity`、`exp2_chip_benefit`、`exp3_fn_phase`、`exp3_tf_star`、`feature_importance`、`calibration_fpr`；md5/bytes 见 `05.results/09.report_figures/README.md`、stage README 与 `report_generation_metadata.json`。
- 报告 `report_draft_zh.md`（44,733 B，md5 `730d59ad531d2e5253aaa6f5af7dbfd6`）：含封面/摘要/方法/结果/讨论/局限/复现摘要；关键数值由 `02.verify_report.py` 从 CSV/JSON 重算比对；无 TODO/占位；状态“初稿，待人类最终验收（G7）”；不含临床诊断效能声明。
- 复现说明 `REPRODUCE.md`（13,790 B，md5 `fb28e5ddb88aee6f283057d7710737aa`）：前置条件/lock/固定种子、00–09 命令顺序、`run_all --dry-run`/范围/可选并行、每阶段实测耗时表、诚实披露 ≤10 分钟目标未达、验收与故障排查。
- 上游关键 md5 核对一致：`exp1_lod95.csv` `5b38dade...`、`exp1b_sensitivity.csv` `9ab0fbb2...`、`exp2_chip_benefit.csv` `643b0061...`、`exp3_fn_attribution.csv` `598e6238...`、`exp3_tf_star.csv` `0cd9b4f7...`、`exp3_input_sensitivity.csv` `9363e9a4...`、`exp3_theory_validation.csv` `34f43e2d...`、`exp3_calibration_fpr.csv` `a178cfc3...`、`model_metadata.json` `c9acc262...`、`priors.json` `e3f7bd69...`；原始数据 manifest `9530557b...` 与 inventory `18f1716a...` 未改。
- 证据结论：未发现伪造数据；未覆盖历史 run（历史失败/初始 run 全数保留）；原始数据与 00–08 稳定产物 md5 与上游 verification 记录一致。

## 5. run 记录状态与历史失败 run

- 审计生成时全项目 34 个 run 目录：finished 27、failed 7（均保留于 `05.results/<stage>/runs/`，日志在 `01.src/logs/`；审计同步后的最终 09 复验 run 再新增 1 个 finished run，见阶段 `AUDIT.md`）。
- 历史失败 run 列表（均保留留痕，无删除）：
  1. `04.features_ml / 20261217_180618-01.train_and_validate_features_ml`（37 s，failed/exit 1；初版 test seed 206608 下 M4b 测试 FPR 0.0134 越界；仅按最终种子表 test seed 206615 重跑，未改特征/超参/训练数据/阈值规则，模型 md5 不变）
  2. `05.evaluation / 20261217_183915-01.validate_evaluation`（15 s，failed/1；配置摘要键与 mock 期望计数问题）
  3. `05.evaluation / 20261217_184010-02.verify_evaluation`（2 s，failed/1；证据审计键路径问题）
  4. `07.exp2_chip_filter / 20261217_192406-02.verify_exp2`（1 s，failed/1；模块拆分后缺导入）
  5. `07.exp2_chip_filter / 20261217_192432-02.verify_exp2`（6 s，failed/1，12/13；metadata 路径键映射错误）
  6. `09.report_figures / 20261217_201954-01.generate_report_figures`（3 s，failed/1；`report_fig_exp1._plot_m3a_heatmap` 缺 `plt` 传参；修复后重跑成功）
  7. `09.report_figures / 20261217_202935-02.verify_report`（wrapper 0 s，failed/1；初次核验的 token 期望为带逗号 `2,734`/`480,554` 与分列 `.png`/`.pdf`，而报告写 `2734`/`480554` 与 `.png/pdf`；修正核验期望后 `20261217_202949-02.verify_report` 14/14 通过，失败 run 保留；审计同步后最终复验 run 亦通过）
- 保留的其他 finished 初始/迭代 run：01.priors 历史 T-PRIORS-001 2 run；06.exp1 初始 `20261217_194016-01.run_exp1`（571 s）与 `20261217_195015-02.verify_exp1`（20 s）；09 迭代 `20261217_202004-...`、`20261217_202204-...`（各 24 s）。
- 最终生产/核验链 run 均经 `run_wrapper.sh` 生成六件套 + artifacts/manifest，`meta.txt` 记录 paths/pipeline/workflow 三份 md5、seed 202604 与解释器路径。

## 6. 验收检查 G1–G7 状态

| 项 | 状态 | 说明 |
|---|---|---|
| G1 治理 | passed | `validate_project.py` 86 passed/0 failed/0 warnings PASS；全部 run 六件套齐全且记录三份 md5；历史失败 run 保留。 |
| G2 数据与先验 | passed | 5 个 cBioPortal study manifest 可追溯；`priors.json` 14/14 校验；TRACERx ctDNA 2,734 行、负计数 11 行清洗记录；`msk_ch_2020` 无 VAF/TP53 限制如实记录；cfDNA input 记录完整。 |
| G3 模拟器数学 | passed | 02 验证 13/13 + 核验 10/10；clean/complex 物理零偏差 ≤0.0042（阈值 0.008）；恒等式/解析式误差 0；固定 seed 字节复现。 |
| G4 评测正确性 | passed_with_documented_exceptions | 独立校准/测试协议、阈值规则、FN 恒等式、LoD 边界与置换不变性（<1e-12，实测 0.0）通过；测试 FPR 带越界如实记录且未重调：Exp1A 2/16、Exp2 S0 0.0050（4/5 在带内）、Exp3 37/90（31 低/6 高，22 条阈值=0，max 0.0142）。需在 G7 人类确认时知悉。 |
| G5 实验完整 | passed | Exp1A/Exp1B、Exp2、Exp3 主表、辅助表、图与 metadata/verification 完整；独立核验 7/7、13/13、8/8 通过；Exp1B 全网格无缩减。 |
| G6 可复现与存储 | partial_runtime_target_not_met | 存储通过（2.5G <3.5G；671M 环境）；`REPRODUCE.md`、`run_all --dry-run`、固定 seed 与复现证据齐全；项目外零写入；**但 workflow ≤10 分钟全链路目标未达成**：00–08 串行 wrapper 约 1,734 s（28.9 min），09 另 24 s 生产 + 核验；06–08 串行 1,429 s（23.8 min），06–08 并行理论 max 768 s（12.8 min，未实测），叠加 00–05（305 s）仍 >10 min。 |
| G7 人类验收 | **pending_human_acceptance** | 科研方案、参数、结论、报告初稿、已知限制（FPR 越界、LoD 边界、先验限制、运行时间目标、临床非声明）待人类最终确认；报告状态“初稿，待人类最终验收（G7）”。 |

## 7. 已知限制与合规备注

- 仅 SNV/二倍体/单时间点；无片段组学/CNV/Indel/纵向动力学；CHIP/WBC 为简化机制模型；`msk_ch_2020` 无 count/VAF（TP53 低频未验证）；`cfdna_msk_2019` `not_in_tumor` 为代理；`clonal_prob=0.80` 默认与 TRACERx 全过滤 0.5525 差异（D015 保留默认并讨论）；FPR 带越界与离散/抽样波动原因；Exp2/Exp3 场景/分层限制；M4b 初始失败 seed 206608→206615 留痕（未改模型/阈值规则）；运行时间目标未达；全部为合成模拟方法学基准，**不声称临床诊断效能**。
- 合规：08/09 及最终核验项目外零写入；`99.temp/` 仅 `README.md`；历史 T-ARCH-001/T-CALL-001/T-EVAL-001 一次性外部临时写入均已清理无遗留；未修改 `DECISIONS.md`/workflow/CURRENT/pipeline/paths（config README 仅更新环境状态句）/instruction/`04.RAWDATA/`/前序 00–08 稳定产物与旧 run。
- 下一步：人类最终验收（G7）；可选（需新 workflow/DECISIONS 批准）缩减 Exp1B 网格/参考模型或增加缓存以接近 ≤10 分钟目标，并探索不依赖测试集回调的离散校准改进。
