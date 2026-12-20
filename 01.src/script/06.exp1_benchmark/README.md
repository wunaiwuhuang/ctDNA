# 06.exp1_benchmark

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.3–§2.4、§3、§7、附录 B.2–B.3
最近更新：2026-12-17（T-EXP1-001，已完成）

## 目的

生产运行实验一：**Exp1A 主实验**（Tumor-informed 标准基准下 8 个判读模型在 clean 与 complex 两场景的独立校准/测试 FPR、Probit LoD95、500 次 Bootstrap 95% CI、边界状态与等效 VAF）与 **Exp1B 次要敏感性扩展**（配置网格 K × input_ng × UMI，8 模型全量，clean tumor-informed 基线）。全部复用 02–05 共享库与上游产物，不修改任何共享库、阈值规则、模型或前序阶段产物。

## 输入

- 上游阶段（只读）：
  - `02.simulator`：`load_simulator` / `Simulator.simulate`（obs 五键 `D,n,e_hat,c,keep`；真值不进入打分）。
  - `03.callers`：`build_statistical_caller`、`MODEL_IDS`、`fit_threshold_from_scores`、`THRESHOLD_RULE_DESCRIPTION`；严格阈值判定 `score > threshold`。M3b 按场景显式传 κ（clean→`None` 即 Binomial；complex→`4.0` 即 Beta-Binomial）。
  - `04.features_ml`：`make_b8_feature_fn`、`load_trained_m4_callers(kappa=scenario_kappa)`（clean→`None`，complex→`4.0`）；M4a/M4b 仅经 `MLCaller` 接收 obs 五键。
  - `05.evaluation`：`load_evaluation_config`、`exp1_scenario`、`evaluate_calibration_and_test`、`probit_lod95`（Bootstrap CI/边界状态/等效 VAF）、`LOD_STATUSES`、`require_project_and_run_dirs`。
- 配置与治理快照（生产前于 `exp1_schema.py` 锁定并核对，全部一致）：
  - `paths_hku-sbms-spgpu.yaml` md5 `4594b9f9b03b00a017d561d5a97e8623`
  - `pipeline.yaml` md5 `972b5590a4537c1166b98d1e0caacfca`
  - `05.results/01.priors/priors.json` md5 `e3f7bd694df2d0b14adb172853525410`
  - workflow v1 md5 `44e5e1930de3419668e700f597146728`
  - 上游产物 md5：`03.callers/callers_validation.json` `2ef8ba823862c58c4396bd1824f88bfc`；`04.features_ml/model_metadata.json` `c9acc2624f41bb9ee1f33b8967d314b8`；`features_ml_validation.json` `3e24d129f63733c16b1477dc4a11dac6`；`m4a_logreg.pkl` `2f28af5ec79905f9076c89932ddb93aa`；`m4b_xgb.json` `1b30ec57c4454eaca494de424d6efbe4`；`05.evaluation/evaluation_validation.json` `967da1b5fcc58a48908af70126c69a86`；`evaluation_verification.json` `9ed6d1a88e09969ed3cc2d197059ba68`。
- 阶段专用非共享 helper 位于本目录 `exp1_*.py`（不修改 `01.src/script/lib/`）：见下表。

## 输出

稳定产物（`05.results/06.exp1_benchmark/`；无大矩阵落盘）：

