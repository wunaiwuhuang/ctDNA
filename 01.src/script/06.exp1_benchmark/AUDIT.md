# 06.exp1_benchmark · AUDIT

- 流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
- 状态：**已完成**（2026-12-17，T-EXP1-001）
- 最近审计：2026-12-17

## 脚本与 run 清单

| 脚本 | 行数 | 用途 | 最近 run | 耗时 | 状态 |
|---|---:|---|---|---:|---|
| `01.run_exp1.py` | 133 | 生产运行 Exp1A（8 模型 × clean/complex 独立校准/测试 FPR + Probit LoD95/Bootstrap CI）+ Exp1B（完整 40 条件 × 8 模型敏感性网格）；写 CSV/counts/校准表/metadata/PNG+PDF 并登记 artifacts；结构性错误非零退出（FPR 越界只记录不阻断） | `20261217_195134-01.run_exp1` | 559 s（内部生产 556.17 s：Exp1A 42.41 s + Exp1B 509.23 s） | finished / exit 0 / 日志 `01.src/logs/20261217_195134-06.exp1_benchmark-01.run_exp1.log` |
| `02.verify_exp1.py` | 115 | 独立核验稳定产物（7 项 checks：B.2/B.3 schema 与状态规则、校准表、336 行 probit 复算、独立重模拟/缓存等价、metadata/产物 md5/图/卫生、FPR 越界记录与 800 种子协议）；写 `exp1_verification.json`；核心 check 失败非零退出 | `20261217_200058-02.verify_exp1` | 20 s | finished / exit 0 / 日志 `01.src/logs/20261217_200058-06.exp1_benchmark-02.verify_exp1.log` |
| （初始 run，保留）`01.run_exp1.py` | 133 | 同上（首版绘图 colorbar 与面板重叠） | `20261217_194016-01.run_exp1` | 571 s | finished / exit 0 / 日志 `01.src/logs/20261217_194016-06.exp1_benchmark-01.run_exp1.log`；数值与最终一致，仅图布局不同 |
| （初始 run，保留）`02.verify_exp1.py` | 115 | 同上（核验初始 run 产物） | `20261217_195015-02.verify_exp1` | 20 s | finished / exit 0 / 日志 `01.src/logs/20261217_195015-06.exp1_benchmark-02.verify_exp1.log`；旧 verification md5 `07311e8e...` 已由最终 run 覆盖，旧 run manifest 保留 |

