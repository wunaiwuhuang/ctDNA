# 09.report_figures · AUDIT

- 流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
- 状态：**已完成（2026-12-17，T-REPORT-001）；报告初稿与结果待人类最终验收（G7）**
- 最近审计：2026-12-17

## 脚本（`01.src/script/09.report_figures/`，全部 ≤400 行/函数 ≤80 行/公开接口 docstring/无裸 assert/无分号/无硬编码绝对路径）

| 脚本 | 行数 | 用途 | 最近 run | 状态 |
|---|---:|---|---|---|
| `01.generate_report_figures.py` | 111 | 生成 7 组图 + 报告初稿 + figure_table_map + generation metadata；清理 mpl_report；登记 artifacts | `20261217_202259-01.generate_report_figures`（24 s） | finished / exit 0 |
| `02.verify_report.py` | 138 | 独立核验报告/图/map/metadata/上游完整性/run_all dry-run/final_audit/共享文档并写 `report_verification.json` | `20261217_203106-02.verify_report`（wrapper 0 s / <1 s） | finished / exit 0，14/14 passed |
| `03.run_all.py` | 216 | 00–09 复现驱动：`--dry-run` 完整命令计划、`--start/--end/--stages`、06/07/08 可选并行；不调用自身 | `--dry-run` 实测通过（不写盘） | 就绪（未全量重跑） |
| `report_common.py` | 308 | 路径/配置/md5/IO/matplotlib/`ReportError`/MD helper | — | 通过 |
| `report_data.py` | 282 | 只读加载上游 22 文件、行数/配置校验与查询 helper | — | 通过 |
| `report_draft.py` | 110 | 报告组装与生成 metadata | — | 通过 |
| `report_map.py` | 116 | figure_table_map.csv（27 行） | — | 通过 |
| `report_fig_exp1.py` | 301 | Exp1A/Exp1B 图 | — | 通过 |
| `report_fig_exp2.py` | 261 | Exp2 六面板图 | — | 通过 |
| `report_fig_exp3.py` | 220 | Exp3 相图与 TF* 图 | — | 通过 |
| `report_fig_meta.py` | 263 | 特征重要性与 calibration FPR 图 | — | 通过 |
| `report_text_front.py` | 119 | 封面/摘要 | — | 通过 |
| `report_text_methods.py` | 155 | 方法 2.1–2.5 | — | 通过 |
| `report_text_results_exp12.py` | 238 | 结果 3.1–3.4 | — | 通过 |
| `report_text_results_exp3.py` | 258 | 结果 3.5–3.8 | — | 通过 |
| `report_text_discussion.py` | 114 | 讨论/局限/复现摘要 | — | 通过 |
| `report_verify_checks.py` | 267 | 报告/图/map/metadata/上游完整性检查 | — | 通过 |
| `report_verify_audit.py` | 209 | run_all dry-run/final_audit/共享文档检查 | — | 通过 |

合计 18 个 `.py`、3,686 行（最大 308 行）；未修改 `lib/*`（09 无新增 lib 文件）与前序 00–08 脚本/产物/旧 run。

## run 记录

| run_id | 脚本 | 耗时 | 状态 | 说明 |
|---|---|---:|---|---|
| `20261217_202259-01.generate_report_figures` | `01.generate_report_figures.py` | 24 s | finished / exit 0 | **最终生产 run**；17 产物（14 图文件 + 报告 + map + metadata）；日志 `01.src/logs/20261217_202259-09.report_figures-01.generate_report_figures.log` |
| `20261217_202204-01.generate_report_figures`（保留） | `01.generate_report_figures.py` | 24 s | finished / exit 0 | 第二次生成，数值/报告一致；后续仅调整图例/标注布局 |
| `20261217_202004-01.generate_report_figures`（保留） | `01.generate_report_figures.py` | 24 s | finished / exit 0 | 首次成功生成；后续修复 `report_text_discussion` FPR 越界计数与图布局 |
| `20261217_201954-01.generate_report_figures`（历史失败，保留） | `01.generate_report_figures.py` | 3 s | failed / exit 1 | `report_fig_exp1._plot_m3a_heatmap` 未传入 `plt` 引发 NameError；修复后重跑成功，旧 run/日志保留 |
| `20261217_203106-02.verify_report` | `02.verify_report.py` | wrapper 0 s（<1 s） | finished / exit 0 | **最终核验 run**；14/14 checks passed、`all_passed=true`；写 `report_verification.json`（md5 `2f5625729c25a4b03055ba6551db71ad`，8,653 B）；日志 `01.src/logs/20261217_203106-09.report_figures-02.verify_report.log` |
| `20261217_202949-02.verify_report`（保留） | `02.verify_report.py` | wrapper 0 s（<1 s） | finished / exit 0 | 第一次通过的核验 run（14/14；final_audit 同步前）；保留 |
| `20261217_202935-02.verify_report`（历史失败，保留） | `02.verify_report.py` | wrapper 0 s（<1 s） | failed / exit 1 | 初次核验 token 期望为带逗号 `2,734`/`480,554` 与分列 `.png`/`.pdf`，报告写 `2734`/`480554` 与 `.png/pdf`；修正核验期望后重跑通过，旧 run 保留 |

