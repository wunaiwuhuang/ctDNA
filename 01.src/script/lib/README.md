# lib

公共库：不编号、不产生 `05.results/lib/`（G-LAY-05）。业务脚本用 `from lib import ...` 导入（`run_wrapper.sh` 已设置 `PYTHONPATH=01.src/script`）。

> 2026-12-17 09.report_figures 收尾说明：本阶段**未新增或修改 `lib/` 任何文件**（仍为下列 93 个 `.py` + `run_wrapper.sh`）；报告/图表/核验专用 helper 全部位于阶段目录 `01.src/script/09.report_figures/`（`report_*.py`），不改变共享库契约。

## 现有文件（已实现）

| 文件 | 用途 | 行数 |
|---|---|---:|
| `__init__.py` | 包声明 | — |
| `run_wrapper.sh` | 所有阶段共用的唯一 run 入口：创建 `05.results/<stage>/runs/YYYYMMDD_HHMMSS-<script>/`，写 `meta.txt`（paths/pipeline/workflow 三 md5、seed、host、command 等）、`status`、`exit_code`、`pid`、`manifest.tsv`、`notes.md`，并把 stdout/stderr 合并写入 `01.src/logs/YYYYMMDD_HHMMSS-<stage>-<script>.log` | — |
| `priors_common.py` | 01.priors 共享配置/环境/路径解析、clinical 表读取、MAF 流式读取（跳注释/按列名索引）、SNP 分类（负计数异常行归入 `negative_counts` 剔除）、6/12 通道映射与 `PriorsError` | 384 |
| `priors_stats.py` | p*(n-1) 线性插值分位数、均值/样本 sd/偏度、分块 md5、递归非有限值检测、严格 JSON 原子写（`99.temp/` 临时文件 + `os.replace`）、`$RUN/artifacts.txt` 写出 | 149 |
| `priors_tissue.py` | TRACERx/LUAD/LUSC 临床映射与 MAF 扫描：组织频谱计数、k_avail 唯一键集合、TRACERx `-R` clonal 记录 | 328 |
| `priors_summary.py` | 6/12 通道频谱汇总与比例归一、k_avail 摘要/固定分箱直方图、`cfdna_input_ng` 分布与分位点/偏度 | 255 |
| `priors_clonal.py` | TRACERx 多区域 clonal/vs subclonal 共享度、top-16/32/50 高平均 VAF 位点检查，并与 `pipeline.yaml` clonality 默认值对齐 | 207 |
| `priors_chip.py` | cfdna_msk_2019 cfDNA 过滤（含 `negative_counts` 审计键）与配对肿瘤比较、4 个 `chip_vaf` 子集摘要、log10 VAF 矩估计与 `fit_note` | 307 |
| `priors_chip_genes.py` | msk_ch_2020 MAF 扫描（确认 count 列全空）、单碱基 SNP 基因权重/携带率与 TP53 无 VAF 说明 | 275 |
| `priors_notes.py` | 01.priors 的 `method_notes` 与 `notes[]` 生成（清洗计数、ctDNA/negative_counts/TP53/CHIP 代理/clonal/fallback/无 NaN-Inf） | 328 |
| `priors_validation_meta.py` | 校验：顶层 schema、递归有限性、sources inventory+磁盘分块 md5、notes 关键事实、filter_audit 对账（含 `negative_counts` 键及 retained=0 校验）、校验运行框架 | 319 |
| `priors_validation_distribution.py` | 校验：6/12 通道频谱与 by_study、k_avail、clonal_fraction 与 pipeline 对齐 | 305 |
| `priors_validation_science.py` | 校验：chip_vaf（含 4 子集）、chip_gene_weights（top15/TP53）、cfdna_input_ng 及源患者表重算 | 365 |
| **`simulator.py`** | **02.simulator 稳定公开入口**：导出 `Simulator`、`SimulatorError`、`load_simulator`、`load_simulator_config`、`build_fixed_panel_metadata`、`OBS_FIELD_NAMES`/`TRUTH_*` 字段常量；只读配置，输出 `{'obs','truth','meta'}` | 43 |
| `simulator_common.py` | 02 共享错误 `SimulatorError`、`$PROJECT_ROOT`/`$RUN` 校验、项目相对路径、YAML/严格 JSON 读取、md5、递归有限性检测、`to_builtin`、严格原子 JSON 写（`99.temp/` + `os.replace`）、`artifacts.txt` | 208 |
| `simulator_config.py` | 配置上下文加载：`load_simulator_config(project_root=None)` 读 `paths_*.yaml`、`pipeline.yaml`、`05.results/01.priors/priors.json` 并校验；`load_simulator()` 工厂；`build_fixed_panel_metadata(pipeline)` 构建固定 Panel 15/15/20 分组/索引/权重/示例基因 | 279 |
| `simulator_params.py` | 参数校验与解析：维度/seed/tf/input_ng 向量、UMI/误差通道表、tracking/regime、过离散 κ（auto 映射）、Gamma 深度形状、channel_mode、默认值从 pipeline 读取 | 272 |
| `simulator_scenarios.py` | 场景解析：CHIP prevalence/max clones/VAF range/locus weights（归一化、全 0 均匀）、WBC mode/depth/min support/beta_escape 与 `wbc_min_support_override` | 199 |
| `simulator_sampling.py` | 向量化抽样组件：通道分配（按样本/按位点/显式 indices，逆 CDF 分类抽样）、clonality、CHIP 位点/克隆数与 log-uniform VAF、WBC 机制化/参数化、Beta-Binomial `e_true` | 231 |
| `simulator_layers.py` | 四层单一路径：L1 Poisson 分子池+精确两步二项多项拆分、L2 转化/Gamma 深度、L3 错误读数+WBC keep/`m_chip_res`+观测读数、L4 `obs`/`truth` 组装与恒等式/物理零/解析式；导出字段常量 | 216 |
| `simulator_meta.py` | JSON-safe `meta` 组装：模式、seed、输入/tf 摘要、通道/误差表、κ、clonality、CHIP、WBC、公式/语义标注 | 142 |
| `simulator_core.py` | `Simulator(pipeline, priors, seed=None)` 与 `simulate(...)`：校验、单一 PCG64 RNG 顺序驱动 L1–L4、返回隔离的 obs/truth/meta | 145 |
| `simulator_validation_core.py` | 校验核心：`validation_params`（从 pipeline 读测试场景参数）、共享 clean/complex/fixed_panel 10k 模拟、clean/complex 物理零检查、性能检查、标准 check record | 218 |
| `simulator_validation_integrity.py` | 校验：逐项恒等式（`n`/`D`/`N_pool`/定义/解析式，记录 `max_abs_err`/`checked_elements`/`passed`）、NaN/负值/形状/dtype/布尔/字段隔离完整性 | 250 |
| `simulator_validation_modes.py` | 校验：fixed_panel 元数据分组、CHIP prevalence/clones/VAF/分组位点/WBC/channel、clean/complex、residual 场景与配置一致性 | 342 |
| `simulator_validation_repro.py` | 校验：28 数组字节级 sha256 复现（同 seed 相等/异 seed 不同）+ 28 个非法参数用例与 6 个特性用例 | 257 |
| `simulator_validation_wbc.py` | 校验：WBC 配置映射、depth 0 全 keep、depth 300 高/低 VAF、depth 3000 min support 3 对照 depth 300 min support 2、参数化 escape 敏感性 | 221 |
| `simulator_validation.py` | 校验套件编排 `run_validation_suite(config)` 与 `required_check_names()`（返回 13 项 check 记录和聚合计数） | 113 |
| `simulator_verification.py` | 独立核验（不复用 validation 生成代码）：schema/config md5、必需 check、物理零重算、恒等式/完整性、seed 复现；调用场景核验模块 | 352 |
| `simulator_verification_scenarios.py` | 独立核验：WBC 配置/行为、fixed_panel 分组/比例/场景、参数校验、性能与 shape/bytes 一致性 | 296 |
| `simulator_verify_smoke.py` | 独立冒烟：`load_simulator()` 后 n=200 K=8 复现、恒等式/隔离/形状/dtype、异 seed、加权 fixed_panel 强制 locus 0、非法输入哨兵 | 269 |
| **`callers.py`** | **03.callers 稳定公开入口**：导出 `BaseMRDCaller`、`MLCaller`、`M1aCaller`–`M3cCaller`、`MODEL_IDS`、`STATISTICAL_CALLER_CLASSES`、`build_statistical_caller`、观测/阈值校验与配置加载 | 87 |
| `callers_common.py` | `CallerError`、`MODEL_IDS`、五键观测严格校验（形状/有限/非负/整数/e_hat∈(0,1)/keep）、log mid-P helper、`fit_threshold_from_scores` 阈值规则 | 236 |
| `callers_config.py` | 从 paths/pipeline 解析 caller 参数（m1a_min_support、m1b_min_loci、theta 网格、m3c_min_k、m3c_trim_top_n、overdispersion κ、target_fpr、种子/FPR 带）、stage03 路径 | 243 |
| `callers_base.py` | `BaseMRDCaller` 抽象接口（`score`/`fit_threshold`/`fit_threshold_from_scores`/`predict`/`score_details`）与 `MLCaller`（callable/`predict_proba`/`decision_function` 适配、特征/输出校验、五键隔离） | 234 |
| `callers_midp.py` | `M1aCaller`（单点 mid-P 最大）、`M1bCaller`（共享单点得分的第 `min_loci` 顺序统计量）、`M2Caller`（Poisson 联合计数 mid-P） | 214 |
| `callers_m3_core.py` | 向量化 Poisson/Binomial/Beta-Binomial 对数似然网格、`ell'(0)` 解析导数、M3c `(-n,locus_index)` 确定性修剪、theta 状态与边界标记核心 | 259 |
| `callers_m3.py` | `M3aCaller`（联合泊松 LLR）、`M3bCaller`（`kappa=None`→binomial / 正 κ→Beta-Binomial）、`M3cCaller`（trimmed M3a）分批计算与 `score_details` | 314 |
| `callers_validation.py` | 03 验证套件编排（12 项必需 checks 顺序/汇总，异常转 passed=false） | 237 |
| `callers_validation_models.py` | 场景种子派生（project.seed+3001/3002/3003）、独立校准/测试阴性模拟、6 模型阈值/FPR/接口评估、阈值协议检查 | 368 |
| `callers_validation_rules.py` | 阈值规则契约（切点/k=0/并列/全等/非法）与 M3b κ/binomial/complex κ=4 冒烟检查 | 169 |
| `callers_validation_cases.py` | M3c 单点 CHIP 极端用例与 tie-break、M1a/M1b、零/边界、keep 掩码与观测隔离检查 | 299 |
| `callers_validation_invalid.py` | 18 个非法 obs、6 模型拒绝缺失/负值、9 个非法构造参数、非法阈值/target FPR 的 `CallerError` 校验 | 190 |
| `callers_validation_ml.py` | `MLCaller` 适配器自测（callable、sklearn `predict_proba`、`decision_function`、feature_fn 五键隔离、11 个非法用例） | 271 |
| `callers_verification.py` | 独立核验 validation JSON：schema/config md5、12 项必需 check、6 模型 FPR/阈值指标重算、边界/ML 证据 | 329 |
| `callers_verify_smoke.py` | 独立 n=200 K=8 固定 seed 冒烟（seed+3010/3011）：阈值三方复算、`predict==score>threshold`、非法输入、观测隔离 | 292 |
| **`features.py`** | **04.features_ml 特征稳定入口**：导出 `B8_NAMES`/`A12_NAMES`/`FeatureMLError`/`FeatureExtractor`/`compute_b8`/`compute_a12`/`make_b8_feature_fn`/`make_a12_feature_fn`；缓存统计 caller，obs 五键规范化排序保证位级置换不变 | 111 |
| `features_common.py` | 04 共享：`FeatureMLError`、B8/A12 常量、pipeline 特征契约校验、`kappa`（None=binomial/正数=Beta-Binomial，拒绝 `"auto"`）、`target_fpr`、`canonicalize_obs`、统计 caller 构建/校验、特征矩阵校验 | 300 |
| `features_config.py` | 04 配置：解析 pipeline `features`/`ml`（样本数/logreg/xgb 超参）与 stage04 路径/workflow md5/模型文件名；`load_feature_ml_config` | 239 |
| `features_b8.py` | B8 计算：`log1p_S_M3a`、`log1p_S_M3b`、`S_M1b`、`S_M2`、`max_to_sum`、`frac_loci_positive`、`frac_loci_single_locus_significant`（binomial mid-P）、`log10_theta_mle` | 132 |
| `features_a12.py` | A12 敏感性计算（规划 A §5 12 维：total_alt/expected_bg/agg_snr/llr_full/theta_mle/llr_trimmed/breadth/gini/gof/total_hge） | 187 |
| **`ml.py`** | **04.features_ml 模型稳定入口**：导出 `train_and_save_m4_models`、`fit_m4a_model`/`fit_m4b_model`、`load_model_metadata`、`load_trained_m4_callers`、`derive_feature_ml_seeds`、`training_design`、`evaluation_ood_scenario`、`environment_versions`、`FeatureMLError` | 51 |
| `ml_data.py` | 04 种子表 `SEED_OFFSETS`（4001–4011，test_null=4011）、mild/light OOD 训练设计、complex OOD 场景、10k+10k 训练队列（标签仅来自训练 `truth.tf>0`）与独立评测批模拟 | 356 |
| `ml_training.py` | M4a L2 LogisticRegression（C/max_iter/lbfgs）与 M4b XGBClassifier（pipeline `ml.xgb` 全部超参 + `tree_method=hist,n_jobs=1,objective=binary:logistic`，无早停）训练、指标、gain/weight、metadata 构建与保存编排 | 380 |
| `ml_models.py` | M4a pickle/M4b 原生 JSON（临时文件后缀 `.json`）原子保存与校验加载、`load_model_metadata`、`load_trained_m4_callers(project_root=None, pipeline=None, kappa=None, target_fpr=None)` 返回 `{"M4a": MLCaller, "M4b": MLCaller}` | 292 |
| `ml_validation.py` | 04 六项验证编排（异常转 failed record）：feature_contract/permutation_invariance/cohort_seed_isolation_and_ood/independent_calibration_and_test_fpr/model_validity_and_data_checks/artifacts_and_metadata | 117 |
| `ml_validation_contract.py` | 特征名称/顺序/形状/有限/独立重算/边界用例检查 | 254 |
| `ml_validation_permutation.py` | n=256 独立 complex 批次 3 次列置换（B8/A12/M4a/M4b max diff）与固定 8 列 B8 模型输入契约 | 190 |
| `ml_validation_isolation.py` | 种子互异/训练评测隔离、训练 vs complex OOD 差异、meta 对账、无泄露与 pipeline 超参核对 | 238 |
| `ml_validation_fpr.py` | 独立 complex 校准 10k/测试 5k 的阈值拟合/FPR/耗时/predict 一致性检查 | 244 |
| `ml_validation_model.py` | 合理性 AUC（1k+1k、200ppm complex）、重载一致性、非法输入拒绝、feature importance 检查 | 259 |
| `ml_validation_artifacts.py` | 产物 md5/bytes、metadata 契约与无大矩阵落盘检查 | 166 |
| `ml_validation_report.py` | 构建 `features_ml_validation.json` payload（特征/训练/OOD/种子/模型配置/artifacts） | 145 |
| `ml_verification.py` | 独立核验编排与 `features_ml_verification.json` payload（含 validation md5/bytes） | 144 |
| `ml_verification_checks.py` | validation schema/config/必需 checks/FPR 证据/产物 md5、种子与训练记录一致性 | 302 |
| `ml_verification_model.py` | `load_trained_m4_callers` 接口/kappa 绑定/两次重载与手工直接加载模型预测一致性 | 201 |
| `ml_verification_smoke.py` | 独立 n=128 complex 特征/2 次置换/truth-like 键观测隔离冒烟 | 233 |
| `ml_verification_threshold.py` | 独立阈值规则合成用例（cut/tie/k=0）与局部 seed n=200 复杂小重校准 | 169 |
| **`evaluation.py`** | **05.evaluation 稳定公开入口**：导出 `EvaluationError`、`OBS_KEYS`/`LOD_STATUSES`/`TF_STAR_STATUSES`/`THRESHOLD_RULE_DESCRIPTION`、`load_evaluation_config`、`exp1_scenario`、`derive_evaluation_seeds`、`evaluate_calibration_and_test`、`classify_lod_status`、`fit_probit_batch`、`probit_lod95`、`attribute_false_negatives`、`check_theoretical_zero`、`compute_tf_star` | 74 |
| `evaluation_common.py` | 05 共享：`EvaluationError`、常量、50xx 种子派生、五键 obs 投影校验、mask/predictions 校验 | 166 |
| `evaluation_config.py` | 05 配置：paths/pipeline/priors 上下文、`global.*` 参数解析、workflow md5、stage03/04/05 路径、clean/complex Exp1 场景（K/input/UMI/wbc_depth/κ） | 270 |
| `evaluation_fpr.py` | 独立校准/测试 FPR helper：仅校准集 `score`+`fit_threshold_from_scores` 拟合阈值，严格 `score>threshold` 预测，返回阈值/计数/比率/带内/隔离证据 | 177 |
| `evaluation_probit_core.py` | Probit 输入校验、`classify_lod_status` 边界/过渡选点（0.01<rate<0.999 + 邻点/跨目标相邻对）、向量化 2 参数二项 Probit Fisher scoring 批量拟合（log_ndtr 稳定） | 259 |
| `evaluation_probit.py` | `probit_lod95`：公式反解、边值裁剪、within-grid Binomial Bootstrap 2.5%/97.5% CI、状态/note/字段组装 | 246 |
| `evaluation_fn_core.py` | FN 校验、理论零概率重算（保留/过滤前）与 truth 对账（1e-9）、2×2 计数/速率/份额恒等式、n_pos=0 payload | 329 |
| `evaluation_fn.py` | `attribute_false_negatives`、`check_theoretical_zero` 公开入口 | 188 |
| `evaluation_tf_star.py` | `compute_tf_star`：TF* log10 线性插值、精确 0.5 命中、None/NaN 丢弃、状态与异常校验 | 191 |
| `evaluation_validation.py` | 05 校验编排（9 项必需 checks 顺序/汇总/异常转 failed） | 164 |
| `evaluation_validation_env.py` | 配置 md5/global 参数/种子协议/clean-complex 场景核对 | 161 |
| `evaluation_validation_probit_numeric.py` | Probit 合成真值恢复、statsmodels 参考对比、公式反解、500 次 Bootstrap 可复现 | 222 |
| `evaluation_validation_probit.py` | Probit 边界/全零/全满/负斜率/分离/准分离、classify 独立用例、16 非法输入拒绝 | 276 |
| `evaluation_validation_fpr.py` | clean 8 模型独立校准/测试 FPR（复用 03 零种子，阈值/FPR/接口/带内与耗时） | 226 |
| `evaluation_validation_fn_mock.py` | FN mock 精确计数/恒等式/mask/n_pos=0/全 FN=0/n_molecule_present=0/理论篡改/非法输入 | 318 |
| `evaluation_validation_fn_sim.py` | clean M3a 与 complex WBC300 M3b(kappa=4) 模拟 FN 归因、理论零概率与 WBC 前后对比 | 265 |
| `evaluation_validation_tf_star.py` | TF* 合成场景、精确命中、无穿越、None/NaN、不足点、互补校验与非法输入 | 193 |
| `evaluation_validation_interface.py` | 合成 recording caller 五键隔离/校准-only/额外 bomb 键/非法 evaluate 输入/500 bootstrap 计时 | 337 |
| `evaluation_validation_api.py` | API 导出/docstring、有限严格 JSON、stage05 无大矩阵检查 | 131 |
| `evaluation_validation_report.py` | 构建 `evaluation_validation.json` payload（环境/配置与上游产物 md5/spec/checks/summary） | 181 |
| `evaluation_verification.py` | 05 独立核验编排与 `evaluation_verification.json` payload（含 validation md5/bytes） | 155 |
| `evaluation_verification_checks.py` | 核验 validation schema/config 与上游产物 md5、spec/params/seeds、必需 checks 全通过 | 147 |
| `evaluation_verification_evidence.py` | 核验指标证据自洽：Probit diffs/bootstrap、8 模型 FPR 计数与 03.callers 6 模型逐位复算、FN/理论/TF*/接口/API | 307 |
| `evaluation_verification_probit.py` | 独立核验：statsmodels 重拟记录合成 counts + 新合成案例（seed 207616）对比与 Bootstrap 复现 + 独立边界 | 282 |
| `evaluation_verification_fn_tf.py` | 独立核验：新 FN mock（8 阳性+2 阴性）计数/恒等式/理论/WBC 前后/mask/n_pos=0 + TF* 独立插值用例 | 307 |
| `evaluation_verification_helper.py` | 独立核验：合成 caller 阈值规范复算/改测试观测不改阈值 + 小模拟 M1a（seed 207615/207617）+ API 符号/docstring | 311 |

