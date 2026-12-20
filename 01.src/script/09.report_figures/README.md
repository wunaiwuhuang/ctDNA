# 09.report_figures

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §4、§7、§8、附录 B.6
最近更新：2026-12-17（T-REPORT-001，**已完成；报告与结果待人类最终验收 G7**）

## 目的

汇总 06–08 实验结果，生成出版级图表、中文方法学报告初稿与 `run_all` 一键复现说明，完成最终合规/存储/可复现审计并向人类交付。本阶段只读 00–08 稳定产物，不修改前序脚本/表/图/模型/旧 run 或共享 `lib/`。

## 输入（只读稳定产物）

- `05.results/01.priors/priors.json`（md5 `e3f7bd694df2d0b14adb172853525410`）
- `05.results/04.features_ml/model_metadata.json`（md5 `c9acc2624f41bb9ee1f33b8967d314b8`）
- `05.results/06.exp1_benchmark/`：`exp1_lod95.csv`（16 行）、`exp1b_sensitivity.csv`（320 行）、`exp1_calibration_fpr.csv`（336 行）、`exp1_metadata.json`、`exp1_verification.json`
- `05.results/07.exp2_chip_filter/`：`exp2_chip_benefit.csv`（40 行）、`exp2_calibration_fpr.csv`（5 行）、`exp2_lod_counts.json`、`exp2_metadata.json`、`exp2_verification.json`
- `05.results/08.exp3_fn_attribution/`：`exp3_fn_attribution.csv`（450 行）、`exp3_tf_star.csv`（50 行）、`exp3_input_sensitivity.csv`（40 行）、`exp3_theory_validation.csv`（10 行）、`exp3_calibration_fpr.csv`（90 行）、`exp3_metadata.json`、`exp3_verification.json`
- 配置：`00.topInfo/01.config/pipeline.yaml`（md5 `972b5590a4537c1166b98d1e0caacfca`）、`paths_hku-sbms-spgpu.yaml`（md5 `4594b9f9b03b00a017d561d5a97e8623`）、workflow v1（md5 `44e5e1930de3419668e700f597146728`）、`04.RAWDATA/00.manifest/README.md`。

## 输出（`05.results/09.report_figures/`）

### 出版级图（PNG+PDF，英文标签避免缺字形；页脚含生成日期 2026-12-17 与 workflow/pipeline/paths/priors md5 快照）

| 图件 | 源数据 | 说明 |
|---|---|---|
| `exp1_lod95.png/pdf` | `exp1_lod95.csv`, `exp1_calibration_fpr.csv` | Exp1A 8 模型 clean vs complex LoD95（log 轴、CI 误差棒、`boundary_gt_max` 空心三角 800*、测试 FPR 带外 X 与 #；标注 14/16 in-band、complex M1b 0.0010/M3c 0.0008 低于带） |
| `exp1b_sensitivity.png/pdf` | `exp1b_sensitivity.csv`, `exp1_calibration_fpr.csv` | Exp1B 六面板：SSCS/Duplex `ok` 模型数 x/8 热图（覆盖 40 条件）、M3a LoD95 热图（800* 标边界）、按 K ok 计数、K=16/30ng 全 8 模型；标题标注 158 ok/162 boundary_gt_max，脚注说明完整 320 行在 CSV |
| `exp2_chip_benefit.png/pdf` | `exp2_chip_benefit.csv`, `exp2_calibration_fpr.csv`, `exp2_lod_counts.json` | Exp2 六面板：`all` 敏感性、特异性/测试 FPR 带（S0 0.0050 低于带，4/5 在带内）、Youden、未校准 vs 重校准 FPR、重校准 LoD95 状态（S3 四组 ok 约 238–249 ppm，其余 800* `boundary_gt_max`）、CHIP 阈值抬升 |
| `exp3_fn_phase.png/pdf` | `exp3_fn_attribution.csv`, `exp3_tf_star.csv` | Exp3 M3a 双源占比相图（2 UMI×5 K=10 面板，share_phys 实线/share_algo 虚线，TF* 竖虚线+星标或 `crossing_out_of_range`；未定义 share 不当作 0） |
| `exp3_tf_star.png/pdf` | `exp3_tf_star.csv` | 全 5 模型 TF* vs K（SSCS/Duplex 两面板，仅连接 ok 值并列出 OOR）+ 完整 50 组 5×5 状态矩阵（数值或红色 OOR，38 ok/12 crossing_out_of_range） |
| `feature_importance.png/pdf` | `04.features_ml/model_metadata.json` | M4b gain/weight（B8 顺序，`frac_loci_positive` 615.33 最高）与 M4a 系数对照；注明 OOD 轻训练设计（mild κ=10、CHIP 4.375%、无 WBC、n=20,000）与 A12 仅敏感性未入模型 |
| `calibration_fpr.png/pdf` | `exp1_calibration_fpr.csv`, `exp2_calibration_fpr.csv`, `exp3_calibration_fpr.csv` | 四面板：Exp1A 16 点（14/16 在带内，2 低）、Exp2 5 策略（4/5 在带内，S0 0.0050 低于带）、Exp3 90 条（53/90 在带内、31 低/6 高、max 0.0142）、Exp3 按模型带内/越界分解；越界点显式标出 |

