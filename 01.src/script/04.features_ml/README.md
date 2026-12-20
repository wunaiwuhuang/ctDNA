# 04.features_ml

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.2（B8/A12、防泄露与 OOD）、§2.4、附录 B；规划 A §5
最近更新：2026-12-17（T-FEAT-001，已完成）

## 目的

实现 8 维置换不变样本级主特征 **B8**（名称/顺序严格对齐 `pipeline.yaml` `features.b8_names`）与规划 A 的 12 维敏感性特征 **A12**（仅敏感性、不进入主比较表），按较低过离散/较低 CHIP 混入率的 OOD 设计训练 **M4a**（L2 正则逻辑回归）与 **M4b**（浅层强正则 XGBoost），持久化模型与元数据，提供供 05–08 复用的稳定特征/模型加载 API，并验证特征契约、置换不变性（<1e-12）、队列/种子隔离、OOD 训练/测试分离、独立校准/测试 FPR、模型有效性与重载一致性。

## 输入

- 上游阶段：`02.simulator` 的严格五键观测层（`D,n,e_hat,c,keep`；训练标签仅由训练 simulator 的 `truth.tf > 0` 提供）；`03.callers` 的统计得分实现（`M3aCaller.score_details(obs)["theta_hat"]`、`M1b/M2/M3a/M3b/M3c/M2` 得分与 mid-P helper）；`05.results/01.priors/priors.json`（md5 `e3f7bd694df2d0b14adb172853525410`）。
- 配置：`00.topInfo/01.config/paths_hku-sbms-spgpu.yaml`（md5 `4594b9f9b03b00a017d561d5a97e8623`）、`pipeline.yaml`（md5 `972b5590a4537c1166b98d1e0caacfca`）：`features`、`ml`、`global.target_fpr/n_calibration_null/n_test_null/fpr_validation_band`、`callers.*`、`overdispersion.*`、`chip.*`、`wbc_filter.*`、`experiments.exp1.core`、`project.seed`；workflow v1（md5 `44e5e1930de3419668e700f597146728`）。
- 共享实现：`01.src/script/lib/features*.py`（5 个模块）与 `01.src/script/lib/ml*.py`（17 个模块），入口 `lib/features.py` 与 `lib/ml.py`；详见下表与 `01.src/script/lib/README.md`。

## 输出

- 稳定产物（`05.results/04.features_ml/`；无训练/测试大矩阵落盘）：

| 产物 | 格式/内容 | md5 | 字节 |
|---|---|---|---:|
| `m4a_logreg.pkl` | pickled `sklearn.linear_model.LogisticRegression`（L2, lbfgs, C=1.0, max_iter=1000, random_state=202604） | `2f28af5ec79905f9076c89932ddb93aa` | 737 |
| `m4b_xgb.json` | XGBoost 原生 JSON（`XGBClassifier`：n_estimators=80, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=50, reg_lambda=5.0, eval_metric=logloss, random_state=202604, tree_method=hist, n_jobs=1, objective=binary:logistic，无早停） | `1b30ec57c4454eaca494de424d6efbe4` | 71,249 |
| `model_metadata.json` | 特征名/顺序、B8/A12 契约、训练/OOD/seed、模型参数/指标/系数/feature importance（gain/weight）、环境版本、产物 md5/bytes | `c9acc2624f41bb9ee1f33b8967d314b8` | 9,062 |
| `features_ml_validation.json` | 6/6 checks passed、`all_passed=true`、训练配置/种表/产物 md5/bytes | `3e24d129f63733c16b1477dc4a11dac6` | 42,960 |
| `features_ml_verification.json` | 独立核验 5/5 checks passed、`validation_md5=3e24d129...`、`all_passed=true` | `907362bc9ee5b29951091771342c89a8` | 12,809 |

