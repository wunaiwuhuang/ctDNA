# 05.evaluation

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.3、§1.5、§3、附录 B.2–B.5
最近更新：2026-12-17（T-EVAL-001，已完成）

## 目的

实现三组实验共用的评估管线：独立校准/测试阴性队列 FPR 核验、Probit 剂量-反应 LoD95 与 Bootstrap 95% CI、拟合边界状态标记、假阴性物理/算法双源归因、理论物理零概率（含 WBC 过滤前/后）校验，以及 TF* 相变临界计算。所有函数只从传参读取数据；供判读器/特征打分只传观测层五键 `D,n,e_hat,c,keep`；真值层仅用于 FN 归因、理论校验与独立诊断，绝不进入 callers/features 打分输入。

## 输入

- 上游阶段：`02.simulator` 的 `obs` 五键与 `truth` 字段（`M_tumor`/`M_prime_tumor`/`f_tumor`/`physical_zero`/`theoretical_zero_prob`/`theoretical_zero_prob_pre_filter`/`tf` 等）；`03.callers` 的 `BaseMRDCaller`/`MLCaller` 接口、统一阈值规则与 `build_statistical_caller`；`04.features_ml` 的 `load_trained_m4_callers`（按场景显式传 κ：clean→`None`，complex→`4.0`，mild→`10.0`）与模型产物。
- 配置：`00.topInfo/01.config/paths_hku-sbms-spgpu.yaml`（md5 `4594b9f9b03b00a017d561d5a97e8623`）、`pipeline.yaml`（md5 `972b5590a4537c1166b98d1e0caacfca`）的 `global` 段（`target_fpr=0.01`、`n_calibration_null=10000`、`n_test_null=5000`、`n_eval_per_grid=2000`、`bootstrap_iters=500`、`lod_grid_primary_ppm`、`lod_grid_extended_ppm`、`fpr_validation_band=[0.0075,0.0125]`）、`experiments.exp1.core`、`overdispersion.*`、`wbc_filter.mechanistic_depths`、`project.seed=202604`；`05.results/01.priors/priors.json`（md5 `e3f7bd694df2d0b14adb172853525410`）；workflow v1（md5 `44e5e1930de3419668e700f597146728`）。
- 阶段校验输入产物：`05.results/03.callers/callers_validation.json`（md5 `2ef8ba823862c58c4396bd1824f88bfc`）、`05.results/04.features_ml/model_metadata.json`（md5 `c9acc2624f41bb9ee1f33b8967d314b8`）、`features_ml_validation.json`（md5 `3e24d129f63733c16b1477dc4a11dac6`）、`m4a_logreg.pkl`（md5 `2f28af5ec79905f9076c89932ddb93aa`）、`m4b_xgb.json`（md5 `1b30ec57c4454eaca494de424d6efbe4`）。
- 共享实现：`01.src/script/lib/evaluation*.py`（26 个模块，稳定入口 `lib/evaluation.py`）。

## 输出

- 共享实现：`01.src/script/lib/evaluation.py` + 25 个 `evaluation_*.py` 辅助模块（入口导出见下）。
- 稳定产物（`05.results/05.evaluation/`；均严格 JSON、无 NaN/Inf、无大矩阵落盘）：

| 产物 | 内容 | md5 | 字节 |
|---|---|---|---:|
| `evaluation_validation.json` | 9/9 checks passed、`all_passed=true`；环境/配置/上游产物 md5、验证规格、9 项校验指标 | `967da1b5fcc58a48908af70126c69a86` | 58,130 |
| `evaluation_verification.json` | 独立核验 7/7 checks passed、`all_passed=true`、`validation_md5=967da1b5...`、`validation_bytes=58130` | `9ed6d1a88e09969ed3cc2d197059ba68` | 18,660 |

- run 记录（`run_wrapper.sh` 六件套 + artifacts + manifest；日志在 `01.src/logs/`）：
  - `20261217_183949-01.validate_evaluation`（15 s，finished / exit 0；日志 `01.src/logs/20261217_183949-05.evaluation-01.validate_evaluation.log`）→ `evaluation_validation.json`。
  - `20261217_184024-02.verify_evaluation`（2 s，finished / exit 0；日志 `01.src/logs/20261217_184024-05.evaluation-02.verify_evaluation.log`）→ `evaluation_verification.json`。
  - 历史失败 run（保留不删）：`20261217_183915-01.validate_evaluation`（15 s，failed / exit 1；初版配置摘要读取键与 mock 边界期望计数有误，`evaluation_validation.json` 曾写成 `all_passed=false`）、`20261217_184010-02.verify_evaluation`（2 s，failed / exit 1；证据审计读取 mock check 路径有误）。修正后重跑通过，详见 `AUDIT.md`。

## 主机

`hku-sbms-spgpu`。

## 完成标准（原契约）

