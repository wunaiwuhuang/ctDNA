# 02.activedoc · 活动文档

## 核心文件（名称固定，不得改名）

| 文件 | 作用 |
|---|---|
| `CURRENT.md` | 只做流程版本指针，指向当前生效 workflow |
| `2026-12-16_workflow_v1.md` | 当前研究计划与路线 v1（方法、参数引用、阶段、实验矩阵、验收、变更触发条件） |
| `PROGRESS.md` | 按日期只追加的执行事实、结论、阻塞；不写计划 |
| `DECISIONS.md` | `D001` 起只追加的决策日志（含待人类确认状态与理由/影响） |

## 扩展文件规则（G-DOC-06）

允许的扩展文档前缀：`MEETING_`、`HANDOVER_`、`CROSS_SERVER_`、`MAINT_`、`NOTE_`；不得与核心文件语义重叠。当前无扩展文档。

## 当前状态（2026-12-17）

- 流程版本 v1，状态 confirmed（人类 2026-12-17 全部批准 D005–D011、D013 与 Q1–Q9，D015；按 v1 持续执行；`pipeline.yaml` `plan_status: confirmed`，方法参数数值未变）。
- T-ARCH-002（骨架）之后，T-RAW-001 完成 `00.rawdata`（5 个 cBioPortal study 下载/校验/登记，压缩包保留，3 个 finished run）；T-PRIORS-001/002 完成 `01.priors`（11 个 lib 辅助模块 + 2 阶段脚本，当前有效 2 个 finished run + 历史 2 个 run 保留，`priors.json` md5 `e3f7bd694df2d0b14adb172853525410`，14/14 校验通过）；T-GOV-001 登记 D015 全部确认；T-ENV-001 完成环境安装（`02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M）；T-SIM-001 完成 `02.simulator`（13/13 验证 + 10/10 核验）；T-CALL-001 完成 `03.callers`（12/12 验证 + 5/5 核验）；T-FEAT-001 完成 `04.features_ml`（B8/A12、M4a/M4b、6/6 验证 + 5/5 核验；初始失败 run 保留，最终 test seed 206615 重跑通过）；T-EVAL-001 完成 `05.evaluation`（26 模块评估库，9/9 验证 + 7/7 核验；历史失败 run 保留）；T-EXP1-001 完成 `06.exp1_benchmark`（Exp1A 16 行/Exp1B 320 行，7/7 核验，14/16 测试 FPR 在带内、2 项 complex 低 FPR 如实记录；最终生产 559 s/核验 20 s）；T-EXP2-001 完成 `07.exp2_chip_filter`（主表 40 行/校准 5 行，13/13 核验，S3 LoD95 241.973 ppm `ok`，S0 测试 FPR 0.0050 低于带；生产 75 s/核验 7 s；两次历史失败 verify run 保留）；T-EXP3-001 完成 `08.exp3_fn_attribution`（主表 450 行、TF* 50 组 38 ok/12 crossing_out_of_range、10k 理论校验 10/10、input 40 行、校准 53/90 在带内；8/8 核验；生产 765 s/核验 3 s）；T-REPORT-001 完成 `09.report_figures`（7 组 PNG/PDF、中文报告初稿 `report_draft_zh.md`、`figure_table_map.csv`、`REPRODUCE.md`、`final_audit.json/md`、`report_verification.json`、`run_all --dry-run`；报告与结果**待人类最终验收 G7**）；最终 `validate_project.py` 86 passed/0 failed/0 warnings PASS。
- 变更规则：方法/参数/阶段/schema 变更须新建 `YYYY-MM-DD_workflow_vN+1.md` 并更新 `CURRENT.md`；旧版移入 `00.topInfo/99.history/`；纯文字勘误在 `PROGRESS.md` 留痕。
