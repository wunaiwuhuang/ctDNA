# 03.callers · AUDIT

- 流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
- 状态：**已完成**（2026-12-17，T-CALL-001）
- 最近审计：2026-12-17

## 脚本与 run 清单

| 脚本 | 行数 | 用途 | 最近 run | 耗时 | 状态 |
|---|---:|---|---|---:|---|
| `01.validate_callers.py` | 186 | 运行 12 项验证（6 模型独立校准/测试 FPR、阈值协议、阈值规则、接口一致性、M3b κ/binomial、M3c 极端用例、M1a/M1b、零/边界、keep 掩码/隔离、异常输入、`MLCaller` 适配器）并写 `callers_validation.json` | `20261217_173509-01.validate_callers` | 8 s | finished / exit 0 / 日志 `01.src/logs/20261217_173509-03.callers-01.validate_callers.log` |
| `02.verify_callers.py` | 169 | 独立核验 validation JSON（schema/config md5/必需 check/6 模型 FPR/边界证据）并做 n=200 K=8 固定 seed 独立冒烟（阈值重算、predict 一致性、非法输入、观测隔离），写 `callers_verification.json` | `20261217_173521-02.verify_callers` | 2 s | finished / exit 0 / 日志 `01.src/logs/20261217_173521-03.callers-02.verify_callers.log` |

共享实现：`01.src/script/lib/callers*.py` 共 17 个模块（`callers.py` 87、`callers_common.py` 236、`callers_config.py` 243、`callers_base.py` 234、`callers_midp.py` 214、`callers_m3_core.py` 259、`callers_m3.py` 314、`callers_validation.py` 237、`callers_validation_models.py` 368、`callers_validation_rules.py` 169、`callers_validation_cases.py` 299、`callers_validation_invalid.py` 190、`callers_validation_ml.py` 271、`callers_verification.py` 329、`callers_verify_smoke.py` 292，另 2 个阶段脚本 186/169；合计 4,097 行）；全部文件 ≤400 行、所有函数与 `main()` ≤80 行、公开接口有 docstring、生产校验抛 `CallerError`（I/O 辅助沿用 `SimulatorError`）、无裸 assert、无分号拼接、无硬编码绝对路径。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 输入配置 | `pipeline.yaml` md5 `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410` | 两 run `meta.txt` 与 `callers_validation.json.config` 记录相同 md5；`callers_verification.json` 校验当前 config md5 一致 | 一致 |
| 主产物 | `05.results/03.callers/callers_validation.json` | md5 `2ef8ba823862c58c4396bd1824f88bfc`，**19,749 字节**；12/12 checks passed、`all_passed=true`；schema_version 1.0、environment（Python 3.11.18 / numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / yaml 6.0.5）、seed 202604、config/validation_spec/checks/summary 完整 | 通过 |
| 核验产物 | `05.results/03.callers/callers_verification.json` | md5 `687de27a5d03872f0913b6e98f4aa631`，**12,219 字节**；5/5 checks passed、`all_passed=true`、`validation_md5=2ef8ba823862c58c4396bd1824f88bfc`、`validation_bytes=19749` | 通过 |
| run 记录 | 两 run 六件套 + artifacts + manifest | `20261217_173509-01.validate_callers` 与 `20261217_173521-02.verify_callers`：`meta.txt`/`status=finished`/`exit_code=0`/`pid`/`manifest.tsv`/`notes.md` 齐全，`artifacts.txt` 各登记对应 JSON；`meta.txt` 记录解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18） | 齐全 |
| 缺失/空值 | 0 | 两个 JSON 经 `find_nonfinite` 检查空；无 NaN/Inf；产物无缺失 | 通过 |
| 失败行为 | 任一 check 失败须先落盘 false 再非零退出 | 验证/核验脚本均先原子写 JSON、登记 artifacts、打印摘要，再在 `all_passed=false` 时抛 `CallerError`/`SimulatorError` 非零退出；check 函数异常被捕获为 `passed=false`（含 `error` 字段） | 符合 |

## 校准/测试与实际数值（生产验证 JSON）

- 种子派生：`project.seed=202604` → 校准 **205605**（n=10,000）、测试 **205606**（n=5,000）、M3b complex 冒烟 **205607**（n=500）；设置 clean `tumor_informed`、K=16、input 30 ng、SSCS、wbc_depth=0、`tf=0`；两个 obs 键集合严格 `["D","c","e_hat","keep","n"]` 且与 truth 键交集为空、首行 D 不同、meta seeds 一致。
- 目标 FPR=0.01；`k=floor(0.01*10000)=100`；验收带 `[0.0075,0.0125]`（测试 5000 例，允许 37.5–62.5 例，实测 49–61 例）。