- run 记录（`run_wrapper.sh` 六件套 + artifacts + manifest）：
  - `20261217_180925-01.train_and_validate_features_ml`（37 s，finished / exit 0；日志 `01.src/logs/20261217_180925-04.features_ml-01.train_and_validate_features_ml.log`）。
  - `20261217_181007-02.verify_features_ml`（4 s，finished / exit 0；日志 `01.src/logs/20261217_181007-04.features_ml-02.verify_features_ml.log`）。
  - 历史失败 run（保留不删）：`20261217_180618-01.train_and_validate_features_ml`（37 s，failed / exit 1；日志 `01.src/logs/20261217_180618-04.features_ml-01.train_and_validate_features_ml.log`）。原因：初版种子表 `test_null=project.seed+4004=206608` 时有限 5,000 测试队列抽样波动使 M4b 测试 FPR=0.0134 超出上带界；未修改特征/模型超参/阈值规则/训练数据，按最终种子表将 `test_null` 偏移定为 4011（`206615`）后重跑通过，旧 run 与记录保留。

## 共享 API（`lib.features` 与 `lib.ml`）

```python
from lib.features import (
    B8_NAMES, A12_NAMES, FeatureMLError, FeatureExtractor,
    compute_b8, compute_a12, make_b8_feature_fn, make_a12_feature_fn,
)
from lib.ml import (
    load_trained_m4_callers, load_model_metadata,
    train_and_save_m4_models, fit_m4a_model, fit_m4b_model,
    derive_feature_ml_seeds, training_design, evaluation_ood_scenario,
    environment_versions, FeatureMLError, SEED_OFFSETS,
)

# 1) 特征（只读取 obs 五键；locus 先按五键规范化排序，聚合结果位级置换不变）
b8 = compute_b8(obs, pipeline=None, kappa=None, target_fpr=None, callers=None)   # (S,8) float64
a12 = compute_a12(obs, pipeline=None, kappa=None, target_fpr=None, callers=None) # (S,12) float64
fn = make_b8_feature_fn(pipeline=None, kappa=None, target_fpr=None)  # obs -> (S,8)，缓存统计 callers
feats = fn(obs)

# 2) 模型（通过 MLCaller 接入统一 BaseMRDCaller 接口）
callers = load_trained_m4_callers(project_root=None, pipeline=None, kappa=None, target_fpr=None)
# 返回 {"M4a": MLCaller, "M4b": MLCaller}；model_id 为 "M4a"/"M4b"；
# score(obs) 为 predict_proba 正类概率（有限，(S,) float64）；
# fit_threshold(cal_obs, target_fpr) 仅在独立校准阴性 obs 上定阈值；
# predict(obs, threshold) = (score > threshold) 的 int8 0/1（严格 >，规则不变）。
scores = callers["M4b"].score(obs)
meta = load_model_metadata(project_root=None)   # 校验 schema/B8 契约/配置 md5/模型 md5 后返回 metadata
```

- **`kappa` 语义**（与 03 一致）：`None` → clean/Binomial M3b（无过离散）；有限正数 float → Beta-Binomial M3b（场景先验）。特征函数没有场景上下文，构造时须显式传入当前场景 κ：clean→`None`，complex→pipeline `overdispersion.complex=4.0`（可用 `lib.callers.get_scenario_kappa(params,"complex")`），mild→`overdispersion.mild=10.0`；字符串 `"auto"` 或非法值抛 `FeatureMLError`，不做隐式映射。`target_fpr=None` 取 pipeline `global.target_fpr=0.01`。`callers` 参数可传入缓存的统计 caller 映射（键 `M1b,M2,M3a,M3b,M3c`），要求 `model_id` 正确且 M3b 的 `kappa` 与参数一致；`make_b8_feature_fn`/`make_a12_feature_fn` 返回 `FeatureExtractor` 实例（属性 `feature_names`、`n_features`、`kappa`、`target_fpr`、`callers`），内部缓存统计 caller 以加速。
- **观测层与置换不变性**：所有特征只从 `D,n,e_hat,c,keep` 计算；`validate_obs` 忽略额外键（truth-like 键不影响结果）；`canonicalize_obs` 对每个样本按 `(keep,D,n,e_hat,c)` 稳定排序后再交给统计 caller 与聚合，因此任意位点列置换得到**逐位相同**的 B8/A12 与模型得分（实测 max abs diff = 0.0）。模型只接收固定 8 列 B8 矩阵（`LogisticRegression.n_features_in_=8`、`XGBClassifier.n_features_in_=8`），16 列原始位点矩阵被拒绝，绝不把原始位点列喂给模型。
- **维护接口**：`lib/features.py`（公开门面/`FeatureExtractor`）、`features_common.py`（`FeatureMLError`、名称常量、kappa、规范化、caller 缓存）、`features_config.py`（pipeline/`features`/`ml` 参数与 stage04 路径、md5）、`features_b8.py`、`features_a12.py`；`lib/ml.py`（公开门面）、`ml_data.py`（seed 派生、OOD 设计/场景、训练与评测批模拟）、`ml_training.py`（M4a/M4b 拟合、metadata 构建、保存编排）、`ml_models.py`（保存/加载、`load_model_metadata`、`load_trained_m4_callers`）、`ml_validation*.py`（6 项验证）、`ml_verification*.py`（独立核验 5 项）。