1. 各模型阈值只由独立校准阴性集确定；在独立测试阴性集（默认 5,000 例）上实测 FPR 须落在 `global.fpr_validation_band` 默认 `[0.0075, 0.0125]` 内；越界须显式记录与排查，不得用测试集重新调阈值。
2. Probit 拟合仅使用阳性 TF 梯度，按过渡区间规则筛选梯度，输出 LoD95 及 Bootstrap 95% CI；边界/不收敛时返回明确状态且批量任务不崩溃、不静默外推。
3. FN 归因恒等式逐行成立：`FN_total == FN_phys + FN_algo`（整数计数），`FNR_total == FNR_phys + FNR_algo`（浮点容差内）；同时输出 `sens_cond` 与 `lucky_fp`。
4. 理论物理零概率 `exp(-sum_i D_i * TF * c_i)` 与经验值的校验流程可复用，WBC 过滤移除位点时用保留位点集重算并记录前后值。
5. 关键逻辑具备单元测试（含边界状态与恒等式）；通过 `run_wrapper.sh` 留痕；`AUDIT.md` 与全局 `AUDIT.md` 同步。

## 共享 API（`from lib.evaluation import ...`）

```python
from lib.evaluation import (
    EvaluationError, OBS_KEYS, LOD_STATUSES, TF_STAR_STATUSES,
    THRESHOLD_RULE_DESCRIPTION, EVALUATION_SEED_OFFSETS,
    load_evaluation_config, require_project_and_run_dirs, exp1_scenario,
    derive_evaluation_seeds, project_obs_five_keys, validate_predictions,
    evaluate_calibration_and_test,
    classify_lod_status, fit_probit_batch, probit_lod95,
    attribute_false_negatives, check_theoretical_zero, compute_tf_star,
)
```

- 异常：`EvaluationError(RuntimeError)`；所有生产校验/输入验证失败抛 `EvaluationError`（caller 的 `CallerError` 被包装），不使用裸 `assert`。
- 常量：`OBS_KEYS=("D","n","e_hat","c","keep")`；`LOD_STATUSES=("ok","boundary_gt_max","boundary_lt_min","not_estimable")`；`TF_STAR_STATUSES=("ok","crossing_out_of_range","insufficient_points")`；`THRESHOLD_RULE_DESCRIPTION` 复用 03 固定规则。
- `load_evaluation_config(project_root=None)`：经 `lib.simulator_config.load_simulator_config` 读取 paths/pipeline/priors，补全 workflow md5、`params`（global 默认值 + `seeds`）、`stage03/04/05` 路径、`scenario_clean`/`scenario_complex`（K/input_ng/umi_mode/tracking_mode/regime/wbc_depth/kappa）。
- `derive_evaluation_seeds(project_seed)`：`project.seed + 50xx` 固定偏移表（`EVALUATION_SEED_OFFSETS`），与 03（30xx）和 04（40xx）种子范围不重叠。

### A. 独立校准/测试 FPR 核验

```python
result = evaluate_calibration_and_test(
    caller, cal_obs, test_obs, target_fpr=None, validation_band=None,
    project_root=None,
)
```

- `target_fpr=None` 取 `pipeline.global.target_fpr`（0.01）；`validation_band=None` 取 `pipeline.global.fpr_validation_band`（`[0.0075,0.0125]`）。
- 只对 `cal_obs`/`test_obs` 的五键投影调用 `caller.score(cal_obs)` → `caller.fit_threshold_from_scores(cal_scores, target_fpr)`（阈值规则引用 03：`k=floor(target_fpr*N)`，`k<=0` 取 `max(null_scores)`，否则升序 `[N-k-1]`；预测严格 `score > threshold`），再对 `test_obs` 调用 `caller.score` 与 `caller.predict`。额外键（含 truth-like 键）永不转发；测试观测永不参与阈值拟合。
- 返回字段：`threshold`, `target_fpr`, `validation_band`, `n_cal`, `n_test`, `cal_fp`, `cal_fpr`, `test_fp`, `test_fpr`, `calibration_leq_target`（`cal_fpr <= target_fpr + 1e-12`）, `test_in_band`（`low <= test_fpr <= high`）, `predict_equals_score_gt_threshold`, `test_scores_used_for_threshold`（恒 `False`）, `threshold_source`（`"calibration_null_only"`）, `threshold_recomputed_from_cal_scores`（与 `lib.callers_common.fit_threshold_from_scores` 规范规则一致）, `threshold_rule`, `cal_fpr_tolerance`, `obs_keys_forwarded`。
- 非法 `obs`（缺键/形状错/非映射）、非法 `target_fpr`/band、caller 缺方法或抛 `CallerError` 等均抛 `EvaluationError`。

### B. Probit LoD95、Bootstrap CI 与边界

```python
info = classify_lod_status(tf_ppm, detected_counts, n_per_grid, target_response=0.95)
result = probit_lod95(
    tf_ppm, detected_counts, n_per_grid, target_response=0.95,
    bootstrap_iters=None, seed=None, project_root=None,
)
```

