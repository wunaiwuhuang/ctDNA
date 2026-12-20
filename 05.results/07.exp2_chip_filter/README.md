# 07.exp2_chip_filter（结果）

对应 `01.src/script/07.exp2_chip_filter/`。最近更新：2026-12-17（T-EXP2-001，**已完成**）。

## 稳定产物

| 产物 | 内容 | 行数/大小 | md5 | bytes |
|---|---|---|---:|---:|
| `exp2_chip_benefit.csv` | Exp2 主表：5 策略 × TF 0.2%/0.4% × 4 gene_group（`myeloid_chip`/`chip_driver_overlap`/`lung_specific`/`all`）= 40 数据行，列顺序严格按 workflow 附录 B.4（17 列） | 41 行（含表头） | `643b006119a852f278a3c7d472637800` | 35,364 |
| `exp2_metadata.json` | 配置/上游 md5、模型 M3a、scenario、Panel K=50 15/15/20、CHIP 权重设计（4/2/1 → 60/110, 30/110, 20/110）、五策略、gene_group 规则、95 项种子表、队列/分组计数、CHIP/WBC 诊断、阈值证据、图/表 md5/bytes、耗时 | — | `a04ec8025e27dd3eaf5a167b7196a3b8` | 81,633 |
| `exp2_calibration_fpr.csv` | 策略级校准/测试 FPR 辅助表：重校准阈值、无 CHIP 阈值与差值、cal/test FPR、band 判定、未校准 FPR（5 行） | 6 行（含表头） | `3bcbeedd3d258755b07d2e6ba921d988` | 4,382 |
| `exp2_lod_counts.json` | 20 个策略×gene_group 的 LoD 梯度 counts/n/rates、probit 完整结果（CI/β/状态/note）、LoD/probit 种子，可供独立重算 | — | `2a48e4912431d7ebee2f9d0e05f48343` | 59,271 |
| `exp2_chip_benefit.png` | 六面板策略对比图（敏感性/特异性/Youden/未校准 FPR 冲击/重校准 LoD95/gene_group delta），标题含日期与 pipeline+workflow md5 | 290,791 B | `9060b8dd865acf641ffba66956293a01` | 290,791 |
| `exp2_chip_benefit.pdf` | 同上 PDF 版本 | 33,680 B | `092e9936abb9486392d538d641c7175c` | 33,680 |
| `exp2_verification.json` | 独立核验 JSON：13/13 checks passed、`all_passed=true`、产物 md5/bytes（含 metadata 自身）、S1a 重放、20 组 probit 重跑、cal-only/predict 规则、WBC 冒烟证据 | — | `a34c35ec31716dab4c6adde2cc47bc89` | 13,151 |

> 说明：`exp2_chip_benefit.csv` 为 40 数据行 + 表头；`exp2_calibration_fpr.csv` 为 5 数据行 + 表头；metadata 自身 md5/bytes 记录在 `exp2_verification.json` 与 run `manifest.tsv`（不能自哈希写入自身）。产物 md5/bytes 与磁盘一致已由核验检查。

## run 记录（`runs/`；日志在 `01.src/logs/`）

| run_id | 脚本 | 耗时 | 状态 | 产物 |
|---|---|---:|---|---|
| `20261217_192205-01.run_exp2` | `01.run_exp2.py` | 75 s（脚本内部 72.26 s） | finished / exit 0 | 六个稳定产物（表/元数据/图）并登记 artifacts；日志 `20261217_192205-07.exp2_chip_filter-01.run_exp2.log` |
| `20261217_192449-02.verify_exp2` | `02.verify_exp2.py` | 7 s | finished / exit 0 | `exp2_verification.json`（13/13 passed）；日志 `20261217_192449-07.exp2_chip_filter-02.verify_exp2.log` |
| `20261217_192406-02.verify_exp2`（历史失败，保留） | `02.verify_exp2.py` | 1 s | failed / exit 1 | verifier 模块拆分导入缺函数；修复后保留留痕 |
| `20261217_192432-02.verify_exp2`（历史失败，保留） | `02.verify_exp2.py` | 6 s | failed / exit 1 | verifier metadata 路径键映射错误（12/13 passed）；修复后保留留痕 |

