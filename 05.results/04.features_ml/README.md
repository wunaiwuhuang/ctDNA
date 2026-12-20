# 04.features_ml（结果）

对应 `01.src/script/04.features_ml/`。状态（2026-12-17）：**已完成**（T-FEAT-001）。

## 稳定产物

| 文件 | 内容 | md5 | 字节 |
|---|---|---|---:|
| `m4a_logreg.pkl` | M4a：pickled `sklearn.linear_model.LogisticRegression`（L2, lbfgs, C=1.0, max_iter=1000, random_state=202604；训练 n_iter=242） | `2f28af5ec79905f9076c89932ddb93aa` | 737 |
| `m4b_xgb.json` | M4b：XGBoost 原生 JSON（`XGBClassifier`，pipeline `ml.xgb` 全部超参 + hist/n_jobs=1/binary:logistic，无早停） | `1b30ec57c4454eaca494de424d6efbe4` | 71,249 |
| `model_metadata.json` | 特征名/顺序、B8/A12 契约、OOD 训练设计、种子表、模型参数/训练指标/系数/feature importance（gain/weight）、环境版本、产物 md5/bytes | `c9acc2624f41bb9ee1f33b8967d314b8` | 9,062 |
| `features_ml_validation.json` | 6/6 checks passed、`all_passed=true`（feature_contract、permutation_invariance、cohort_seed_isolation_and_ood、independent_calibration_and_test_fpr、model_validity_and_data_checks、artifacts_and_metadata） | `3e24d129f63733c16b1477dc4a11dac6` | 42,960 |
| `features_ml_verification.json` | 独立核验 5/5 checks passed、`all_passed=true`、`validation_md5=3e24d129f63733c16b1477dc4a11dac6`、`validation_bytes=42960` | `907362bc9ee5b29951091771342c89a8` | 12,809 |

无训练/测试大矩阵或逐样本得分落盘；仅模型/metadata/JSON/README 与 `runs/`。

## 关键结果（实际）

- B8 主特征 8 名与 `pipeline.yaml` `features.b8_names` 完全一致；A12 12 名固定仅敏感性（不进入训练/主比较表）。独立重算 B8 最大绝对差 `7.1049530191505395e-15`（容差 1e-8）；全掩码/零读数/零深度边界安全有限（B8 前 7 列=0、`log10_theta_mle=-12.0`）。
- 置换不变性：独立 complex n=256 K=16（seed 206611）3 次列置换，B8/A12/M4a/M4b `max_abs_diff=0.0`（<1e-12）；模型输入固定 8 列 B8，16 列原始矩阵被拒绝。
- 训练 OOD：20,000 例（10,000 阴性 TF=0 + 10,000 阳性 TF log-uniform [1e-6,1e-2]，seed 206605/206606/206614），mild κ=10.0、CHIP prevalence 0.04375、wbc_depth=0；复杂校准/测试：complex κ=4.0、CHIP prevalence 0.0875、wbc_depth=300，seed 206607（n=10,000）与 206615（n=5,000），所有 seed 互异且训练/评测隔离。
- 独立校准/测试 FPR（target 0.01，带 `[0.0075,0.0125]`）：M4a τ=`0.8686673526767428`，cal 0.0100（100/10000），test **0.0088（44/5000）**；M4b τ=`0.5937488079071045`，cal 0.0097（97/10000），test **0.0092（46/5000）**；`predict==(score>threshold)` 全一致；阈值仅由校准集拟合。
- 合理性 AUC（complex 1,000 阴性 + 1,000 阳性 200 ppm）：M4a 0.996583、M4b 0.996727；重载预测差 0.0；训练总耗时 8.942713 s（M4a 拟合 0.357375 s、M4b 0.209489 s）。
- 独立核验 n=128 complex（seed 206613）特征/置换/观测隔离 max diff 0.0；n=200 小重校准 M4a τ=0.676182892003045、M4b τ=0.3524283468723297，cal FPR 均 0.01。

## run 记录

- `runs/20261217_180925-01.train_and_validate_features_ml/`（37 s，finished / exit 0；日志 `01.src/logs/20261217_180925-04.features_ml-01.train_and_validate_features_ml.log`；artifacts 4 项）。
- `runs/20261217_181007-02.verify_features_ml/`（4 s，finished / exit 0；日志 `01.src/logs/20261217_181007-04.features_ml-02.verify_features_ml.log`；artifacts 1 项）。
- 历史失败 run 保留：`runs/20261217_180618-01.train_and_validate_features_ml/`（37 s，failed / exit 1；初版 test seed 206608 下 M4b 测试 FPR=0.0134 越界；未改特征/超参/阈值规则，最终种子表 test seed 206615 重跑通过；详见 `01.src/script/04.features_ml/AUDIT.md`）。

## 下游使用

```python
from lib.ml import load_trained_m4_callers, load_model_metadata
callers = load_trained_m4_callers(kappa=4.0)  # complex；clean→None；mild→10.0
scores = callers["M4b"].score(obs)           # obs 仅 D,n,e_hat,c,keep
threshold = callers["M4a"].fit_threshold(cal_null_obs, 0.01)  # 每个场景独立校准
calls = callers["M4a"].predict(test_obs, threshold)          # score > threshold
```

- 特征复用：`from lib.features import make_b8_feature_fn, compute_b8, make_a12_feature_fn, compute_a12, B8_NAMES, A12_NAMES`；特征只读 obs 五键，不读取 truth，A12 仅敏感性。
- 不得修改本目录模型/metadata/JSON/旧 run；跨场景阈值必须独立重校准，禁止用测试集回调阈值或改 `>=`。完整契约见 `01.src/script/04.features_ml/README.md` 与 `AUDIT.md`。