- 输入校验：`tf_ppm` 必须一维、非空、全部有限正值（`TF=0`/负数/NaN/重复值抛 `EvaluationError`，不使用 0 梯度；`tf` 会按升序排序并记 note）；`detected_counts`/`n_per_grid` 同形整数、`n>0`、`0<=k<=n`；`target_response∈(0,1)`。`bootstrap_iters=None` 取 pipeline `global.bootstrap_iters=500`；`seed=None` 取 `project.seed=202604`（下游实验应按条件派生显式 seed 并写入结果表）；返回结果记录实际 `seed`。`bootstrap_iters` 允许显式 0（不重抽样、CI=None）。
- 模型：二项 Probit GLM `Phi^{-1}(pi_g)=beta0 + beta1*x_g`，`x_g=log10(tf_ppm_g)`，使用自实现向量化 2 参数 Fisher scoring/IRLS（`fit_probit_batch`，`log_ndtr` 稳定尾部、`Phi^{-1}` 初值、最多 150 次、步长容差 1e-11），结果与 statsmodels `GLM(Binomial(), Probit())` 逐参数一致（实测差 ~1e-11）。
- 边界规则（`target_response` 缺省/工作流固定 0.95；`target_z=Phi^{-1}(target_response)`）：
  1. `max(rate) < target_response` → `boundary_gt_max`，`lod95_ppm=max(tf_ppm)`，不拟合（β=None、`probit_converged=False`）、CI=None；
  2. `min(rate) >= target_response` → `boundary_lt_min`，`lod95_ppm=min(tf_ppm)`，不拟合、CI=None；
  3. 否则在过渡区间选点：`core = {g: 0.01 < rate_g < 0.999}`；若 core 非空，取 core 索引的最小/最大范围并纳入紧邻的前/后边界梯度点（若存在，且保证至少 2 点）；若 core 为空，取最接近跨越 `target_response` 的相邻梯度对（相邻 rate 一侧 `<target`、另一侧 `>=target`）。完全确定 0/n 模式（完全分离）、拟合不收敛、`beta1<=0` 或非有限 → `not_estimable`、`lod95_ppm=None`、CI=None（保留有限 β 诊断或 None），不抛异常。
- 成功拟合：`lod95_ppm=10**((target_z-beta0)/beta1)`；若 `lod95_ppm > max(tf_ppm)` 则标 `boundary_gt_max` 并截到 `max(tf_ppm)`，若 `< min(tf_ppm)` 则标 `boundary_lt_min` 并截到 `min(tf_ppm)`（保留 β 诊断，CI=None，note 说明外推裁剪）；否则 `status="ok"`。`equivalent_vaf_pct = lod95_ppm * 1e-6 * 0.5 * 100`（杂合 c=0.5 换算；lod None 则 None）。
- Bootstrap CI（仅 `status=="ok"` 且 `bootstrap_iters>0`）：固定 `np.random.default_rng(seed)`，在用于拟合的选定梯度点上有放回重抽样 `k*_g ~ Binomial(n_g, k_g/n_g)`（向量化生成 `(B, m)` 并以同一 Fisher scoring 批量重拟合）；单次不收敛/分离/`beta1<=0`/非有限计入失败；成功 LoD95 取 2.5%/97.5% 线性分位数；成功 0 则 CI=None 并记 note；`bootstrap_success + bootstrap_failed == bootstrap_iters`。同 seed 完全可复现。边界/not_estimable 返回 CI=None 且 `bootstrap_success=0, bootstrap_failed=0`。
- 返回字段：`tf_grid_positive`, `detected_counts`, `n_per_grid`, `response_rates`, `core_indices`, `selected_indices`, `lod95_ppm`, `lod95_ci_low_ppm`, `lod95_ci_high_ppm`, `equivalent_vaf_pct`, `lod95_status`, `lod95_status_note`, `probit_beta0`, `probit_beta1`, `probit_converged`, `bootstrap_iters`, `bootstrap_success`, `bootstrap_failed`, `bootstrap_percentiles`, `target_response`, `target_z`, `seed`, `fit_method`, `equivalent_vaf_conversion`。所有数值经有限性检查，空值统一为 JSON `null`（Python `None`）。

### C. FN 双源归因与理论零概率

```python
attr = attribute_false_negatives(
    obs, truth, predictions, sample_mask=None, theoretical_tolerance=0.008,
)
chk = check_theoretical_zero(obs, truth, sample_mask=None, tolerance=0.008)
```