| 模型 | 校准阈值 τ | 校准 FPR（超阈值数/N） | 测试 FPR（超阈值数/N） | 阈值重算一致 | predict==score>τ | 总耗时 s |
|---|---:|---:|---:|---|---|---:|
| M1a | 1.5852463626758884 | 0.0100（100/10000） | 0.0106（53/5000） | 是 | 是 | 0.0176 |
| M1b | 0.5271017274651509 | 0.0098（98/10000） | 0.0098（49/5000） | 是 | 是 | 0.0171 |
| M2 | 4.425263456356968 | 0.0100（100/10000） | 0.0122（61/5000） | 是 | 是 | 0.0188 |
| M3a | 4.812877956905922 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 是 | 1.1613 |
| M3b | 4.8129130066940995 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 是 | 1.9335 |
| M3c | 3.054816787430177 | 0.0100（100/10000） | 0.0102（51/5000） | 是 | 是 | 1.4939 |

- 6/6 模型测试 FPR 落在验证带内；所有校准 FPR ≤0.01；M1b 因离散分数在阈值处并列（`scores > threshold` 保守侧）校准 FPR=0.0098；M2 测试 FPR=0.0122 在带内但接近上界（61/5000），独立 seed 下属离散计数抽样波动，已如实记录、未用测试集回调阈值。
- 阈值协议检查：`threshold_source="calibration_null_only"`，`threshold_recomputed_from_cal_scores=true`，`test_scores_used_for_threshold=false`，`calibration_exceed_count<=k=100` 全部成立；`fit_threshold(null_obs,target)` 与 `fit_threshold_from_scores(score(null_obs),target)` 在 64 例子集上完全一致且返回 Python float；strict `>` 在全测试集与最大分数阈值下验证通过。
- 阈值规则契约：精确切点（N=100,k=10→89.0，超阈值 10 例）、k=0→max、并列保守（>1 仅 1/10=0.10≤0.20）、全常数 3.5→FPR=0、near-one 0.999→阈值 0/99 例；9/9 非法 target FPR 与 6/6 非法分数数组均抛 `CallerError`。

## 边界用例与异常验证

- **M3c 单点 CHIP 极端用例**（K=20、D=3000、e_hat=1e-5、c=0.5，仅 locus 7 的 n=40，其余 19 位点 n=0）：M3a score=**257.14021121960536**，`theta_hat=0.0012736262949268804`，`theta_status=ok`；M3c score=**0.0**，`trimmed_indices=[[7]]`，K_valid=20，K_kept=19，`theta_hat=0.0`，`theta_status=boundary_zero`，`status=ok`。确定性 tie-break：`n=[5,5,0,0,0]`（K=5）→ `trimmed_indices=[[0]]`（较小 locus index 先修剪），K_kept=4。
- **M1a/M1b 行为**（K=16、D=3000、e_hat=1e-5、c=0.5）：单点高读数 `n=[20,0,...]` → M1a=47.97988418002288、M1b=**0.0**；两位点中等 `n=[8,8,0,...]` → M1a=M1b=15.899624801422899；`min_loci=3` 时两位点 M1b=0；`n=1`（低于 `m1a_min_support=2`）两者=0。
- **零值/边界**：全 n=0（D=3000）、全 D=0、全 keep=False 时 6 模型得分均=0 且有限；M2 `N_obs=0→score=0`（`lambda0=0.24`）；全掩码时 M1b=`["insufficient_loci","insufficient_loci"]`、M3a/M3b=`no_valid_loci`、M3c=`insufficient_loci` 且 `trimmed_indices=[[],[]]`；M3c K_valid=4<m3c_min_k=5 → `score=0.0`、`status=insufficient_loci`、`K_kept=0`、`trimmed_indices=[]`。
- **keep 掩码/观测隔离**：部分 keep（3×8，前 5 列有效）下无效列的 D/n/e_hat/c 任意改动，6 模型得分 max abs diff 全为 **0.0**，K_valid 全为 5；向 64 例模拟 obs 追加 `e_true/M_tumor/truth_shadow` 后 6 模型得分 max abs diff 全为 **0.0**；模拟 obs 键严格五键。
- **异常输入**：18 个非法 obs 用例（非映射、缺 keep、1D、形状不匹配、负计数、非整数计数、n>D、e_hat=0/1/NaN、D NaN/bool、c 负/Inf、keep 非 0/1/float）对 M1a/M3a/M3b 全部抛 `CallerError`；6 模型对缺失 keep 与负 n 均抛 `CallerError`；9 个非法构造参数（min_support/min_loci/points/range/kappa/min_k/trim/未知 model_id）全部拒绝；6 个非法阈值（NaN/±Inf/string/None/bool）与 5 个非法 target FPR（0/1/负/NaN/bool）全部拒绝。
- **M3b κ/binomial**：clean 256 例子集 `kappa_effective="binomial"`、得分有限；complex 500 例（`regime=complex`，wbc_depth=0，seed=205607）使用 pipeline `overdispersion.complex=4.0`，`kappa_effective=4.0`、得分有限（max=9.659479286861263），46/500 样本得分与 binomial 不同；7/7 非法 κ（0/-1/-0.5/NaN/Inf/bool/"4"）抛 `CallerError`；theta 网格默认 120 点、`[-6.5,-1.0]` 与 pipeline 一致。
- **`MLCaller` 适配器**：`predict_fn` 路径（model_id M4a）score 与期望差 0.0、继承阈值/predict 一致；`LogisticRegression`（pipeline `ml.logreg` C=1.0、max_iter=1000）`predict_proba` 路径（正类列）误差 0.0 且概率∈[0,1]；`decision_function` 路径（model_id M4b）误差 0.0；`feature_fn` 捕获到键严格为 `["D","c","e_hat","keep","n"]`，额外 truth-like 键不影响得分；11/11 非法特征/预测器/构造用例（1D/NaN/行数错/异常/输出长度错/NaN/2D/非可调用/同时或都未提供 predictor/坏模型）抛 `CallerError`，3 列 `predict_proba` 亦抛错。

