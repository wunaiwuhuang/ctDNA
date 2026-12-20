# 03.callers

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.2、§2.3.1、§3
最近更新：2026-12-17（T-CALL-001，已完成）

## 目的

实现统一判读器接口 `BaseMRDCaller` 与 6 个统计判读模型（`M1a`、`M1b`、`M2`、`M3a`、`M3b`、`M3c`），提供供 04 阶段实例化的 `MLCaller` 适配基类（`M4a`/`M4b`），并在独立校准阴性队列上按统一目标 FPR 拟合阈值，输出连续有限得分与 0/1 判定。所有判读器只消费观测层五键 `D,n,e_hat,c,keep`，绝不读取真值层。

## 输入

- 上游阶段：`02.simulator` 的观测层模拟接口（`from lib.simulator import load_simulator, load_simulator_config, Simulator`）；校准/测试阴性队列在验证脚本内按需在内存中模拟，不读取真值打分。
- 配置：`00.topInfo/01.config/paths_hku-sbms-spgpu.yaml`（md5 `4594b9f9b03b00a017d561d5a97e8623`）、`pipeline.yaml`（md5 `972b5590a4537c1166b98d1e0caacfca`）：`callers.*`、`overdispersion.*`、`global.target_fpr`、`global.n_calibration_null`、`global.n_test_null`、`global.fpr_validation_band`、`project.seed`；`05.results/01.priors/priors.json`（md5 `e3f7bd694df2d0b14adb172853525410`，经 `load_callers_config` 间接校验）。
- 共享实现：`01.src/script/lib/callers*.py`（见下表与 `01.src/script/lib/README.md`）。

## 输出

- 稳定产物：
  - `05.results/03.callers/callers_validation.json`（md5 `2ef8ba823862c58c4396bd1824f88bfc`，19,749 字节；schema_version `1.0`；12/12 checks passed，`all_passed=true`）。
  - `05.results/03.callers/callers_verification.json`（md5 `687de27a5d03872f0913b6e98f4aa631`，12,219 字节；5/5 checks passed，`all_passed=true`，`validation_md5=2ef8ba82...`，`validation_bytes=19749`）。
- run 记录（`run_wrapper.sh` 六件套 + artifacts + manifest）：
  - `05.results/03.callers/runs/20261217_173509-01.validate_callers/`（8 s，finished / exit 0；日志 `01.src/logs/20261217_173509-03.callers-01.validate_callers.log`）。
  - `05.results/03.callers/runs/20261217_173521-02.verify_callers/`（2 s，finished / exit 0；日志 `01.src/logs/20261217_173521-03.callers-02.verify_callers.log`）。
- 不落盘样本矩阵/逐样本得分（仅写校验/核验 JSON；模拟观测留在进程内）。

## 共享 API

入口 `from lib.callers import ...`（`lib/callers.py` 为稳定门面；`MODEL_IDS = ("M1a","M1b","M2","M3a","M3b","M3c","M4a","M4b")`，`STATISTICAL_MODEL_IDS = ("M1a","M1b","M2","M3a","M3b","M3c")`）。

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

