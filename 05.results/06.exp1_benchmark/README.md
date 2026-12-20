# 06.exp1_benchmark（结果）

对应 `01.src/script/06.exp1_benchmark/`。最近更新：2026-12-17（T-EXP1-001，**已完成**）。

## 稳定产物（下游报告读取；不依赖 `runs/` 内临时文件）

| 产物 | 内容 | md5 | 字节 | 行数 |
|---|---|---|---:|---:|
| `exp1_lod95.csv` | Exp1A 主表（8 模型 × clean/complex，严格附录 B.2 的 22 列；`experiment=exp1a`） | `5b38dade787b10b8d84af2fe4a584a62` | 9,179 | 16 数据行（+表头） |
| `exp1b_sensitivity.csv` | Exp1B 敏感性表（40 条件 × 8 模型 = 320 行，严格附录 B.3 的 11 列；`experiment=exp1b`） | `9ab0fbb2a8dfba6f3dc609c3088b3312` | 97,732 | 320（+表头） |
| `exp1_calibration_fpr.csv` | 补充校准/测试 FPR 汇总（Exp1A 16 + Exp1B 320 = 336 行；含阈值、阈值规则、种子、`test_in_band`/`fpr_band_status`） | `468a0d9443ba7995ad181d3395e36afa` | 112,908 | 336（+表头） |
| `exp1_counts.json` | 每行梯度 `detected_counts`/`n_per_grid`/`probit_seed`（Exp1A 16 + Exp1B 320），供独立复算 | `ce0c7300a88cb76f0fc9a9bc7ec62c43` | 252,400 | — |
| `exp1_lod95.png` / `exp1_lod95.pdf` | Exp1A clean vs complex LoD95 对比（CI 误差棒、状态标记、日期/配置快照） | `f3a9bc34dde2d8c34e70295bc675580e` / `a2e39560110840ec7d5156d1b002ca75` | 45,976 / 25,152 | — |
| `exp1b_sensitivity.png` / `exp1b_sensitivity.pdf` | Exp1B 分面热图（8 模型 × 2 UMI；K × input_ng；log10 LoD95 与状态标注） | `bbf25493e45b49bb03c8e10c119dd49c` / `e658ceff9b6f5eb40a0e8570bbe9978e` | 169,443 / 40,303 | — |
| `exp1_metadata.json` | 配置/上游 md5、场景与模拟器 meta 摘要、评估参数、种子表、缓存统计、耗时、校准汇总、FPR 越界、产物 md5/bytes/rows | `5e728fda61b4a789fa4bc4f397179854` | 70,582 | — |
| `exp1_verification.json` | 02 独立核验 7/7 checks passed、`all_passed=true`、CSV/metadata/counts/图 md5+bytes、FPR 越界列表、验收字段 | `c5b164bf4a68305c5c8af7bf5b0a9248` | 10,226 | — |

CSV 空值写空字段（无 NaN/Inf 字面量）；`equivalent_vaf_pct = lod95_ppm × 1e-6 × 0.5 × 100`。无大矩阵落盘。

## run 记录（`runs/`，六件套 + artifacts + manifest；日志在 `01.src/logs/`）

| run_id | 脚本 | 耗时 | 状态 | 说明 |
|---|---|---:|---|---|
| `20261217_195134-01.run_exp1` | `01.run_exp1.py` | 559 s（生产内部 556.17 s：Exp1A 42.41 s + Exp1B 509.23 s） | finished / exit 0 | **最终生产 run**；Exp1A + Exp1B 全量；manifest 9 产物 |
| `20261217_200058-02.verify_exp1` | `02.verify_exp1.py` | 20 s | finished / exit 0 | **最终核验 run**；`exp1_verification.json`（7/7 passed） |
| `20261217_194016-01.run_exp1`（初始 run，保留） | `01.run_exp1.py` | 571 s | finished / exit 0 | 首次运行；仅 Exp1B 热图 colorbar 布局在后续修复，数值 CSV md5 与最终一致；旧 run 保留 |
| `20261217_195015-02.verify_exp1`（初始 run，保留） | `02.verify_exp1.py` | 20 s | finished / exit 0 | 初始 run 的核验；旧产物已被最终 run 覆盖，旧 run 记录保留 |

无 failed run。所有 run 记录 `paths_md5=4594b9f9...`、`pipeline_md5=972b5590...`、`workflow_md5=44e5e193...`、`seed=202604`；解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18）。

## 关键结果摘要