所有模块均 ≤400 行；函数 ≤80 行；公开接口有 docstring；生产校验抛 `SimulatorError`/`PriorsError`/`CallerError`/`FeatureMLError`/`EvaluationError`，不使用裸 `assert`。

## 用法

包装器运行：

```bash
PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh <stage> <script> [args...]
```

可选：`RUN_INPUTS=<file>` 在启动前校验输入并写入 `input.<n>`；脚本将产物相对路径逐行写入 `$RUN/artifacts.txt`，wrapper 收尾时填入 `manifest.tsv`。

### 02.simulator 配置加载与模拟 API（供 03–08 下游）

```python
from lib.simulator import (
    Simulator, SimulatorError, OBS_FIELD_NAMES, TRUTH_REQUIRED_FIELDS,
    build_fixed_panel_metadata, load_simulator, load_simulator_config,
)

config = load_simulator_config()   # project_root 缺省取 $PROJECT_ROOT
# config 含 paths/pipeline/priors、paths_md5/pipeline_md5/priors_md5、results/stage01/stage02 目录
sim = load_simulator()             # 或 Simulator(config["pipeline"], config["priors"], seed=...)
result = sim.simulate(n_samples=10000, K=16, tf=100e-6, seed=202604,
                      input_ng=30.0, umi_mode="sscs",
                      tracking_mode="tumor_informed", regime="complex",
                      wbc_depth=300)
obs, truth, meta = result["obs"], result["truth"], result["meta"]
panel = build_fixed_panel_metadata(config["pipeline"])
# panel["K"]=50, panel["group_sizes"]={"myeloid_chip":15,"chip_driver_overlap":15,"lung_specific":20}
```