- 生产/核验 run `meta.txt` 记录 `paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、`seed=202604`；解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18；numpy 2.4.6/scipy 1.17.1/statsmodels 0.15.0/scikit-learn 1.9.1/xgboost 3.4.2/matplotlib 3.11.2/PyYAML 6.0.5）。
- 环境变量：`PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`；`99.temp/mpl_report` 在脚本 finally 清理，`99.temp/` 最终仅 `README.md`。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 配置 md5 | workflow `44e5e1930de3419668e700f597146728`；pipeline `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；priors `e3f7bd694df2d0b14adb172853525410` | 生成 metadata、图页脚与 `final_audit.json` 一致；当前磁盘 md5 相同 | 通过 |
| 上游输入行数/完整性 | 16/320/336/40/5/450/50/40/10/90；06–08 verification 全 passed；上游产物 md5 与磁盘一致 | `report_data.load_report_data` 与 `02.verify_report.py` 独立核对通过；`figure_table_map.csv` 源 md5 全匹配 | 通过 |
| 图件 | 7 组 PNG/PDF 非空、合法魔数、PNG 尺寸 ≥800×500、PNG≥20KB/PDF≥5KB、英文标签无缺字、日期与 md5 快照 | 全部通过；已人工查看 7 张 PNG 布局（图例/标注/热图/矩阵无重叠，exp1/exp2/calibration 两轮美化后复检） | 通过 |
| 报告初稿 | 包含封面/摘要/方法/结果/讨论/局限/复现摘要；关键数值从表重算一致；无 TODO/占位；无临床诊断声明；状态待 G7 | `report_draft_zh.md` 44,733 B / 318 行 / md5 `730d59ad531d2e5253aaa6f5af7dbfd6`；35 个关键重算 token 全部命中；无 TODO/TBD/占位/待实现；含“不声称临床诊断效能” | 通过 |
| figure_table_map | 覆盖 14 图文件 + 报告 + 上游关键表/JSON；源与产物 md5/bytes 有效；日期 2026-12-17；run id 非空 | 27 行（12 上游 + 7×2 图 + 1 报告），md5 `baeab7b241c5d6268ceebc5d0b1462f6`；独立核验逐行通过 | 通过 |
| run_all --dry-run | 打印 00–09 完整命令（21 条/10 阶段）、不写 99.temp、不自调用、支持 06/07/08 并行计划 | exit 0，21 条命令（含 09 01/02，不含 03 自调用），99.temp 不变；`--stages 06,07,08 --parallel --dry-run` 打印 6 条 PARALLEL 命令 | 通过 |
| report_verification.json | 列出全部 checks、summary、figures md5/sizes、all_passed；失败非零退出 | 由 `02.verify_report.py` 最终 run `20261217_203106-02.verify_report` 生成；14/14 passed、`all_passed=true`；md5 `2f5625729c25a4b03055ba6551db71ad`（8,653 B） | 通过 |
| final_audit.json/md | 00–09 状态、validator 86/0/0 PASS、存储 2.5G/671M、映射、run 记录/失败 run、配置 md5、G1–G7（G7 pending）、已知限制/合规 | 已生成并纳入 02 核验字段检查；`final_audit.json` 与 `final_audit.md` 均存在非空 | 通过 |
| 共享文档 | root README/00.topInfo/01.src/script/AUDIT/PROGRESS/config README/05.results README/09 README 均反映 00–09 完成与待 G7 | 已统一更新；02 核验 shared_docs 检查通过 | 通过 |
| 项目外写入/卫生 | 项目外零写入；`99.temp/` 仅 README；无 `__pycache__`/`.pyc`/`.part`；前序产物 md5 不变 | 09 运行期间与最终核对均符合；前序 06–08 表/图/metadata/verification md5 与上游 verification 记录一致 | 通过 |

## 实际交付与核心数值（详见 `report_draft_zh.md`）