- 阶段专用非共享 helper：`01.src/script/06.exp1_benchmark/exp1_*.py` 共 17 个（`exp1_common` 195、`exp1_schema` 191、`exp1_seeds` 230、`exp1_models` 215、`exp1_exp1a` 287、`exp1_exp1b` 279、`exp1_metadata` 231、`exp1_figures` 296、`exp1_runner` 298、`exp1_verify` 242、`exp1_verify_parse` 296、`exp1_verify_tables` 314、`exp1_verify_meta` 375、`exp1_verify_seed_impl` 145、`exp1_verify_seeds` 299、`exp1_verify_probit` 239、`exp1_verify_spot` 326；加 2 个阶段脚本共 19 个 `.py`、合计 4,706 行）。全部文件 ≤400 行、所有函数与 `main()` ≤80 行、公开接口有 docstring、无裸 assert/分号/硬编码绝对路径。**未修改 `01.src/script/lib/` 任何共享库**（共享库文件及 `run_wrapper.sh` md5 未变）。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 治理配置 md5 | pipeline `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410` | 两最终 run `meta.txt`、`exp1_metadata.json config`、`exp1_verification.json config` 完全一致；当前磁盘 md5 相同 | 一致 |
| 上游产物 md5 | 03 `callers_validation.json` `2ef8ba82...`；04 `model_metadata.json` `c9acc262...`、`features_ml_validation.json` `3e24d129...`、`m4a_logreg.pkl` `2f28af5e...`、`m4b_xgb.json` `1b30ec57...`；05 `evaluation_validation.json` `967da1b5...`、`evaluation_verification.json` `9ed6d1a8...` | 生产前 `exp1_schema.verify_governance_and_collect_upstream` 逐项校验一致并记录于 metadata；verification 逐项核对磁盘 md5/bytes 一致 | 通过 |
| 主产物 `exp1_lod95.csv` | 附录 B.2 22 列、16 行（8 模型 × clean/complex） | md5 `5b38dade787b10b8d84af2fe4a584a62`，9,179 B，16 行；列顺序/行数/覆盖/数值/状态规则核验 0 errors | 通过 |
| 次产物 `exp1b_sensitivity.csv` | 附录 B.3 11 列、40 条件 × 8 模型 = 320 行 | md5 `9ab0fbb2a8dfba6f3dc609c3088b3312`，97,732 B，320 行；配置网格全覆盖、无缩减 | 通过 |
| 补充校准表 `exp1_calibration_fpr.csv` | Exp1A 16 + Exp1B 320 = 336 行 | md5 `468a0d9443ba7995ad181d3395e36afa`，112,908 B，336 行；阈值/校准 FPR/带内标记/种子核验一致 | 通过 |
| 计数复算文件 `exp1_counts.json` | 16 + 320 条记录，含 tf/counts/n/probit_seed | md5 `ce0c7300a88cb76f0fc9a9bc7ec62c43`，252,400 B；verification 重算 336 行 probit 全部一致（最大差 0.0） | 通过 |
| metadata | 配置/场景/种子/缓存/耗时/校准/越界/产物 md5 | md5 `5e728fda61b4a789fa4bc4f397179854`，70,582 B；schema/语义/摘要/产物记录核验一致；无 NaN/Inf | 通过 |
| 图件 | `exp1_lod95.png/.pdf`、`exp1b_sensitivity.png/.pdf` 非空、带日期/配置快照、md5 记录 | PNG md5 `f3a9bc34...`（45,976 B）/`bbf25493...`（169,443 B）；PDF md5 `a2e39560...`（25,152 B）/`e658ceff...`（40,303 B）；PNG/PDF 签名有效；已目视检查布局 | 通过 |
| 核验产物 | `exp1_verification.json` 7/7 checks、`all_passed=true`、含 CSV md5/bytes/summary | md5 `c5b164bf4a68305c5c8af7bf5b0a9248`，10,226 B；`summary n_checks=7/n_passed=7/n_failed=0`；`acceptance.fpr_test_all_in_band=false` 并列出 2 项越界 | 通过（越界如实记录） |
| run 记录 | 六件套 + artifacts + manifest | 两最终 run 及两初始 run 均 `meta.txt`/`status`/`exit_code`/`pid`/`manifest.tsv`/`notes.md` 齐全；解释器 `02.envs/ctdna_mrd_bench/bin/python` 3.11.18；最终 01 manifest 9 产物、最终 02 manifest 1 产物 | 齐全 |
| 缺失/空值/大矩阵 | 空值写空字段、无 NaN/Inf；不落盘大矩阵 | CSV 严格解析无 NaN/Inf 字面量；stage06 顶层仅稳定产物 + `README.md` + `runs/`；无 `.npy/.npz/.parquet/.arrow/.feather/.h5` 大矩阵；无 `__pycache__`/`.pyc`/`.part`；`99.temp/` 仅 `README.md` | 通过 |
| 失败行为 | 结构性错误非零退出；FPR 越界不阻断但如实写入 | 01 在写前校验行/列/有限性/校准 FPR≤target/计数范围；02 任一核心 check 失败即非零退出；FPR 越界写入 notes/metadata/verification 且不改变阈值与种子 | 符合 |

- 受保护文件/前序产物复核（本轮未修改，md5 与上游记录一致）：`00.topInfo/01.config/pipeline.yaml` `972b5590...`、`paths_hku-sbms-spgpu.yaml` `4594b9f9...`、`00.topInfo/01.config/README.md` `03a326fd...`、`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` `44e5e193...`、`05.results/01.priors/priors.json` `e3f7bd69...`、`05.results/03.callers/callers_validation.json` `2ef8ba82...`、`05.results/04.features_ml/` 全部产物（`c9acc262...`/`3e24d129...`/`2f28af5e...`/`1b30ec57...`/`907362bc...`）、`05.results/05.evaluation/` 两 JSON（`967da1b5...`/`9ed6d1a8...`）、`01.src/script/lib/run_wrapper.sh` `6aed4d3e...`；未修改根 README、PROGRESS、全局/脚本 README、AUDIT、`00.topInfo/*`、`04.RAWDATA/`、`05.results/00–05` 与旧 run；`05.results/lib` 与 `lib/*` 未改。

