# 01.src

项目源码与运行支撑（`01.src/` 下只含 `script/`、`logs/`、`envlists/`，G-LAY-02）。

| 子目录 | 用途 |
|---|---|
| `script/` | 源码：`lib/` 共享模块（不编号）+ 00–09 十个阶段目录 + `99.archive/`；每个阶段有 README/AUDIT，与 `05.results/` 同名镜像 |
| `logs/` | 生产 run 日志：`YYYYMMDD_HHMMSS-<stage>-<script>.log`（stdout+stderr 合并捕获） |
| `envlists/` | 环境与版本清单：`environment_ctdna_mrd_bench.yml`（生效配方）、`ctdna_mrd_bench.lock.yml`（精确 lock）、`env_inventory.md`、`README.md`；环境已安装（2026-12-17，D010/D015） |

## 原则

1. 代码只从这里运行；生产 run 唯一入口为 `bash 01.src/script/lib/run_wrapper.sh <stage> <script> [args...]`。
2. 每个源码文件只解决一个独立问题；日志必须落盘；环境清单必须可复现。
3. 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，代码不写死绝对路径；方法参数只从 `pipeline.yaml` 读取。
4. 当前状态（2026-12-17）：**00–09 十阶段全部完成**。`00.rawdata`（3 脚本/3 个 finished run，5 study 下载校验登记）；`01.priors`（T-PRIORS-002 修正后，`priors.json`/`priors_validation.json` 14/14 通过）；`02.simulator`（18 个 `lib/simulator*.py` + 2 脚本，13/13 验证 + 10/10 核验）；`03.callers`（15 个 `lib/callers*.py` + 2 脚本，12/12 验证 + 5/5 核验）；`04.features_ml`（5 个 `lib/features*.py` + 17 个 `lib/ml*.py` + 2 脚本，6/6 验证 + 5/5 核验，初始失败 run 保留）；`05.evaluation`（26 个 `lib/evaluation*.py` + 2 脚本，9/9 验证 + 7/7 核验）；`06.exp1_benchmark`（2 脚本 + 17 helper，19 `.py`/4,706 行；Exp1A 16 行/Exp1B 320 行，7/7 核验，最终生产 559 s/核验 20 s）；`07.exp2_chip_filter`（2 脚本 + 13 helper，15 `.py`/4,069 行；主表 40 行/校准 5 行，13/13 核验，75 s/7 s）；`08.exp3_fn_attribution`（2 脚本 + 16 helper，18 `.py`/4,172 行；主表 450 行/TF* 50 组/理论 10k 10/10/校准 53/90 在带内，8/8 核验，765 s/3 s）；`09.report_figures`（3 脚本 + 15 helper，18 `.py`/3,686 行；7 组图 + 中文报告初稿 + `figure_table_map.csv` + `REPRODUCE.md` + `final_audit.*` + `report_verification.json`，报告与结果待人类最终验收 G7）。环境已安装（2026-12-17，D010/D015：`02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M）；D015 已全部确认方法与参数。