- 默认值全从 `pipeline.yaml` 读取（`hge_per_ng`、`default_input_ng`、`conversion_efficiency`、`depth_gamma_shape`、`clonality`、`chip.*`、`experiments.exp2.*`、`error_channels`、`overdispersion`、`wbc_filter`、`project.seed`）；`priors.json` 只提供 `mutation_spectrum_6`（校验 6 通道、非负、正和并归一化）。
- `simulate` 关键参数与语义、`obs` 五键、`truth` 23 键、`meta` 字段、CHIP/WBC/物理零/解析式口径详见 `01.src/script/02.simulator/README.md` 与 `02.simulator/AUDIT.md`。
- 观测/真值隔离：`obs` 严格只有 `D,n,e_hat,c,keep` 五键；真值仅 `truth` 返回。下游 03/04 只允许传 `obs`；05 评测才使用 `truth`。
- 关键敏感性开关：`wbc_mode="parametric"`（仅敏感性，`keep` 全 True）、`beta_escape`、`chip_locus_weights`（固定 Panel 按组权重）、`chip_sample_prevalence`/`chip_max_clones_per_sample`/`chip_vaf_range`、`c_override`、`channel_indices`/`channel_mode`、`depth_gamma_shape`（可传 `pipeline.simulator.optional_depth_gamma_shape_sensitivity`）、`overdispersion_kappa`（缺省 `"auto"`，`residual→clean null`）、`wbc_min_support_override`（仅未知 depth 时显式提供）。