| 产物 | 内容 | md5 | 字节 | 行数 |
|---|---|---|---:|---:|
| `exp1_lod95.csv` | Exp1A 主表，严格 workflow 附录 B.2 的 22 列 × 16 行（8 模型 × clean/complex） | `5b38dade787b10b8d84af2fe4a584a62` | 9,179 | 16 数据行（+表头） |
| `exp1b_sensitivity.csv` | Exp1B 敏感性表，严格附录 B.3 的 11 列 × 320 行（40 条件 × 8 模型） | `9ab0fbb2a8dfba6f3dc609c3088b3312` | 97,732 | 320（+表头） |
| `exp1_calibration_fpr.csv` | 补充校准/测试 FPR 汇总（Exp1A 16 行 + Exp1B 320 行 = 336 行；含阈值、阈值规则、种子、带内标记） | `468a0d9443ba7995ad181d3395e36afa` | 112,908 | 336（+表头） |
| `exp1_counts.json` | 每行阳性梯度的 `detected_counts`/`n_per_grid`/`probit_seed`（Exp1A 16 + Exp1B 320），供独立复算 | `ce0c7300a88cb76f0fc9a9bc7ec62c43` | 252,400 | — |
| `exp1_lod95.png` / `.pdf` | Exp1A clean vs complex LoD95 对比图（CI 误差棒、边界/不可估计标记、日期与配置快照脚注） | `f3a9bc34dde2d8c34e70295bc675580e` / `a2e39560110840ec7d5156d1b002ca75` | 45,976 / 25,152 | — |
| `exp1b_sensitivity.png` / `.pdf` | Exp1B 分面热图（8 模型 × 2 UMI 共 16 面板；K × input_ng；log10 LoD95 颜色与数值/状态标注） | `bbf25493e45b49bb03c8e10c119dd49c` / `e658ceff9b6f5eb40a0e8570bbe9978e` | 169,443 / 40,303 | — |
| `exp1_metadata.json` | 配置/上游 md5、场景与模拟器 meta 摘要、评估参数、种子表（Exp1A + Exp1B 40 条件）、缓存统计、耗时、校准汇总、FPR 越界记录、产物 md5/bytes/rows | `5e728fda61b4a789fa4bc4f397179854` | 70,582 | — |
| `exp1_verification.json` | 02 独立核验：7/7 checks passed、`all_passed=true`、CSV/metadata/counts/图 md5/bytes、FPR 越界列表、验收字段 | `c5b164bf4a68305c5c8af7bf5b0a9248` | 10,226 | — |

- CSV 空值写空字段（无 `NaN`/`Inf` 字面量）；数值以 Python `repr` 往返精度输出；`probit_converged` 写 `true`/`false`。
- `exp1_metadata.json` 记录除自身外全部产物的 md5/bytes/rows；`exp1_verification.json` 记录 metadata 与全部稳定产物（含自身之外）的 md5/bytes。

## run 记录（`runs/`，六件套 + artifacts + manifest；日志在 `01.src/logs/`）

| run_id | 脚本 | 耗时 | 状态 | 产物/说明 |
|---|---|---:|---|---|
| `20261217_195134-01.run_exp1` | `01.run_exp1.py` | 559 s（内部生产 556.17 s：Exp1A 42.41 s + Exp1B 509.23 s） | finished / exit 0 | **最终生产 run**；日志 `01.src/logs/20261217_195134-06.exp1_benchmark-01.run_exp1.log`；manifest 9 产物 |
| `20261217_200058-02.verify_exp1` | `02.verify_exp1.py` | 20 s | finished / exit 0 | **最终核验 run**；日志 `01.src/logs/20261217_200058-06.exp1_benchmark-02.verify_exp1.log`；`exp1_verification.json`（md5 `c5b164bf...`，10,226 B） |
| `20261217_194016-01.run_exp1`（初始 run，保留） | `01.run_exp1.py` | 571 s | finished / exit 0 | 首次生产运行：数值/CSV/md5 与最终一致（`exp1_lod95.csv`、`exp1b_sensitivity.csv`、`exp1_calibration_fpr.csv` md5 相同），但 Exp1B 热图 colorbar 与右侧面板重叠；仅修复绘图 colorbar 布局（`exp1_figures.py`）后重跑得到最终 run；旧 run 六件套保留不改 |
| `20261217_195015-02.verify_exp1`（初始 run，保留） | `02.verify_exp1.py` | 20 s | finished / exit 0 | 初始 run 的核验（7/7 passed）；对应的旧 `exp1_metadata.json`/`exp1_counts.json`/图/`exp1_verification.json` md5（如旧 verification `07311e8e...`、旧 metadata `11c9800b...`）已由最终 run 产物覆盖，旧 run manifest 保留其当时记录 |

无 failed run。所有 wrapper run `meta.txt` 均记录 `paths_md5=4594b9f9...`、`pipeline_md5=972b5590...`、`workflow_md5=44e5e193...`、`seed=202604`、解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18；numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / xgboost 3.4.2 / yaml 6.0.5 / matplotlib 3.11.2）。

## 脚本与阶段专用 helper

阶段脚本（唯一入口 `run_wrapper.sh 06.exp1_benchmark <script>`）：