- 输入：`obs` 至少含 `D,keep`（2D 同形，`D>=0` 有限，`keep` bool/0-1）；`truth` 必含 `tf`（1D 非负）、`physical_zero`（1D bool/0-1）、`f_tumor`（2D 同 `D` 形状、非负有限），可选 `theoretical_zero_prob` 与 `theoretical_zero_prob_pre_filter`（若提供须与重算最大绝对差 `<=1e-9`，否则 `attribute_false_negatives` 抛 `EvaluationError`；`check_theoretical_zero` 记录差值并将 `passed` 置 False）；`predictions` 为长度 S 的 0/1/bool；`sample_mask` 默认 `truth["tf"]>0`，显式 mask 若选中任何 `tf<=0` 样本抛 `EvaluationError`（禁止把阴性计入 `N_pos`）。
- 独立重算理论物理零概率（每样本）：保留位点 `theory_kept = exp(-sum_i D_i * f_tumor_i * keep_i)`；过滤前 `theory_pre = exp(-sum_i D_i * f_tumor_i)`（`f_tumor_i=TF*c_i`，数值 `exp` 稳定）；与 truth 字段一致性容差 `1e-9`（`TRUTH_THEORY_TOLERANCE`）。
- 2×2 归因（选中阳性样本）：`n_pos`；`n_physical_zero=sum(physical_zero)`；`n_molecule_present=n_pos-n_physical_zero`；`fn_phys=sum(physical_zero & ~pred)`；`fn_algo=sum(~physical_zero & ~pred)`；`tp_true=sum(~physical_zero & pred)`；`lucky_fp=sum(physical_zero & pred)`；`fn_total=fn_phys+fn_algo`；`fnr_total=fn_total/n_pos`、`fnr_phys=fn_phys/n_pos`、`fnr_algo=fn_algo/n_pos`（恒等式误差 `<=1e-12`，违反抛 `EvaluationError`）；`sens_cond=tp_true/n_molecule_present`（`n_molecule_present==0` 时取 `0.0` 并记 note）；`share_phys=fnr_phys/fnr_total`、`share_algo=fnr_algo/fnr_total`（`fn_total==0` 时均为 None、`share_defined=False` 并记 note；定义时和≈1 误差 `<=1e-12`）；`theoretical_zero_prob=mean(theory_kept over selected)`、`theoretical_zero_prob_pre_filter=mean(theory_pre)`、`empirical_zero_prob=n_physical_zero/n_pos`、`theory_minus_empirical`、`abs_theory_minus_empirical`、`theoretical_tolerance`、`theory_within_tolerance`（`abs <= tolerance`，默认 0.008）、`identities_ok=True`、`identity_checks` 明细、truth-vs-recomputed 差值诊断。
- `n_pos==0` 边界：不崩溃，计数全 0、比率/理论均值/经验值/差值均为 None、`share_defined=False`、`identities_ok=True`、note `n_pos_zero_no_selected_positive_samples;ratios_undefined`。
- `check_theoretical_zero` 返回：`empirical_mean`, `theoretical_kept_mean`, `theoretical_pre_mean`, `absolute_diff`, `tolerance`, `passed`（需 `|kept_mean-empirical|<=tolerance` 且 truth 理论字段一致 `<=1e-9`）, `n_pos`, `n_physical_zero`, `theoretical_pre_minus_kept`（WBC 过滤前后差，保留位点集零概率应 `>=` 过滤前，故该值 `<=0`）, `max_truth_vs_recomputed_diff`, truth 字段存在标志与逐字段最大差；`n_pos==0` 时均值为 None、`passed=False`。

### D. TF* 相变临界

```python
tf_star = compute_tf_star(tf_ppm, share_phys, share_algo=None)
```

- 输入一维等长序列（可含 `None`/NaN，按点对丢弃并记录 `n_dropped`；有限非正 TF、share 越界、重复 TF、数值不可转换/长度不一致、`share_algo` 提供时与 `share_phys` 之和偏离 1 超过 `1e-6` 抛 `EvaluationError`）。
- 有效点按 TF 升序排序（记录 `crossing_indices` 指向原始输入索引）。若某点 `|share_phys-0.5|<=1e-12` 精确命中返回该 TF（`crossing_interval=[tf,tf]`）；否则寻找 `share_phys-0.5` 变号的相邻点对，在 `x=log10(tf_ppm)` 上线性插值：`x* = x0 + (0.5-sp0)*(x1-x0)/(sp1-sp0)`，`tf_star_ppm=10**x*`（有多处穿越取第一处并在 note 注明）。
- 状态：`ok`；有效点 `<2` → `insufficient_points`（`tf_star_ppm=None`）；有效范围内无穿越（含所有点同侧/交点落在扫描范围外）→ `crossing_out_of_range`（`tf_star_ppm=None`）。
- 返回字段：`tf_star_ppm`, `tf_star_status`, `crossing_interval`（两 TF 或 None）, `crossing_indices`, `interpolation_space="log10_tf"`, `share_threshold=0.5`, `exact_hit_tolerance`, `n_input`, `n_valid`, `n_dropped`, `note`。

## 脚本

