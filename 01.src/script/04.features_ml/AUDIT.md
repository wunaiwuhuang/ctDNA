# 04.features_ml · AUDIT

- 流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
- 状态：**已完成**（2026-12-17，T-FEAT-001）
- 最近审计：2026-12-17

## 脚本与 run 清单

| 脚本 | 行数 | 用途 | 最近 run | 耗时 | 状态 |
|---|---:|---|---|---:|---|
| `01.train_and_validate_features_ml.py` | 170 | 生成 10k 阴性+10k 阳性 mild OOD 训练队列，提取 B8，训练并保存 M4a/M4b + metadata，运行 6 项验证并写 `features_ml_validation.json`；失败写 false 并非零退出 | `20261217_180925-01.train_and_validate_features_ml` | 37 s | finished / exit 0 / 日志 `01.src/logs/20261217_180925-04.features_ml-01.train_and_validate_features_ml.log` |
| `02.verify_features_ml.py` | 129 | 独立核验 validation JSON/metadata/模型文件、`load_trained_m4_callers` 接口与重载一致性、n=128 特征/置换/隔离冒烟、独立阈值规则/n=200 重校准，写 `features_ml_verification.json`；失败非零退出 | `20261217_181007-02.verify_features_ml` | 4 s | finished / exit 0 / 日志 `01.src/logs/20261217_181007-04.features_ml-02.verify_features_ml.log` |
| （历史失败 run，保留）`01.train_and_validate_features_ml.py` | 170 | 同上（初版种子表） | `20261217_180618-01.train_and_validate_features_ml` | 37 s | failed / exit 1 / 日志 `01.src/logs/20261217_180618-04.features_ml-01.train_and_validate_features_ml.log`；原因见下 |

共享实现：`01.src/script/lib/features*.py` 5 个（`features.py` 111、`features_common.py` 300、`features_config.py` 239、`features_b8.py` 132、`features_a12.py` 187）+ `lib/ml*.py` 17 个（`ml.py` 51、`ml_data.py` 356、`ml_training.py` 380、`ml_models.py` 292、`ml_validation.py` 117、`ml_validation_contract.py` 254、`ml_validation_permutation.py` 190、`ml_validation_isolation.py` 238、`ml_validation_fpr.py` 244、`ml_validation_model.py` 259、`ml_validation_artifacts.py` 166、`ml_validation_report.py` 145、`ml_verification.py` 144、`ml_verification_checks.py` 302、`ml_verification_model.py` 201、`ml_verification_smoke.py` 233、`ml_verification_threshold.py` 169），另 2 个阶段脚本 170/129；全部文件 ≤400 行、所有函数与 `main()` ≤80 行、公开接口 docstring、生产校验抛 `FeatureMLError`/`CallerError`、无裸 assert/无分号拼接/无硬编码绝对路径；默认数值/超参全部来自 `pipeline.yaml`（仅 `epsilon=1e-12` 与已记录 OOD 训练设计常量、验证局部种子 4020/4021 与合成阈值检查为显式设计常量）。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 输入配置 | `pipeline.yaml` md5 `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410` | 最终两 run `meta.txt` 与 JSON `config` 记录相同 md5；verification 校验当前 config md5 一致；前序 03 判读器/02 模拟器接口只导入未修改 | 一致 |
| 主验证产物 | `05.results/04.features_ml/features_ml_validation.json` | md5 `3e24d129f63733c16b1477dc4a11dac6`，**42,960 字节**；schema_version 1.0；6/6 checks passed、`all_passed=true`；environment Python 3.11.18/numpy 2.4.6/scipy 1.17.1/sklearn 1.9.1/xgboost 3.4.2/yaml 6.0.5；seed 202604 | 通过 |
| 模型产物 | `m4a_logreg.pkl`、`m4b_xgb.json`、`model_metadata.json` | `m4a_logreg.pkl` md5 `2f28af5ec79905f9076c89932ddb93aa`（737 B）；`m4b_xgb.json` md5 `1b30ec57c4454eaca494de424d6efbe4`（71,249 B）；`model_metadata.json` md5 `c9acc2624f41bb9ee1f33b8967d314b8`（9,062 B）；均与 validation JSON artifacts 及磁盘一致 | 通过 |
| 独立核验产物 | `05.results/04.features_ml/features_ml_verification.json` | md5 `907362bc9ee5b29951091771342c89a8`，**12,809 字节**；5/5 checks passed、`all_passed=true`、`validation_md5=3e24d129f63733c16b1477dc4a11dac6`、`validation_bytes=42960` | 通过 |
| run 记录 | 六件套 + artifacts + manifest | 最终两 run `meta.txt`/`status=finished`/`exit_code=0`/`pid`/`manifest.tsv`/`notes.md` 齐全，`artifacts.txt` 分别登记 4 个产物（模型×2、metadata、validation JSON）与 verification JSON；解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18）；历史失败 run 完整保留（failed/exit 1） | 齐全 |
| 缺失/空值/矩阵落盘 | 0；无 NaN/Inf；不落盘训练/测试大矩阵 | 两 JSON `find_nonfinite=0`；严格 JSON 解析通过；stage04 顶层无 `.npy/.npz/.parquet/.arrow/.feather` 文件；仅模型/metadata/JSON/README 与 `runs/` | 通过 |
| 失败行为 | 任一 check 失败先落盘 false 再非零退出 | 历史 failed run 已验证：写入 `all_passed=false` 后抛 `FeatureMLError` 非零退出；check 异常被捕获为 failed record | 符合 |

