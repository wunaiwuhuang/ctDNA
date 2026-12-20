# 02.simulator

流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §2.1、§1.5 第 3 条、§2.3.3
最近更新：2026-12-17（T-SIM-001，已完成）

## 目的

实现四层计数级蒙特卡洛模拟器（L1 分子池 → L2 采样/文库转化 → L3 纠错残余错误、过离散与机制化 WBC 过滤 → L4 观测层/真值层严格隔离），支持 `tumor_informed` 与 `fixed_panel` 两种 tracking 模式、SSCS/Duplex 两种 UMI 化学、clean/complex/mild/residual 场景、机制化与参数化敏感性 WBC 模式，并通过 10,000 例解析校验、恒等式/隔离/可复现检查与独立核验。

## 输入

- 上游阶段：`00.rawdata`（数据边界）、`01.priors` 的 `05.results/01.priors/priors.json`（`mutation_spectrum_6`；md5 `e3f7bd694df2d0b14adb172853525410`）。
- 配置：`00.topInfo/01.config/paths_hku-sbms-spgpu.yaml`（md5 `4594b9f9b03b00a017d561d5a97e8623`，路径解析）、`00.topInfo/01.config/pipeline.yaml`（md5 `972b5590a4537c1166b98d1e0caacfca`，唯一方法参数源）；workflow v1（md5 `44e5e1930de3419668e700f597146728`）。
- 配置加载接口：`lib.simulator_config.load_simulator_config(project_root=None)` 读取 paths 配置（含 `config.pipeline`、`dirs.results`、`stages`）、`pipeline.yaml` 与 `stages.01` 下的 `priors.json`，返回 `pipeline`、`priors`、md5 与各 stage 结果目录；`load_simulator(project_root=None, seed=None)` 返回 `Simulator` 实例。默认参数不在代码重复硬编码，全部从 `pipeline.yaml` 解析；`PROJECT_ROOT` 可由环境变量或参数提供。

## 输出

- 共享实现：`01.src/script/lib/simulator*.py`（18 个模块，见 `01.src/script/lib/README.md` 行数表；入口 `lib/simulator.py`）。
- 阶段脚本：`01.src/script/02.simulator/` 下 2 个驱动（均已生产运行）。
- 稳定产物：`05.results/02.simulator/simulator_validation.json`（md5 `f118e7da98deeff22cceef25b7d8427d`，39,427 字节）与 `05.results/02.simulator/simulator_verification.json`（md5 `f2e5189d988fb9324dfdd5214bcd20df`，11,603 字节）。
- run 记录：`05.results/02.simulator/runs/20261217_170510-01.run_simulator_validation/` 与 `20261217_170520-02.verify_simulator/`（六件套齐全，`finished` / exit 0）；日志 `01.src/logs/20261217_170510-02.simulator-01.run_simulator_validation.log`、`20261217_170520-02.simulator-02.verify_simulator.log`。
- 结果不落盘大矩阵（仅写校验 JSON）；10k×16 clean 结果内存约 22.6 MB，全部结果留在进程内供调用方/下游使用。

## 完成标准对照（原契约）

1. 严格实现 workflow §2.1 L1–L4 与两种 `tracking_mode`，同一版本只保留一条实现路径（`simulator_layers.py` 两步条件二项拆分 + 独立 Binomial L2/L3），经解析解与恒等式锁定：已满足（见上）。
2. 固定参数 10,000 例样本上，经验 `PHYSICAL_ZERO` 比例与解析式 `exp(-sum_i D_i TF c_i)`（WBC 过滤时保留位点重算并记录过滤前后）绝对偏差 ≤0.8 个百分点：clean 0.004130756、complex 保留 0.004202274、过滤前 0.004158524，均通过。
3. 恒等式严格成立：`n_i=M'_tumor+m_chip_res+m_err`、`D_i=M'_tumor+M'_chip+M'_wt`（定义口径 `M'_wt` 存活口径），无 NaN、无负数：三条件 `max_abs_err=0`，NaN/Inf=0、负值=0。
4. 固定 seed（默认 202604，场景派生）两次运行结果字节级一致：n=2,000 K=16 complex seed=202614 的 28 个数组全部字节/sha256 一致，异 seed 不同；n=200 K=8 独立冒烟同样一致。
5. 机制化 WBC 按 `mechanistic_depths`（0/300/3000）与 `min_support_by_depth`（300→2、3000→3）工作；参数化漏检（β_escape）仅敏感性：全部实测通过。
6. 通过 `run_wrapper.sh` 留下 run 记录；`AUDIT.md` 与全局 `AUDIT.md` 同步：两个 finished run 与产物已留痕，validator 0 failed / 0 warnings。