| 脚本 | 行数 | 作用 | 最近 run | 耗时/状态 | 产物 |
|---|---:|---|---|---|---|
| `01.validate_evaluation.py` | 158 | 运行 9 项校验：配置/种子协议；Probit 合成数据恢复+statsmodels 参考+公式反解+500 次 Bootstrap 可复现；Probit 边界/分离/非正斜率/异常输入；clean 场景 8 模型独立校准/测试 FPR；FN mock 计数/恒等式/边界/理论校验；clean M3a + complex WBC300 M3b 模拟 FN 与理论零概率；TF* 场景；接口/隔离/非法输入/500-bootstrap 计时；API 导出/有限性/无大矩阵；写 `evaluation_validation.json`，失败写 false 并非零退出 | `20261217_183949-01.validate_evaluation` | 15 s / finished / exit 0 | `05.results/05.evaluation/evaluation_validation.json`（58,130 B，md5 `967da1b5fcc58a48908af70126c69a86`） |
| `02.verify_evaluation.py` | 116 | 独立核验 validation JSON 的 schema/config/上游产物 md5/必需 checks/指标证据与 03.callers 6 模型复算一致；用 statsmodels 重拟记录合成 counts + 新合成案例（seed 207616）对比 + 独立边界；独立 FN mock 恒等式/理论；独立 TF* 插值；合成 caller 阈值独立复算 + 小模拟 M1a 校准冒烟（seed 207615/207617）；API 符号/docstring 检查；写 `evaluation_verification.json`；失败非零退出 | `20261217_184024-02.verify_evaluation` | 2 s / finished / exit 0 | `05.results/05.evaluation/evaluation_verification.json`（18,660 B，md5 `9ed6d1a88e09969ed3cc2d197059ba68`） |

共享模块（`01.src/script/lib/evaluation*.py`，26 个文件，全部 ≤400 行、函数与 `main()` ≤80 行、公开接口有 docstring、无裸 assert/分号/硬编码绝对路径；合计 5,883 行）：

| 模块 | 行数 | 用途 |
|---|---:|---|
| `evaluation.py` | 74 | 稳定公开门面/导出 |
| `evaluation_common.py` | 166 | `EvaluationError`、常量、50xx 种子派生、五键 obs 投影校验、mask/predictions 校验 |
| `evaluation_config.py` | 270 | paths/pipeline/priors 上下文、global 参数校验、workflow md5、stage03/04/05 路径、clean/complex 场景解析 |
| `evaluation_fpr.py` | 177 | `evaluate_calibration_and_test` 独立校准/测试 FPR helper |
| `evaluation_probit_core.py` | 259 | Probit 输入校验、`classify_lod_status` 边界/过渡选点、向量化 2 参数 Fisher scoring 批量拟合 |
| `evaluation_probit.py` | 246 | `probit_lod95` 公式反解、边值裁剪、within-grid 二项 Bootstrap CI 与字段组装 |
| `evaluation_fn_core.py` | 329 | FN obs/truth 校验、理论零概率重算与 truth 对账、2×2 计数/速率/份额恒等式、n_pos=0 payload |
| `evaluation_fn.py` | 188 | `attribute_false_negatives`、`check_theoretical_zero` 公开入口 |
| `evaluation_tf_star.py` | 191 | `compute_tf_star` log10 插值、缺失值丢弃、状态与异常校验 |
| `evaluation_validation*.py`（11 个） | 2,474 | 验证编排/报告、配置种子、Probit 数值与边界、8 模型 FPR、FN mock/sim、TF*、接口隔离/性能、API/有限性：`validation.py` 164、`env.py` 161、`probit_numeric.py` 222、`probit.py` 276、`fpr.py` 226、`fn_mock.py` 318、`fn_sim.py` 265、`tf_star.py` 193、`interface.py` 337、`api.py` 131、`report.py` 181 |
| `evaluation_verification*.py`（6 个） | 1,509 | 独立核验编排、schema/config/必需 checks、指标证据与 03 复算、独立 Probit/FN/TF*/helper/API：`verification.py` 155、`checks.py` 147、`evidence.py` 307、`probit.py` 282、`fn_tf.py` 307、`helper.py` 311 |

## 验证结果摘要（2026-12-17 最终生产产物）

### 配置与环境

- 解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18；numpy 2.4.6 / scipy 1.17.1 / statsmodels 0.15.0 / sklearn 1.9.1 / xgboost 3.4.2 / yaml 6.0.5）；`project.seed=202604`。所有 run 记录 `paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`。
- 验证种子表（`EVALUATION_SEED_OFFSETS`，全部与 03（30xx）/04（40xx）不重叠）：`fn_clean=207607`、`fn_complex=207608`、`probit_synthetic_counts=207609`、`probit_bootstrap=207610`、`complex_null_smoke=207611`、`verify_synthetic_helper=207614`、`verify_null_smoke_cal=207615`、`verify_probit_synthetic=207616`、`verify_null_smoke_test=207617`、`verify_bootstrap=207618`。8 模型 clean FPR 复用 03 已预注册的 clean 零种子 `base+3001=205605`（校准）/`base+3002=205606`（测试），使 6 个统计模型阈值/FPR 与 03 完全复现（差值 0）；阈值仍仅由校准阴性集拟合，未用测试结果回调。