caller = build_statistical_caller("M3a")          # 默认参数从 pipeline.yaml 读取
scores = caller.score(obs)                         # float64, shape (S,), 有限
threshold = caller.fit_threshold(null_obs, target_fpr)  # Python float；仅用校准阴性 obs
# 或批量：threshold = caller.fit_threshold_from_scores(null_scores, target_fpr)
calls = caller.predict(test_obs, threshold)        # int8 0/1, shape (S,), score > threshold
details = caller.score_details(obs)                # dict；M3* 提供内部量，默认只含 score
```

### 接口契约

- `BaseMRDCaller.score(obs) -> np.ndarray`：形状 `(S,)` 的有限 float64；输入 `obs` 为映射，必须含 `D,n,e_hat,c,keep` 五键（可含额外键但永不读取），五键必须同为二维 `(S,K)` 且 `S>=1`；`D,n` 非负整数值且 `n<=D`；`e_hat` 有限且严格位于 `(0,1)`；`c` 有限且非负；`keep` 为 bool 或 0/1 整数掩码。非法输入抛 `CallerError`，不静默回退。
- `BaseMRDCaller.fit_threshold(null_obs, target_fpr) -> float`：先校验 `0<target_fpr<1`，再在给定独立校准阴性 obs 上算分并套用阈值规则；返回 Python `float`。
- `BaseMRDCaller.fit_threshold_from_scores(null_scores, target_fpr) -> float`：直接由分数校准（批量高效）；同样校验非空一维有限分数与 `target_fpr`。
- `BaseMRDCaller.predict(obs, threshold) -> np.ndarray`：校验标量有限阈值，返回 `int8` 0/1，严格 `score > threshold`（与 workflow §2.1 L4 一致）。
- `BaseMRDCaller.score_details(obs) -> dict`：默认返回 `{"score": ndarray(S,)}`。
- `validate_obs(obs)` 返回规范化五键数组（`D,n` int64；`e_hat,c` float64；`keep` bool），`MLCaller` 只把该五键字典传给外部 `feature_fn`，实现严格观测层隔离。

### 构造参数（默认全部来自 pipeline.yaml，可显式覆盖）

| 类 | 构造签名 | 默认/语义 |
|---|---|---|
| `M1aCaller` | `(min_support=None, batch_size=None)` | `callers.m1a_min_support`（2）；有效位点 `s_i=-log10(K_valid*p_mid)*I(n_i>=min_support)`，其余有效位点 `s_i=0`，`S=max_i s_i`（仅有效位点；`K_valid=0` 返回 0） |
| `M1bCaller` | `(min_loci=None, min_support=None, batch_size=None)` | `callers.m1b_min_loci`（2）+ 与 M1a 相同 `min_support`；使用同一单点 `s_i`（同一 helper 保持数值一致），取有效位点降序第 `min_loci` 个顺序统计量；`K_valid<min_loci` 返回 0 并记 `insufficient_loci` |
| `M2Caller` | `(batch_size=None)` | `N_obs=sum_keep n_i`，`Lambda0=sum_keep D_i*e_hat_i`，`S=-ln(P(X>=N_obs)-0.5P(X=N_obs))`，`X~Poisson(Lambda0)`；`N_obs==0` 或 `Lambda0==0` 返回 0 |
| `M3aCaller` | `(theta_grid_log10_range=None, theta_grid_points=None, batch_size=None)` | 默认 `[-6.5,-1.0]`、`120`；`ell(theta)=sum_keep[n_i ln lambda_i - lambda_i]`，`lambda_i=D_i(theta*c_i+e_hat_i)`；`ell'(0)=sum_keep[n_i c_i/e_hat_i - D_i c_i]`；`ell'(0)<=0` 取 `theta_hat=0,S=0`；否则在 `theta=0` + 正网格（`np.logspace`）上全局求最大，`S=2*(ell(theta_hat)-ell(0))` clip `>=0` |
| `M3bCaller` | `(kappa=None, theta_grid_log10_range=None, theta_grid_points=None, batch_size=None)` | `kappa=None` → `"binomial"` 二项似然（含组合项，`p_i=clip(theta*c_i+e_hat_i,1e-12,1-1e-12)`）；有限正 κ → `"BetaBinomial"` 边缘似然 `BetaBinomial(D_i, a=κp_i, b=κ(1-p_i))`（gammaln 稳定公式）；在同一 `theta=0`+网格上全局求最大；κ 只作场景先验构造参数，不读取 truth `e_i` |
| `M3cCaller` | `(min_k=None, trim_top_n=None, theta_grid_log10_range=None, theta_grid_points=None, batch_size=None)` | 默认 `callers.m3c_min_k=5`、`m3c_trim_top_n=1`；`K_valid>=min_k` 时按 `(-n_i, locus_index)` 确定性排序剔除前 `trim_top_n` 个有效位点（并列 count 时较小 locus index 先被修剪），在保留位点重算 M3a 统计量；`K_valid<min_k` 得分 0、`status='insufficient_loci'` |
| `MLCaller` | `(feature_fn, predict_fn=None, model=None, model_id="ML", batch_size=None)` | `feature_fn(obs)->(S,F)` 返回有限数值矩阵；`predict_fn(features)->(S,)` 与 `model` 二选一；`model` 支持 `predict_proba`（取正类列；形状 `(S,2)` 或 `(S,)`）或 `decision_function`；`score = 模型输出连续有限实数`；特征非法/预测输出非有限或形状不符/构造二义性抛 `CallerError` |

`score_details` 字段：

- M3a：`score`, `theta_hat`, `theta_hat_grid`, `theta_status`, `log_likelihood_0`, `log_likelihood_hat`, `ell_prime_0`, `grid_index`, `K_valid`, `theta_grid_log10_range`, `theta_grid_points`（后两项为标量元数据，其余为长度 `S` 数组/列表）。`theta_status` 取值：`ok`、`boundary_zero`、`boundary_lower_grid`、`boundary_upper_grid`、`no_valid_loci`。上界/下界命中时保留网格边界值并显式标记，不静默外推；`theta_hat` 与 `theta_hat_grid` 均为所选网格点（同一值，04 可直接用 `theta_hat` 计算 `log10_theta_mle`）。
- M3b：`score`, `theta_hat`, `theta_hat_grid`, `theta_status`, `log_likelihood_0`, `log_likelihood_hat`, `ell_prime_0`, `grid_index`, `K_valid`, `kappa_effective`（字符串 `"binomial"` 或 float κ）, `theta_grid_log10_range`, `theta_grid_points`。
- M3c：`score`, `trimmed_indices`（每样本 list[int]，未启用时为空 list）, `K_valid`, `K_kept`（未启用时 0）, `theta_hat`, `theta_hat_grid`, `theta_status`（保留位点上 M3a 边界状态；未启用时 `insufficient_loci`）, `status`（`ok`/`insufficient_loci`）, `log_likelihood_0`, `log_likelihood_hat`, `ell_prime_0`, `grid_index`, `min_k`, `trim_top_n`, `theta_grid_log10_range`, `theta_grid_points`。
- M1a/M1b/M2 也提供 `score_details`（分别含 `K_valid`、`n_significant_loci`、`max_locus_index` / `status` / `N_obs`、`lambda0` 等）；`MLCaller` 沿用基类默认 `{"score": ...}`。

### 阈值规则（严格实现，不可更改）

`N=len(null_scores)`，`k=floor(target_fpr*N)`：

- 若 `k<=0`：`threshold=max(null_scores)`（校准 FPR=0≤target）；
- 若 `k>=N`：抛 `CallerError`（`0<target_fpr<1` 下正常不会触发）；
- 一般 `k>=1`：`threshold=sorted_ascending(null_scores)[N-k-1]`（0-based），返回 Python float；
- 判定严格 `score > threshold`，故与阈值并列的分数全部排除，校准 FPR=`#(scores>threshold)/N <= k/N <= target_fpr`（尽可能接近且不超目标）；所有分数相等或全为常数时安全返回该常数，FPR=0，不崩溃。
- 规则说明字符串由 `THRESHOLD_RULE_DESCRIPTION` 导出并写入 validation JSON。