| 脚本 | 行数 | 作用 |
|---|---:|---|
| `01.run_exp1.py` | 133 | 加载配置、在项目临时目录设置 `MPLCONFIGDIR` 并在 finally 清理；运行 `run_production`；打印 Exp1A 每行结果、FPR 越界、Exp1B 范围/耗时/状态计数/缓存统计/产物 md5；结构性错误非零退出（FPR 越界仅记录不阻断）。 |
| `02.verify_exp1.py` | 115 | 独立核验稳定产物（7 项 checks）、写 `exp1_verification.json` 与 `$RUN/artifacts.txt`、打印检查结果/FPR 越界/摘要/产物 md5；任一核心 check 失败非零退出（FPR 越界以 `fpr_band_violations` 列出，不伪造通过）。 |

阶段专用非共享 helper（均在 `01.src/script/06.exp1_benchmark/`，不修改共享 `lib/*`，全部 ≤400 行、公开函数/类有 docstring、无裸 assert/分号/硬编码绝对路径）：

| 模块 | 行数 | 用途 |
|---|---:|---|
| `exp1_common.py` | 195 | `StageError`、严格 CSV 格式化/原子写入/读取、notes 拼接、有限性检查、临时目录安全清理 |
| `exp1_schema.py` | 191 | 三类表列 schema（B.2/B.3/校准表）、治理与上游 md5 锁定校验、stage06 目录解析、产物记录、环境版本、模拟器 meta 摘要 |
| `exp1_seeds.py` | 230 | 预注册种子派生（Exp1A/Exp1B，偏移 6001–8999）与配置网格解析（K → input_ng → UMI 顺序） |
| `exp1_models.py` | 215 | 统一 8 模型套件：统计 caller（M3a/M3b/M3c `batch_size=16`；M3b 显式场景 κ）+ `load_trained_m4_callers(kappa=...)` + M4a/M4b 共享 B8 LRU 特征缓存（最多 4 项，按 obs 数组身份键）；`score_all`/`calibrate_only`/`calibrate_and_test` |
| `exp1_exp1a.py` | 287 | Exp1A 两场景：独立校准/测试阴性模拟、`evaluate_calibration_and_test`、共享阳性批次打分、`probit_lod95`、构造 B.2 行/计数/校准/越界记录 |
| `exp1_exp1b.py` | 279 | Exp1B 全网格 40 条件：独立校准阴性拟合阈值（`fit_threshold_from_scores`）、阳性批次打分、`probit_lod95`、B.3 行/校准行/计数/耗时 |
| `exp1_metadata.py` | 231 | `exp1_counts.json`、`exp1_calibration_fpr.csv` 行与 `exp1_metadata.json` 构建（provenance/场景/种子/结果/缓存/耗时） |
| `exp1_figures.py` | 296 | Agg 渲染 `exp1_lod95` 与 `exp1b_sensitivity`（PNG+PDF 原子写出，带日期/配置快照/状态标注） |
| `exp1_runner.py` | 298 | 生产编排：治理校验、运行 Exp1A/Exp1B、写前结构校验、CSV/counts/图/metadata 原子写出、artifacts 登记 |
| `exp1_verify.py` | 242 | 核验编排与 payload（checks/summary/fpr_band_violations/acceptance/artifact digests） |
| `exp1_verify_parse.py` | 296 | 独立 CSV 严格解析（拒绝 NaN/Inf 字面量）、B.2/B.3 行解析、LoD/CI/状态/等效 VAF 规则 |
| `exp1_verify_tables.py` | 314 | 三张 CSV 的 schema/覆盖/数值/状态/带内标记一致性检查 |
| `exp1_verify_probit.py` | 239 | 从 `exp1_counts.json` 独立重算全部 336 行 `probit_lod95` 并与 CSV/notes 种子比对 |
| `exp1_verify_meta.py` | 375 | metadata 配置/场景/Exp1B 范围/产物 md5/图签名/工作区卫生检查 |
| `exp1_verify_seed_impl.py` | 145 | 独立预期种子偏移公式、metadata 种子表核对、唯一性与不重叠范围检查 |
| `exp1_verify_seeds.py` | 299 | FPR 带内标记/越界清单与 notes/metadata/校准表一致性、CSV/notes/校准表/counts 种子互查 |
| `exp1_verify_spot.py` | 326 | 独立抽查：Exp1A clean 校准/测试（10k/5k）与 100 ppm 梯度重模拟打分、Exp1B 条件 0（K=1/10ng/SSCS）校准与全 10 梯度重算、缓存 vs 直接 caller 等价（clean/complex n=128） |