### Probit LoD95 / Bootstrap / 边界

- 合成数据：TF `[10,20,40,80,160,320,640]` ppm、n=2000/点、真值 β0=`-1.355146373` / β1=`1.5`（理论 LoD95=100 ppm），counts `[1076,1418,1724,1851,1953,1983,1998]`（seed 207609）。拟合 β0=`-1.4579835376472694`、β1=`1.5548270274510332`（`probit_converged=true`，selected 全部 7 点）；LoD95=**98.995547 ppm**（相对理论误差 **1.00%** ≤10%）；与 statsmodels 参考 β0 差 `3.47e-11`、β1 差 `2.89e-11`、LoD95 相对差 `3.41e-11`；公式反解相对误差 0；等效 VAF=`0.00494978%`（换算相对误差 0）。Bootstrap 500 次（seed 207610）：成功 500 / 失败 0，95% CI **`[92.884479, 106.205851]` ppm**（包含点估计，同 seed 两次结果完全相等），首次调用耗时 **0.0111 s**（接口性能检查另测 500 次 **0.00897 s**）。
- 边界/稳健用例：`boundary_gt_max`→status `boundary_gt_max`、LoD=80、β=None、CI=None；`boundary_lt_min`→`boundary_lt_min`、LoD=10；全零→`boundary_gt_max`、全满→`boundary_lt_min`；非单调负斜率→`not_estimable`（β0=6.7507、β1=-4.6507，converged=true，LoD/CI=None，note `probit_beta1_nonpositive`）；完全分离 `[0,0,1000,1000]`→选点 `[1,2]`、`not_estimable`（converged=false）；core 邻点扩展 `[0,500,970,999]/1000`→core=`[1,2]`、selected=`[0,1,2,3]`、`ok`、LoD=35.104337、CI=`[33.496871, 36.625616]`；准分离 `[0,0,999,1000]`→`not_estimable`（不崩溃）。`classify_lod_status` 独立用例（gt_max/lt_min/fit_required/core_empty）全部通过；16/16 非法输入（TF 含 0/负/NaN/空/重复、长度不匹配、k>n、n=0、k 负/非整、target_response 0/1、bootstrap_iters 负/bool、seed 负/bool）均抛 `EvaluationError`；边界输出无 NaN/Inf。

### 8 模型独立校准/测试 FPR（clean K=16、input 30 ng、SSCS、wbc_depth=0、κ=None）

校准 n=10,000（seed 205605）、测试 n=5,000（seed 205606），`target_fpr=0.01`、`k=floor(0.01*10000)=100`，验收带 `[0.0075,0.0125]`（测试允许 37.5–62.5/5000）：

| 模型 | 阈值 τ | 校准 FPR（超阈值/10000） | 测试 FPR（超阈值/5000） | 在带内 | 耗时 s |
|---|---:|---:|---:|---|---:|
| M1a | 1.5852463626758884 | 0.0100（100） | **0.0106（53）** | 是 | 0.0189 |
| M1b | 0.5271017274651509 | 0.0098（98） | **0.0098（49）** | 是 | 0.0164 |
| M2 | 4.425263456356968 | 0.0100（100） | **0.0122（61）** | 是 | 0.0164 |
| M3a | 4.812877956905922 | 0.0100（100） | **0.0110（55）** | 是 | 1.1214 |
| M3b | 4.8129130066940995 | 0.0100（100） | **0.0110（55）** | 是 | 1.8307 |
| M3c | 3.054816787430177 | 0.0100（100） | **0.0102（51）** | 是 | 1.3856 |
| M4a | 0.8566462303829386 | 0.0100（100） | **0.0122（61）** | 是 | 3.2004 |
| M4b | 0.8755702972412109 | 0.0093（93，阈值并列保守侧） | **0.0110（55）** | 是 | 3.3568 |

- **8/8 模型测试 FPR 全部在 `[0.0075,0.0125]` 内**（M2/M4a 0.0122 接近上带界但仍在带内）；全部满足 `cal_fpr<=target`、`predict==(score>threshold)` 全样本一致、阈值仅由校准集重算（与规范阈值规则一致）、`test_scores_used_for_threshold=false`；6 个统计模型阈值与测试 FPR 与 03.callers 产物逐位一致（最大差 0.0）。额外 truth-like 键（含一旦访问即抛错的 bomb 对象）不被读取、完整传入五键；改测试观测只改测试 FPR 不改阈值，改校准观测才改阈值。

### FN 双源归因与理论零概率

