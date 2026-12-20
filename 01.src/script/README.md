# 01.src/script

源码目录：共享库 `lib/`（不编号）+ 十个编号阶段（两位数字，G-LAY-04/07）。阶段目录名与 `05.results/` 一一镜像（G-LAY-06）。

| 目录 | 任务 | 当前状态 |
|---|---|---|
| `lib/` | 公共库与 `run_wrapper.sh`（不产生 `05.results/lib/`） | 已完成：`__init__.py`、`run_wrapper.sh` + 11 个 `priors_*.py` + 18 个 `simulator*.py` + 15 个 `callers*.py` + 5 个 `features*.py` + 17 个 `ml*.py` + 26 个 `evaluation*.py` 共享模块（共 93 个 `.py`）；09 未新增 lib 文件，报告 helper 位于阶段目录；详见 `lib/README.md` |
| `00.rawdata/` | 5 个 cBioPortal 研究数据获取/校验/登记（强制阶段） | 已完成（2026-12-17）：3 脚本；3 个 finished run（约 219 s）；5 study 已下载校验并登记（压缩包保留） |
| `01.priors/` | 清洗 MAF/临床表，生成 `priors.json` | 已完成（2026-12-17，T-PRIORS-002 修正后）：2 阶段脚本 + 11 个 lib 辅助模块；当前有效 2 个 finished run + 历史 2 个 run 保留；`priors.json` md5 `e3f7bd69...`、`priors_validation.json` 14/14 通过 |
| `02.simulator/` | 四层计数级模拟器、两种 tracking 模式与数学校验 | **已完成（2026-12-17）**：2 个阶段脚本 + 18 个 lib 共享模块；2 个 finished run（2 s）；13/13 验证 + 10/10 独立核验通过；产物 `simulator_validation.json`（md5 `f118e7da...`）与 `simulator_verification.json`（md5 `f2e5189d...`） |
| `03.callers/` | `BaseMRDCaller`、8 个判读模型与独立校准 | **已完成（2026-12-17，T-CALL-001）**：2 个阶段脚本 + 15 个 lib `callers*.py` 模块；2 个 finished run（10 s）；`callers_validation.json` 12/12 通过（6 模型测试 FPR 6/6 在 `[0.0075,0.0125]`；M3c 单点 CHIP 用例 M3a=257.14/M3c=0）+ 独立 `callers_verification.json` 5/5 通过；M4a/M4b 通过 `MLCaller` 留给 04 接入 |
| `04.features_ml/` | B8 主特征、A12 敏感性、M4a/M4b 与防泄露检查 | **已完成（2026-12-17，T-FEAT-001）**：2 个阶段脚本 + 5 个 `lib/features*.py` + 17 个 `lib/ml*.py`；2 个最终 finished run（37 s/4 s；初始失败 run 保留）；`features_ml_validation.json` 6/6 通过（置换 max diff=0.0、测试 FPR M4a 0.0088/M4b 0.0092 在带内、AUC 0.996583/0.996727、训练 8.94 s）+ 独立 `features_ml_verification.json` 5/5 通过；模型/metadata 产物落盘 |
| `05.evaluation/` | Probit LoD95、Bootstrap CI、边界标记、FN 双源归因、TF* | **已完成（2026-12-17，T-EVAL-001）**：26 个 `lib/evaluation*.py` + 2 个阶段脚本；最终 2 个 finished run（15 s/2 s；各 1 个历史失败 run 保留）；`evaluation_validation.json` 9/9 通过（8 模型 clean 测试 FPR 8/8 在带内、Probit 合成 98.9955 ppm vs 理论 100、statsmodels 差 3.5e-11、500 次 bootstrap 可复现、FN 恒等式/理论差 0、TF* 场景与 16/16 非法输入）+ 独立 `evaluation_verification.json` 7/7 通过 |
| `06.exp1_benchmark/` | Exp1A/Exp1B 模型基准实验 | **已完成（2026-12-17，T-EXP1-001）**：2 脚本 + 17 helper（19 `.py`，4,706 行，全部 ≤400 行/函数 ≤80 行）；最终生产 run `20261217_195134-01.run_exp1`（559 s，Exp1A 42.41 s + Exp1B 509.23 s）与核验 run `20261217_200058-02.verify_exp1`（20 s，7/7）；Exp1A 16 行（11 ok/5 boundary_gt_max；14/16 测试 FPR 在带内，complex M1b 0.0010/M3c 0.0008 低于带）；Exp1B 320 行（158 ok/162 boundary_gt_max，完整 40 条件无缩减）；初始 2 个 run 保留 |
| `07.exp2_chip_filter/` | Exp2 五种 CHIP 过滤策略净收益 | **已完成（2026-12-17，T-EXP2-001）**：2 脚本 + 13 helper（15 `.py`，4,069 行）；生产 run `20261217_192205-01.run_exp2`（75 s）与核验 run `20261217_192449-02.verify_exp2`（7 s，13/13）；主表 40 行/校准 5 行；S3 WBC 3000x LoD95=241.973 ppm（ok），其余策略 boundary_gt_max（800 ppm）；S0 测试 FPR 0.0050 低于带（4/5 策略在带内）；2 个历史失败 verify run 保留 |
| `08.exp3_fn_attribution/` | Exp3 FN 双源归因与 TF* 相图 | **已完成（2026-12-17，T-EXP3-001）**：2 脚本 + 16 helper（18 `.py`，4,172 行）；生产 run `20261217_192523-01.run_exp3`（765 s）+ 核验 run `20261217_193830-02.verify_exp3`（3 s，8/8）；主表 450 行（恒等式最大误差 2.22e-16，46 行 share 为空已注）、TF* 50 组（38 ok/12 crossing_out_of_range）、10k 理论校验 10/10、input 40 行、校准 90 条（53 在带内/37 越界：31 低/6 高，如实记录） |
| `09.report_figures/` | 图表、中文报告初稿、复现说明与最终审计 | **已完成（2026-12-17，T-REPORT-001；报告与结果待人类最终验收 G7）**：3 脚本 + 15 helper（18 `.py`，3,686 行）；7 组 PNG/PDF 图、`report_draft_zh.md`（44,733 B）、`figure_table_map.csv`（27 行）、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.json`/`final_audit.md`、`report_verification.json`；生产 run `20261217_202259-01.generate_report_figures`（24 s，finished）；`03.run_all.py --dry-run` 通过；最终 validator 86/0/0 PASS |
| `99.archive/` | 归档旧脚本（只增不改，编号不复用） | 就绪（当前无脚本） |

## 规则

1. 分析阶段从 01 开始；00 只给 rawdata；依赖方向为 00 → 01 → 02 →（03、04）→ 05 → 06/07/08 → 09。
2. 代码与 `05.results/` 同名同号；`lib/` 是唯一不编号例外。
3. 每个 stage 有 `README.md`（目的/输入/输出/主机/完成标准/脚本/状态）与 `AUDIT.md`（脚本/run/输入输出核对/已知问题/修复记录/下游注意）。
4. 阶段目录名只用两位数字 + 点 + 小写蛇形；脚本建议 `NN.verb_noun.py`，字母后缀只用于脚本名。
5. 每个源码文件只解决一个独立问题；目标 400 行以内，硬上限 800 行；`main()` 只做编排，目标 80 行、硬上限 150 行。
6. 公开接口写 docstring；注释解释 Why；生产校验抛项目异常，不用裸 `assert`（G-COD-17..22）。
7. 路径从配置读取；唯一运行入口 `bash 01.src/script/lib/run_wrapper.sh <stage> <script> [args...]`；日志写 `01.src/logs/`；run 六件套由 wrapper 生成；生产运行使用 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`、`PYTHONDONTWRITEBYTECODE=1` 与项目内 `MPLCONFIGDIR`。
8. 新增/修改脚本时同步更新本目录 `AUDIT.md`、stage `AUDIT.md` 与相关 README。最终报告与结果待人类验收（G7）。