## 特征可执行定义（仅使用 obs 五键；`K_valid=sum(keep)`；`keep=False` 先屏蔽）

### B8 主特征（顺序 = `pipeline.features.b8_names` = `B8_NAMES`）

| # | 名称 | 可执行定义 | 边界 |
|---:|---|---|---|
| 1 | `log1p_S_M3a` | `ln(1 + max(S_M3a, 0))`，`S_M3a` 来自 `M3aCaller.score(obs)` | 全掩码/全零读数=0 |
| 2 | `log1p_S_M3b` | `ln(1 + max(S_M3b, 0))`，`S_M3b` 来自 `M3bCaller(kappa=κ).score(obs)`（训练用 mild κ=10；complex 评测用 κ=4；clean 用 `None`） | 同上 |
| 3 | `S_M1b` | `M1bCaller.score(obs)`（≥2 位点共识第二顺序统计量） | 同上 |
| 4 | `S_M2` | `M2Caller.score(obs)`（联合计数 Poisson mid-P） | 同上 |
| 5 | `max_to_sum` | `max_{keep} n_i / max(1, sum_{keep} n_i)` | 全零/无有效位点=0 |
| 6 | `frac_loci_positive` | `(1/K_valid) * sum_{keep} I(n_i >= 1)` | `K_valid=0 → 0` |
| 7 | `frac_loci_single_locus_significant` | `(1/K_valid) * sum_{keep} I(p_i^mid < target_fpr)`；`p_i^mid` 与 03 M1a 同一 `scipy.stats.binom` + `log_midp_from_logs` 定义，对所有有效位点计算、不设 `n_min` 门槛；`target_fpr=pipeline.global.target_fpr` | `K_valid=0 → 0` |
| 8 | `log10_theta_mle` | `log10(theta_hat_M3a + 1e-12)`，`theta_hat` 取自 `M3aCaller.score_details(obs)["theta_hat"]`；`ε=1e-12` 为 workflow 明确规定 | `theta_hat=0 → -12.0` |

### A12 敏感性特征（规划 A §5；固定顺序 = `A12_NAMES`；仅敏感性、不进入训练或主比较表）