- **Exp1A 场景**：clean = tumor_informed、K=16、30 ng、SSCS、wbc_depth=0、κ=None、CHIP 0%；complex = 同基座 + wbc_depth=300（min support 2）、κ=4.0、CHIP prevalence 0.0875、1 clone/sample、VAF log-uniform `[0.0005,0.05]`。两场景各用独立校准阴性（10,000，TF=0）定阈值、独立测试阴性（5,000）核对 FPR；阳性网格 `[10,20,35,50,75,100,150,200,400,800]` ppm × 2,000/点；Bootstrap 500 次；阈值规则严格 `score > threshold`（03 固定规则）。
- **Exp1A FPR 与 LoD95（16 行；5 `boundary_gt_max`、11 `ok`）**：
  - clean：M1a/M1b `boundary_gt_max`（800 ppm）；M2 612.08、M3a 534.46、M3b 534.46、M3c 607.33、M4a 547.24、M4b 586.01 ppm（均 `ok`，CI 完整）；测试 FPR 0.0094–0.0120 **8/8 在带内**。
  - complex：M1a/M2/M3a `boundary_gt_max`（800 ppm）；M1b 700.21、M3b 220.08、M3c 441.02、M4a 148.96、M4b 134.58 ppm（`ok`）；测试 FPR：M1b=0.0010（5/5000）与 M3c=0.0008（4/5000）**低于验收带 [0.0075,0.0125]**，其余 6 模型在带内。两项越界源于 complex 校准阴性中离散得分并列、固定阈值规则取保守侧使阈值落在 `0.0`（校准 FPR 分别 0.0006/0.0005）；已如实记录于 CSV notes、校准表、`exp1_metadata.json exp1a_fpr_band_violations` 与 `exp1_verification.json fpr_band_violations`，未用测试集回调阈值或换种。
  - 复杂场景下稳健 LLR/ML 模型（M3b、M4a、M4b）LoD95 明显低于 M1b/M3c/M1a/M2/M3a，体现干扰下排序翻转（描述性结果，不作验收断言）。
- **Exp1B 范围与结果**：完整配置网格 `K=[1,5,16,32,64] × input_ng=[10,20,30,50] × umi=[sscs,duplex]` = 40 条件 × 8 模型 = **320 行**，**无缩减**（`reduction_applied=false`）；clean tumor_informed 基线（wbc_depth=0、κ=None），每条件独立校准阴性 10,000（仅校准阈值，无测试阴性 FPR）、阳性 10×2,000、Bootstrap 500；全部校准 FPR ≤0.01。状态：162 `boundary_gt_max`、158 `ok`（K=1: 0/64 ok；K=5: 6/64；K=16: 38/64；K=32: 55/64；K=64: 59/64；Duplex ok 88/160 vs SSCS 70/160）。示例：K=16/30 ng/SSCS 的 M2/M3a/M3b/M3c/M4a/M4b = 622.9/549.0/549.0/609.2/556.6/610.7 ppm；K=64/50 ng/Duplex 的 M1a..M4b = 165.7/197.5/46.5/42.1/42.1/45.0/41.9/46.4 ppm。
- **独立核验（`exp1_verification.json`，7/7 passed，`all_passed=true`）**：CSV schema/覆盖/状态规则与校准表 0 errors；336 行 `probit_lod95` 独立重算最大差 **0.0**；独立重模拟 Exp1A clean 校准/测试与 100 ppm 梯度、Exp1B 条件 0（K=1/10 ng/SSCS）阈值/FPR/全梯度计数一致；缓存套件 vs 直接 caller 8 模型得分最大差 **0.0**；metadata/9 产物 md5+bytes/PNG+PDF 签名/卫生通过；800 个预注册生产种子互异且与 02–05 不重叠。`acceptance.core_integrity_all_passed=true`、`acceptance.fpr_test_all_in_band=false`（2 项越界如实列出）。

## 下游使用约定

- `09.report_figures` 直接读取本目录稳定表/图与 `exp1_verification.json`；不得读取或依赖 `runs/` 内文件。
- 报告/图表必须如实说明 complex M1b/M3c 测试 FPR 低于验收带（固定阈值规则下离散并列保守侧），不得重调阈值或换种；`boundary_gt_max` 的 800 ppm 仅为网格上限边界标记，不等同于精确 LoD95。
- 复算 LoD95/CI 使用 `exp1_counts.json` 每行 counts/seed 调用 `lib.evaluation.probit_lod95`；M3b κ：clean→`None`、complex→`4.0`；M4a/M4b 用 `load_trained_m4_callers(kappa=scenario_kappa)`；判读只传 obs 五键。
- 不得修改本目录稳定产物、metadata/verification 与旧 run；不得修改前序 00–05 产物与共享库。历史初始 run 保留留痕（见 `01.src/script/06.exp1_benchmark/AUDIT.md`）。