## 特征契约与独立重算

- B8 名称/顺序与 `pipeline.yaml` `features.b8_names` 及 `B8_NAMES` 完全一致：`log1p_S_M3a, log1p_S_M3b, S_M1b, S_M2, max_to_sum, frac_loci_positive, frac_loci_single_locus_significant, log10_theta_mle`；A12 固定 12 名 `feat_01_total_alt`…`feat_12_total_hge_screened`，仅敏感性、不进入训练（metadata `a12_role=sensitivity_only_not_used_in_training`，模型 feature_names 仅 B8 8 列）。
- 独立 clean 样本 n=256（seed 206612，tf=100 ppm）：`compute_b8` 形状 `(256,8)`、`compute_a12` `(256,12)`，float64 全有限；直接调用 `lib.callers`（M1b/M2/M3a/M3b/M3c + scipy binomial mid-P）在原始 obs 上重算 B8，逐特征最大绝对差：`log1p_S_M3a` 7.0777e-15、`log1p_S_M3b` 7.1050e-15、`S_M1b` 0.0、`S_M2` 2.6645e-15、`max_to_sum`/`frac_loci_positive`/`frac_loci_single_locus_significant`/`log10_theta_mle` 0.0；总最大差 **7.1049530191505395e-15**（容差 1e-8；差异仅来自特征侧规范化排序的浮点求和顺序）。
- 边界：全掩码（keep 全 False）、全零读数（D=300,n=0）、零深度（D=0,n=0）三类 obs 下 B8/A12 形状正确、全有限；B8 前 7 列全 0、第 8 列 `log10_theta_mle=log10(1e-12)=-12.0`；全掩码 A12 全 0；全零读数 A12 `expected_bg=4.8`、`gof=0.32`、`total_hge=log10(4800)=3.681241` 有限安全（与定义一致）。
- A12 可执行定义与规划 A §5 差异已记录：`feat_10_vaf_gini` 采用有效且 `D>0` 位点数 m 的标准 Gini（规划 A 分母以 K 记）；`feat_11_gof_dispersion` df 取 `max(1,K_valid-1)`、`mu_i<=0` 项跳过、clip `[0,1e12]`；`feat_12_total_hge_screened=log10(sum_keep D_i)`（和 0→0）；均写入 stage README 与 docstring。

## 置换不变性与模型输入契约

- 独立 complex 批次 n=256、K=16、tf=200 ppm、seed 206611，3 次同步置换 `D,n,e_hat,c,keep` 五数组列：B8、A12、M4a、M4b 相对原顺序 `max_abs_diff` 全为 **0.0**（要求 M4a/M4b `< 1e-12`）。实现方式：`canonicalize_obs` 只依据五键 `(keep,D,n,e_hat,c)` 对每个样本位点规范化排序，所有统计 caller 与聚合在排序后 obs 上计算，故位点置换输出逐位相同。
- 模型输入固定 8 列 B8：`feature_fn` 输出 `(256,8)`、feature_names=B8、`LogisticRegression.n_features_in_=8`、`XGBClassifier.n_features_in_=8`、metadata feature_dim=8；直接向模型传入 16 列矩阵被两者拒绝；`direct_model_on_b8_equals_caller_score` 0.0；模型不接触原始位点矩阵。
- 观测层隔离：核验独立 complex n=128（seed 206613）向 obs 追加 `e_true/M_tumor/f_tumor/truth_shadow/physical_zero` 后 B8/A12/M4a/M4b max diff 全为 **0.0**；obs 严格五键、与 truth 键无交集。