## 关键实测结果（最终产物）

### Exp1A（`exp1_lod95.csv`；5 `boundary_gt_max`、11 `ok`、0 `boundary_lt_min`、0 `not_estimable`）

- 场景参数（metadata `scenarios` + `simulator_meta_summary` 核对）：clean = tumor_informed/K=16/30 ng/SSCS/wbc_depth=0/κ=None/CHIP 0%；complex = tumor_informed/K=16/30 ng/SSCS/wbc_depth=300（min support 2）/κ=4.0/CHIP prevalence 0.0875/1 clone/sample/VAF log-uniform [0.0005,0.05]。两场景各自用独立校准阴性（10,000）拟合阈值与独立测试阴性（5,000）核对；阳性网格 10 点 × 2,000；阈值严格 `score > threshold`。
- 完整 16 行表见 `README.md` 与 CSV；要点：
  - clean：M1a/M1b `boundary_gt_max`（800 ppm，拟合后外推裁剪，保留 β/`converged=true`）；M2 612.08、M3a 534.46、M3b 534.46、M3c 607.33、M4a 547.24、M4b 586.01 ppm（均 `ok` 且 CI 含点估计）；测试 FPR 0.0094–0.0120 全部在带内；校准 FPR 0.0098–0.0100 ≤ 0.01。
  - complex：M1a/M2/M3a `boundary_gt_max`（800 ppm；边界预检最高梯度检出率 <0.95，β/CI=null、`converged=false`）；M1b 700.21、M3b 220.08、M3c 441.02、M4a 148.96、M4b 134.58 ppm（`ok`，CI 完整）；M3b 稳健 LLR 与 M4a/M4b 的 LoD95 明显低于 M1b/M3c，排序发生翻转。
  - **FPR 越界（2 项，均 complex）**：M1b 测试 FPR=0.0010（5/5000）、M3c 测试 FPR=0.0008（4/5000），低于验收带下界 0.0075；对应校准阈值均为 `0.0`（按固定阈值规则 `k=100`、严格 `>`、并列取保守侧导致校准 FPR 仅 0.0006（6/10000）与 0.0005（5/10000））。未用测试集回调阈值、未换种、未改阈值规则；在 `exp1_lod95.csv notes`（`fpr_test_in_band=false;fpr_band_status=out_of_band`）、`exp1_calibration_fpr.csv`、`exp1_metadata.json exp1a_fpr_band_violations` 与 `exp1_verification.json fpr_band_violations` 中一致记录。
- 边界状态集合与 LoD/CI 空值规则均由 02 核验：`ok` 状态 LoD 在 [10,800] 内、CI 为 null 或有限且 low≤点估计≤high；`boundary_gt_max` LoD=800 且 CI=null；`not_estimable` 与 `boundary_lt_min` 在本次 Exp1A 未出现；`equivalent_vaf_pct = lod95_ppm × 5e-5` 全部校验通过。

### Exp1B（`exp1b_sensitivity.csv`，320 行；162 `boundary_gt_max` / 158 `ok` / 0 `boundary_lt_min` / 0 `not_estimable`）

- 范围：`experiments.exp1.expansion_secondary` 完整网格 `K∈{1,5,16,32,64} × input_ng∈{10,20,30,50} × umi∈{sscs,duplex}` = 40 条件 × 全 8 模型 = 320 行；**无缩减**（`reduction_applied=false`）；clean tumor_informed 基线 `wbc_depth=0, kappa=None`；每条件独立校准阴性 10,000（仅校准阈值，记录于 `exp1_calibration_fpr.csv`，不模拟测试阴性）；阳性 10×2,000；Bootstrap 500 次/行。
- 校准 FPR：320 行全部 ≤0.01（最大 0.01、中位 0.01、40 行为 0.0，系离散得分并列取保守侧所致）；所有行 `threshold_rule_recomputed=true`。
- 分面趋势：`ok` 行数随 K 增加（K=1: 0/64；K=5: 6/64；K=16: 38/64；K=32: 55/64；K=64: 59/64），Duplex `ok` 88/160 高于 SSCS 70/160；低 K/低 input 条件多为 `boundary_gt_max`（800 ppm）。代表条件：K=16/30 ng/SSCS 的 M2/M3a/M3b/M3c/M4a/M4b = 622.9/549.0/549.0/609.2/556.6/610.7 ppm（M1a/M1b `boundary_gt_max`）；K=64/50 ng/Duplex 的 M1a..M4b = 165.7/197.5/46.5/42.1/42.1/45.0/41.9/46.4 ppm；与 Exp1A clean 基线量级一致但使用独立预注册种子（Exp1B 基线为独立校准与阳性队列）。