## 脚本

| 脚本 | 作用 | 最近 run | 耗时/状态 | 产物 |
|---|---|---|---|---|
| `01.run_simulator_validation.py`（171 行） | 运行完整验证套件并写 `simulator_validation.json`（13 项检查） | `20261217_170510-01.run_simulator_validation` | 1 s / finished / exit 0 | `simulator_validation.json`（39,427 B） |
| `02.verify_simulator.py`（151 行） | 独立核验验证产物（schema/md5/物理零/恒等式/隔离/复现/WBC/场景/参数/性能）并做 n=200 K=8 独立冒烟，写 `simulator_verification.json`（10 项检查） | `20261217_170520-02.verify_simulator` | 1 s / finished / exit 0 | `simulator_verification.json`（11,603 B） |

环境调用方式（环境已安装，2026-12-17 D010/D015）：

```bash
PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 02.simulator 01.run_simulator_validation.py
PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 02.simulator 02.verify_simulator.py
```

## 共享 API 摘要

```python
from lib.simulator import (
    Simulator, SimulatorError, OBS_FIELD_NAMES, TRUTH_REQUIRED_FIELDS,
    build_fixed_panel_metadata, load_simulator, load_simulator_config,
)

config = load_simulator_config()          # 读取 paths/pipeline/priors（只读）
sim = load_simulator()                    # Simulator(pipeline, priors, seed=None)
result = sim.simulate(
    n_samples=10000, K=16, tf=100e-6, seed=202604, input_ng=30.0,
    umi_mode="sscs", tracking_mode="tumor_informed", regime="clean",
)
obs, truth, meta = result["obs"], result["truth"], result["meta"]
```

- `Simulator(pipeline, priors, seed=None)`：校验 pipeline 必需段与 priors `mutation_spectrum_6`；默认 seed 取 `project.seed`；公开 `default_input_ng`、`default_seed`、`hge_per_ng`、`seed`。`seed` 合法值为非负整数（拒绝 bool/负数/非整数）。
- `sim.simulate(n_samples, K, tf, seed=None, input_ng=None, umi_mode=None,
  tracking_mode=None, regime=None, chip_sample_prevalence=None,
  chip_max_clones_per_sample=None, chip_vaf_range=None, chip_locus_weights=None,
  wbc_depth=None, wbc_mode=None, beta_escape=0.0, overdispersion_kappa="auto",
  channel_mode="auto", c_override=None, channel_indices=None,
  depth_gamma_shape=None, wbc_min_support_override=None)`：
  - `n_samples`/`K` 正整数；`tf` 标量或长度 `n_samples` 数组，有限且 `0 <= tf < 1`；`input_ng` 同形，有限且 `>=0`，默认 `simulator.default_input_ng`（30.0 ng）。
  - `umi_mode`：`sscs`/`duplex`（缺省取 `experiments.exp1.core.umi_mode`，读 `conversion_efficiency` 与 `error_channels`）。`tracking_mode`：`tumor_informed`/`fixed_panel`（缺省取 `simulator.tracking_modes[0]`）。`regime`：`clean`/`complex`/`mild`/`residual`（缺省 `clean`；`residual` 仅允许 `tumor_informed`）。
  - 相同输入与 seed 使用单一 `numpy.random.Generator(PCG64(seed))` 固定抽样顺序，逐数组字节级一致；`rng` 算法、参数与抽样顺序记录在 `meta`。
  - 非法参数（负数/NaN/Inf、`tf>=1`、非法 K/umi/regime/wbc 深度、非法 c_override/channel_indices 等）抛 `SimulatorError`，不静默回退。
- `build_fixed_panel_metadata(pipeline)`：从 `experiments.exp2.gene_groups` 构建固定 Panel 分组元数据（当前 K=50：`myeloid_chip` 15 / `chip_driver_overlap` 15 / `lung_specific` 20）；返回 `K`、`group_sizes`、`group_indices`、`labels`、`uniform_locus_weights`、`equal_group_locus_weights`、`example_genes`（示例基因名仅作标记）。`chip_locus_weights` 可直接传长度 K 非负权重（内部归一化；全 0 视为均匀）。

