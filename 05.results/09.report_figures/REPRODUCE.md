# 复现说明（REPRODUCE）

项目：`ctdna_toolbench`（NSCLC 术后 ctDNA-MRD 低丰度 SNV 判读基准）
日期：2026-12-17；流程：workflow v1 confirmed（md5 `44e5e1930de3419668e700f597146728`）；`pipeline.yaml` `plan_status: confirmed`（md5 `972b5590a4537c1166b98d1e0caacfca`）；`paths_hku-sbms-spgpu.yaml` md5 `4594b9f9b03b00a017d561d5a97e8623`；`priors.json` md5 `e3f7bd694df2d0b14adb172853525410`。
执行主机：`hku-sbms-spgpu`（单机 CPU，无 GPU，不跨主机）。

## 1. 前置条件

1. **项目根与路径配置**：项目根由 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 的 `project.root` 管理；本节示例命令均从项目根运行（`$PWD` 即项目根）。代码不写死绝对路径；`03.run_all.py` 从 `paths` 配置解析环境解释器 `02.envs/ctdna_mrd_bench/bin/python`。
2. **环境**：`02.envs/ctdna_mrd_bench` 已安装（D010/D015，2026-12-17）；Python `3.11.18`，关键包 `numpy 2.4.6`、`scipy 1.17.1`、`pandas 3.1.2`、`pyarrow 26.0.1`、`statsmodels 0.15.0`、`scikit-learn 1.9.1`、`xgboost 3.4.2`（CPU build）、`matplotlib 3.11.2`、`seaborn 0.13.2`、`PyYAML 6.0.5`、`tqdm 4.70.2`、`pytest 9.2.0`（185 个 conda 包）。精确版本以 `01.src/envlists/ctdna_mrd_bench.lock.yml` 为准（sha256 `ec474005...`），配方与安装/重装命令见 `01.src/envlists/README.md` 与 `env_inventory.md`；重装需网络审批并保持 `HOME`/缓存/临时目录重定向到 `99.temp/` 内后清理。
3. **原始数据缓存**：`04.RAWDATA/` 已包含 5 个 cBioPortal 公开 study（`nsclc_tracerx_2017`、`luad_tcga_pan_can_atlas_2018`、`lusc_tcga_pan_can_atlas_2018`、`cfdna_msk_2019`、`msk_ch_2020`）的压缩包与定向抽取文件，登记与 md5 见 `04.RAWDATA/00.manifest/README.md`（md5 `9530557bbb8c56056a078a99aec0874e`）；原始数据只读、不修改。若从干净状态且无缓存，阶段 00 需联网下载，须事先获得网络审批（D009；D014 仅授权了 00.rawdata 的 5 个公开 study 下载）并保留压缩包/更新 manifest。
4. **固定随机种子与版本锁定**：`project.seed = 202604`（`pipeline.yaml`，所有 run `meta.txt` 记录）。各阶段预注册偏移：00/01 无模拟种子；02 使用 202604 及偏移 0–2、9001–9003；03 偏移 3001–3003；04 偏移 4001–4021（最终 `test_null` 偏移 4011 = seed 206615；初始 206608 失败 run 保留）；05 验证偏移 5003–5014；06 偏移 6001–8999；07 偏移 7000–7xxx（95 项种子见 `exp2_metadata.json`）；08 偏移 8000–8499（280 项）；09 不新增模拟种子。不得用验证种子替换生产种子或重抽。
5. **配置/文档完整性**：不要修改 `pipeline.yaml`/`paths_hku-sbms-spgpu.yaml`/workflow v1/`CURRENT.md`/`DECISIONS.md`/`04.RAWDATA/`；参数或方法变更须新建 workflow 版本并记 `DECISIONS.md`。
6. **存储与时间**：项目当前约 2.5G（目标 <3.5GB、硬限 50GB；环境约 671M）；全量复现需约 29 分钟以上（见 §4，目标 ≤10 分钟未达），请按需预留时间并保留已有 run 不删/不覆盖。
7. **写入边界**：所有运行产物/日志/run 记录均写项目根内；设置 `PYTHONDONTWRITEBYTECODE=1` 避免 `__pycache__`；matplotlib 缓存指向 `99.temp/mpl_*` 并在阶段结束后清理；最终 `99.temp/` 仅保留 `README.md`。不写 `/tmp`、home 或项目外目录。

