# 09.report_figures（结果）

对应 `01.src/script/09.report_figures/`。状态（2026-12-17）：**已完成（T-REPORT-001）；报告初稿与结果待人类最终验收（G7）**。

## 出版级图（PNG+PDF；英文标签避免缺字形；生成日期 2026-12-17 与 workflow/pipeline/paths/priors md5 快照页脚）

| 图件 | 源数据 | 说明 |
|---|---|---|
| `exp1_lod95.png` / `.pdf` | `exp1_lod95.csv`, `exp1_calibration_fpr.csv` | Exp1A 8 模型 clean vs complex LoD95、CI、`boundary_gt_max` 800* 与 FPR 带外标记；14/16 in-band，complex M1b 0.0010/M3c 0.0008 低于带 |
| `exp1b_sensitivity.png` / `.pdf` | `exp1b_sensitivity.csv`, `exp1_calibration_fpr.csv` | Exp1B 六面板汇总（40 条件 ok 模型数、M3a LoD95 热图、按 K ok 计数、K=16/30ng 全模型）；158 ok/162 boundary_gt_max；完整 320 行在 CSV |
| `exp2_chip_benefit.png` / `.pdf` | `exp2_chip_benefit.csv`, `exp2_calibration_fpr.csv`, `exp2_lod_counts.json` | Exp2 5 策略 sensitivity/specificity/Youden/未校准 FPR/重校准 LoD95/阈值六面板；S0 0.0050 低于带（4/5 在带内）；S3 LoD95 241.97 ppm ok，其余 800* boundary_gt_max |
| `exp3_fn_phase.png` / `.pdf` | `exp3_fn_attribution.csv`, `exp3_tf_star.csv` | Exp3 M3a 双源占比 TF 相图（2 UMI×5 K 分面、TF* 标注；未定义 share 不当作 0） |
| `exp3_tf_star.png` / `.pdf` | `exp3_tf_star.csv` | 5 模型 TF* vs K（仅连接 ok 值并列出 OOR）+ 完整 50 组状态/值矩阵（38 ok/12 crossing_out_of_range） |
| `feature_importance.png` / `.pdf` | `04.features_ml/model_metadata.json` | M4b gain/weight（B8 顺序，`frac_loci_positive` 615.33 最高）与 M4a 系数；OOD 轻训练设计；A12 仅敏感性未入模型 |
| `calibration_fpr.png` / `.pdf` | `exp1_calibration_fpr.csv`, `exp2_calibration_fpr.csv`, `exp3_calibration_fpr.csv` | Exp1A 16 点（14/16 在带内）+ Exp2 5 策略（4/5 在带内，S0 0.0050 低于带）+ Exp3 90 条（53/90 在带内，31 低/6 高，max 0.0142）与按模型分解；越界点清楚标出 |

## 报告、映射、复现与审计

| 产物 | 内容/大小/md5 |
|---|---|
| `report_draft_zh.md` | 中文方法学报告初稿（封面/摘要/方法/结果/讨论 Q1–Q3/局限与展望/复现摘要；无临床诊断效能声明；状态“初稿，待人类最终验收（G7）”）；44,733 B，md5 `730d59ad531d2e5253aaa6f5af7dbfd6` |
| `figure_table_map.csv` | 27 行（12 上游表/JSON + 7×2 图 + 报告）→ 源路径、源/产物 md5、bytes、日期 2026-12-17、来源 run id；10,772 B，md5 `baeab7b241c5d6268ceebc5d0b1462f6` |
| `report_generation_metadata.json` | 配置快照、环境版本、上游 md5、生成产物 md5/bytes、图题说明、producer run id；7,289 B，md5 `5f2f97d584659b7657bce615c3f53936` |
| `REPRODUCE.md` | 前置条件/lock/固定 seeds、00–09 命令与 `run_all` 用法（`--dry-run`/范围/可选并行）、每阶段实测耗时、诚实运行时间目标未达说明、验收与故障排查 |
| `final_audit.json` / `final_audit.md` | 00–09 状态、validator 86/0/0 PASS、存储 2.5G/671M、产物-来源映射、run 记录与历史失败 run、配置 md5、G1–G7（G7 待人类验收）、已知限制、外部写入清理合规证据 |
| `report_verification.json` | `02.verify_report.py` 独立核验结果：全部 checks、summary、figures md5/sizes、report/map/final_audit 信息、`all_passed=true` |

图件 md5/bytes（最终生产 run `20261217_202259-01.generate_report_figures` 24 s，manifest 17 产物）见 `runs/` 与 `01.src/script/09.report_figures/README.md`；例如 `exp1_lod95.png` `33458211...`（150,532 B）、`exp2_chip_benefit.png` `3f7ed41e...`（417,706 B）、`calibration_fpr.png` `89ae9fe8...`（302,988 B）。

## run 记录

- 最终生产 run `20261217_202259-01.generate_report_figures`（24 s，finished/exit 0）；迭代保留 run：`20261217_202204-...`（24 s，finished）、`20261217_202004-...`（24 s，finished）、`20261217_201954-...`（3 s，failed/exit 1；已修复保留）。
- 最终核验 run `20261217_203106-02.verify_report`（`02.verify_report.py`，经 wrapper，wrapper 0 s/<1 s，finished/exit 0，14/14 checks passed，`all_passed=true`），生成 `report_verification.json`（md5 `2f5625729c25a4b03055ba6551db71ad`，8,653 B）；在此之前 `20261217_202949-02.verify_report`（finished，14/14）与 `20261217_202935-02.verify_report`（failed/1，初次核验 token 格式期望不符，修正后通过）均保留留痕；六件套 + artifacts/manifest 齐全，解释器 `02.envs/ctdna_mrd_bench/bin/python` 3.11.18，配置 md5 与 seed 202604 已记录。
- 日志位于 `01.src/logs/`；`99.temp/` 仅 `README.md`，无 `__pycache__`/`.pyc`/`.part`；未修改 00–08 稳定产物/旧 run/共享 `lib/*`。

## 复现

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 09.report_figures 01.generate_report_figures.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 09.report_figures 02.verify_report.py
```

完整说明见 `REPRODUCE.md`；`run_all` 试运行：`02.envs/ctdna_mrd_bench/bin/python 01.src/script/09.report_figures/03.run_all.py --dry-run`。

## 当前状态（2026-12-17）

**已完成（T-REPORT-001）**：图、报告初稿、`figure_table_map.csv`、`REPRODUCE.md`、`final_audit.*`、`report_verification.json` 与 run 记录齐全；最终 `validate_project.py` 86/0/0 PASS，存储约 2.5G（<3.5G 目标）。**报告初稿与结果待人类最终验收（G7）**；未经人类确认不得作为对外定稿。