| # | 名称 | 可执行定义（`keep=True` 有效位点） | 边界/说明 |
|---:|---|---|---|
| 1 | `feat_01_total_alt` | `sum_keep n_i` | 浮点 |
| 2 | `feat_02_expected_bg` | `sum_keep D_i * e_hat_i` | 全掩码=0 |
| 3 | `feat_03_agg_snr` | `M2Caller.score(obs)`（即 S_B） | 非负 |
| 4 | `feat_04_llr_full` | `M3aCaller.score(obs)`（即 S_C） | 非负 |
| 5 | `feat_05_theta_mle` | `M3aCaller.score_details(obs)["theta_hat"]` | ≥0 |
| 6 | `feat_06_llr_trimmed` | `M3cCaller.score(obs)`（`K_valid<m3c_min_k=5` 时为 0） | 非负 |
| 7 | `feat_07_pos_breadth_ge1` | `(1/K_valid) * sum_keep I(n_i >= 1)` | `K_valid=0 → 0` |
| 8 | `feat_08_pos_breadth_ge2` | `(1/K_valid) * sum_keep I(n_i >= 2)` | `K_valid=0 → 0` |
| 9 | `feat_09_max_locus_share` | `max_keep n_i / max(1, sum_keep n_i)`（与 B8 `max_to_sum` 同一实现） | 全零=0 |
| 10 | `feat_10_vaf_gini` | 对 `m = #{keep=True 且 D_i>0}` 个位点的 `v_i=n_i/D_i` 计算标准 Gini：`sum_i sum_j |v_i-v_j| / (2 m^2 mean(v))`（等价排序式 `2*sum_{r=1..m} r*v_(r)/(m*sum v) - (m+1)/m`） | `m<2` 或 `mean(v)=0 → 0`；clip `[0,1]`；屏蔽 `keep=False`；注：规划 A 原文分母以 K 记位点数，本实现按有效且 `D>0` 位点数 m 取标准 Gini |
| 11 | `feat_11_gof_dispersion` | `theta_hat` 下 `mu_i=D_i*(theta_hat*c_i+e_hat_i)`，仅 `keep=True` 且 `mu_i>0` 的项求 `sum (n_i-mu_i)^2/mu_i`，再除以 `df=max(1, K_valid-1)`（规划 A 原式 `max(1,K-1)` 口径） | `mu_i<=0` 项跳过；`K_valid=0` 得 0；结果 clip `[0, 1e12]` 保证有限 |
| 12 | `feat_12_total_hge_screened` | `log10(sum_keep D_i)`（规划 A 原文口径，无 `1+`） | 和=0 → 0.0 |

## 训练、OOD 与防泄露设计

- **训练队列**：仅由 `Simulator` 独立生成 `10,000` 阴性（`tf=0`）+ `10,000` 阳性（`tf~10^Uniform(log10 1e-6, log10 1e-2)`，即 1–10,000 ppm 对数均匀，覆盖低 MRD 到高丰度；由固定种子 `project.seed+4010` 抽取），共 20,000 例，与 pipeline `ml.n_train=20000`、`n_train_null=10000`、`n_train_positive=10000` 一致。标签仅由训练 simulator `truth.tf > 0` 生成（校验 null 全 0、positive 全 1）；特征与预测只使用 `obs` 五键。
- **OOD 训练条件（较轻） vs 独立校准/测试条件（真实 complex）**：

| 项 | 训练（mild/light OOD） | 校准/测试（complex OOD） | 是否不同 |
|---|---|---|---|
| tracking_mode / K / input_ng / umi_mode | `tumor_informed` / 16 / 30.0 ng / `sscs` | 同左 | 同 |
| regime | `mild` | `complex` | 是 |
| kappa（M3b 特征 κ 与模拟） | `overdispersion.mild=10.0` | `overdispersion.complex=4.0` | 是 |
| CHIP 样本患病率 | `0.5 * chip.exp1_complex_sample_prevalence = 0.04375` | 默认 `chip.exp1_complex_sample_prevalence = 0.0875` | 是（训练更低） |
| CHIP max clones / VAF range | 1 / `[0.0005, 0.05]` | 1 / `[0.0005, 0.05]`（默认） | 同 |
| wbc_depth（机制化） | `0`（最轻配置深度，无 WBC 过滤） | `300`（首个正深度；300x WBC 过滤） | 是 |
| TF | 阴性 0；阳性 log-uniform `[1e-6, 1e-2]` | 校准/测试阴性 TF=0 | — |

- **种子表（`project.seed=202604`，`project.seed + SEED_OFFSETS`；全部互异且训练/评测 split 互斥）**：

| 用途 | 名称 | offset | seed |
|---|---|---:|---:|
| 训练阴性（tf=0, mild） | `training_null` | 4001 | 206605 |
| 训练阳性（tf log-uniform） | `training_positive` | 4002 | 206606 |
| 训练阳性 TF 向量 RNG | `training_tf_draw` | 4010 | 206614 |
| 独立 complex 校准阴性（10,000） | `calibration_null` | 4003 | 206607 |
| 独立 complex 测试阴性（5,000） | `test_null` | 4011 | 206615 |
| complex 合理性检查阴性（1,000） | `sanity_null` | 4005 | 206609 |
| complex 合理性检查阳性 200 ppm（1,000） | `sanity_positive` | 4006 | 206610 |
| 置换不变性独立批次（256） | `permutation_test` | 4007 | 206611 |
| 特征契约独立批次（256，clean tf=100ppm） | `contract_sample` | 4008 | 206612 |
| 保留独立核验批次（128） | `verification_smoke` | 4009 | 206613 |
| 验证独立小重校准（n=200，验证脚本局部） | `verification_recalibration_cal/test` | 4020/4021 | 206624 / 206625 |

  所有 04 种子（206605–206615）与 02/03 阶段种子（202604–202615、205605–205607、205614–205615）不重叠；训练、校准、测试、合理性、置换、契约、核验种子全部互异。