## 2. 运行环境变量与唯一入口

生产/核验 run 的唯一入口是 `01.src/script/lib/run_wrapper.sh`（创建 `05.results/<stage>/runs/YYYYMMDD_HHMMSS-<script>/` 六件套 + `manifest.tsv` + 日志 `01.src/logs/YYYYMMDD_HHMMSS-<stage>-<script>.log`）。推荐环境变量（从项目根）：

```bash
export PYTHONDONTWRITEBYTECODE=1
export MPLCONFIGDIR="$PWD/99.temp/mpl_report"   # 各阶段脚本会自动使用/清理项目内缓存；09 使用 mpl_report
export PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"
bash 01.src/script/lib/run_wrapper.sh <stage_dir> <script> [args...]
```

## 3. `run_all` 一键复现说明

驱动脚本：`01.src/script/09.report_figures/03.run_all.py`（不调用自身；按阶段顺序调用各阶段 wrapper；从 paths 配置解析环境 Python；`MPLCONFIGDIR` 指向 `99.temp/mpl_*`；`PYTHONDONTWRITEBYTECODE=1`；不改变日志/输出路径）。

```bash
# 1) 只打印完整命令计划，不创建/不写入任何文件（快速核验计划）
02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --dry-run

# 2) 正式串行运行全部 00–09（约 29 分钟以上；本轮未全量重跑，仅实测 dry-run）
02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py

# 3) 按阶段范围运行（例如只重跑 06–09）
02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --start 06 --end 09

# 4) 指定阶段列表 + 06/07/08 阶段并行（各阶段内 01→02 仍顺序执行；09 在所有 06–08 完成后运行）
02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --stages 06,07,08 --parallel
```

- `--dry-run` 实测：exit 0，输出 10 阶段 21 条 wrapper 命令（含 09 的 `01.generate_report_figures.py` 与 `02.verify_report.py`，不含 03 自调用），不写 `99.temp`；`--stages 06,07,08 --parallel --dry-run` 输出 6 条 PARALLEL 命令。
- `--parallel` 仅将 06/07/08 三个阶段并发启动（每个阶段内部脚本顺序执行），00–05 与 09 仍顺序；并行理论耗时见 §4，**未实测全量并行**。

## 4. 完整步骤与每阶段实测耗时

下列命令可逐条从项目根运行（`STAGE`/`SCRIPT` 按表替换；`run_all` 内部即按此顺序调用；每阶段先生产后核验）。`<ENV_PY>` = `02.envs/ctdna_mrd_bench/bin/python`。