共 19 个 Python 文件（2 个阶段脚本 + 17 个 helper），合计 4,706 行；`01.src/script/lib/` 未新增或修改任何文件。

## 场景语义与模型/阈值约定

- **Exp1A clean**：`exp1_scenario(pipeline,"clean")` → `tracking_mode=tumor_informed`、`regime=clean`、`K=16`、`input_ng=30.0`、`umi_mode=sscs`、`wbc_depth=0`、`kappa=None`；模拟器 meta：CHIP 患病率 `0.0`、`max_clones=1`、VAF 范围 `[0.0005,0.05]`（未触发）、WBC 深度 0、无过离散。M3b κ=`None`（Binomial）。每模型独立校准阈值（cal n=10,000，TF=0，seed `208605`）与独立测试阴性队列（n=5,000，TF=0，seed `208606`）经 `evaluate_calibration_and_test` 核对；阳性网格 10 点 × n=2000。
- **Exp1A complex**：`tracking_mode=tumor_informed`、`regime=complex`、`K=16`、`input_ng=30.0`、`umi_mode=sscs`、`wbc_depth=300`、`kappa=4.0`；模拟器 meta（实际记录于 `exp1_metadata.json scenarios.complex.simulator_meta_summary`）：CHIP 患病率 `0.0875`（8.75%）、每样本最多 1 个 CHIP 位点、CHIP VAF 为 log-uniform `[0.0005,0.05]`、机制化 WBC 300x（最小支持 2）、Beta-Binomial κ=4.0。M3b κ=`4.0`；M4a/M4b `load_trained_m4_callers(kappa=4.0)`。独立校准 seed `208607`（10,000）与测试 seed `208608`（5,000）；阳性网格同 10 点 × n=2000。
- **阈值规则**：严格复用 03 固定规则（`k=floor(target_fpr*N)`；`k<=0` 取 `max(null_scores)`；否则升序 `[N-k-1]`；预测严格 `score > threshold`），所有行 `threshold_rule` 存完整规则字符串；Exp1A 用 `evaluate_calibration_and_test`（阈值只由校准阴性拟合，测试集只用于验证 FPR），Exp1B 用 `caller.fit_threshold_from_scores(cal_scores, target_fpr)` 并对规范规则复算一致。`target_fpr=0.01`、验收带 `[0.0075,0.0125]`。
- **阳性 LoD 网格**：`global.lod_grid_primary_ppm=[10,20,35,50,75,100,150,200,400,800]`（10 点，TF=0 不进入 Probit）；每梯度 `n_eval_per_grid=2000`；每个 regime/条件/梯度独立 seed 模拟；同一模拟批次供 8 模型共同打分；`probit_lod95(tf_ppm, detected_counts, n_per_grid=2000, bootstrap_iters=500, seed=派生显式 seed)`；`equivalent_vaf_pct = lod95_ppm * 1e-6 * 0.5 * 100`。
- **缓存/等价性**：`build_model_suite` 中 M4a/M4b 共享一个 B8 特征缓存（`SharedFeatureCache`，LRU 最多 4 项，按五键数组合并身份键；缓存仅保存 B8 矩阵），M3a/M3b/M3c 使用 `batch_size=16` 以改善缓存局部性；统计模型与 M4 的连续得分与默认 batch/无缓存直接 caller 在 clean/complex 小批次上逐模型最大绝对差 **0.0**（02 核验独立确认）；统计模型、阈值规则、特征定义与模型文件均未改动。

## 预注册种子表（运行前固定，未因结果更换种子或回调阈值）

`project.seed=202604`；stage06 保留偏移 `6001–8999`。全部 800 个生产种子互异，且与 02（偏移 0–2、9001–9003）、03（3001–3003）、04（4001–4021）、05（5003–5014）不重叠（02 核验核对并确认）。