### 独立核验（`exp1_verification.json`，7/7 passed）

- `exp1a_schema_and_status_rules`、`exp1b_schema_and_status_rules`、`calibration_csv_consistency`：schema/覆盖/状态/CI/等效 VAF/阈值规则/带内标记全部 0 errors。
- `counts_and_probit_recompute`：独立重算全部 336 行 `probit_lod95`（500 Bootstrap、显式种子）与 CSV/notes 一致，status/LoD95/CI/equiv VAF/β/收敛最大绝对差全为 **0.0**（2.43 s）。
- `independent_simulation_scoring_and_cache_equivalence`：Exp1A clean 校准 10,000（seed 208605）+ 测试 5,000（208606）直接 caller 重算 8 模型阈值/FPR 一致；clean 100 ppm 梯度（seed 208709）8 模型检出计数一致；Exp1B 条件 0（K=1/10 ng/SSCS，校准 seed 208904、梯度 209004–209013）8 模型阈值/校准 FPR 与全 10 梯度计数一致；缓存套件 vs 直接 caller（clean/complex n=128，scratch seed 210505/210506）8 模型得分最大差 **0.0**、缓存 calls=2/hits=1、M3b κ 正确（15.63 s）。
- `metadata_artifacts_digests_and_hygiene`：metadata/config/上游产物/场景语义/Exp1B 范围/产物 md5+bytes/PNG+PDF 签名/无 bytecode/part/`99.temp` 卫生通过（0 errors）。
- `fpr_band_reporting_and_seed_protocol`：FPR 越界 2 项与 notes/metadata/校准表一致；800 个生产种子互异、偏移 6001–8999、不重叠 02–05，metadata/counts/校准表/notes 全部符合独立公式（0 errors）。
- 验收字段：`acceptance.core_integrity_all_passed=true`；`acceptance.fpr_test_all_in_band=false`；`acceptance.n_fpr_band_violations=2`；`fpr_band_violations` 列出 complex M1b（0.0010, 5/5000）与 complex M3c（0.0008, 4/5000）。

## 已知问题与边界

- **FPR 越界 2 项（complex M1b/M3c）**：固定阈值规则在离散得分并列时取保守侧，使 complex 校准阴性上超过阈值例数仅 6/10000 与 5/10000，测试 FPR 低于验收带；此结果不阻断产出但已如实记录于 CSV notes、校准表、metadata 与 verification，严格未使用测试集重调阈值或更换种子。下游报告必须说明该越界及其机制原因，不得将其解读为达到目标 FPR（实际低于目标但保守）。
- **边界状态解释**：clean M1a/M1b 为拟合后 LoD 外推 >800 ppm 被裁剪标记 `boundary_gt_max`（保留有限 β、`converged=true`、CI null）；complex M1a/M2/M3a 为响应率边界预检不拟合（β/CI null、`converged=false`）；两者均符合 05 定义。Exp1B 162 行 `boundary_gt_max` 均为网格最高 800 ppm 未达 95% 检出或拟合后外推裁剪；本次无 `not_estimable`/`boundary_lt_min`。
- **Exp1B 基线语义**：Exp1B 仅运行 clean tumor_informed（wbc_depth=0、κ=None）基线，用于 K × input_ng × UMI 敏感性；不包含 complex 干扰场景；不输出测试阴性 FPR（B.3 不含该列），所有阈值仅由每条件独立校准阴性队列拟合。完整配置网格与 8 模型均已执行，无任何缩减；Exp1B 耗时约 509 s，总生产 wrapper 559 s（<10 min，满足目标）。
- **性能优化与等价性**：M4a/M4b 通过阶段内 `SharedFeatureCache` 共享单次 B8 特征提取（LRU max 4，按 obs 数组身份键；Exp1A 每场景 calls=26/hits=14，Exp1B calls=880/hits=440）；M3a/M3b/M3c 以 `batch_size=16` 构建以降低内存带宽开销（结果与默认 `batch_size=256` 及无缓存直接 caller 逐模型最大差 0.0，由 02 独立验证）。未修改 03/04 共享实现、模型文件、特征定义或阈值规则。
- **初始 run 图布局修复**：`20261217_194016-01.run_exp1`（571 s，finished）初版 `exp1b_sensitivity` colorbar 与右侧面板重叠；仅修改 `exp1_figures.py` colorbar 为独立右侧 axes 并重跑得到最终 run `20261217_195134-01.run_exp1`（559 s，finished）。两次生产 CSV/数值完全一致（`exp1_lod95.csv`、`exp1b_sensitivity.csv`、`exp1_calibration_fpr.csv` md5 逐字节相同），counts/metadata 仅生成时间戳不同，图件更新为无重叠版本；初始两 run 六件套保留不改（旧 run manifest 中记录的旧 fig/counts/metadata/verification md5 为当时值）。
- **机器负载/耗时**：共享主机负载波动明显（同期其他阶段任务运行），最终运行 559 s；耗时已记录在 metadata `timings_seconds`（Exp1A 42.41 s、Exp1B 509.23 s）。
- **卫生与边界**：无 `__pycache__`/`.pyc`/`.part`；`99.temp/` 仅 `README.md`（`MPLCONFIGDIR=99.temp/mpl_exp1` 由 01 finally 删除）；stage06 无大矩阵落盘；验证 scratch seeds 210505/210506 仅用于缓存等价抽查、不参与生产结果。

