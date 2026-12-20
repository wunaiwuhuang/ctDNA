# 00.topInfo

顶层信息区：路径、参数、当前流程、进度、决策与历史归档。

| 子目录/文件 | 用途 |
|---|---|
| `01.config/` | 唯一路径注册表 `paths_hku-sbms-spgpu.yaml`、方法参数 `pipeline.yaml` 与配置注册表 `README.md` |
| `02.activedoc/` | 活动文档：`CURRENT.md`（流程指针）、`2026-12-16_workflow_v1.md`（研究计划与路线 v1）、`PROGRESS.md`（只追加）、`DECISIONS.md`（只追加） |
| `99.history/` | 旧版 workflow、历史技术文档与审计（只增不改） |

## 原则

1. 配置是唯一参数源：数值默认值只在 `01.config/pipeline.yaml`，路径只在 `01.config/paths_<host>.yaml`。
2. 活动文档保持最新；`CURRENT.md` 只做指针；`PROGRESS.md`/`DECISIONS.md` 只追加不改历史条目。
3. 方法、参数默认值、实验、阶段或 schema 变化须新建 workflow 版本；原版归档；纯文字勘误在 `PROGRESS.md` 留痕。
4. 当前状态（2026-12-17）：计划 v1 已由人类 2026-12-17 全部批准（D015；D005–D011、D013 与 Q1–Q9 生效，workflow confirmed，`pipeline.yaml` `plan_status: confirmed`，方法参数数值未变，md5 `972b5590a4537c1166b98d1e0caacfca`）；**00–09 十阶段全部完成**：`00.rawdata` 已完成（5 study 下载/校验/登记，压缩包保留）；`01.priors` 已完成（T-PRIORS-002 修正后：`priors.json`/`priors_validation.json` 14/14 通过，当前有效 2 个 finished run + 历史 2 个 run 保留）；`02.simulator` 已完成（`simulator_validation.json` 13/13 通过、`simulator_verification.json` 10/10 通过）；`03.callers` 已完成（T-CALL-001：`callers_validation.json` 12/12、`callers_verification.json` 5/5，6 模型 clean 测试 FPR 6/6 在带内）；`04.features_ml` 已完成（T-FEAT-001：B8/A12 与 M4a/M4b 模型/metadata 落盘，验证 6/6 + 核验 5/5，初始失败 run 留痕）；`05.evaluation` 已完成（T-EVAL-001：26 模块评估库，验证 9/9 + 核验 7/7，8 模型 clean 测试 FPR 8/8 在带内）；`06.exp1_benchmark` 已完成（T-EXP1-001：Exp1A 16 行/Exp1B 320 行，7/7 核验，14/16 在带内 + 2 项 complex 低 FPR 如实记录）；`07.exp2_chip_filter` 已完成（T-EXP2-001：主表 40 行/校准 5 行，13/13 核验，S3 LoD95 241.97 ppm `ok`，S0 测试 FPR 0.0050 低于带）；`08.exp3_fn_attribution` 已完成（T-EXP3-001：主表 450 行/理论 10k 10/10/TF* 38 ok+12 越界/校准 53/90 在带内）；`09.report_figures` 已完成（T-REPORT-001：7 组图 + 中文报告初稿 + `figure_table_map.csv` + `REPRODUCE.md` + `final_audit.*` + `report_verification.json`，**报告与结果待人类最终验收 G7**）；环境已安装（2026-12-17，D010/D015：`02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M）；最终 `validate_project.py` 86 passed/0 failed/0 warnings PASS。