### 03.callers 判读器 API（供 04–08 下游）

```python
from lib.callers import (
    BaseMRDCaller, MLCaller,
    M1aCaller, M1bCaller, M2Caller, M3aCaller, M3bCaller, M3cCaller,
    CallerError, MODEL_IDS, STATISTICAL_MODEL_IDS, STATISTICAL_CALLER_CLASSES,
    build_statistical_caller, fit_threshold_from_scores,
    validate_obs, validate_target_fpr, validate_threshold,
    load_callers_config, load_caller_params, get_scenario_kappa,
    THRESHOLD_RULE_DESCRIPTION,
)

config = load_callers_config()          # paths/pipeline/priors md5 + params + stage03_abs
caller = build_statistical_caller("M3a")  # 默认参数从 pipeline.yaml 读取
scores = caller.score(obs)               # float64 (S,), finite；仅读 obs 五键
threshold = caller.fit_threshold(cal_null_obs, target_fpr)   # 仅在独立校准阴性上
calls = caller.predict(test_obs, threshold)  # int8 0/1 = (score > threshold)
details = caller.score_details(obs)      # M3a: theta_hat/theta_status/log_likelihood_0/ell_prime_0 等
```

- `BaseMRDCaller`：抽象 `score(obs)`；实现 `score_details(obs)`（默认 `{"score": ...}`）、`fit_threshold(null_obs, target_fpr)`、`fit_threshold_from_scores(null_scores, target_fpr)`（Python float）、`predict(obs, threshold)`（严格 `score > threshold`，int8 0/1）。输入校验失败抛 `CallerError`。
- 阈值规则（`THRESHOLD_RULE_DESCRIPTION`）：`N=len(null_scores)`，`k=floor(target_fpr*N)`；`k<=0` 取 `max(scores)`；`k>=N` 抛错；否则 `threshold=sorted_ascending[N-k-1]`；预测严格 `>`，并列分数全部排除，校准 FPR `<= k/N <= target_fpr`；`0<target_fpr<1` 强制校验。
- 6 个统计模型构造参数默认全部来自 pipeline：`M1aCaller(min_support=None, batch_size=None)`（`callers.m1a_min_support`）、`M1bCaller(min_loci=None, min_support=None, batch_size=None)`（`m1b_min_loci`+同 M1a 单点得分）、`M2Caller(batch_size=None)`、`M3aCaller(theta_grid_log10_range=None, theta_grid_points=None, batch_size=None)`、`M3bCaller(kappa=None, ...)`（`None`→`"binomial"` 二项似然；有限正 κ→Beta-Binomial `BetaBinomial(D, κp, κ(1-p))`，κ 由场景 prior 传入，不读 truth `e_i`）、`M3cCaller(min_k=None, trim_top_n=None, ...)`（`m3c_min_k=5`、`m3c_trim_top_n=1`，确定性 tie-break 按 `(-n_i, locus_index)` 剔除，`K_valid<min_k` 得 0 + `status="insufficient_loci"`）。
- `score_details`：M3a 返回 `score, theta_hat, theta_hat_grid, theta_status, log_likelihood_0, log_likelihood_hat, ell_prime_0, grid_index, K_valid, theta_grid_log10_range, theta_grid_points`；M3b 额外 `kappa_effective`（`"binomial"` 或 float κ）；M3c 返回 `score, trimmed_indices, K_valid, K_kept, theta_hat, theta_hat_grid, theta_status, status, ...`。`theta_status ∈ {ok, boundary_zero, boundary_lower_grid, boundary_upper_grid, no_valid_loci}`，命中网格边界保留边界值不外推。04 的 B8 特征可直接使用 `M3aCaller.score_details(obs)["theta_hat"]` 与各模型 `score(obs)`。
- `MLCaller(feature_fn, predict_fn=None, model=None, model_id="ML", batch_size=None)`：供 04 实例化 M4a/M4b；`feature_fn` 只收到规范化的五键 obs 字典并须返回有限 `(S,F)` 矩阵；`predict_fn` 或带 `predict_proba`/`decision_function` 的已拟合 sklearn/xgboost 模型二选一；本库不含 B8/A12 定义，不含 M4a/M4b 训练。
- `MODEL_IDS=("M1a","M1b","M2","M3a","M3b","M3c","M4a","M4b")`；`STATISTICAL_CALLER_CLASSES` 注册 6 个统计类；`load_callers_config()` 返回 config 上下文与校验过的 `params`、`stage03_abs`。
- 语义、边界与实测 FPR 详见 `01.src/script/03.callers/README.md` 与 `AUDIT.md`。