- Mock 精确用例（12 例=10 阳性 TF=100 ppm + 2 阴性；K=3，阳性 keep=`[True,True,False]`，f_tumor 使理论保留零概率=0.3）：`n_pos=10`、`n_physical_zero=3`、`n_molecule_present=7`、`fn_phys=2`、`fn_algo=2`、`tp_true=5`、`lucky_fp=1`、`fn_total=4`、`fnr_total=0.4`、`fnr_phys=0.2`、`fnr_algo=0.2`、`sens_cond=5/7`、`share_phys=share_algo=0.5`；理论保留均值 `0.3`、过滤前 `0.16431677`、经验值 `0.3`；全部计数/速率恒等式误差 0；19/19 mock/边界检查通过（mask 选择、mask 选阴性拒绝、`n_pos=0` 安全返回 None 比率、全零 FN 时 share=None、`n_molecule_present=0` 时 sens_cond=0.0、篡改 truth 理论值 +1e-6 时 `attribute_false_negatives` 抛 `EvaluationError` 而 `check_theoretical_zero` 软失败、缺 truth 理论字段可运行、非法 predictions/truth 拒绝）。
- 模拟 clean（M3a，阈值取 clean 校准 4.8128779569；seed 207607；n=2000，TF=100 ppm）：`n_pos=2000`、`n_physical_zero=158`、`fn_phys=158`、`fn_algo=1230`、`tp_true=612`、`lucky_fp=0`、`fn_total=1388`、`fnr_total=0.694`、`fnr_phys=0.079`、`fnr_algo=0.615`、`sens_cond=0.332248`、`share_phys=0.113833`/`share_algo=0.886167`；理论保留/过滤前均值=`0.0766396`（WBC 深度 0、keep 全 True，前后差 0）、经验 `0.079`，差 `-0.0023604`（≤0.05），truth 重算最大差 **0.0**，全部恒等式误差 0。
- 模拟 complex + WBC 300（M3b κ=4.0，阈值 8.9121479 由 complex 零队列 n=2000 seed 207611 拟合；seed 207608；n=2000，TF=100 ppm）：32,000 位点中 WBC 过滤剔除 **88** 个位点；`n_pos=2000`、`n_physical_zero=155`、`fn_phys=155`、`fn_algo=314`、`tp_true=1531`、`lucky_fp=0`、`fn_total=469`、`fnr_total=0.2345`、`fnr_phys=0.0775`、`fnr_algo=0.157`、`sens_cond=0.829810`、`share_phys=0.330490`/`share_algo=0.669510`；理论过滤前均值 `0.0766201` < 保留位点均值 `0.0772283`（WBC 剔除位点后物理零概率上升）、经验 `0.0775`，差 `-0.0002717`（≤0.05）；truth 重算最大差 **0.0**，前置值/保留值字段齐全，恒等式误差 0。

### TF* 相变临界

- 合成用例全部通过（8 个场景 + 9/9 非法输入）：单调穿越 `[10,100,1000]`/`[0.8,0.6,0.2]`→**177.827941 ppm**（`10**2.25`，区间 `[100,1000]`）；精确命中 0.5→100（中间）、10（首点边界）、无穿越（全 >0.5 或全 <0.5）→`crossing_out_of_range`/None；含 `None`/NaN 丢弃后有效 2 点→28.284271 ppm（区间 `[20,40]`，`n_dropped=2`）；有效点不足→`insufficient_points`/None；乱序输入按 TF 排序后穿越 31.622777 ppm（indices `[1,0]`）；`share_algo` 互补校验通过、不互补拒绝；非法长度/越界/非正 TF/空/重复/非数值/二维/标量均抛 `EvaluationError`。

### 接口、隔离、异常、性能与产物

- 合成 `_RecordingCaller` 11/11 隔离/校准检查通过：仅收到五键 `D,n,e_hat,c,keep`（3 次 obs 调用：cal score、test score、test predict）；阈值与独立规范规则一致；`cal_fp=11/120 (0.091667)`、`test_fp=19/60 (0.316667)`；额外 bomb truth-like 键不影响；改测试观测阈值不变而 `test_fp` 19→50；改校准观测阈值 5.3→54.1；12/12 非法 `evaluate_calibration_and_test` 输入（非映射、缺键、形状错、target_fpr 0/1/bool/string、band 反向/越界/长度错、caller 缺方法、caller 抛 `CallerError`）均抛 `EvaluationError`。
- API 导出与产物检查通过：全部期望符号存在于 `lib.evaluation` 与 `__all__`，公开函数/类均有 docstring，`EvaluationError` 继承 `RuntimeError`，状态集合精确，所有校验记录无 NaN/Inf 且严格 JSON 可序列化，stage05 无 `.npy/.npz/.parquet/.arrow/.feather/.h5/.hdf5` 大矩阵文件，`99.temp/` 仅 `README.md`。
- 独立核验 `evaluation_verification.json` 7/7 passed：validation schema/config/上游产物 md5 与当前配置一致；全部 9 项必需 checks passed 且指标证据自洽（含 03.callers 6 模型阈值/FPR 复算差 0）；独立 statsmodels 重拟记录合成 counts + 新合成案例（seed 207616：β 与 LoD 对 statsmodels 差 <1e-6/1e-8、理论误差 <15%、Bootstrap 200 次同 seed 复现）；独立 FN mock（8 阳性+2 阴性，计数/恒等式/理论/WBC 前后/Mask/n_pos=0/篡改报错）；独立 TF*（中点 31.622777 ppm、精确命中、无穿越、不足点、None 丢弃、非法拒绝）；合成 caller 阈值复算与改测试观测阈值不变 + 小模拟 M1a（n=200，seed 207615/207617，阈值仅由校准集确定、predict 一致）；API 符号/docstring 可用。