### 数学与数值实现要点

- **M1a/M1b mid-P**：`p_mid=P(X>=n)-0.5P(X=n)` 用 `scipy.stats.binom.logsf(n-1,D,e_hat)` 与 `logpmf` 经 `log_midp_from_logs` 在 log 域计算（`sf*(1-0.5*pmf/sf)`），避免 `1-cdf` 下溢；极端尾部 log mid-P 下限截断为 -700 保证有限。`keep=False` 位点在聚合前被屏蔽（M1a 取有效位点 max；M1b 对有效位点降序排序；无效位点不参与）；`K_valid==0` 返回 0。
- **M2**：Poisson `logsf(N_obs-1,Lambda0)` 与 `logpmf` 同样在 log 域计算 mid-P；`N_obs==0` 或 `Lambda0==0` 得 0；`-log_pmid` clip `>=0` 且有限。
- **M3a/M3b 网格与边界**：`theta_all=[0]+theta_grid`（120 正网格点，共 121 点）；按样本批次（默认 `DEFAULT_BATCH_SIZE=256`）向量化（`(B,G,K)` 临时数组）控制内存峰值；M3a `ell'(0)<=0` 或数值上正网格不优时取 `theta_hat=0,S=0,status=boundary_zero`；M3b 直接对 `theta=0`+正网格 `argmax`，最大值在 0 时取 `boundary_zero`；最优在网格最小/最大正网格点时分别标 `boundary_lower_grid`/`boundary_upper_grid`，不超出网格外推；`S=2*(ell_max-ell_0)` clip `>=0`，所有输出经有限性校验，非法抛 `CallerError`。
- **M3c tie-break**：对每个样本仅取 `keep=True` 位点索引，按 `(-n_i, locus_index)` 升序排序（`np.lexsort((valid_idx, -n[valid_idx]))`），截取前 `trim_top_n` 个剔除；因此相同 `n_i` 时较小原始 locus 索引先被剔除。移除后有效位点数 `K_kept=K_valid-len(trimmed_indices)`；若修剪后零位点则 M3a 核心报 `no_valid_loci`（仍有限安全）。`K_valid<m3c_min_k` 时不执行修剪/打分，`score=0`、`status='insufficient_loci'`、`trimmed_indices=[]`、`K_kept=0`。
- **观测层隔离**：`validate_obs` 只读五键并忽略额外键；`MLCaller.feature_fn` 接收规范化后的五键字典；验证中向 obs 追加 `e_true/M_tumor/truth_shadow` 后 6 模型得分完全一致（max abs diff=0）。