### 04.features_ml 特征与模型 API（供 05–08 下游）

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

# 特征：只读 obs 五键；kappa=None(clean/binomial)/4.0(complex)/10.0(mild)
b8 = compute_b8(obs, pipeline=None, kappa=4.0, target_fpr=None, callers=None)   # (S,8) float64
a12 = compute_a12(obs, pipeline=None, kappa=4.0, target_fpr=None, callers=None) # (S,12)
fn = make_b8_feature_fn(kappa=4.0)      # 缓存 M1b/M2/M3a/M3b/M3c callers
feats = fn(obs)                        # (S,8)，位级置换不变

# 模型：返回 MLCaller（BaseMRDCaller 子类），统一 score/fit_threshold/predict
callers = load_trained_m4_callers(kappa=4.0)   # {"M4a": MLCaller, "M4b": MLCaller}
scores = callers["M4a"].score(obs)             # predict_proba 正类概率，(S,) finite
thr = callers["M4a"].fit_threshold(cal_null_obs, 0.01)  # 仅校准阴性集；严格 >
calls = callers["M4a"].predict(test_obs, thr)  # int8 0/1 = (score > threshold)
meta = load_model_metadata()                   # 校验并返回 model_metadata.json
```

- `B8_NAMES`（8，严格等于 `pipeline.features.b8_names`）：`log1p_S_M3a, log1p_S_M3b, S_M1b, S_M2, max_to_sum, frac_loci_positive, frac_loci_single_locus_significant, log10_theta_mle`；`A12_NAMES`（12，仅敏感性、不进入主训练/主比较表）：`feat_01_total_alt` … `feat_12_total_hge_screened`。
- `compute_b8(obs, pipeline=None, kappa=None, target_fpr=None, callers=None)`：返回 `(S,8)` float64；`compute_a12(...)` 返回 `(S,12)`；`make_b8_feature_fn(pipeline=None, kappa=None, target_fpr=None, callers=None)` / `make_a12_feature_fn(...)` 返回可复用 `FeatureExtractor`（属性 `feature_names`/`n_features`/`kappa`/`target_fpr`/`callers`）。
- `kappa` 语义：`None` = clean/Binomial M3b；有限正数 = Beta-Binomial M3b，调用方须传当前场景 κ（complex=`overdispersion.complex=4.0`、mild=`10.0`）；`"auto"`/非法值抛 `FeatureMLError`。`target_fpr=None` 取 pipeline `global.target_fpr=0.01`。特征只从 obs 五键计算（拒绝/忽略额外键），按 `(keep,D,n,e_hat,c)` 规范化排序保证置换位级不变；B8 各列/ A12 可执行定义见 `01.src/script/04.features_ml/README.md`。
- `load_trained_m4_callers(project_root=None, pipeline=None, kappa=None, target_fpr=None)`：加载 `05.results/04.features_ml/m4a_logreg.pkl`（pickle `LogisticRegression`）与 `m4b_xgb.json`（XGBoost 原生 JSON），返回 `{"M4a": MLCaller, "M4b": MLCaller}`，`model_id` 正确、`predictor_source="predict_proba"`、特征函数为绑定传入 `kappa` 的 B8（只接受 8 列）；`load_model_metadata(project_root=None)` 校验 metadata schema/B8 契约/配置 md5/模型 md5 后返回 dict。训练/保存函数：`train_and_save_m4_models(config)`、`fit_m4a_model`、`fit_m4b_model`。
- 下游必须按场景显式传 κ 并在独立校准阴性集重拟阈值，不得修改阈值规则或测试集回调；不得修改 `05.results/04.features_ml/` 现有产物/旧 run。完整签名、OOD 设计与实测值见 `01.src/script/04.features_ml/README.md` 与 `AUDIT.md`。

### 05.evaluation 评估 API（供 06–08 下游）

```python
from lib.evaluation import (
    EvaluationError, OBS_KEYS, LOD_STATUSES, TF_STAR_STATUSES,
    load_evaluation_config, evaluate_calibration_and_test,
    classify_lod_status, probit_lod95,
    attribute_false_negatives, check_theoretical_zero, compute_tf_star,
)