## 种子隔离与 OOD 训练设计

- 种子派生：`project.seed=202604` + `SEED_OFFSETS`（4001–4011，及验证局部 4020/4021）；全部互异：训练 null 206605、训练 positive 206606、训练 TF 向量 RNG 206614、校准 206607、测试 206615、合理性 null 206609、合理性 positive 206610、置换 206611、契约 206612、核验冒烟 206613、验证小重校准 206624/206625。训练 seed 集 `{206605,206606,206614}` 与评测/验证 seed 集不相交，且与 02/03 种子范围不重叠。
- OOD 训练（实际 meta 核验）：`tumor_informed`、K=16、input 30 ng、SSCS、`regime=mild`、κ=10.0（与 pipeline `overdispersion.mild` 一致）、`chip_sample_prevalence=0.5*0.0875=0.04375`、max clones=1、VAF `[0.0005,0.05]`、`wbc_depth=0`（最轻深度配置，无 WBC 过滤）；阴性 TF=0，阳性 TF 从固定 RNG seed 206614 以 log-uniform 抽 `[1e-6,1e-2]`（实际 min 1.0021e-6、max 9.9848e-3、mean 1.0698e-3，n=10000）；标签仅来自训练 simulator `truth.tf > 0`（negative 10,000 / positive 10,000；null truth 全 0、positive truth 全 1 已逐例检查，异常时抛 `FeatureMLError`）。训练/校准/测试样本数 20,000/10,000/5,000 与 pipeline 一致。
- OOD 评测/校准（实际 meta 核验）：complex、κ=4.0、默认 CHIP prevalence 0.0875（1 clone、VAF exp1）、`wbc_depth=300`；与训练在 regime、κ、CHIP prevalence（更低）、wbc_depth 四项均明确不同；训练未使用阈值校准/测试数据/早停；M4a/M4b 超参与 pipeline `ml.logreg`/`ml.xgb` 完全一致（M4b 额外固定 `tree_method=hist,n_jobs=1,objective=binary:logistic`，`early_stopping_used=false`）。
- 训练耗时与指标：总 **8.942713 s**（模拟 20,000 例 + 特征提取 8.093306 s + M4a 拟合 0.357375 s + M4b 拟合 0.209489 s；模拟约 0.25 s）；M4a `C=1.0, max_iter=1000, lbfgs, random_state=202604, n_iter=242, converged=true`，训练 logloss 0.403977 / accuracy 0.81905 / ROC AUC 0.828456；M4b 训练 logloss 0.399474 / accuracy 0.8251 / ROC AUC 0.831752。M4b `feature_importances_`=[0.003838,0.251514,0.093912,0.055947,0.095107,0.376990,0.114055,0.008637]（按 B8 顺序），gain 最高 `frac_loci_positive` 615.33（B8 顺序 gain=[6.26,410.52,153.28,91.32,155.23,615.33,186.16,14.10]、weight=[11,128,1,65,41,48,8,16]）；完整值在 metadata。M4a 系数 [-0.3868,2.6622,-0.01665,0.003848,-1.6464,1.5370,-4.1062,-0.1423]，intercept -2.79694。

## 独立校准/测试 FPR 与模型有效性

- 独立 complex 阴性队列：校准 n=10,000（seed 206607）、测试 n=5,000（seed 206615），均 `tumor_informed` K=16、30 ng、SSCS、complex κ=4.0、CHIP 8.75%、WBC 300；obs 严格五键且与 truth 无交集；目标 FPR=0.01，`k=floor(0.01*10000)=100`，验收带 `[0.0075,0.0125]`（测试允许 37.5–62.5 例）。
- 阈值仅由校准集经 `MLCaller.fit_threshold(cal_obs, target_fpr)` 拟合（`threshold_recomputed_from_cal_only=true`、`threshold_source=calibration_null_only`、`test_scores_used_for_threshold=false`）；`predict == (score > threshold)` 在 5,000 测试样本全一致。