- **Exp1A clean**：校准 `208605`（+6001）、测试 `208606`（+6002）；阳性梯度 seed `208704+g`（+6100+g，g=0..9 → 208704–208713）；Probit seed 按 `MODEL_IDS` 顺序 `M1a..M4b` = `208744+m`（+6140+m → 208744–208751）。
- **Exp1A complex**：校准 `208607`（+6003）、测试 `208608`（+6004）；阳性梯度 seed `208724+g`（+6120+g → 208724–208733）；Probit seed `208754+m`（+6150+m → 208754–208761）。
- **Exp1B**：条件顺序 `K_grid=[1,5,16,32,64]` 外层 × `input_ng_grid=[10.0,20.0,30.0,50.0]` 中层 × `umi_modes=[sscs,duplex]` 内层，共 40 个条件（索引 c=0..39）。校准 seed `208904+c`（+6300+c → 208904–208943）；阳性梯度 seed `209004+c*10+g`（+6400+c*10+g → 209004–209403）；Probit seed `209504+c*8+m`（+6900+c*8+m → 209504–209823）。逐条件完整种子表见 `exp1_metadata.json seeds.exp1b.conditions`（含 `positive_seeds` 10 个与 `probit_seeds` 8 个）。
- **核验专用临时 seed**：`210505`（base+7901，complex 缓存等价批次）与 `210506`（base+7902，clean 缓存等价批次），仅用于 02 独立缓存等价检查，不属于生产结果种子。

## Exp1B 实际运行范围

- 配置网格 **完整执行，无任何缩减**：`K_grid=[1,5,16,32,64]` × `input_ng_grid=[10.0,20.0,30.0,50.0]` × `umi_modes=[sscs,duplex]` = **40 条件**；每条件全 **8 模型** → **320 行**（`metadata.exp1b_scope.reduction_applied=false`）。
- 场景：**clean tumor-informed 基线** `tracking_mode=tumor_informed`、`regime=clean`、`wbc_depth=0`、`kappa=None`（M3b κ=`None`）作为敏感性基线（与 Exp1A complex 无关）。
- 每条件：独立校准阴性队列 `n_calibration_null=10000`（TF=0，拟合 8 模型阈值并记录校准 FPR/阈值到 `exp1_calibration_fpr.csv`，不模拟测试阴性集）；阳性主网格 10 点 × `n_eval_per_grid=2000`；Probit Bootstrap 500 次/行。
- 总模拟样本量约 400,000 校准阴性 + 800,000 阳性；Exp1B 内部耗时 **509.23 s**（含 40 条件模拟/打分/Probit；全部模型共享每条件模拟批次与 B8 缓存），Exp1A 42.41 s，总生产 556.17 s（wrapper 559 s）。

## 关键结果摘要（最终产物实测）

### Exp1A（`exp1_lod95.csv`，16 行；5 `boundary_gt_max` / 11 `ok` / 0 `boundary_lt_min` / 0 `not_estimable`）