| 阶段 | 命令顺序（`bash 01.src/script/lib/run_wrapper.sh <stage> <script>`） | 最终实测耗时（wrapper `duration_s`） | 说明/最终 run |
|---|---|---|---|
| 00.rawdata | `00.rawdata 01.fetch_rawdata.py` → `02.validate_rawdata.py` → `03.update_manifest.py` | **219 s**（181+38+0） | 5 study 下载/校验/manifest（下载需 D009/D014 审批；缓存已存在时可选跳过/重校验） |
| 01.priors | `01.priors 01.extract_priors.py` → `02.validate_priors.py` | **16 s**（14+2） | T-PRIORS-002 最终有效 2 run；历史 2 run 保留 |
| 02.simulator | `02.simulator 01.run_simulator_validation.py` → `02.verify_simulator.py` | **2 s**（1+1） | 13/13 验证 + 10/10 核验 |
| 03.callers | `03.callers 01.validate_callers.py` → `02.verify_callers.py` | **10 s**（8+2） | 12/12 验证 + 5/5 核验 |
| 04.features_ml | `04.features_ml 01.train_and_validate_features_ml.py` → `02.verify_features_ml.py` | **41 s**（37+4） | 6/6 验证 + 5/5 核验；历史失败 run 37 s 保留 |
| 05.evaluation | `05.evaluation 01.validate_evaluation.py` → `02.verify_evaluation.py` | **17 s**（15+2） | 9/9 验证 + 7/7 核验；历史失败 run（15+2 s）保留 |
| 06.exp1_benchmark | `06.exp1_benchmark 01.run_exp1.py` → `02.verify_exp1.py` | **579 s**（559+20） | Exp1A 42.41 s + Exp1B 509.23 s（脚本内部 556.17 s）；7/7 核验；初始 run（571+20 s）保留 |
| 07.exp2_chip_filter | `07.exp2_chip_filter 01.run_exp2.py` → `02.verify_exp2.py` | **82 s**（75+7） | 脚本内部 72.26 s；13/13 核验；2 个历史失败 verify run 保留 |
| 08.exp3_fn_attribution | `08.exp3_fn_attribution 01.run_exp3.py` → `02.verify_exp3.py` | **768 s**（765+3） | 脚本内部 763.15 s；8/8 核验；无失败 run |
| 09.report_figures | `09.report_figures 01.generate_report_figures.py` → `02.verify_report.py` | **24 s + <1 s**（生产 24 s；核验 wrapper `duration_s=0`，独立核验 14/14 checks passed） | 7 组 PNG/PDF + 报告初稿 + `figure_table_map.csv` + metadata；`report_verification.json`；最终核验 run 见阶段 `AUDIT.md` 与 `runs/` |

- 09 生产最终 run：`20261217_202259-01.generate_report_figures`（24 s，finished/exit 0，manifest 17 产物）；迭代/失败 run 保留于 `05.results/09.report_figures/runs/`。
- 09 核验命令：`PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" bash 01.src/script/lib/run_wrapper.sh 09.report_figures 02.verify_report.py`。

### 实测总耗时与 ≤10 分钟目标说明（诚实披露）

- **00–08 串行 wrapper 合计**：219+16+2+10+41+17+579+82+768 = **1,734 s（约 28.9 分钟）**；加上 09 生产 24 s 与核验 <1 s，全链路约 **1,758 s（约 29.3 分钟）**。
- 仅 06/07/08 串行：579+82+768 = **1,429 s（约 23.8 分钟）**；06/07/08 并行理论 max = max(559+20, 75+7, 765+3) = **768 s（12.8 分钟，按阶段串行内部；未实测并行全量）**。
- **workflow ≤10 分钟全链路目标未达成**：即使 06–08 并行，叠加 00–05 的 305 s（约 5.1 分钟）与 09，仍约 18 分钟以上；本轮未修改已批准配置或缩减网格。
- 可选达标路径（须新 workflow/DECISIONS 批准，本轮未改）：缩减 Exp1B 网格/模型（Exp1B 单独占 06 的 509.23 s；或只保留部分模型/网格）、减少参考模型（Exp3 主阳性 + 校准 765 s 的大头为 90 条独立校准/测试与 5 模型打分）、并行化独立阶段（06–08）并评估合并模拟/缓存优化。任何变更不得用测试集回调阈值或牺牲已有校验口径。
- 复现时如需重跑 09：`01.generate_report_figures.py` 会重写 7 组图/报告/map/metadata 并新增 09 run（不覆盖旧 run）；PDF 生成时间戳会使 PDF md5 变化，重跑后需同步更新 `figure_table_map.csv`/`final_audit` 与文档 md5 记录。

## 5. 输出产物清单

- 稳定表/中间结果：`05.results/06.exp1_benchmark/{exp1_lod95,exp1b_sensitivity,exp1_calibration_fpr}.csv`、`exp1_counts.json`、`exp1_metadata.json`、`exp1_verification.json`；`05.results/07.exp2_chip_filter/{exp2_chip_benefit,exp2_calibration_fpr}.csv`、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_verification.json`；`05.results/08.exp3_fn_attribution/{exp3_fn_attribution,exp3_tf_star,exp3_input_sensitivity,exp3_theory_validation,exp3_calibration_fpr}.csv`、`exp3_metadata.json`、`exp3_verification.json`；以及 01/04/05 的 `priors.json`、`model_metadata.json`、模型与验证 JSON。
- 09 稳定交付：`05.results/09.report_figures/` 下 7 组 PNG+PDF（`exp1_lod95`、`exp1b_sensitivity`、`exp2_chip_benefit`、`exp3_fn_phase`、`exp3_tf_star`、`feature_importance`、`calibration_fpr`）、`report_draft_zh.md`、`figure_table_map.csv`、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.json`、`final_audit.md`、`report_verification.json`；运行记录在 `runs/`，日志在 `01.src/logs/`；报告状态“初稿，待人类最终验收（G7）”。