### 观测层 `obs`（严格仅 5 键，形状 `(S,K)`）

| 字段 | dtype | 含义 |
|---|---|---|
| `D` | int64 | L2 有效去重深度：`D_i = M'_{tumor,i}+M'_{chip,i}+M'_{wt,i}` |
| `n` | int64 | 观测突变读数：`n_i = M'_{tumor,i}+m^{res}_{chip,i}+m_{err,i}` |
| `e_hat` | float64 | 先验通道错误率 `error_channels[umi_mode][channel_i]`（真值 `e_true` 不暴露） |
| `c` | float64 | 克隆乘数 `c_i`（默认按 `simulator.clonality` 抽，可用 `c_override` 覆盖） |
| `keep` | bool | 有效位点掩码：`keep_i = ~((wbc_depth>0) & (n_wbc_i >= w_min))`（`wbc_depth=0` 全 True） |

`obs` 不含任何真值键；下游判读/特征模块只接收 `obs`（需要 `keep` 时取 `obs["keep"]`），真值仅评测/归因模块使用。`obs` 可由 `validation` 的 `obs_keys` 与独立冒烟确认严格为 `D,c,e_hat,keep,n` 五键、无 NaN/负值、dtype/shape 固定。

### 真值层 `truth`（必需 19 键 + 4 个辅助键）

| 字段 | 形状/dtype | 含义 |
|---|---|---|
| `M_tumor`, `M_chip`, `M_wt`, `N_pool` | `(S,K)` int64 | L1 三项拆分与原始池；`M_tumor+M_chip+M_wt == N_pool` |
| `M_prime_tumor`, `M_prime_chip`, `M_prime_wt` | `(S,K)` int64 | L2 转化存活三类分子；与 `D` 恒等 |
| `f_tumor`, `f_chip` | `(S,K)` float64 | `f_tumor=TF_s c_i`；CHIP 血浆真实丰度（未受影响位点 0） |
| `e_true` | `(S,K)` float64 | L3 真实错误率（clean 等于 `e_hat`；有限 κ 为 Beta 抽样裁剪后的值） |
| `m_err`, `m_chip_res` | `(S,K)` int64 | 野生型错误读数；机制化 `I(keep)*M'_chip`（参数化 `Z*M'_chip`） |
| `n_wbc` | `(S,K)` int64 | 配对白细胞支持读数 `Binomial(wbc_depth, f_chip)`（参数化模式为 0） |
| `physical_zero` | `(S,)` bool | `TF_s>0` 且保留位点上 `sum_i M'_{tumor,i} I(keep_i=1)==0` |
| `physical_zero_pre_filter` | `(S,)` bool | `TF_s>0` 且 `sum_i M'_{tumor,i}==0`（过滤前参考） |
| `chip_present` | `(S,)` bool | 样本至少有一个 CHIP 位点（`chip_locus.any(axis=1)`） |
| `chip_locus` | `(S,K)` bool | `f_chip>0` |
| `chip_clone_count` | `(S,)` int64 | 受影响样本的克隆位点数（`tumor_informed` 为 1；`fixed_panel` 为 1..max） |
| `M_tumor_total`, `M_prime_tumor_kept_total` | `(S,)` int64 | L1 肿瘤分子总数；保留位点上的 L2 肿瘤分子总数 |
| `theoretical_zero_prob` | `(S,)` float64 | `exp(-sum_i D_i f_tumor_i keep_i)`（保留位点解析零概率） |
| `theoretical_zero_prob_pre_filter` | `(S,)` float64 | `exp(-sum_i D_i f_tumor_i)`（过滤前解析值） |
| `tf` | `(S,)` float64 | 样本级肿瘤分数向量 |

### `meta`

JSON 兼容字典，记录 `schema_version`、`n_samples`、`K`、`tracking_mode`、`regime`、`umi_mode`、`seed`、`seed_source`、`input_ng`/`tf` 摘要、`hge_per_ng`、`conversion_efficiency`、`channel_order`、`mutation_spectrum_6`、`channel_error_rates`、`channel_mode_requested/effective`、`channel_source`、`channel_unique_count`、`depth_gamma_shape/applied`、`overdispersion_kappa`（有效值/请求值/`overdispersion_pipeline` 表）、`clonality`、`chip`（患病率、max clones、VAF 分布与范围、位点权重模式及归一化权重）、`wbc`（depth/mode/min_support/beta_escape/min_support_override/min_support_by_depth/规则）、公式与规则字符串、`main_analysis_wbc_mode: mechanistic`、`parametric_wbc_scope: sensitivity_only`、`truth_layer_separate: true`。