| regime | model | 阈值 τ | 校准 FPR（fp/10000） | 测试 FPR（fp/5000） | 带内 | LoD95 ppm | 95% CI ppm | status | 等效 VAF % |
|---|---|---:|---:|---:|---|---:|---|---|---:|
| clean | M1a | 1.88807340 | 0.0100（100） | 0.0094（47） | 是 | 800.00 | null | `boundary_gt_max` | 0.040000 |
| clean | M1b | 0.52687169 | 0.0100（100） | 0.0114（57） | 是 | 800.00 | null | `boundary_gt_max` | 0.040000 |
| clean | M2 | 4.38887134 | 0.0100（100） | 0.0116（58） | 是 | 612.08 | [582.93, 638.74] | `ok` | 0.030604 |
| clean | M3a | 4.56995775 | 0.0100（100） | 0.0112（56） | 是 | 534.46 | [510.67, 556.00] | `ok` | 0.026723 |
| clean | M3b | 4.56998565 | 0.0100（100） | 0.0112（56） | 是 | 534.46 | [511.92, 558.07] | `ok` | 0.026723 |
| clean | M3c | 2.82260894 | 0.0100（100） | 0.0110（55） | 是 | 607.33 | [580.41, 637.56] | `ok` | 0.030366 |
| clean | M4a | 0.85138333 | 0.0100（100） | 0.0120（60） | 是 | 547.24 | [524.33, 573.49] | `ok` | 0.027362 |
| clean | M4b | 0.87137567 | 0.0098（98） | 0.0112（56） | 是 | 586.01 | [558.50, 611.55] | `ok` | 0.029300 |
| complex | M1a | 70.9096881 | 0.0100（100） | 0.0096（48） | 是 | 800.00 | null | `boundary_gt_max` | 0.040000 |
| complex | M1b | 0.0 | 0.0006（6） | 0.0010（5） | **否（低于带下界）** | 700.21 | [679.50, 721.88] | `ok` | 0.035010 |
| complex | M2 | 61.2640026 | 0.0100（100） | 0.0100（50） | 是 | 800.00 | null | `boundary_gt_max` | 0.040000 |
| complex | M3a | 138.963841 | 0.0100（100） | 0.0098（49） | 是 | 800.00 | null | `boundary_gt_max` | 0.040000 |
| complex | M3b | 8.81103049 | 0.0100（100） | 0.0086（43） | 是 | 220.08 | [211.92, 228.23] | `ok` | 0.011004 |
| complex | M3c | 0.0 | 0.0005（5） | 0.0008（4） | **否（低于带下界）** | 441.02 | [425.50, 458.42] | `ok` | 0.022051 |
| complex | M4a | 0.87614545 | 0.0100（100） | 0.0084（42） | 是 | 148.96 | [143.46, 155.09] | `ok` | 0.007448 |
| complex | M4b | 0.57713651 | 0.0100（100） | 0.0094（47） | 是 | 134.58 | [130.00, 140.50] | `ok` | 0.006729 |

- **FPR 越界（如实记录，未用测试集回调阈值/换种）**：complex 场景 **M1b** 与 **M3c** 的测试 FPR（0.0010、0.0008）低于验收带下界 0.0075；归类为 `fpr_band_violations`（`exp1_metadata.json`、CSV `notes`、`exp1_verification.json` 三处一致）。原因：complex 校准阴性集含 CHIP 干扰，M1b（第二位点统计量）与 M3c（截尾 LLR）得分离散且大量为 0，按 03 固定阈值规则（`k=100`、严格 `score > threshold`、并列取保守侧）阈值落到 `0.0`，校准告警 FPR 实际仅 0.0006/0.0005（6/5 例超阈值），测试集随之显著低于目标。这是固定阈值规则与离散得分并列的预期保守行为，非实现错误；按治理要求不回填阈值、不更换种子。
- **边界/收敛**：clean M1a/M1b 与 complex M1a/M2/M3a 为 `boundary_gt_max`（网格最高 800 ppm 仍未达 95% 检出或拟合后 LoD 外推超网格被裁剪到 800 ppm；其中 clean M1a/M1b 保留有限 β 诊断且 `probit_converged=true`，complex M1a/M2/M3a 由边界预检（最高梯度检出率 <0.95）直接标记，β/CI 为 null、`probit_converged=false`）；complex M1b/M3c 的 `ok` LoD 与 CI 完整。
- **主要方向性观察（描述性，非验收断言，遵循 D011）**：clean 下各路 LoD95 约 534–800 ppm，M3a/M3b 最低（534.46 ppm，M3a 与 M3b 在 clean κ=None 下网格检出计数一致）；complex 干扰使单点/联合模型 M1a/M2/M3a 抬升至 `boundary_gt_max`，M3b 稳健 LLR 与 M4a/M4b 的 LoD95 明显降至 220.08/148.96/134.58 ppm，排序发生翻转；M4a/M4b 在复杂场景表现最佳（M4b 134.58 ppm）。

### Exp1B（`exp1b_sensitivity.csv`，320 行；162 `boundary_gt_max` / 158 `ok`）