## 修复记录

- 开发期通过小规模 smoke 修复（均在正式生产前）：① 通用行校验器误将 Exp1A 专属 `empirical_fpr_calibration`/状态字段套用到 Exp1B 与校准表行 → 拆分为 `validate_created_rows` 与 `validate_calibration_rows`；② verification 对 Exp1B 误检 `equivalent_vaf_pct` 换算（B.3 无该列）→ 按列是否存在于解析结果决定是否检查；③ probit 复算比较器对字符串状态字段误走浮点比较 → 字符串/布尔字段精确比较；④ `exp1_seeds` 偏移范围校验误用绝对种子 → 改为校验偏移；⑤ 阶段模块按 400 行/80 行函数规范拆分（`exp1_common`/`exp1_schema`、`exp1_verify_*` 等）。
- 生产后修复：初版 `exp1b_sensitivity` colorbar 布局与面板重叠（初始 run `20261217_194016-01.run_exp1`）→ 仅调整 `exp1_figures.plot_exp1b_sensitivity` 使用独立右侧 `colorbar_axes`，重跑 01 与 02（最终 run `20261217_195134-01.run_exp1` / `20261217_200058-02.verify_exp1`）；数值产物逐字节复现，旧 run 全部保留留痕。

## 下游注意

- `09.report_figures` 只读 `05.results/06.exp1_benchmark/` 稳定路径的 CSV/JSON/PNG/PDF，不读取 `runs/` 内部临时文件；图已带日期（2026-12-17）与配置快照 md5。
- Exp1A 主表 16 行完整，complex M1b/M3c 测试 FPR 越界必须在报告与图表解读中显式说明（低于验收带，因固定阈值规则的离散并列保守侧）；不得用测试集回调阈值或换种重算，也不得把 `boundary_gt_max` 的 800 ppm 解读为精确检出限（仅为网格上限裁剪/边界标记）。Exp1A complex 中 M3b/M4a/M4b 的 `ok` LoD95 与 CI 可直接引用。
- Exp1B 仅 clean 基线（wbc_depth=0、κ=None）、无缩减、仅校准 FPR；不要把 Exp1B 与 Exp1A complex 直接混淆；需要复算时用 `exp1_counts.json` 对应 `detected_counts`/`n_per_grid`/`probit_seed` 调用 `lib.evaluation.probit_lod95`。
- 种子与阈值：所有生产种子已预注册并记录于 `exp1_metadata.json`（Exp1A 分 regime/model，Exp1B 分 40 条件）；不得把验证 scratch seeds（210505/210506）当作生产种子复用；下游新实验须按自身阶段保留偏移派生新种子。
- 不得修改本阶段稳定产物、metadata/verification 与旧 run；若需重跑，使用同一 wrapper 命令（见 README），保留旧 run 不改；共享库与前序 00–05 产物保持只读。