## 科学语义实现要点（单一路径）

1. **L1 池与多项拆分**：`N_pool ~ Poisson(input_ng*hge_per_ng)`，形状 `(S,K)`；`(M_tumor,M_chip,M_wt)` 用精确等价的两步条件二项拆分实现三项 Multinomial：`M_tumor~Binomial(N_pool, f_tumor)`，`M_chip~Binomial(N_pool-M_tumor, f_chip/(1-f_tumor))`，`M_wt=N_pool-M_tumor-M_chip`；恒等式 `M_tumor+M_chip+M_wt=N_pool` 严格成立。若 `f_tumor+f_chip>1`（容差 1e-12）抛 `SimulatorError`。`clonality` 从 `pipeline.yaml` 解析：`clonal_prob` 取 `clonal_fraction`，否则 `Uniform(subclonal_range)`；`c_override` 支持标量、`(K,)`、`(S,1)`、`(S,K)`，仅用于测试/覆盖。
2. **L2 转化**：`eta=conversion_efficiency[umi_mode]`；默认 `w_i=1`；显式 `depth_gamma_shape`（缺省读 `simulator.depth_gamma_shape`，当前 null）为正数时按 `(S,K)` 抽 `w~Gamma(shape, 1/shape)`，`p=clip(eta*w,0,1)`；三类存活分子独立 `Binomial(M, p)`，`D=三者之和` 严格成立。敏感性可传 `depth_gamma_shape=pipeline.simulator.optional_depth_gamma_shape_sensitivity`（10.0）。
3. **L3 通道/过离散/WBC**：
   - 通道顺序固定为 `C>A,C>T,T>C,T>G,C>G,T>A`。`tumor_informed` 缺省 `channel_mode="auto"→per_sample`：每样本每位点按 priors `mutation_spectrum_6`（归一化）独立抽通道，`e_hat` 每样本可变；`fixed_panel` 缺省 `auto→per_locus`：每位点抽一次并广播到全部样本（`e_hat` 行完全相同）。显式 `channel_mode` 可覆盖；`channel_indices` 支持 `(K,)` 或 `(S,K)` 整数 0..5。
   - `overdispersion_kappa="auto"`：`clean→pipeline.overdispersion.clean(null)`、`complex→4.0`、`mild→10.0`、`residual→clean(null)`；显式数值覆盖，显式 `None` 关闭。`kappa is None` 时 `e_true=e_hat`；有限 κ 时 `e_true~Beta(κ e_hat, κ(1-e_hat))` 并裁剪到 `[1e-12, 1-1e-12]`。`m_err~Binomial(D-M'_tumor-M'_chip, e_true)=Binomial(M'_wt, e_true)`。
   - **机制化 WBC（主分析）**：`wbc_mode` 缺省读 `wbc_filter.mode=mechanistic`；`wbc_depth` 缺省读 `mechanistic_depths[0]=0`；`wbc_depth=0` 时 `n_wbc=0, keep` 全 True；`wbc_depth>0` 按 `wbc_filter.min_support_by_depth` 精确匹配 `w_min`（300→2、3000→3），无匹配抛 `SimulatorError`，除非显式传 `wbc_min_support_override`（正整数且 ≤depth；不支持 depth=0 时覆盖）。`n_wbc~Binomial(wbc_depth,f_chip)`，`keep=~((wbc_depth>0)&(n_wbc>=w_min))`，`m_chip_res=I(keep)*M'_chip`，`n=M'_tumor+m_chip_res+m_err` 对所有 loci 精确成立；被剔除位点的肿瘤信号同时丢失（`theoretical_zero_prob` 使用 `keep` 重算）。
   - **参数化模式（仅敏感性）**：`wbc_mode="parametric"` 时不做机制化位点剔除（`keep` 全 True、`n_wbc=0`），`Z~Bernoulli(beta_escape)`（`beta_escape` 须在 [0,1]），`m_chip_res=Z*M'_chip`；不用于主分析，`meta` 显式标注 `parametric_wbc_scope=sensitivity_only`。