## 独立核验摘要

`callers_verification.json` 5/5 checks passed：`validation_schema_and_config`（schema_version 1.0、config md5 与当前一致、seed/spec/summary 对账、nonfinite=0）、`validation_required_checks_passed`（12/12 必需 check 均 present/passed）、`validation_model_fpr_and_metrics`（6 模型阈值有限、cal FPR≤target、测试 FPR 在带、test_exceed/n_test 与 FPR 一致、cal_exceed≤k）、`validation_edge_case_evidence`（协议/M3c/M3b/掩码/异常/ML 证据标志全部为真）、`independent_smoke`：n=200、K=8、seed 205614/205615 独立模拟，6 模型阈值 M1a 1.8306675484765502、M1b 0.8041194464531921、M2 4.966949608383369、M3a 4.391381105389922、M3b 4.391997560034788、M3c 1.7513746260268928；`fit_threshold`/`fit_threshold_from_scores`/独立重算阈值三方完全一致（cut/k=0/tie/all-equal 小例通过），6 模型 `predict == (score > threshold)`，校准 FPR=0.01≤target；7/7 非法输入用例（missing keep、负 D、e_hat NaN、target=0、阈值 NaN、κ=0、trim=0）抛 `CallerError`；独立冒烟观测层键严格五键、truth 键无交集、追加额外键得分 max diff=0.0。

## 已知问题与边界

- **离散/并列阈值**：M1a/M1b 得分在低读数/离散计数下可能出现阈值并列，严格 `>` 会排除等于阈值的一侧，使校准 FPR 略低于目标（本次 M1b 0.98%）；这是 workflow 要求的保守侧规则，不得事后改为 `>=` 或用测试集回调阈值。`near_one` 极端目标 FPR 在 N 较小时可能退化为 min 阈值/FPR 远低于目标，但规则安全且有限。
- **M2 测试 FPR 接近上带界**：本次主验证 M2 测试 FPR=0.0122（61/5000），仍在 `[0.0075,0.0125]` 内；这是离散整数计数 + 有限 5,000 测试样本的抽样波动（换独立 seed 可能 49–61 例之间波动），不构成实现错误；若 05/06 发现某场景校准 M2 阈值并列需按规则如实记录。
- **M3 网格边界/数值**：`theta` 仅在配置网格（`[-6.5,-1]` 日志 120 点）+ `theta=0` 上搜索；上/下网格命中保留边界值并标 `boundary_upper_grid`/`boundary_lower_grid`，不外推。极端大计数/极端尾部由 log-mid-P 下限 `-700` 与概率 clip `1e-12` 保持有限；非常极端非模拟尺度输入可能触发 `CallerError` 而非伪造有限值。
- **M3b κ 属于场景先验**：`kappa=None` 为 clean/binomial；complex 4.0、mild 10.0 须由调用方从 pipeline `overdispersion` 读取并通过构造参数传入（`get_scenario_kappa` 可辅助）；严禁从 truth `e_true` 估计 κ 或让 κ 依赖测试集。当前验证仅覆盖 clean binomial 与 complex κ=4.0 小规模冒烟；未在 complex 全量 10k/5k 校准，后续实验场景按需用 `M3bCaller(kappa=...)` 重定阈值。
- **M4a/M4b**：本阶段只提供 `MLCaller` 适配器与自测；B8/A12 特征、OOD 训练/测试分离、置换不变性（<1e-12）与真实 M4a/M4b 模型由 04.features_ml 实现并用 `MLCaller(model_id="M4a"/"M4b")` 接入；`MLCaller` 不做置换不变性保证（特征函数责任在 04）。
- **M3c K_valid 不足**：`K_valid < m3c_min_k` 不评分（score=0、`status=insufficient_loci`、`K_kept=0`）；若外部覆盖 `trim_top_n` 导致修剪后零位点，M3a 核心返回 `no_valid_loci` 且 score=0 有限，不崩溃。
- **性能**：M3a/M3b/M3c 按 `DEFAULT_BATCH_SIZE=256` 分块（`(B,G,K)` 临时数组约 0.5M float64/数组）；10k+5k 全验证 wrapper 8 s，独立冒烟 2 s；不落盘得分矩阵（下游 05/06 按需计算或只存汇总）。
- **其他**：`validate_project.py` 检测到代码行数/函数长度/裸 assert/分号/硬编码路径均为 0 问题；本阶段未改任何受保护文件（`04.RAWDATA/`、`05.results/00.rawdata/`、`05.results/01.priors/`、`05.results/02.simulator/`、`01.src/script/lib/simulator*.py`、`run_wrapper.sh`、`pipeline.yaml`、`paths_hku-sbms-spgpu.yaml`、config README、`CURRENT.md`、`DECISIONS.md`、workflow v1、`instruction/`）。