### 模型注册与 04.features_ml（M4a/M4b）约定

- `MODEL_IDS` 列出全部 8 个模型；6 个统计模型可经 `STATISTICAL_CALLER_CLASSES`/`build_statistical_caller(model_id, **kwargs)` 实例化；M4a/M4b 的 B8/A12 特征定义、训练数据、模型拟合与置换不变性检查由 04 阶段实现，不内置于本库。
- 04 阶段通过 `MLCaller(feature_fn=..., model=..., model_id="M4a"/"M4b")`（或自定义子类）接入：例如 M4a 使用 `sklearn.linear_model.LogisticRegression` 的 `predict_proba` 正类概率或 `decision_function`；M4b 使用 XGBoost sklearn 包装器 `predict_proba`。`MLCaller` 继承同一 `score/fit_threshold/predict/score_details` 契约与同一阈值规则，因此 05 evaluation 与 06–08 可统一调用；04 需自行保证 B8 置换不变性与 OOD/队列隔离。
- `M3aCaller.score_details(obs)["theta_hat"]` 供 B8 的 `log10_theta_mle=log10(theta_hat+1e-12)`（workflow 定义）直接复用；`M3a/M3b/M1b/M2/M3c` 得分实现均通过 `lib.callers` 暴露，确保 04 特征与 03 模型数值一致。

## 脚本

| 脚本 | 行数 | 作用 | 最近 run | 耗时/状态 | 产物 |
|---|---:|---|---|---|---|
| `01.validate_callers.py` | 186 | 生成独立校准（10,000 阴性）/测试（5,000 阴性）队列，评估 6 模型阈值/FPR/耗时/接口一致性，运行阈值规则、M3b κ/binomial、M3c 极端用例、M1a/M1b、零/边界、keep 掩码/隔离、异常输入、`MLCaller` 适配器共 12 项检查，写 `callers_validation.json`；任一失败写 false 并非零退出 | `20261217_173509-01.validate_callers` | 8 s / finished / exit 0 | `05.results/03.callers/callers_validation.json`（19,749 B，md5 `2ef8ba823862c58c4396bd1824f88bfc`） |
| `02.verify_callers.py` | 169 | 独立核验 validation JSON（schema/config md5/必需 check/模型 FPR/边界证据）并做 n=200、K=8、seed 固定（205614/205615）的独立校准+predict 一致性+非法输入+观测隔离冒烟；写 `callers_verification.json`；失败非零退出 | `20261217_173521-02.verify_callers` | 2 s / finished / exit 0 | `05.results/03.callers/callers_verification.json`（12,219 B，md5 `687de27a5d03872f0913b6e98f4aa631`） |