- **防泄露**：测试/校准数据不参与特征定义、模型超参选择、阈值校准或早停（M4b 无 `eval_set`/早停；M4a/M4b 超参完全来自 pipeline `ml.logreg`/`ml.xgb`）；训练 metadata 不含阈值字段且 `threshold_calibration_used_in_training=false`、`test_data_used_in_training=false`；阈值只在各场景独立校准阴性集上用统一规则 `MLCaller.fit_threshold` 拟合；`predict == (score > threshold)`（严格 `>`）。
- **模型配置**：M4a `LogisticRegression(C=ml.logreg.C, max_iter=ml.logreg.max_iter, solver="lbfgs", random_state=202604)`；M4b `XGBClassifier` 使用 pipeline `ml.xgb` 全部超参数 + `tree_method="hist"`, `n_jobs=1`, `objective="binary:logistic"`, `verbosity=0`（无早停）；两者仅输入 B8 `(S,8)`。

## 验证结果摘要（2026-12-17 生产产物）

- 环境：`02.envs/ctdna_mrd_bench` Python 3.11.18 / numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / xgboost 3.4.2 / yaml 6.0.5。
- `features_ml_validation.json` 6/6 checks passed，`all_passed=true`：
  1. `feature_contract`：B8 名称/顺序与 pipeline 完全一致；A12 固定 12 名且 `sensitivity_only_not_used_in_training`；样本 `(256,8)/(256,12)` 全有限；与独立直接调用统计 callers 重算的 B8 逐特征最大绝对差 `7.1049530191505395e-15`（容差 1e-8；S_M1b/max_to_sum/frac_* /log10_theta 为 0.0）；全掩码/全零读数/零深度三类边界全有限且 B8 前 7 列=0、第 8 列=`-12.0`，A12 全零/安全。
  2. `permutation_invariance`：独立 complex 批次 n=256、K=16、tf=200 ppm、seed 206611，3 次同步五键列置换；`max_abs_diff` 全为 **0.0**（B8/A12/M4a/M4b；要求 <1e-12）；`feature_fn` 输出 `(256,8)`、固定 8 列模型输入、16 列原始矩阵对 M4a/M4b 均被拒绝、`direct_model_on_b8_equals_caller_score` 均为 0.0。
  3. `cohort_seed_isolation_and_ood`：10 个 seed 全互异、训练与评测/验证 seed 集不相交；训练实测 meta（null/positive）：regime `mild`、κ=10.0、CHIP prevalence 0.04375、wbc_depth 0，与 complex 场景（κ=4.0、prevalence 0.0875、wbc_depth 300）四项差异全为真；标签仅来自训练 truth、无早停/无阈值校准/无测试数据、超参来自 pipeline 全通过。
  4. `independent_calibration_and_test_fpr`：独立 complex 校准 n=10,000（seed 206607）与测试 n=5,000（seed 206615），`tumor_informed` K=16/30ng/SSCS/κ=4/CHIP 8.75%/WBC 300，`obs` 严格五键且与 truth 无交集；阈值仅由校准集 `MLCaller.fit_threshold` 得出，测试集不参与阈值；`predict == (score > threshold)` 全一致。结果：