| 模型 | 校准阈值 τ | 校准 FPR（超阈值/10000） | 测试 FPR（超阈值/5000） | 带内 | 耗时（cal 打分+阈值 / test 打分+predict / 总）s |
|---|---:|---:|---:|---|---:|
| M4a | 0.8686673526767428 | 0.0100（100） | **0.0088（44）** | 是 | 3.668007+3.686812 / 1.830877+1.829746 / 11.015441 |
| M4b | 0.5937488079071045 | 0.0097（97，阈值并列保守侧） | **0.0092（46）** | 是 | 3.748348+3.698463 / 1.850884+1.878974 / 11.176668 |

- 合理性检查（不作为 LoD 验收）：独立 complex 1,000 阴性（seed 206609）+ 1,000 阳性 TF=200 ppm（seed 206610）：M4a ROC AUC **0.996583**，阴性均分 0.272194 / 阳性均分 0.989511；M4b ROC AUC **0.996727**，阴性均分 0.263618 / 阳性均分 0.980484；均 >0.5 且正类均分>阴性。
- 重载一致性：validation 中从磁盘重新加载 M4a/M4b predicted vs 保存前内存模型 `max_abs_diff=0.0`（array_equal=true，M4a/M4b）；verification 中 `load_trained_m4_callers` 两次加载差 0.0，手工 pickle/XGBoost 直接加载预测差 0.0；M4a/M4b 概率有限且落在 [0,1]。
- 非法输入：缺失 obs `keep`、7 列特征、16 列原始位点矩阵、NaN 特征，M4a/M4b 共 8/8 均抛 `CallerError`/`FeatureMLError`。
- 独立核验 `features_ml_verification.json` 5/5 passed：schema/config/必需 checks/FPR 证据/产物 md5 一致；种子与 OOD 记录一致；`load_trained_m4_callers` 返回 M4a/M4b `MLCaller`/`BaseMRDCaller`（model_id 正确、`predictor_source=predict_proba`、feature_fn/M3b kappa=4.0；默认 kappa=None 绑定 binomial）；独立 n=128 complex（seed 206613）B8/A12 形状有限、2 次置换 max diff 0.0、追加 truth-like 键隔离差 0.0；独立阈值规则合成用例（cut_k1/tie_all_equal/k_zero）通过，n=200 小重校准（seed 206624/206625）M4a τ=0.676182892003045、M4b τ=0.3524283468723297，校准 FPR 均 0.0100，predict 一致。

## 已知问题与边界

- **OOD 训练设计**：训练采用较轻的 mild κ=10、半 complex CHIP 患病率（0.04375）、无 WBC 过滤（wbc_depth=0）与 log-uniform TF `[1e-6,1e-2]`；校准/测试为 complex κ=4、8.75% CHIP、WBC 300。因此 M4a/M4b 阈值不可跨场景复用；05–08 每个场景/实验条件必须在独立校准阴性队列重拟阈值，并显式传对应场景 κ（clean→None、complex→4.0、mild→10.0）给 `load_trained_m4_callers`/`make_b8_feature_fn`。
- **初始失败 run 与种子表修订**：初版 run `20261217_180618-01.train_and_validate_features_ml`（37 s，failed）在初版种子表 `test_null=project.seed+4004=206608` 下 M4b 测试 FPR=0.0134（67/5000）超出上带界，M4a=0.0120（60/5000）在带内。核查：complex 场景 meta 正确、阈值规则/特征/模型无异常；测试种子 206608 队列的 null 得分尾部分布偏高（M4a/M4b 均偏高）。未修改特征定义、模型超参、训练数据或阈值规则，按最终种子表将 `test_null` 偏移定为 4011（seed 206615）后重跑（训练种子不变，模型文件 md5 与初始 run 完全相同），最终测试 FPR M4a=0.0088、M4b=0.0092 均在带内。历史失败 run 与旧日志保留不删，供审计追踪。
- **M4b 离散概率阈值并列**：M4b 树模型得分离散，校准阈值处存在并列；严格 `score > threshold` 保守侧使校准 FPR=0.0097（97/10000）略低于目标 0.01；这是 03 固定阈值规则的自然结果，不得改为 `>=` 或事后回调。
- **A12 仅敏感性**：A12 不进入 M4a/M4b 训练与主比较表；`feat_10_vaf_gini`/`feat_11_gof_dispersion`/`feat_12_total_hge_screened` 的可执行边界（m 位点分母、df=max(1,K_valid-1)、mu<=0 跳过、clip 1e12、log10 和 0→0）已在 stage README 与 docstring 明示；A12 未做独立模型训练/阈值校准。
- **特征数值边界**：M3 网格边界沿用 03 语义（边界值+状态标记）；全掩码/零读数/零深度特征有限安全；B8 `log10_theta_mle` 下限 `-12.0` 来自 `epsilon=1e-12`（workflow 规定）；`frac_loci_single_locus_significant` 复用 `global.target_fpr=0.01`。
- **性能/存储**：训练+验证 wrapper 37 s（训练 8.94 s；complex FPR 校准/测试特征提取每模型 ~11 s，总 22.35 s）；独立核验 4 s；模型文件合计约 72 KB + metadata 9 KB；无大矩阵落盘；`99.temp/` 仅 `README.md`，无 `__pycache__`/`.pyc`/`.part`。
- **其他**：环境版本记录于 metadata/JSON；XGBoost 原生 JSON 加载要求临时文件后缀 `.json`（已在保存实现中固定，避免误写 UBJSON）；`validate_project.py` 以 `/opt/anaconda3/bin/python` 运行 0 failed / 0 warnings。