- 按 K：K=1 全部 64 行 `boundary_gt_max`（最低 10 ng 等条件检出不足）；K=5 `ok` 6/64；K=16 `ok` 38/64；K=32 `ok` 55/64；K=64 `ok` 59/64。按 UMI：SSCS `ok` 70/160、Duplex `ok` 88/160（Duplex 低错误率使更多条件落入网格内可估计）。
- 代表性条件（`boundary_gt_max` 以 `>` 标记为 800 ppm）：
  - K=16, 30 ng, SSCS（敏感性基线）：M1a `>800`、M1b `>800`、M2 622.9、M3a 549.0、M3b 549.0、M3c 609.2、M4a 556.6、M4b 610.7 ppm（与 Exp1A clean 独立种子下的 612.1/534.5/534.5/607.3/547.2/586.0 一致量级，差异来自独立预注册种子）。
  - K=16, 30 ng, Duplex：M1a 686.8、M1b 799.3、M2 250.0、M3a 238.8、M3b 238.8、M3c 261.9、M4a 238.4、M4b 241.2 ppm。
  - K=64, 50 ng, SSCS：M1a 573.5、M1b 342.3、M2 153.4、M3a/M3b 122.0、M3c 124.5、M4a 120.9、M4b 131.9 ppm。
  - K=64, 50 ng, Duplex：M1a 165.7、M1b 197.5、M2 46.5、M3a/M3b 42.1、M3c 45.0、M4a 41.9、M4b 46.4 ppm。
- 校准 FPR（Exp1B，320 行，仅校准阴性）：全部 ≤0.01（最大 0.01，中位 0.01，40 行因离散并列取 0.0）；`notes` 记录 `calibration_seed`/`probit_seed`/阈值/校准 FPR；无测试阴性集 FPR（B.3 不要求）。

## 图说明

- `exp1_lod95.png/.pdf`：8 模型 × clean（蓝）/ complex（橙）LoD95 对比；log 纵轴；误差棒为 500 次 within-grid Bootstrap 95% CI（仅 `ok` 且成功时有）；标记形状区分状态（`ok` 圆、`boundary_gt_max` 空心三角、`boundary_lt_min` 空心倒三角、`not_estimable` ×）；点旁标注 LoD95 数值；底部含生成日期、`seed=202604`、pipeline/workflow/paths md5 前 12 位、target FPR=0.01、验收带与 bootstrap 次数。
- `exp1b_sensitivity.png/.pdf`：8 模型 × 2 UMI 共 16 个分面热图（4×4 排列）；面板内行=K、列=input_ng；颜色为 `log10(LoD95 ppm)`（固定色标 10–800 ppm）；单元文字为 LoD95 数值并附状态后缀（`+` = `boundary_gt_max` 裁剪到 800 ppm，`-` = `boundary_lt_min`，`NE` = `not_estimable`，无后缀 = `ok`）；右侧独立 colorbar；底部含生成日期与配置快照。图件均以 Agg 渲染，`MPLCONFIGDIR` 仅指向项目内 `99.temp/mpl_exp1` 并在 01 运行 finally 清理。

## 独立核验摘要（`exp1_verification.json`，7/7 checks passed，`all_passed=true`）

1. `exp1a_schema_and_status_rules`：22 列名/顺序严格一致、16 行完整、模型/场景覆盖完整、无 NaN/Inf、`threshold_rule` 与 05 导出规则一致、状态集合合法、LoD/CI/等效 VAF/β/收敛规则与 FPR 带内 notes 一致（0 errors）。
2. `exp1b_schema_and_status_rules`：11 列名/顺序严格一致、320 行、配置 40 条件 × 8 模型全覆盖（无重复/缺失）、LoD/CI/状态规则一致（0 errors）。
3. `calibration_csv_consistency`：336 行校准表 schema/阈值规则/校准 FPR≤target/Exp1A 带内标记/Exp1B 测试字段为空一致（0 errors）。
4. `counts_and_probit_recompute`：从 `exp1_counts.json` 独立重算全部 **336 行**（16 Exp1A + 320 Exp1B）`probit_lod95`（显式种子、500 Bootstrap），与 CSV 的 status/LoD95/CI/等效 VAF/β/收敛及 notes 中 probit seed 全部一致，最大绝对差 **0.0**（耗时 2.43 s）。
5. `independent_simulation_scoring_and_cache_equivalence`：独立重模拟 Exp1A clean 校准 10,000（seed 208605）+ 测试 5,000（208606）直接 caller 复算 8 模型阈值/FPR 全部一致；重模拟 clean 100 ppm 梯度（seed 208709）8 模型检出计数与 counts 逐项一致；重模拟 Exp1B 条件 0（K=1, 10 ng, SSCS；seed 208904 校准 + 209004–209013 梯度）8 模型阈值/校准 FPR 与全 10 梯度计数一致；生产缓存套件 vs 无缓存直接 caller（clean/complex n=128，scratch seeds 210505/210506）8 模型得分最大绝对差 **0.0**，缓存统计 calls=2/hits=1 且 M3b κ 正确（耗时 15.63 s）。
6. `metadata_artifacts_digests_and_hygiene`：metadata schema/config/上游 md5/场景与 Exp1B 范围语义/行数/耗时/状态计数/9 项产物 md5+bytes/PNG/PDF 签名/无 `__pycache__`/`.pyc`/`.part`/`99.temp` 卫生全部通过（0 errors）。
7. `fpr_band_reporting_and_seed_protocol`：Exp1A 测试 FPR 带内判定与 notes/metadata/校准表一致；`fpr_band_violations` 精确列出 2 项（complex M1b、complex M3c）；800 个生产 seed 互异、位于偏移 6001–8999、与 02–05 保留范围不重叠，metadata/counts/校准表/CSV notes 中种子全部匹配独立公式（0 errors）。
- 验收字段：`acceptance.core_integrity_all_passed=true`；`acceptance.fpr_test_all_in_band=false`、`acceptance.n_fpr_band_violations=2`（如实反映越界，不伪造通过；详见上表与 `fpr_band_violations`）。