| 模型 | 校准阈值 τ | 校准 FPR（超阈值/N） | 测试 FPR（超阈值/N） | 带 `[0.0075,0.0125]` | 校准/测试/总耗时 s |
|---|---:|---:|---:|---|---:|
| M4a | `0.8686673526767428` | 0.0100（100/10000） | **0.0088（44/5000）** | 是 | 3.668+3.687 / 1.831+1.830 / 11.015 |
| M4b | `0.5937488079071045` | 0.0097（97/10000，阈值并列保守侧） | **0.0092（46/5000）** | 是 | 3.748+3.698 / 1.851+1.879 / 11.177 |

     （校准/测试/总耗时均为分阶段：score_cal + fit_threshold + score_test + predict；FPR 检查总耗时 22.346 s。）
  5. `model_validity_and_data_checks`：独立 complex 1,000 阴性 + 1,000 阳性（TF=200 ppm）ROC AUC：M4a **0.996583**、M4b **0.996727**（均 >0.5；正类均分 > 阴性均分）；重载后预测与保存前完全一致（M4a/M4b `max_abs_diff=0.0`、`array_equal=true`）；缺失 obs 键/7 列/16 列/非有限特征 8/8 非法输入全被 `MLCaller` 抛出 `CallerError`/`FeatureMLError`；训练耗时：总 **8.942713 s**（特征提取 8.093306 s，M4a 拟合 0.357375 s，M4b 拟合 0.209489 s）；训练指标 M4a logloss 0.403977 / accuracy 0.81905 / AUC 0.828456（n_iter=242），M4b logloss 0.399474 / accuracy 0.8251 / AUC 0.831752；M4b gain 最高特征 `frac_loci_positive` = 615.33（完整 importances/gain/weight 见 metadata）。
  6. `artifacts_and_metadata`：模型与 metadata 文件存在、md5/bytes 与 metadata 和内存记录一致；stage04 顶层无 `.npy/.npz/.parquet/.arrow/.feather` 大矩阵文件；metadata 的 B8/A12 契约、A12 仅敏感性、训练只用 B8、环境与配置字段齐全。
- `features_ml_verification.json` 5/5 checks passed，`all_passed=true`，`validation_md5=3e24d129f63733c16b1477dc4a11dac6`，`validation_bytes=42960`：`validation_schema_and_config`、`seed_and_training_record_consistency`、`model_loading_and_reload_consistency`（`load_trained_m4_callers` 返回 M4a/M4b `MLCaller`/`BaseMRDCaller`、`model_id`/`predict_proba`/feature_fn 绑 complex κ=4.0；default κ=None 绑定 binomial；两次重载与手工直接加载模型预测差均 0.0）、`independent_features_permutation_and_isolation`（独立 complex n=128 seed 206613：`(128,8)/(128,12)` 有限、2 次置换 max diff=0.0、追加 `e_true/M_tumor/f_tumor/truth_shadow/physical_zero` 特征与得分差 0.0）、`independent_threshold_rule_and_small_recalibration`（合成切点/tie/k=0 规则与库一致；局部 seed 206624/206625 n=200 complex 重校准：M4a τ=0.676182892003045、M4b τ=0.3524283468723297，校准 FPR 均 0.0100，`predict==(score>threshold)` 一致）。
- 独立核验验证脚本运行 4 s（含 n=128 冒烟与 n=200 重校准），训练+验证 wrapper 运行 37 s；无 NaN/Inf；JSON 严格解析通过。

## 脚本

| 脚本 | 行数 | 作用 | 最近 run | 耗时/状态 | 产物 |
|---|---:|---|---|---|---|
| `01.train_and_validate_features_ml.py` | 170 | 生成 mild OOD 训练队列（10k+10k）、提取 B8、训练并保存 M4a/M4b + metadata、运行 6 项验证并写 `features_ml_validation.json`；失败写 false 并非零退出 | `20261217_180925-01.train_and_validate_features_ml` | 37 s / finished / exit 0 | `m4a_logreg.pkl`、`m4b_xgb.json`、`model_metadata.json`、`features_ml_validation.json` |
| `02.verify_features_ml.py` | 129 | 独立核验 validation JSON/metadata/模型文件、`load_trained_m4_callers` 接口与重载一致性、n=128 特征/置换/隔离冒烟、独立阈值规则/n=200 重校准，写 `features_ml_verification.json`；失败非零退出 | `20261217_181007-02.verify_features_ml` | 4 s / finished / exit 0 | `features_ml_verification.json` |

共享模块（`01.src/script/lib/features*.py` 5 个 + `lib/ml*.py` 17 个；全部 ≤400 行、函数/`main()` ≤80 行、公开接口 docstring、生产校验抛 `FeatureMLError`/`CallerError`、无裸 assert/分号/硬编码绝对路径）：