4. **CHIP 场景抽样**：
   - `tumor_informed`：clean 默认 `chip.tumor_informed_clean_prevalence`（0.0）；complex 默认 `chip.exp1_complex_sample_prevalence`（0.0875），每个受影响样本恰 1 个位点（`TUMOR_INFORMED_MAX_CLONES=1`）均匀无放回；residual 默认 `chip.tumor_informed_residual_prevalence`（0.005），同样 1 位点/sample；mild 缺省按 clean prevalence（仅过离散敏感性）；`clean/mild` 可用显式 prevalence 支持。VAF 范围默认 `chip.vaf_range_exp1`（[0.0005,0.05]），`vaf_distribution=log_uniform` 实现为 `10**Uniform(log10(lo),log10(hi))`。
   - `fixed_panel`：默认 prevalence 优先 `experiments.exp2.chip_sample_prevalence`（0.45；否则 `chip.exp2_sample_prevalence`），`chip_max_clones_per_sample` 默认 `chip.exp2_max_clones_per_sample`（2）：受影响样本克隆数在 `1..max` 均匀抽，位点无放回不重复抽取（均匀或 `chip_locus_weights` 加权）；VAF 默认 `chip.vaf_range_exp2`（[0.0008,0.08]）。样本级 CHIP 覆盖，未受影响样本 `f_chip=0`、`chip_present=False`。`tf=0` 同样可叠加 CHIP 干扰；`tf>0` 可叠加。
   - 所有 CHIP 抽样使用同一 PCG64 RNG；`fixed_panel` 可用 `build_fixed_panel_metadata(pipeline)` 的 `group_indices/equal_group_locus_weights` 传 `chip_locus_weights`（支持非负权重、自动归一化，全 0 视为均匀；正权重位点数少于 max clones 时抛错）。
5. **物理零与分析式**：保留位点定义 `physical_zero=(tf>0)&(sum_i M'_tumor_i I(keep_i=1)==0)`；过滤前参考 `physical_zero_pre_filter=(tf>0)&(sum_i M'_tumor_i==0)`；解析式 `theoretical_zero_prob=exp(-sum_i D_i f_tumor_i keep_i)`、`theoretical_zero_prob_pre_filter=exp(-sum_i D_i f_tumor_i)`。`tf=0` 时 `physical_zero=False`、解析值 `1.0`。在无 WBC 剔除时两种定义一致；WBC 剔除位点同时移除其捕获肿瘤分子，按保留位点解析值与经验 `physical_zero` 比较。

## 验证结果摘要（2026-12-17 生产产物）

- 运行环境：`02.envs/ctdna_mrd_bench` Python 3.11.18、numpy 2.4.6、scipy 1.17.1、yaml 6.0.5。
- `simulator_validation.json`：13/13 checks passed，`all_passed=true`，seed=202604；`config` md5 指向 paths `4594b9f9...`、pipeline `972b5590...`、priors `e3f7bd69...`。
- 物理零解析校验（10,000 例、K=16、30 ng、SSCS、TF=100 ppm）：
  - clean（seed 202604）：经验 `physical_zero`=0.080400，解析均值=0.076269244，绝对偏差 **0.004130756 ≤ 0.008**（`physical_zero_count=804`，`molecule_present=9196`）。
  - complex + WBC 300（seed 202605，CHIP 患病率 0.0875 默认，1 locus/sample）：保留位点经验=0.081000 vs 解析=0.076797726，偏差 **0.004202274 ≤ 0.008**；过滤前经验=0.080400 vs 解析=0.076241476，偏差 **0.004158524 ≤ 0.008**；CHIP 样本 847（0.0847，95% CI 内），WBC 剔除 418 loci/418 样本（全部为 CHIP 位点，非 CHIP 位点剔除 0）；观测 `f_chip` 范围 [0.000500611, 0.049778250] 在 [0.0005,0.05] 内。