## 6. 验收与故障排查

- **验收核查**：
  1. `PYTHONDONTWRITEBYTECODE=1 /opt/anaconda3/bin/python /data/users/wuguojia/data/source/ProjectEngineer/03.scripts/validate_project.py "$PWD"`（不得加跳过参数）应为 `86 passed, 0 failed, 0 warnings`、`Result: PASS`（当前实测 86/0/0；解释器 3.11.7）。
  2. 各阶段 run 目录六件套 + `manifest.tsv` 齐全：`meta.txt`/`status`/`exit_code`/`pid`/`manifest.tsv`/`notes.md`（另有 `artifacts.txt`）；`meta.txt` 记录 `paths_md5=4594b9f9...`、`pipeline_md5=972b5590...`、`workflow_md5=44e5e193...`、`seed=202604`、解释器与命令。
  3. 验证 JSON：04 `features_ml_validation/verification` 6/6 & 5/5；05 `evaluation_validation/verification` 9/9 & 7/7；06 `exp1_verification.json` 7/7；07 `exp2_verification.json` 13/13；08 `exp3_verification.json` 8/8；09 `report_verification.json` 14/14、`all_passed=true`。
  4. 存储/卫生：`du -sh .` 约 2.5G（<3.5G 目标，<50GB 硬限）；`du -sh 02.envs/ctdna_mrd_bench` 约 671M；`99.temp/` 仅 `README.md`；无 `__pycache__`/`.pyc`/`.part`；项目外零写入。
  5. 已知边界/越界必须保留：Exp1A complex M1b 0.0010/M3c 0.0008 低于带（14/16 在带内）；Exp2 S0 测试 FPR 0.0050 低于带（4/5 在带内）；Exp3 37/90 越界（31 低/6 高，max 0.0142，22 条阈值=0）；`boundary_gt_max` 的 800 ppm 为网格上限；报告不声称临床诊断效能。
- **故障排查**：
  - `run_wrapper.sh` 报 `interpreter not found`/`no such stage dir`：确认从项目根运行、已设置 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`、stage 名精确匹配 `paths` 映射（如 `06.exp1_benchmark`）。
  - 运行出现 `__pycache__` 或项目外写入：检查是否遗漏 `PYTHONDONTWRITEBYTECODE=1` 或 `MPLCONFIGDIR` 未指向 `99.temp/`；清理仅限项目内 `99.temp/mpl_*`（脚本 finally 自动清理）。
  - 阶段验证失败：查看 `01.src/logs/` 对应日志与 `05.results/<stage>/runs/<run_id>/notes.md`；不要删除失败 run，修正后重跑会生成新 run（旧 run 保留）。
  - 无网络/离线：00 已缓存 `04.RAWDATA/` 时无需联网；如需重新下载须先获 D009 审批。环境缺包：按 `01.src/envlists/README.md` 在项目内重装（需审批），不要写 home。
  - 09 校验失败：先运行 `02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --dry-run` 核对命令计划；直接运行 `02.verify_report.py`（经 wrapper）查看 `report_verification.json` 的失败检查项（报告数值、图魔数/阈值、map md5、上游完整性、final_audit、共享文档状态）；不要手工改 06–08 稳定表/metadata/verification 或旧 run 来“修复”校验。
  - 报告/图更新：须回溯 `05.results/06–08` 稳定表并重跑 09 生产/核验脚本更新 `figure_table_map.csv` 与文档 md5；使用模板/从头写入，禁止用代码精确字符串替换生成文档（G-DOC-15）。