### 报告、映射、复现与审计

| 产物 | 内容 |
|---|---|
| `report_draft_zh.md` | 中文方法学报告初稿（封面/元信息、摘要、方法 2.1–2.5、结果 3.1–3.8、讨论 Q1–Q3、差异 D011、局限与展望、复现摘要；状态“初稿，待人类最终验收（G7）”；不含临床诊断效能声明） |
| `figure_table_map.csv` | 27 行机器可核验映射：12 上游表/JSON + 7×2 图 + 报告 -> 源结果路径、源/产物 md5、bytes、生成日期 2026-12-17、对应阶段 run id |
| `report_generation_metadata.json` | 配置快照、环境版本、上游源 md5、生成产物 md5/bytes、图题说明、producer run id |
| `REPRODUCE.md` | 前置条件、环境/lock、固定 seeds、00–09 完整命令顺序、`run_all` 用法与 `--dry-run`/可选并行、每阶段实测耗时表、诚实运行时间目标未达说明、故障排查与验收 |
| `final_audit.json` / `final_audit.md` | 00–09 阶段完成状态、validator 结果（86/0/0 PASS）、存储（约 2.5G/671M）、产物-来源映射、run 记录与历史失败 run、配置 md5、G1–G7（G7 待人类验收）、已知限制与外部写入清理合规备注 |
| `report_verification.json` | `02.verify_report.py` 独立核验结果与图谱 md5/bytes/summary（all_passed 与检查项） |

### 产物 md5/bytes（2026-12-17 最终生成 run `20261217_202259-01.generate_report_figures`，见 `runs/` manifest）

- `exp1_lod95.png` `3345821168155c8f7a58785163acee0a`（150,532 B）；`exp1_lod95.pdf` `c643e69d1e61398d2caeb5fd6f40d001`（30,966 B）
- `exp1b_sensitivity.png` `311316fd8090ce988feb37bab407acb8`（424,561 B）；`exp1b_sensitivity.pdf` `23465e871d1084dd002947d8bb6fad75`（42,721 B）
- `exp2_chip_benefit.png` `3f7ed41e5f94381cd972e48134a20cfd`（417,706 B）；`exp2_chip_benefit.pdf` `8a4ff0adda6d8669b203f92cc0ed87d5`（38,894 B）
- `exp3_fn_phase.png` `14863fd85bfceecaa8ce9365da09d73d`（371,776 B）；`exp3_fn_phase.pdf` `beefc9fd22693307d13297876b06e2dd`（41,125 B）
- `exp3_tf_star.png` `ea375bbc50a9632045311b9272e9ec94`（414,260 B）；`exp3_tf_star.pdf` `bff30360ef2fb35ad2ff5e8d357c9d57`（36,475 B）
- `feature_importance.png` `4549bac47945c2a95f20d43a8cb9a857`（172,696 B）；`feature_importance.pdf` `83700311a16bdf9f386236e7b4d3f9f4`（29,034 B）
- `calibration_fpr.png` `89ae9fe86de6bbfc0aa04ae72aa20770`（302,988 B）；`calibration_fpr.pdf` `2f258703c26623e2de27fc392b503ddf`（45,693 B）
- `report_draft_zh.md` `730d59ad531d2e5253aaa6f5af7dbfd6`（44,733 B）；`figure_table_map.csv` `baeab7b241c5d6268ceebc5d0b1462f6`（10,772 B，27 行）；`report_generation_metadata.json` `5f2f97d584659b7657bce615c3f53936`（7,289 B）

## 脚本（`01.src/script/09.report_figures/`，全部 ≤400 行/函数 ≤80 行）