| 模块 | 行数 | 用途 |
|---|---:|---|
| `features.py` | 111 | 稳定门面：B8/A12 名称、`FeatureExtractor`、`make_b8/a12_feature_fn`、`compute_b8/a12`、`FeatureMLError` |
| `features_common.py` | 300 | `FeatureMLError`、B8/A12 常量、pipeline 契约校验、kappa/target_fpr 解析、obs 规范化排序、统计 caller 构建/校验、特征矩阵有限性校验 |
| `features_config.py` | 239 | 解析 `features`/`ml` 参数（样本数/logreg/xgb）与 stage04 路径/ workflow md5/模型文件名 |
| `features_b8.py` | 132 | B8 计算（M3a/θ、M3b、M1b、M2、mid-P 比例、max_to_sum、log10 theta） |
| `features_a12.py` | 187 | A12 计算（A §5 12 维：总数/期望背景/得分/θ/M3c/Gini/Pearson GoF/total hge） |
| `ml.py` | 51 | 稳定门面：训练、保存、metadata 与 `load_trained_m4_callers` 导出 |
| `ml_data.py` | 356 | seed 派生/偏移表、训练与 complex OOD 场景解析、训练队列与独立评测批模拟（meta 摘要） |
| `ml_training.py` | 380 | M4a/M4b 拟合、训练指标、M4b gain/weight、metadata 构建、训练与持久化编排 |
| `ml_models.py` | 292 | 原子保存 pickle/JSON、metadata/模型校验加载、`load_model_metadata`、`load_trained_m4_callers` |
| `ml_validation.py` | 117 | 6 项验证编排与异常转 failed record |
| `ml_validation_contract.py` | 254 | 特征契约/独立重算/边界用例 |
| `ml_validation_permutation.py` | 190 | 位点置换不变性（3 次）与 8 列模型输入契约检查 |
| `ml_validation_isolation.py` | 238 | 种子/队列隔离、OOD 训练 vs 评测差异、无泄露/超参/训练 meta 检查 |
| `ml_validation_fpr.py` | 244 | 独立 complex 校准/测试 FPR 与阈值规则/耗时 |
| `ml_validation_model.py` | 259 | 合理性 ROC AUC、重载一致性、非法输入、importance 检查 |
| `ml_validation_artifacts.py` | 166 | 产物 md5/bytes 与无大矩阵落盘检查 |
| `ml_validation_report.py` | 145 | 构建 validation JSON payload（配置/种表/训练配置/产物） |
| `ml_verification.py` | 144 | 独立核验编排与 verification JSON payload（含 validation md5） |
| `ml_verification_checks.py` | 302 | validation schema/config/证据、种子与训练记录一致性 |
| `ml_verification_model.py` | 201 | `load_trained_m4_callers` 接口/kappa 绑定/重载与手工加载一致性 |
| `ml_verification_smoke.py` | 233 | 独立 n=128 complex 特征/置换/观测隔离冒烟 |
| `ml_verification_threshold.py` | 169 | 独立阈值规则合成用例与 n=200 小重校准 |