共享模块（`01.src/script/lib/callers*.py`，共 17 个文件、4,097 行含两个阶段脚本；全部 ≤400 行、函数/`main()` ≤80 行、公开接口有 docstring、生产校验抛 `CallerError`、无裸 assert/分号/硬编码绝对路径）：

| 模块 | 行数 | 用途 |
|---|---:|---|
| `callers.py` | 87 | 稳定门面/导出、`MODEL_IDS`、`build_statistical_caller` |
| `callers_common.py` | 236 | `CallerError`、五键观测校验、有限性/形状校验、log mid-P helper、阈值规则函数 |
| `callers_config.py` | 243 | 从 paths/pipeline 解析 caller 参数、theta 网格、overdispersion κ、stage03 路径 |
| `callers_base.py` | 234 | `BaseMRDCaller` 抽象接口与 `MLCaller` 适配器 |
| `callers_midp.py` | 214 | `M1aCaller`、`M1bCaller`、`M2Caller` |
| `callers_m3_core.py` | 259 | Poisson/Binomial/Beta-Binomial 网格似然、`ell'(0)`、M3c 修剪、状态统计 |
| `callers_m3.py` | 314 | `M3aCaller`、`M3bCaller`、`M3cCaller` 分批计算与细节输出 |
| `callers_validation.py` | 237 | 验证套件编排、检查顺序/汇总 |
| `callers_validation_models.py` | 368 | 种子派生、校准/测试阴性模拟、6 模型评估/协议/接口检查 |
| `callers_validation_rules.py` | 169 | 阈值规则契约与 M3b κ/binomial 检查 |
| `callers_validation_cases.py` | 299 | M3c 极端用例、M1a/M1b、零/边界、keep 掩码与隔离 |
| `callers_validation_invalid.py` | 190 | 非法 obs/构造参数/阈值/target FPR 异常检查 |
| `callers_validation_ml.py` | 271 | `MLCaller` 适配器自测（callable/`predict_proba`/`decision_function`/隔离/非法输入） |
| `callers_verification.py` | 329 | 独立核验 validation JSON 的 schema/md5/必需 check/模型指标/边界证据 |
| `callers_verify_smoke.py` | 292 | 独立 n=200 K=8 冒烟与阈值规则独立复算 |