config = load_evaluation_config()   # params（global 默认+50xx seeds）、scenario_clean/complex、stage03/04/05
fpr = evaluate_calibration_and_test(caller, cal_obs, test_obs)   # 默认 target_fpr=0.01/band=[0.0075,0.0125]
# fpr["threshold"], cal_fp/cal_fpr, test_fp/test_fpr, test_in_band, calibration_leq_target,
# predict_equals_score_gt_threshold, test_scores_used_for_threshold=False, threshold_rule

lod = probit_lod95(tf_ppm, detected_counts, n_per_grid,
                   bootstrap_iters=500, seed=207610)  # 正 TF 网格；默认 target_response=0.95
# lod["lod95_ppm"], lod95_ci_low/high_ppm, equivalent_vaf_pct, lod95_status, lod95_status_note,
# probit_beta0/1, probit_converged, bootstrap_success/failed, selected_indices
# 边界/not_estimable 不抛异常，LoD/CI 为 None；非法输入抛 EvaluationError

attr = attribute_false_negatives(obs, truth, predictions, sample_mask=None)
# attr["fn_phys"], fn_algo, tp_true, lucky_fp, fn_total, fnr_total/phys/algo, sens_cond,
# share_phys/share_algo (fn_total=0 -> None), theoretical_zero_prob, theoretical_zero_prob_pre_filter,
# empirical_zero_prob, identities_ok=True, max_truth_vs_recomputed_diff
chk = check_theoretical_zero(obs, truth, tolerance=0.008)  # empirical vs theoretical kept + pre
tf_star = compute_tf_star(tf_ppm, share_phys, share_algo=None)  # log10 插值；ok/无穿越/不足点
```

- `evaluate_calibration_and_test(caller, cal_obs, test_obs, target_fpr=None, validation_band=None, project_root=None)`：只向 caller 传五键投影；阈值仅由校准阴性 `score` + `fit_threshold_from_scores` 确定（规则引用 03）；测试集只打分/predict；返回阈值/计数/FPR/带内/predict 一致性/`test_scores_used_for_threshold=False`/`threshold_source="calibration_null_only"`/`threshold_recomputed_from_cal_scores`。
- `probit_lod95(tf_ppm, detected_counts, n_per_grid, target_response=0.95, bootstrap_iters=None, seed=None, project_root=None)`：`tf_ppm` 必须全正（拒绝 0/负/非有限/重复）；`bootstrap_iters=None` 取 pipeline 500；`seed=None` 取 project.seed；二项 Probit GLM `Phi^-1(pi)=beta0+beta1*log10(tf)` 用向量化 Fisher scoring；边界规则 `boundary_gt_max`/`boundary_lt_min`/`not_estimable`/`ok` 与 CI null 规则见 `05.evaluation/README.md`；Bootstrap 在选定拟合点按 `Binomial(n_g,k_g/n_g)` 重抽并批量重拟合，2.5%/97.5% 线性分位数；`equivalent_vaf_pct=lod*1e-6*0.5*100`。
- `classify_lod_status(tf_ppm, detected_counts, n_per_grid, target_response=0.95)`：独立返回 `boundary_status ∈ {boundary_gt_max,boundary_lt_min,fit_required}`、`core_indices`、`selected_indices`、`response_rates`、note。
- `attribute_false_negatives(obs, truth, predictions, sample_mask=None, theoretical_tolerance=0.008)`：默认选 `truth["tf"]>0`，显式 mask 不得含 `tf<=0`；理论 `theory_kept=exp(-sum D_i*f_tumor_i*keep_i)`、`theory_pre=exp(-sum D_i*f_tumor_i)`，与 truth 理论字段差 >1e-9 或计数/速率恒等式失败抛 `EvaluationError`；`n_pos=0` 返回零计数/None 比率/identities_ok=True；`n_molecule_present=0` 时 `sens_cond=0.0` + note；`fn_total=0` 时 shares=None。
- `check_theoretical_zero(obs, truth, sample_mask=None, tolerance=0.008)`：返回 `empirical_mean/theoretical_kept_mean/theoretical_pre_mean/absolute_diff/tolerance/passed/n_pos/n_physical_zero/max_truth_vs_recomputed_diff/theoretical_pre_minus_kept`；truth 理论字段差 >1e-9 软失败。
- `compute_tf_star(tf_ppm, share_phys, share_algo=None)`：按 TF 升序、在 `log10(tf)` 上对 `share_phys=0.5` 相邻变号线性插值/精确命中；None/NaN 丢弃；状态 `ok/crossing_out_of_range/insufficient_points`；返回 `tf_star_ppm`, `tf_star_status`, `crossing_interval`, `crossing_indices`, `note`, `n_input/n_valid/n_dropped`。
- 种子：`derive_evaluation_seeds(project_seed)` 使用 `project.seed+50xx` 固定偏移（与 03/04 不重叠），验证专用种子不得作为 06–08 实验随机种子。实测与边界详见 `01.src/script/05.evaluation/README.md` 与 `AUDIT.md`。

## 约定

- 公共模块不读取绝对路径；路径由配置解析传入；不读取真值层（除评估模块受控接口）。
- 公开函数/类必须写 docstring；生产校验抛项目异常，不用裸 `assert`（G-COD-21、G-COD-22）。
- 任何新增/修改同步更新本文件与 `01.src/script/AUDIT.md`；`run_wrapper.sh` 保持唯一入口，不在阶段目录复制 wrapper。