- Exp1A：clean M3a 534.46 ppm（CI [510.67, 556.00]）、complex M4b/M4a/M3b 134.58/148.96/220.08 ppm、M3a complex 800 `boundary_gt_max`；14/16 测试 FPR 在带内，complex M1b 0.0010/M3c 0.0008 低于带（未回调/未换种）。Exp1B：320 行，158 ok/162 boundary_gt_max，K=1 0/64→K=64 59/64；509.23 s。
- Exp2：S3 LoD95=241.973 ppm（CI [234.543, 250.304]）四组 ok；S0/S1a/S1b/S2 800 `boundary_gt_max`；S0 测试 FPR 0.0050 低于带（4/5 in-band）；未校准 FPR S0=0.3898、S3=0.0200。
- Exp3：M3a TF=100/K=16 SSCS share_phys=0.0981/sens_cond=0.3077、Duplex 0.3983/0.8431；TF* 50 组 38 ok/12 crossing_out_of_range，10k 理论校验 10/10 passed；校准 90 条 53/90 在带内、37/90 越界（31 低/6 高，max 0.0142）。
- 特征重要性：M4b top `frac_loci_positive` gain 615.33（weight 48），`log1p_S_M3b` 410.52；A12 仅敏感性未入模型。
- 报告/审计要点：状态“初稿，待人类最终验收（G7）”；不声称临床诊断效能；D011 预期数值不作验收；训练种子 206608 failed→206615 留痕未改模型/阈值；全链路 ≤10 分钟目标未达（00–08 串行约 1,734 s/28.9 min，09 另 24 s + 核验）。

## 已知问题

- 报告为初稿，科研结论与参数需人类最终验收（G7）；验收前不得作为对外定稿。
- 报告/图件显式披露上游已知问题：Exp1A 2/16、Exp2 S0 与 Exp3 37/90 测试 FPR 越界；`boundary_gt_max` 裁剪至 800 ppm 不等于精确 LoD；`msk_ch_2020` 无 count/VAF、`cfdna_msk_2019` proxy、clonal 默认 0.80 与实测 0.5525 差异；M4b 初始失败 seed 206608→206615；运行时间目标未达。
- `03.run_all.py` 仅实测 `--dry-run`，未在本轮全量重跑 00–08（避免额外 ~29 分钟与新增全链 run、保护已有结果/旧 run）；首次全量复现时需按 `REPRODUCE.md` 预留存储/time，并保留已有 run 不改。
- 图件 PDF 生成元数据可能含时间戳（创建时间），重跑 01 会改变 PDF md5；报告数值与 PNG/表内容可由固定输入复算一致；如重跑需同步更新 `figure_table_map.csv`、`final_audit` 与共享文档 md5 记录。
- 历史一次性外部临时写入（T-ARCH-001/T-CALL-001/T-EVAL-001 等）均已删除无遗留；本项目 08/09 无项目外写入；`99.temp/` 仅 `README.md`。

## 修复记录

- T-REPORT-001：开发期首次 09 生产 run `20261217_201954-01.generate_report_figures` failed（`report_fig_exp1._plot_m3a_heatmap` 使用 `plt` 未传参 → NameError），已修复并保留旧 run；随后修复 `report_text_discussion` 局限段 FPR 越界计数（误写 90/90 → 37/90），并两轮优化图布局（`exp1_lod95` 标签/图例位置、`exp2_chip_benefit` Panel B 横向条形与 Panel E S3 标注/图例、`calibration_fpr` 图例与 Panel B x 范围/C 上界、`exp1b` 参考面板次刻度与说明），最终 run 与人工目视复检通过；所有 18 文件 ≤400 行、函数/`main()` ≤80 行、无 docstring/assert/分号/硬编码路径问题；未修改任何 00–08 稳定产物/脚本/旧 run 或共享 `lib/`。
- 02 独立核验脚本在最终状态运行并生成 `report_verification.json`；首次核验 run `20261217_202935-02.verify_report` 因 token 期望格式不符 failed（2 项不通过，已如实保留），修正验证期望后 `20261217_202949-02.verify_report` 14/14 通过；`final_audit` 同步后最终复验 run `20261217_203106-02.verify_report` 14/14 通过（md5 `2f5625...`），全部 run 保留。

## 下游注意

- 本阶段为交付终点：对外交付/定稿前须由人类最终验收（G7）；任何结论修订须回溯 `05.results/06–08` 稳定表与 run 记录，并重跑 09 生成/核验脚本更新 md5 与 `figure_table_map.csv`。
- 复现前先读 `05.results/09.report_figures/REPRODUCE.md`，先跑 `03.run_all.py --dry-run` 确认计划；不要覆盖已有 run；不要手工修改 06–08 稳定表/metadata/verification 或 `04.RAWDATA/`。
- 09 未新增/修改 `lib/*`；报告/图表生成 helper 全部位于 `01.src/script/09.report_figures/`。