| 脚本 | 行数 | 作用 |
|---|---:|---|
| `01.generate_report_figures.py` | 111 | 生产入口：加载并校验上游稳定表/配置快照，Agg 生成 7 组图、报告初稿、`figure_table_map.csv` 与 `report_generation_metadata.json`，清理 `99.temp/mpl_report`，登记 artifacts |
| `02.verify_report.py` | 138 | 独立核验入口：报告存在/章节/状态/重算关键数值/无占位、7 图 PNG/PDF 魔数与尺寸阈值、生成 metadata、`figure_table_map` 源/产物 md5、上游 06–08 表行数与验证 md5 未改、`03.run_all.py --dry-run` 输出与不写 99.temp、final_audit 字段、共享文档最终状态；写 `report_verification.json`，失败非零退出 |
| `03.run_all.py` | 216 | 00–09 一键复现驱动：`--dry-run` 打印完整 21 条 wrapper 命令计划且不写盘；`--start/--end/--stages` 范围；`--parallel` 时 06/07/08 阶段并行但各阶段内脚本保持顺序；设 `PYTHONDONTWRITEBYTECODE=1`、项目内 `MPLCONFIGDIR`、`PYTHON` 指向环境 Python；不调用自身 |
| `report_common.py` | 308 | 路径/配置读取、md5/bytes、严格 JSON/CSV/文本写、artifacts 登记、matplotlib Agg 样式/页脚、图保存、格式化与 MD 表 helper、`ReportError` |
| `report_data.py` | 282 | 只读加载 22 个上游稳定 CSV/JSON、行数/配置 md5/上游验证检查、常用查询与 Exp1B/Exp2/Exp3 统计 helper |
| `report_draft.py` | 110 | 组装中文报告并写 `report_generation_metadata.json` |
| `report_map.py` | 116 | 生成 `figure_table_map.csv`（上游表/JSON + 图 + 报告，源/产物 md5 与 run id） |
| `report_fig_exp1.py` | 301 | Exp1A LoD95 图与 Exp1B 六面板敏感性图 |
| `report_fig_exp2.py` | 261 | Exp2 六面板策略对比图 |
| `report_fig_exp3.py` | 220 | Exp3 M3a 相图与 50 组 TF* 图/状态矩阵 |
| `report_fig_meta.py` | 263 | feature_importance 与 calibration_fpr 图 |
| `report_text_front.py` | 119 | 报告封面/元信息与摘要 |
| `report_text_methods.py` | 155 | 报告方法 2.1–2.5（先验/模拟器/模型/评估/实验） |
| `report_text_results_exp12.py` | 238 | 报告结果 3.1–3.4（上游核验/Exp1A/Exp1B/Exp2） |
| `report_text_results_exp3.py` | 258 | 报告结果 3.5–3.8（Exp3/TF*/理论/输入/校准/图表/特征重要性） |
| `report_text_discussion.py` | 114 | 报告讨论/局限与展望/复现摘要 |
| `report_verify_checks.py` | 267 | 报告/图/map/metadata/上游完整性检查 |
| `report_verify_audit.py` | 209 | run_all dry-run/final_audit/共享文档状态检查 |

合计 18 个 `.py`、3,686 行（2026-12-17 实测；最大 308 行 `report_common.py`）；公开函数/类有 docstring；无裸 assert/分号/硬编码绝对路径；未新增/修改 `lib/*`。阶段 helper 全部放在本目录，未进入共享库。

## 运行方式（经 wrapper，环境 Python 3.11.18）

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 09.report_figures 01.generate_report_figures.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 09.report_figures 02.verify_report.py
```

`run_all` 试运行（不写文件）：`02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --dry-run`；完整复现说明见 `05.results/09.report_figures/REPRODUCE.md`。

## 当前状态（2026-12-17）

**已完成（T-REPORT-001）**：7 组图 PNG/PDF、中文报告初稿 `report_draft_zh.md`、`figure_table_map.csv`（27 行）、`report_generation_metadata.json`、`REPRODUCE.md`、`final_audit.json/md` 与 `report_verification.json` 已交付；最终生产 run `20261217_202259-01.generate_report_figures`（24 s，finished/exit 0）与最终核验 run `20261217_203106-02.verify_report`（wrapper 0 s/<1 s，finished/exit 0，14/14 checks passed，`all_passed=true`）经 wrapper 留痕；`report_verification.json` md5 `2f5625729c25a4b03055ba6551db71ad`（8,653 B）；`03.run_all.py --dry-run` 通过；最终 `validate_project.py` 86 passed/0 failed/0 warnings PASS；存储约 2.5G（<3.5G 目标），`99.temp/` 仅 `README.md`，项目外零写入。**报告初稿与结果待人类最终验收（G7）**；迭代/失败 run 均保留于 `runs/`。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死绝对路径。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 09.report_figures <script> [args...]`。
- 日志写 `01.src/logs/YYYYMMDD_HHMMSS-09.report_figures-<script>.log`；run 六件套由 wrapper 生成。
- 不把规划 B 的预期数值当验收断言；所有结论以实跑结果与数学校验为准（D011）。
- 报告/图/表/审计更新后须同步本目录 README/AUDIT、`01.src/script/AUDIT.md` 与 `05.results/09.report_figures/README.md`；不得使用代码精确替换生成文档（G-DOC-15）。