## 环境调用方式

生产运行经 `run_wrapper.sh`，显式设置 `PYTHONDONTWRITEBYTECODE=1`（避免 `__pycache__`/`.pyc`）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 05.evaluation 01.validate_evaluation.py
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 05.evaluation 02.verify_evaluation.py
```

## 下游使用约定（06–08）

- 校准/FPR：`evaluate_calibration_and_test(caller, cal_obs, test_obs)`；每个场景/实验条件在独立校准阴性集（`pipeline.global.n_calibration_null=10000`）上用统一阈值规则（03）重新定阈值；测试阴性集（5,000）只用于核验，结果表直接记录 `empirical_fpr_calibration`/`empirical_fpr_test`/`threshold_rule`；越界显式记录，不得回填阈值。
- 使用 M4a/M4b：`load_trained_m4_callers(kappa=scenario_kappa)`，clean→`None`、complex→`4.0`、mild→`10.0`；不得改模型/特征/阈值规则。
- LoD95：对每个条件在阳性网格（排除 0 ppm）上调用 `probit_lod95(tf_ppm, detected_counts, n_per_grid, bootstrap_iters=<pipeline 默认500>, seed=<派生固定种子>)`；输出 `lod95_ppm`/`lod95_ci_low_ppm`/`lod95_ci_high_ppm`/`equivalent_vaf_pct`/`lod95_status`/`probit_beta0`/`probit_beta1`/`probit_converged` 直接映射到 `exp1_lod95.csv`/`exp1b_sensitivity.csv`；`not_estimable` 或边界时 CI 为 null，`probit_beta0/1` 保留有限诊断或 null，`lod95_status_note` 写入 `notes`。
- FN/理论：用 `attribute_false_negatives(obs, truth, predictions)`（默认 `truth["tf"]>0`，可传 `sample_mask`）输出计数/`fnr_*`/`sens_cond`/`share_phys`/`share_algo`/`theoretical_zero_prob`/`theoretical_zero_prob_pre_filter`/`empirical_zero_prob`，并保留 `theoretical_zero_prob_pre_filter` 列或 notes；`check_theoretical_zero` 用于独立理论校验（模拟上 tolerance 建议 0.008–0.05，按样本量说明）；`fn_total==0` 时 share 为 null。
- TF*：在升序 TF 网格与各点 `share_phys`/`share_algo` 上调用 `compute_tf_star`，`ok` 时取 `tf_star_ppm`，`crossing_out_of_range`/`insufficient_points` 时记录状态与原因，不得外推手填。
- 严禁把 `truth` 或以 truth 填充的额外键传入 callers/features；只传 obs 五键；真值仅用于归因与独立诊断。

## 当前状态（2026-12-17）

**已完成**（T-EVAL-001）：`lib/evaluation*.py` 26 个模块 + 2 个阶段脚本；最终 wrapper runs `20261217_183949-01.validate_evaluation`（15 s，finished）与 `20261217_184024-02.verify_evaluation`（2 s，finished）；`evaluation_validation.json` 9/9 passed（含 8 模型 clean 测试 FPR 8/8 在 `[0.0075,0.0125]`）、`evaluation_verification.json` 7/7 passed；历史失败 run 保留留痕；`validate_project.py` 0 failed / 0 warnings。下一阶段为 `06.exp1_benchmark`（Exp1A 主实验与 Exp1B 敏感性，复用本阶段 API），随后 `07.exp2_chip_filter`、`08.exp3_fn_attribution`、`09.report_figures`。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死；方法参数默认只从 `pipeline.yaml` 读取，仅数值稳定常量（过渡窗 0.01/0.999、预测 clip 60、容差 `1e-9`/`1e-12`、默认响应 0.95 由 workflow 固定）在代码中显式声明并文档化。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 05.evaluation <script> [args...]`；日志写 `01.src/logs/YYYYMMDD_HHMMSS-05.evaluation-<script>.log`；run 六件套由 wrapper 生成。
- 评估结果表 schema 以 workflow 附录 B.2–B.5 为准；06–08 实验阶段只调用本阶段实现，不复制评估公式。
- 新增或修改脚本时同步更新本目录 `AUDIT.md` 与 `01.src/script/AUDIT.md`。