- 恒等式/完整性（clean K=16、complex K=16、fixed_panel K=50，各 10,000 样本）：`n==M'_tumor+m_chip_res+m_err`、`D==M'_tumor+M'_chip+M'_wt`、`N_pool==M_tumor+M_chip+M_wt` 全部 `max_abs_err=0`（检查元素分别 160,000 / 160,000 / 500,000；定义项与解析式误差 0）；28 个数组形状/dtype 全符合，NaN/Inf=0、负值=0，`obs` 严格 5 键且无 truth 键；fixed_panel 50-locus 元数据分组 15/15/20，经验 CHIP 患病率 0.4486（配置 0.45，差 0.0014 ≤ 95% 半宽 0.00975），max clones 观测 2，`f_chip` [0.000800433, 0.079940789] ⊂ [0.0008,0.08]，WBC 剔除 3,991 loci。
- 固定 seed 复现：n=2,000、K=16、complex、seed=202614，两次运行 28 个 obs/truth 数组全部字节相等且 sha256 一致（`obs.D` `07af56d14520ebee63a87b4988a0c5f8554a80d3f5e82238df82345698ae8e47`、`truth.M_tumor` `952c832f3e7af18db83c48429d7e64b664d9306c6b756a467cfacfa7474b02d0`）；改 seed=202615 后 `obs.D` 与 `truth.M_tumor` 均不同。
- WBC 机制化行为：配置 `mechanistic_depths=[0,300,3000]`、`min_support_by_depth={300:2,3000:3}`；depth 0 时 200 个 CHIP 位点 `keep` 全 True、`m_chip_res==M'_chip`；高 VAF [0.05,0.1] depth 300 时 500/500 个 CHIP 位点被剔除（`n_wbc` 7–40，均值 21.698）；低 VAF [1e-5,2e-5] depth 300 时 500/500 保留；中等 VAF [0.0005,0.0009] 对照显示 depth 3000 下 `n_wbc==2` 的 278 个位点全部保留、`n_wbc>=3` 的 342 个全部剔除，而 depth 300 下 `n_wbc==2` 的 17 个全部剔除（严格符合 2 vs 3 阈值）；参数化模式 β=0.3 时 `keep` 全 True、`m_chip_res` 为 `M'_chip` 的 0/1 子集、经验 escape=0.288（容差 0.0507）且 `n` 恒等式成立。
- 场景/参数：tumor_informed clean CHIP 为 0；complex 经验 CHIP 0.0847（配置 0.0875，差 0.0028 ≤ 95% 半宽 0.00554）；residual 5000 例经验 0.0032（配置 0.005，3.5sd 容差 0.00349）且 `kappa=None`；duplex+mild（κ=10）与 28 个非法参数（全部抛 `SimulatorError`）、显式通道/`c_override`/`depth_gamma_shape`/`wbc_min_support_override` 等特性用例全部通过。
- 性能：clean 10k K=16 模拟耗时 **0.1133 s**；obs 5,280,000 B + truth 17,310,000 B = **22,590,000 B**（峰值进程 RSS 162,588 KB）；验证整轮 wrapper 1 s；性能预算 600 s 内。
- `simulator_verification.json`：10/10 checks passed（`schema_and_config`、`required_checks_passed`、`physical_zero_analytical`、`identity_and_integrity`、`seed_reproducibility`、`wbc_filter_config_and_behavior`、`tracking_modes_and_fixed_panel`、`input_parameter_validation`、`performance_benchmark`、`independent_smoke`），`validation_md5` 与主产物一致；独立冒烟 n=200 K=8 seed=211605/211606，恒等式误差 0、隔离/字节复现/加权固定 Panel 强制 locus 0 全部通过。

## 主机

`hku-sbms-spgpu`（单机 CPU；无 GPU）。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死；数值默认值只从 `pipeline.yaml` 读取，不在代码重复硬编码。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 02.simulator <script> [args...]`，并显式设置 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`。
- 日志写 `01.src/logs/YYYYMMDD_HHMMSS-02.simulator-<script>.log`；run 六件套由 wrapper 生成；下游只读稳定产物 `simulator_validation.json` / `simulator_verification.json`，不依赖 `runs/` 内临时文件。
- 判读/特征模块只接收 `obs`（`D,n,e_hat,c,keep`）；真值层只供评测、归因和独立校验使用。
- 已知/边界：参数化 WBC 仅敏感性，不进入主分析；`residual` 的 `kappa="auto"` 按 clean（null）处理；`depth_gamma_shape` 敏感性为 `(S,K)` 独立 Gamma 权重；所有结果经 `SimulatorError` 显式失败，不静默回退；`_features_ml`、`_evaluation` 等后续阶段可直接复用 `lib.simulator` 与 `lib.simulator_config`。