生产 run `meta.txt` 记录 `paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、`seed=202604`、解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18）。

## 关键结果摘要（2026-12-17 生产 run，M3a 主判读器，fixed_panel K=50，clean SSCS）

### 阈值/校准与未校准特异性冲击（`exp2_calibration_fpr.csv`，策略级，CHIP 校准/测试 n=10000/5000，无 CHIP 校准 n=10000，target FPR=1%）

| strategy | thr_recal | thr_nochip | Δthreshold | cal FPR | test FPR / in_band | uncal FPR |
|---|---:|---:|---:|---:|---|---:|
| `S0_none` | 2305.380762 | 5.169815 | -2300.210946 | 0.0100 | 0.0050 (25/5000) **False**（低于带下界，如实记录） | 0.3898 (1949/5000) |
| `S1a_myeloid_blacklist` | 1632.693512 | 4.946517 | -1627.746995 | 0.0100 | 0.0124 (62/5000) True | 0.2232 (1116/5000) |
| `S1b_aggressive_blacklist` | 1449.457417 | 5.063765 | -1444.393652 | 0.0100 | 0.0078 (39/5000) True | 0.1074 (537/5000) |
| `S2_wbc_300x` | 136.957709 | 5.133952 | -131.823757 | 0.0100 | 0.0088 (44/5000) True | 0.1544 (772/5000) |
| `S3_wbc_3000x` | 7.872143 | 5.088264 | -2.783879 | 0.0100 | 0.0094 (47/5000) True | 0.0200 (100/5000) |

- 4/5 策略测试 FPR 在 `[0.0075,0.0125]`；S0 实测 0.0050 低于下界，按治理要求不换种、不回调阈值、如实保留。
- 阈值仅由独立 CHIP-containing 校准阴性队列确定（`calibration_null_only`，`test_scores_used_for_threshold=false`，`predict==score>threshold`）；无 CHIP 阈值约 4.95–5.17，显著低于含 CHIP 重校准阈值（尤其 S0/S1a/S1b），说明未处理 CHIP 会剧烈抬高阈值；未校准阈值应用到含 CHIP 测试阴性时 S0 假阳性率 38.98%、S1a 22.32%、S1b 10.74%、S2 15.44%、S3 2.00%（S3 3000x WBC 大幅降低冲击）。

### `all` 行主结论（n_pos=2000，n_neg=5000，n_samples=7000；详细分组见 CSV）

| strategy | tf | sensitivity | specificity | fpr | youden | delta_sens_vs_S0 | uncal_fpr | recal LoD95 ppm | status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `S0_none` | 0.002 | 0.0560 | 0.9950 | 0.0050 | 0.0510 | +0.0000 | 0.3898 | 800.0 | `boundary_gt_max` |
| `S1a_myeloid_blacklist` | 0.002 | 0.0370 | 0.9876 | 0.0124 | 0.0246 | -0.0190 | 0.2232 | 800.0 | `boundary_gt_max` |
| `S1b_aggressive_blacklist` | 0.002 | 0.0200 | 0.9922 | 0.0078 | 0.0122 | -0.0360 | 0.1074 | 800.0 | `boundary_gt_max` |
| `S2_wbc_300x` | 0.002 | 1.0000 | 0.9912 | 0.0088 | 0.9912 | +0.9440 | 0.1544 | 800.0 | `boundary_gt_max` |
| `S3_wbc_3000x` | 0.002 | 1.0000 | 0.9906 | 0.0094 | 0.9906 | +0.9440 | 0.0200 | 241.973 | `ok` |
| `S0_none` | 0.004 | 0.2760 | 0.9950 | 0.0050 | 0.2710 | +0.0000 | 0.3898 | 800.0 | `boundary_gt_max` |
| `S1a_myeloid_blacklist` | 0.004 | 0.2980 | 0.9876 | 0.0124 | 0.2856 | +0.0220 | 0.2232 | 800.0 | `boundary_gt_max` |
| `S1b_aggressive_blacklist` | 0.004 | 0.0290 | 0.9922 | 0.0078 | 0.0212 | -0.2470 | 0.1074 | 800.0 | `boundary_gt_max` |
| `S2_wbc_300x` | 0.004 | 1.0000 | 0.9912 | 0.0088 | 0.9912 | +0.7240 | 0.1544 | 800.0 | `boundary_gt_max` |
| `S3_wbc_3000x` | 0.004 | 1.0000 | 0.9906 | 0.0094 | 0.9906 | +0.7240 | 0.0200 | 241.973 | `ok` |

- `recalibrated_lod95_ppm/status` 是策略×gene_group 级量，在两 TF 行重复；S3 四组 `ok`：myeloid 238.167（CI [224.057,252.988]）、overlap 249.118（[236.030,264.430]）、lung 238.400（[224.469,252.318]）、all 241.973（[234.543,250.304]）ppm；S0/S1a/S1b 为前置 `boundary_gt_max`（800 ppm 最高梯度率分别 2.45%/1.85%/1.25%，未拟合），S2 为拟合外推 LoD>800 裁剪 `boundary_gt_max`（`extrapolated_lod95_above_tf_max_clipped`），均截 800 ppm、CI 空。
- 机制解读：45% 患病率且 VAF 上至 8% 的 CHIP 使 S0 1% 阈值高达 2305，导致常规肿瘤 TF（0.2%/0.4%）敏感性仅 5.6%/27.6%；S1a/S1b 仅屏蔽部分基因位点，残余高 VAF CHIP 仍抬高阈值（1633/1449）且 S1b 仅留 20 loci 损失信号，未能改善敏感性；S2 300x WBC 将阈值降至 137、恢复常规 TF 敏感性但低 VAF CHIP 残余导致 LoD95 仍超出 800 ppm 网格；S3 3000x WBC 将阈值降至 7.87（接近无 CHIP 阈值 5.09），四组 LoD95 均落入网格内（约 238–249 ppm）且未校准 FPR 冲击降至 2%。主表覆盖完整 5×2×4=40 行。
- 诊断：测试阴性经验 CHIP prevalence 0.4378–0.4566（设计 0.45）、克隆 ≤2、VAF ∈[0.0008,0.08]、组份额接近 54.5/27.3/18.2%；S2/S3 WBC 分别剔除 2024/3148 loci（测试阴性 n=5000，均为 CHIP loci）；S1a/S1b 黑名单剔除 75,000/150,000 loci。

### 独立核验（`exp2_verification.json`，13/13 passed）

主表 B.4 列与 40 行完整；计数/比例/delta 重算误差 0.0；notes 种子/FPR/边界 token 完整；metadata 配置 md5（workflow/pipeline/paths/priors）、M3a、场景、Panel 15/15/20、CHIP 权重 4/2/1 归一化 60/110 等、五策略掩码、95 项种子公式与互异、队列与分组计数、CHIP/WBC 诊断、校准表（5 行）算术与 band 判定、产物 md5/bytes 与磁盘一致；S1a 从原始种子独立重放阈值 1632.6935121348506、无 CHIP 阈值 4.946517265848314、cal_fp=100、test_fp=62、uncal_fp=1116 与 metadata 完全一致；小规模 cal-only 测试证明改 test obs 不改阈值、`predict==score>threshold`；20 个 LoD counts 独立重跑 `probit_lod95` 数值差 0.0；WBC 冒烟（seed 214624，n=2000）prevalence 0.466、WBC3000x 剔除 1316 loci 且 keep 规则精确匹配、无 CHIP 基线零 CHIP。

## 图说明

`exp2_chip_benefit.png`（290,791 B，md5 `9060b8dd...`）与 `.pdf`（33,680 B，md5 `092e9936...`）为 2×3 六面板图，标题含生成日期 `2026-12-17`、pipeline md5 `972b5590a4537c1166b98d1e0caacfca` 与 workflow md5 `44e5e1930de3419668e700f597146728`：
- A：`all` 敏感性（TF 0.2%/0.4% 分组柱）；B：`all` 特异性（标注测试 FPR 与 in_band）；C：`all` Youden（两 TF）；D：未校准 vs 重校准测试 FPR 冲击（含 1% 目标线）；E：重校准 LoD95（策略 × 4 gene_group，`*` 表示 status != ok）；F：TF=0.2% 下各 gene_group 的 delta sensitivity vs S0。

## 复现

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter 01.run_exp2.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp2" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 07.exp2_chip_filter 02.verify_exp2.py
```

## 当前状态（2026-12-17）

**已完成**（T-EXP2-001）：主表 40 行、辅助校准表 5 行、LoD counts JSON、metadata JSON、PNG/PDF 图与独立核验 JSON 均已落盘并经 `exp2_verification.json` 13/13 核验；生产 run `20261217_192205-01.run_exp2`（75 s，finished）、最终 verify run `20261217_192449-02.verify_exp2`（7 s，finished）；历史两次失败 verify run 保留留痕；`99.temp/mpl_exp2` 已清理，未修改共享库/受保护文件/前序产物。下游 `09.report_figures` 直接读取本目录稳定产物，须成对报告未校准 FPR 冲击与重校准 LoD95 代价，并显式说明 S0 测试 FPR 越界与 LoD95 边界状态。