## 修复记录

- 开发期本地验证发现 `check_obs_and_seeds` 将排序后的键与未排序期望列表比较导致假失败；已改为 `sorted([...])` 后通过，不涉及生产 run 失败。
- 开发期本地验证发现 `callers_validation_cases.py` 拆分后 `callers_validation_invalid.py` 缺少 `M3aCaller` 导入与 `_raises_caller_error` 辅助函数定义，导致 `invalid_input_errors` 报 `NameError`；补齐后 12/12 通过，未写入失败生产 run（仅两个生产 run 均 finished/exit 0）。
- 为满足 G-COD-18/19（文件 ≤400 行、函数 ≤80 行）约束，拆分 `callers_validation_models.py`/`callers_validation_rules.py` 与 `callers_validation_cases.py`/`callers_validation_invalid.py`，并将 `callers_verification._check_edge_evidence` 拆为 `_edge_flags`/`_edge_evidence`；拆分后行数最大 368、所有函数 ≤80 行。
- 清理开发期一次错误路径写入（误写到项目外同名目录后立即删除，无遗留）；本阶段所有生产写入均在项目根内，`99.temp/` 仅保留 `README.md`，无 `__pycache__`/`.pyc`/`.part`。

## 下游注意

- **04.features_ml**：用 `from lib.callers import build_statistical_caller, MLCaller, ...`；B8 特征复用 `M3aCaller.score_details(obs)["theta_hat"]`、`M1bCaller/M3aCaller/M3bCaller/M2Caller/M3cCaller.score` 与 `M1a/M1b` 单点 mid-P（workflow §2.2 定义；注意 `frac_loci_single_locus_significant` 阈值复用 `global.target_fpr`、`log10_theta_mle` 截断 `1e-12` 为 provisional 已确认）。M4a/M4b 通过 `MLCaller(feature_fn=b8_feature_fn, model=fitted_model, model_id="M4a"/"M4b")` 接入；特征函数必须只读五键并保持位点置换不变（04 自检 <1e-12）。
- **05.evaluation / 06–08**：所有模型（含 M4a/M4b 的 `MLCaller`）统一使用 `caller.score(obs)`、`caller.fit_threshold(calibration_null_obs, target_fpr)`、`caller.predict(obs, threshold)`；阈值必须在每个场景独立校准阴性集上重拟合，禁止用测试集/阳性梯度回调阈值。复核 `THRESHOLD_RULE_DESCRIPTION`/`score > threshold`，不得改规则或用 `>=`。
- **M3b 场景**：complex 场景实例化 `M3bCaller(kappa=get_scenario_kappa(params,"complex"))`，mild 用 `mild`，clean 用默认 `None`；记录 `score_details["kappa_effective"]` 到结果元数据供审计。
- **观测层隔离**：永远只向判读器传 `obs` 五键（`D,n,e_hat,c,keep`）；`truth` 仅 05/08 归因与独立校验使用；`score_details` 仅返回模型内部推导量（`theta_hat` 等），不含 truth 字段。
- **可追溯性**：本阶段两个 run 与稳定产物已留痕，下游不得修改 `05.results/03.callers/` 现有 JSON/旧 run；如需扩展模型/更改阈值规则须新建 workflow 版本并记 DECISIONS/PROGRESS。