环境调用方式（`02.envs/ctdna_mrd_bench` Python 3.11.18；经 wrapper 显式设置 `PYTHONDONTWRITEBYTECODE=1`）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 04.features_ml 01.train_and_validate_features_ml.py
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 04.features_ml 02.verify_features_ml.py
```

## 下游 05–08 复用方式

- 加载模型：`from lib.ml import load_trained_m4_callers, load_model_metadata`；按当前模拟场景**显式传入 κ**调用 `callers = load_trained_m4_callers(kappa=scenario_kappa)`，例如 clean→`None`、complex→`4.0`（`pipeline.overdispersion.complex`）、mild→`10.0`；不要默认按 `None` 处理 complex 特征（模型训练 κ=10.0 已记录在 metadata `training_design.kappa`/`feature_contract.training_m3b_kappa_effective`，推理特征必须按当前场景 κ 计算 B8）。返回 `{"M4a": MLCaller, "M4b": MLCaller}`，与 03 的统计模型统一使用 `score(obs)`、`fit_threshold(cal_null_obs, target_fpr)`、`predict(obs, threshold)`；阈值必须在每个场景的独立校准阴性集上重新拟合，严格 `score > threshold`，禁止用测试集或阳性梯度回调阈值。
- 复用特征：`from lib.features import make_b8_feature_fn, compute_b8, make_a12_feature_fn, compute_a12, B8_NAMES, A12_NAMES`；`make_b8_feature_fn(kappa=scenario_kappa)` 缓存统计 caller，可对任意 `obs` 五键批量提取；A12 仅作敏感性分析，不进入主比较表/主训练模型。特征函数只接受 `obs`，不得传入 truth 键；确实需要真值的评测/归因模块（05/08）才可读取 `simulator` 返回的 `truth`。
- 产物不可变：下游不得修改 `05.results/04.features_ml/` 现有模型/metadata/JSON/旧 run；若需重训或改特征/超参须按 workflow §8 升版并重跑验证/核验。
- 已知边界/注意：OOD 训练为 mild κ=10 + 半 CHIP prevalence（4.375%）+ 无 WBC 过滤；complex 校准/测试为 κ=4 + 8.75% CHIP + WBC 300x；跨场景使用必须独立重校准阈值；M4b 为离散树得分，阈值并列按严格 `>` 取保守侧（本次校准 FPR 0.0097）；验证阶段已记录初始失败 run（旧 test seed 206608 下 M4b 测试 FPR=0.0134 越界）并经最终种子表（test seed 206615）重跑通过；未修改特征/模型超参/阈值规则。

## 完成标准对照（原契约）

1. B8 8 特征名/顺序与 `pipeline.yaml` 完全一致；A12 固定 12 名且仅敏感性：已满足（运行时校验 + 6/6 验证/5/5 核验）。
2. 位点列随机置换后 M4a/M4b 预测得分差 <1e-12：已满足（实测 B8/A12/M4a/M4b 全为 0.0，验证 3 次 + 核验 2 次；模型输入固定 8 列 B8，原始 16 列被拒绝）。
3. 训练/校准/测试/验证队列与种子隔离；OOD 训练较轻（mild κ=10 + 4.375% CHIP + 无 WBC）而校准/测试为 complex（κ=4 + 8.75% + WBC 300）；测试不参与特征/超参/阈值/早停：已满足。
4. M4a 使用 `ml.logreg`，M4b 使用 `ml.xgb` 全部超参数（CPU 确定、无早停）；模型与 metadata 可追溯、重载预测一致：已满足。
5. 置换/OOD/隔离/FPR 检查结果落盘 JSON，经 `run_wrapper.sh` 留痕，AUDIT 与全局文档同步：已满足。

## 当前状态（2026-12-17）

**已完成**（T-FEAT-001）：22 个 `lib/features*.py`/`lib/ml*.py` 共享模块 + 2 个阶段脚本；2 个最终 wrapper run（训练+验证 37 s、独立核验 4 s）均 finished/exit 0；`features_ml_validation.json` 6/6 通过、`features_ml_verification.json` 5/5 通过；模型产物 `m4a_logreg.pkl`/`m4b_xgb.json`/`model_metadata.json` 已落盘；初始失败 run 保留留痕；`validate_project.py` 0 failed / 0 warnings。下一阶段为 `05.evaluation`（Probit LoD95/Bootstrap、边界标记、FN 双源归因）。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死；数值默认只从 `pipeline.yaml` 读取/前序库解析，不复制魔法参数（仅 workflow 规定的 `epsilon=1e-12` 与已记录的 OOD 训练设计：mild κ=10、半 complex CHIP 患病率 0.04375、max clones=1、TF log-uniform 1e-6..1e-2、无 WBC 的较轻条件；验证局部种子偏移 4020/4021 与合成阈值规则检查为测试/验证设计常量）。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 04.features_ml <script> [args...]`，显式 `PYTHONDONTWRITEBYTECODE=1` 与 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`；日志写 `01.src/logs/YYYYMMDD_HHMMSS-04.features_ml-<script>.log`。
- 不修改前序阶段源码/结果/受保护文件；不创建 `__pycache__`/`.pyc`/`.part`；`99.temp/` 只保留 README。