环境调用方式（`02.envs/ctdna_mrd_bench` Python 3.11.18；numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / yaml 6.0.5，经 wrapper 显式设置 `PYTHONDONTWRITEBYTECODE=1`）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 03.callers 01.validate_callers.py
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 03.callers 02.verify_callers.py
```

## 验证结果摘要（2026-12-17 生产产物）

- 配置与种子：`project.seed=202604`，派生校准 seed **205605**（10,000 例）、测试 seed **205606**（5,000 例）、M3b complex 冒烟 seed **205607**（500 例）、独立核验冒烟 seed **205614/205615**（各 200 例 K=8）；clean `tumor_informed` K=16、input 30 ng、SSCS、wbc_depth=0，`tf=0`。`obs` 严格仅五键 `D,n,e_hat,c,keep` 且与 truth 键交集为空。
- 6 模型独立校准/测试（`target_fpr=0.01`，验收带 `[0.0075,0.0125]`，`k=100`）：

| 模型 | 校准阈值 τ | 校准 FPR（超阈值数） | 测试 FPR（超阈值数） | 在带内 | 总耗时 s |
|---|---:|---:|---:|---|---:|
| M1a | 1.5852463626758884 | 0.0100（100/10000） | 0.0106（53/5000） | 是 | 0.0176 |
| M1b | 0.5271017274651509 | 0.0098（98/10000） | 0.0098（49/5000） | 是 | 0.0171 |
| M2 | 4.425263456356968 | 0.0100（100/10000） | 0.0122（61/5000） | 是 | 0.0188 |
| M3a | 4.812877956905922 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 1.1613 |
| M3b | 4.8129130066940995 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 1.9335 |
| M3c | 3.054816787430177 | 0.0100（100/10000） | 0.0102（51/5000） | 是 | 1.4939 |

  M1b 校准 FPR 略低于 1%（0.0098，阈值并列保守侧），M3a/M3b/M3c 校准 FPR=0.0100，均满足 `校准FPR<=target` 且测试 FPR 6/6 在带内；阈值均由校准集重算一致（`threshold_recomputed_from_cal_scores=true`，`test_scores_used_for_threshold=false`），`predict == (score > threshold)` 在全部测试样本上一致，预测值为 `{0,1}`。
- M3b κ：clean 默认 `kappa=None → kappa_effective="binomial"`；complex 冒烟 n=500（regime=complex，wbc_depth=0，seed=205607）用 pipeline `overdispersion.complex=4.0`，`kappa_effective=4.0`，得分有限（max=9.659479），46/500 样本得分与 binomial 不同；7/7 非法 κ 值（0/-1/-0.5/NaN/Inf/bool/string）均抛 `CallerError`；theta 网格 120 点 `[-6.5,-1.0]` 与配置一致。
- M3c 极端单点 CHIP 用例：K=20、D=3000、e_hat=1e-5、c=0.5，仅 locus 7 的 n=40、其余 19 位点 n=0：**M3a score=257.140211**（`theta_hat=0.00127363`，`theta_status=ok`），**M3c score=0.0**（修剪 `trimmed_indices=[[7]]`，K_valid=20、K_kept=19、`theta_status=boundary_zero`、`status=ok`）；并列 tie-break 用例 `n=[5,5,0,0,0]` 时 `trimmed_indices=[[0]]`（较小索引先修剪），K_kept=4。
- M1a/M1b 行为：单点高读数 n=[20,0,...] → M1a=47.979884、M1b=0.0；两位点中等 n=[8,8,0,...] → M1a=M1b=15.899625；`min_loci=3` 时两位点 M1b=0；n=1（低于 min_support=2）两者=0。
- 边界/零值：全 n=0、全 D=0、全 keep=False 时 6 模型得分均有限且=0；M2 N_obs=0→0；全掩码时 M1b=`insufficient_loci`、M3a/M3b=`no_valid_loci`、M3c=`insufficient_loci`（`trimmed_indices=[[],[]]`）；M3c K_valid=4<m3c_min_k=5 → score=0、`status=insufficient_loci`、`K_valid=4`、`K_kept=0`、`trimmed_indices=[]`。
- keep 掩码/隔离/异常：部分 keep 掩码下无效位点计数/深度/错误率/克隆权重任意改动，6 模型得分差均为 **0.0**，K_valid=5；向 obs 加入 `e_true/M_tumor/truth_shadow` 后 6 模型得分差均为 **0.0**；18/18 非法 obs、6 模型均拒绝缺失 keep/负 n、9/9 非法构造参数、6/6 非法阈值、5/5 非法 target FPR 全部抛 `CallerError`。
- `MLCaller` 适配器：callable `predict_fn`（model_id `M4a`）得分与期望差 0.0、继承 `fit_threshold`/`predict` 一致；sklearn `LogisticRegression(C=1.0,max_iter=1000)` `predict_proba` 路径误差 0.0 且概率∈[0,1]；`decision_function` 路径（model_id `M4b`）误差 0.0；`feature_fn` 仅看到五键；11/11 非法特征/预测器/构造用例抛 `CallerError`；损坏的 3 列 `predict_proba` 抛 `CallerError`。不内含 B8 定义，真实 M4a/M4b 训练由 04 阶段完成。
- 独立核验 `callers_verification.json`：5/5 checks passed（schema/config md5、12 项必需 check 全通过、6 模型 FPR 指标重算、边界证据、独立冒烟）；独立冒烟 n=200 K=8 clean tumor_informed SSCS：6 模型阈值（M1a 1.830668、M1b 0.804119、M2 4.966950、M3a 4.391381、M3b 4.391998、M3c 1.751375）与 `fit_threshold`/`fit_threshold_from_scores`/独立重算阈值完全一致，`predict == (score>threshold)` 全通过，校准 FPR 均 0.01≤target；非法输入 7/7 抛 `CallerError`；观测隔离得分差 0.0；阈值规则独立小例（cut/k=0/tie/all-equal）全通过。

## 完成标准对照（原契约）

1. 8 模型接口/注册就绪：6 个统计模型实现 `BaseMRDCaller` 统一接口；M4a/M4b 通过 `MLCaller` 适配器基类在 04 阶段以相同接口实例化；`MODEL_IDS` 含 8 模型。
2. M1a/M1b 使用 mid-P 与对数生存函数，离散并列按保守侧（严格 `>`）；阈值仅由独立校准阴性队列按规则确定，未用测试集反推。
3. M3a/M3b 在配置 120 点对数网格 + `theta=0` 上求全局最优，命中网格边界保留边界值并标 `boundary_lower_grid`/`boundary_upper_grid`，不静默外推；M3b 支持 κ=None（binomial）或有限正 κ（Beta-Binomial），不读 truth `e_i`。
4. M3c 按 `m3c_min_k=5`、`m3c_trim_top_n=1` 与确定性 `(-n, locus_index)` tie-break 实现，单点 CHIP 极端用例 M3a>0 且 M3c=0 通过。
5. 校准/测试阴性使用互异种子（205605 vs 205606），实测测试 FPR 6/6 在 `[0.0075,0.0125]`；产物经 wrapper 留痕；AUDIT 与全局文档已同步。

## 当前状态（2026-12-17）

**已完成**（T-CALL-001）：`lib/callers*.py` 17 个模块 + 2 个阶段脚本；两个 wrapper run 均 finished/exit 0；`callers_validation.json` 12/12 通过、`callers_verification.json` 5/5 通过；`validate_project.py` 0 failed / 0 warnings。下一阶段为 `04.features_ml`（B8/A12 特征、M4a/M4b 训练与置换不变性/防泄露检查），使用 `lib.callers` 的统计模块/`MLCaller` 并按本 README 契约接入。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死；所有方法数值默认只从 `pipeline.yaml` 读取，不复制魔法数值；仅计算分块 `DEFAULT_BATCH_SIZE=256` 与概率 clip `1e-12`/log mid-P 下限 `-700` 为数值稳定常量。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 03.callers <script> [args...]` 并显式设置 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`；日志写 `01.src/logs/YYYYMMDD_HHMMSS-03.callers-<script>.log`。
- 判读器只消费观测层五键；真值层只供 05 evaluation/08 归因与独立校验使用；不得修改本阶段阈值规则、网格或 M3c tie-break（改动须升 workflow 版本）。
- M3b 的 κ 属于场景 prior（clean→None/binomial；complex→`overdispersion.complex`；mild→`overdispersion.mild`），由调用方显式传入或经 `get_scenario_kappa` 读取；不得读取 truth `e_i` 估计 κ。
- 已知边界：M1a/M1b 离散并列时阈值法保守侧（`predict` 严格 `>`）可能使校准 FPR 略低于 1%（本次 M1b=0.98%）；M2 测试 FPR 0.0122 接近上带界仍在带内；M3c 在 `K_valid<m3c_min_k` 不评分；`score_details` 中 M3* 的 `theta_status` 为逐样本列表；M3 网格按 256 样本分块，10k 校准+5k 测试全验证 wrapper 8 s。M4a/M4b 的实际训练与 B8/A12 特征不在本阶段实现，留待 04。