## 环境调用方式

生产运行经 `run_wrapper.sh`，显式设置 `PYTHONDONTWRITEBYTECODE=1` 与项目内 `MPLCONFIGDIR`（01 脚本 finally 自动清理 `99.temp/mpl_exp1`）：

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp1" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 06.exp1_benchmark 01.run_exp1.py
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp1" \
  PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 06.exp1_benchmark 02.verify_exp1.py
```

## 下游使用约定（07–09）

- 只读取本目录稳定路径的 `exp1_lod95.csv`、`exp1b_sensitivity.csv`、`exp1_calibration_fpr.csv`、`exp1_counts.json`、`exp1_metadata.json` 与图；不要依赖 `runs/` 内临时文件（06 的旧 run 仅作留痕）。
- `exp1_lod95.csv` 列顺序严格为 workflow 附录 B.2 的 22 列；`lod95_status` 边界/不可估计时空值为 CSV 空字段；`not_estimable` 时 LoD/CI 均为空；`boundary_gt_max`/`boundary_lt_min` 的 LoD 固定为网格端点 800/10 ppm 且 CI 为空；`equivalent_vaf_pct=lod95_ppm×5e-5`。
- Complex 场景 M1b/M3c 的测试 FPR 低于带下界是固定阈值规则下校准阴性得分离散并列所致，报告/汇总必须如实说明，不得回填阈值或换种重算；Exp1B 仅 clean 基线、仅校准阴性阈值（无测试 FPR 列）。
- 复算或作图统一用 `exp1_counts.json` 中的 counts/seed 调用 `lib.evaluation.probit_lod95` 即可逐位复现；M3b 语义 clean→`None`、complex→`4.0`；M4 使用 `load_trained_m4_callers(kappa=scenario_kappa)`；判读器/特征只传 obs 五键。
- 不得修改本阶段稳定产物、metadata/verification/旧 run 或前序 00–05 产物；`09.report_figures` 直接引用本目录表/图与 `exp1_verification.json` 的 `fpr_band_violations`。

## 当前状态（2026-12-17）

**已完成**（T-EXP1-001）：19 个阶段 Python 文件（2 脚本 + 17 个阶段专用 helper）；最终 wrapper runs `20261217_195134-01.run_exp1`（559 s，finished/exit 0）与 `20261217_200058-02.verify_exp1`（20 s，finished/exit 0）；9 项稳定产物 + 核验 JSON 落盘并可追溯 md5/bytes；Exp1A 16 行（8 模型 × clean/complex，LoD95+CI/边界状态完整，14/16 测试 FPR 在带内，2 项 complex 越界如实记录）；Exp1B 全配置网格 40 条件 × 8 模型 = 320 行（无缩减，509 s）；独立核验 7/7 passed（336 行 probit 复算差 0、缓存等价差 0、独立重模拟与种子协议通过）；`validate_project.py` 0 failed / 0 warnings；`99.temp/` 仅 `README.md`。下一阶段为 `07.exp2_chip_filter`、`08.exp3_fn_attribution` 与 `09.report_figures`。
