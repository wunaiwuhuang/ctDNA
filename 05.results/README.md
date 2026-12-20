# 05.results

结果与运行证据目录：每个 stage 与 `01.src/script/` 同名同号镜像（G-LAY-06）；`lib/` 不产生结果目录。当前（2026-12-17）**00–09 全部完成**；09 交付图表、中文报告初稿、复现说明与最终审计，报告与结果待人类最终验收（G7）。

| 目录 | 内容/实际产物 | 当前状态 |
|---|---|---|
| `00.rawdata/` | rawdata 的 run 记录、校验结果与 manifest 登记（数据本体在 `04.RAWDATA/`） | 已完成：`rawdata_inventory.json`（md5 `18f1716ab8ce952e67beb28251e48f5d`）+ 3 个 finished run（约 219 s） |
| `01.priors/` | 先验提取产物 `priors.json`（schema 见 workflow 附录 B.1）、校验产物 `priors_validation.json` 与 run 记录 | 已完成（T-PRIORS-002 修正后）：`priors.json`（37,799 B，md5 `e3f7bd694df2d0b14adb172853525410`）+ `priors_validation.json`（md5 `0b8a7e76be9b5dbeba16d5d73672d565`，14/14 passed）+ 当前有效 2 个 finished run（历史 2 个 run 保留） |
| `02.simulator/` | 四层模拟器验证汇总、独立核验记录与 run | **已完成**：`simulator_validation.json`（39,427 B，md5 `f118e7da98deeff22cceef25b7d8427d`，13/13 passed）+ `simulator_verification.json`（11,603 B，md5 `f2e5189d988fb9324dfdd5214bcd20df`，10/10 passed）+ 2 个 finished run |
| `03.callers/` | 6 个统计判读模型独立校准/测试 FPR、边界/异常与 `MLCaller` 适配器验证、独立核验记录与 run | **已完成（T-CALL-001）**：`callers_validation.json`（19,749 B，md5 `2ef8ba823862c58c4396bd1824f88bfc`，12/12 passed；6 模型测试 FPR 6/6 在带内）+ `callers_verification.json`（12,219 B，md5 `687de27a5d03872f0913b6e98f4aa631`，5/5 passed）+ 2 个 finished run |
| `04.features_ml/` | B8/A12 特征、M4a/M4b 模型产物与置换不变性/OOD 检查 | **已完成（T-FEAT-001）**：`m4a_logreg.pkl`（737 B，md5 `2f28af5ec79905f9076c89932ddb93aa`）+ `m4b_xgb.json`（71,249 B，md5 `1b30ec57c4454eaca494de424d6efbe4`）+ `model_metadata.json`（9,062 B，md5 `c9acc2624f41bb9ee1f33b8967d314b8`）+ `features_ml_validation.json`（42,960 B，md5 `3e24d129f63733c16b1477dc4a11dac6`，6/6 passed）+ `features_ml_verification.json`（12,809 B，md5 `907362bc9ee5b29951091771342c89a8`，5/5 passed）+ 2 个最终 finished run（41 s；初始失败 run 保留，旧 seed 206608→最终 206615 未改模型/阈值） |
| `05.evaluation/` | 共享评估库校验、8 模型 FPR/Probit/Bootstrap/边界/FN/TF* 验证与 run | **已完成（T-EVAL-001）**：`evaluation_validation.json`（58,130 B，md5 `967da1b5fcc58a48908af70126c69a86`，9/9 passed）+ `evaluation_verification.json`（18,660 B，md5 `9ed6d1a88e09969ed3cc2d197059ba68`，7/7 passed）+ 2 个最终 finished run（17 s；各 1 个历史失败 run 保留） |
| `06.exp1_benchmark/` | Exp1A 主表、Exp1B 敏感性表、校准表、counts、metadata/verification、PNG/PDF 与 run | **已完成（T-EXP1-001）**：`exp1_lod95.csv`（16 行，md5 `5b38dade787b10b8d84af2fe4a584a62`）、`exp1b_sensitivity.csv`（320 行，md5 `9ab0fbb2a8dfba6f3dc609c3088b3312`）、`exp1_calibration_fpr.csv`（336 行，md5 `468a0d9443ba7995ad181d3395e36afa`）、`exp1_counts.json`、`exp1_metadata.json`、`exp1_verification.json`（7/7 passed；14/16 测试 FPR 在带内，complex M1b 0.0010/M3c 0.0008 低于带如实记录）、图；最终生产 559 s/核验 20 s；初始 2 run 保留 |
| `07.exp2_chip_filter/` | Exp2 主表 40 行、校准辅助表 5 行、LoD counts、metadata/verification、PNG/PDF 与 run | **已完成（T-EXP2-001）**：`exp2_chip_benefit.csv`（md5 `643b006119a852f278a3c7d472637800`）、`exp2_calibration_fpr.csv`（md5 `3bcbeedd3d258755b07d2e6ba921d988`）、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_verification.json`（13/13 passed）、图；S3 LoD95 241.973 ppm `ok`，其余策略 800 `boundary_gt_max`；S0 测试 FPR 0.0050 低于带（4/5 在带内）；生产 75 s/核验 7 s；2 个失败 verify run 保留 |
| `08.exp3_fn_attribution/` | 主表 450 行、TF* 50 行、theory 10 行、input 40 行、calibration 90 行、metadata/verification、图与 run | **已完成（T-EXP3-001）**：`exp3_fn_attribution.csv`（md5 `598e6238ab0f644f03c54e65ea056470`）、`exp3_tf_star.csv`（md5 `0cd9b4f72d8c9e1d1a9be3768c5eae39`）、`exp3_input_sensitivity.csv`（md5 `9363e9a4c024155799551329c78aac13`）、`exp3_theory_validation.csv`（md5 `34f43e2df83640bfc5685a434a0aac91`，10/10 passed）、`exp3_calibration_fpr.csv`（md5 `a178cfc3a412998909b626e70d1bbc6b`，53/90 在带内/37 越界）、`exp3_metadata.json`、`exp3_verification.json`（8/8 passed）、图；生产 765 s/核验 3 s |
| `09.report_figures/` | 出版级图 7 组（PNG/PDF）、中文报告初稿 `report_draft_zh.md`、`figure_table_map.csv`、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.json/md`、`report_verification.json` 与 run | **已完成（T-REPORT-001；报告待人类最终验收 G7）**：7 组图 + `report_draft_zh.md`（44,733 B，md5 `730d59ad531d2e5253aaa6f5af7dbfd6`）+ `figure_table_map.csv`（27 行）+ `REPRODUCE.md` + `final_audit.*` + `report_verification.json`；生产 run `20261217_202259-01.generate_report_figures`（24 s）；最终 validator 86/0/0 PASS |
| `99.archive/` | 归档旧结果（只增不改） | 就绪（当前无内容） |

## 规则

1. 与 `01.src/script/` 同名同号；不覆盖历史 run，每次生产 run 在 `<stage>/runs/YYYYMMDD_HHMMSS-<script>/` 下由 `run_wrapper.sh` 生成六件套记录。
2. 阶段稳定产物放 `<stage>/` 根（供下游读取）；run 目录只放当次执行证据，下游不直接依赖 `runs/` 内临时文件。
3. 派生数据只写 `05.results/`，不回写 `04.RAWDATA/`；大型中间缓存可放 `99.temp/`，但可复现结果必须落在本目录。
4. 结果表 schema 按 workflow 附录 B；任何边界状态、失败或缺失须显式记录，不伪造结果；FPR 越界、LoD `boundary_gt_max` 与历史失败 run 均保留留痕。
5. 存储受 D012 约束：全项目目标 <3.5 GB、硬限 50 GB；当前项目约 2.5G（环境 `02.envs/ctdna_mrd_bench` 约 671M），`99.temp/` 仅 `README.md`。