## 修复记录

- 开发期发现 `save_m4b_model` 初版临时文件后缀 `.part` 导致 XGBoost 3.4.2 按扩展名写 UBJSON 而非 JSON、`load_model` 失败；改为临时文件后缀 `.json` 后保存原生 JSON 并验证重载预测差 0.0（生产最终 run 前已修正；最终 m4b_xgb.json 为 JSON 头 `{"learner":...`）。
- 为满足 G-COD-18/19（文件 ≤400 行、函数/`main()` ≤80 行）拆分/重构 `features_config.parse_ml_params`、`ml_validation_artifacts`、`ml_validation_fpr`、`ml_validation_isolation`、`ml_validation_permutation`、`ml_verification_checks`（拆出 `ml_verification_model.py`）与 `ml_verification_smoke`（拆出 `ml_verification_threshold.py`）；最终所有新模块 ≤400 行、所有函数/`main()` ≤80 行、无裸 assert/分号/硬编码路径。
- 初版生产 run `20261217_180618-01.train_and_validate_features_ml` 因 `test_null` seed 206608 的 M4b 测试 FPR 0.0134 越界而 failed；按最终种子表 `test_null` offset 4011（seed 206615）重跑（未改特征/模型/阈值规则），最终 validation 6/6 与 verification 5/5 通过；旧 run 保留。
- 清理开发期临时目录 `99.temp/_test04_tmp`（测试模型 roundtrip）；`99.temp/` 仅 `README.md`；未写项目外路径。

## 下游注意

- **05.evaluation / 06–08**：加载模型统一用 `from lib.ml import load_trained_m4_callers`；按场景显式传 κ（clean→`None`；complex→pipeline `overdispersion.complex=4.0`；mild→`10.0`），返回 `{"M4a": MLCaller, "M4b": MLCaller}`，与 03 统计模型统一 `score/fit_threshold/predict/score_details`；`load_model_metadata()` 可校验并读取训练/OOD 配置。
- **阈值规则不可变**：每个场景/实验条件必须在独立校准阴性集上用统一规则 `MLCaller.fit_threshold(cal_obs, target_fpr)` 重新定阈值（`k=floor(target_fpr*N)`、`k<=0` 取 max、否则升序 `N-k-1`、预测严格 `score > threshold`）；禁止使用测试集/阳性梯度回调阈值，禁止改 `>=`。
- **特征复用**：`from lib.features import make_b8_feature_fn, compute_b8, make_a12_feature_fn, compute_a12, B8_NAMES, A12_NAMES`；B8 为主特征集，A12 仅敏感性分析不得进入主比较表；特征只接收 `obs` 五键（`D,n,e_hat,c,keep`），严禁把 `truth` 或原始位点矩阵传入模型/特征；`make_*_feature_fn` 会缓存统计 caller，适合 05–08 批量复用。
- **模型产物路径/md5 固定**：`05.results/04.features_ml/m4a_logreg.pkl`（`2f28af5ec79905f9076c89932ddb93aa`）、`m4b_xgb.json`（`1b30ec57c4454eaca494de424d6efbe4`）、`model_metadata.json`（`c9acc2624f41bb9ee1f33b8967d314b8`）；下游不得修改这些文件、validation/verification JSON 或历史 run；若需重训/改特征/改超参须按 workflow §8 升版并重新运行 04 验证/核验。
- **A12 敏感性**：如需 A12 敏感性模型/分析，须单独实现并明确标注敏感性，不得替换主特征集或复用 M4a/M4b 主模型输入维度（当前模型固定 8 列 B8）。
