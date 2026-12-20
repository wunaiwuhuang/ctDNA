# 02.simulator · AUDIT

- 流程版本：v1（2026-12-16，confirmed；D015 2026-12-17 全部批准）
- 状态：**已完成**（2026-12-17，T-SIM-001）
- 最近审计：2026-12-17

## 脚本与 run 清单

| 脚本 | 行数 | 用途 | 最近 run | 耗时 | 状态 |
|---|---:|---|---|---:|---|
| `01.run_simulator_validation.py` | 171 | 生成 `simulator_validation.json`（13 项数学/契约/性能检查，失败非零退出） | `20261217_170510-01.run_simulator_validation` | 1 s | finished / exit 0 / 日志 `01.src/logs/20261217_170510-02.simulator-01.run_simulator_validation.log` |
| `02.verify_simulator.py` | 151 | 独立核验产物与配置/md5/阈值/场景，并独立调用库做 n=200 K=8 冒烟，写 `simulator_verification.json` | `20261217_170520-02.verify_simulator` | 1 s | finished / exit 0 / 日志 `01.src/logs/20261217_170520-02.simulator-02.verify_simulator.log` |

共享实现：`01.src/script/lib/simulator*.py` 共 18 个 Python 模块（`simulator.py` 43、`simulator_common.py` 208、`simulator_config.py` 279、`simulator_core.py` 145、`simulator_layers.py` 216、`simulator_meta.py` 142、`simulator_params.py` 272、`simulator_sampling.py` 231、`simulator_scenarios.py` 199、`simulator_validation.py` 113、`simulator_validation_core.py` 218、`simulator_validation_integrity.py` 250、`simulator_validation_modes.py` 342、`simulator_validation_repro.py` 257、`simulator_validation_wbc.py` 221、`simulator_verification.py` 352、`simulator_verification_scenarios.py` 296、`simulator_verify_smoke.py` 269 行；全部 ≤400 行、函数/`main()` ≤80 行、公开接口有 docstring、生产校验使用 `SimulatorError`、无裸 assert/分号/硬编码绝对路径）。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 输入配置 | `pipeline.yaml` md5 `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410` | 两个 run `meta.txt` 与 `simulator_validation.json.config` 均记录相同 md5；未修改受保护文件 | 一致 |
| 主产物 | `05.results/02.simulator/simulator_validation.json` | md5 `f118e7da98deeff22cceef25b7d8427d`，**39,427 字节**；13/13 checks passed，`all_passed=true`；schema/环境/seed/config/spec/summary 完整 | 通过 |
| 核验产物 | `05.results/02.simulator/simulator_verification.json` | md5 `f2e5189d988fb9324dfdd5214bcd20df`，**11,603 字节**；10/10 checks passed，`validation_md5=f118e7da...`，`validation_bytes=39427` | 通过 |
| run 记录 | 两个 run 六件套 + artifacts + manifest + 日志 | `20261217_170510-01.run_simulator_validation` 与 `20261217_170520-02.verify_simulator`：`meta.txt`/`status=finished`/`exit_code=0`/`pid`/`manifest.tsv`/`notes.md` 齐全，artifacts 各登记对应 JSON；解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18） | 齐全 |
| 缺失/空值 | 0 | 两个 JSON 无 NaN/Inf，`find_nonfinite` 空；产物无缺失 | 通过 |
| 缺失/空/错误 | 0 | 验证/核验脚本在任一 check 失败时先落盘再抛 `SimulatorError` 非零退出；本轮全部通过 | 符合 |

## 数学验证关键实测值

- **clean 物理零解析校验**（n=10,000、K=16、input 30 ng、SSCS、TF=100 ppm、seed 202604）：经验 `physical_zero`=**0.080400**（804/10,000），解析 `theoretical_zero_prob` 均值=**0.076269244**，绝对偏差=**0.004130756**（阈值 0.008，通过）；`molecule_present`=9,196。
- **complex + 机制化 WBC 300**（n=10,000、K=16、同参数、seed 202605、CHIP prevalence 0.0875、1 locus/sample）：保留位点经验=**0.081000**（810/10,000），解析均值=**0.076797726**，绝对偏差=**0.004202274** ≤0.008；过滤前经验=**0.080400**，过滤前解析均值=**0.076241476**，偏差=**0.004158524** ≤0.008；CHIP 样本 847（0.0847），WBC 剔除 418 loci/418 样本，全部为 CHIP 位点（非 CHIP 剔除 0）；观测 `f_chip` 范围 [0.000500611, 0.049778250] ⊂ 配置 [0.0005,0.05]。
- **恒等式/数值完整性**（clean K=16、complex K=16、fixed_panel K=50，各 10,000 样本）：
  - `n == M'_tumor + m_chip_res + m_err`：三项条件 `max_abs_err=0`，检查元素 160,000/160,000/500,000；
  - `D == M'_tumor + M'_chip + M'_wt`：`max_abs_err=0`，同上元素数；
  - `N_pool == M_tumor + M_chip + M_wt`：`max_abs_err=0`，同上；
  - `physical_zero` / `physical_zero_pre_filter` / `M_prime_tumor_kept_total` / `M_tumor_total` / `chip_present` / 机制化 `m_chip_res` 定义误差均 0；`theoretical_zero_prob` 与 `theoretical_zero_prob_pre_filter` 解析式重算误差 0.0；
  - 每条件 28 个 obs/truth 数组 shape/dtype 全对；数值检查元素 2,780,000（clean/complex）、8,560,000（fixed_panel），NaN/Inf=0、负值=0；`obs` 键严格 `['D','c','e_hat','keep','n']`，与 truth 键交集为空；布尔字段 dtype/shape 正确。
- **固定 seed 逐字节复现**（n=2,000、K=16、complex、seed=202614；另 seed=202615 对照）：28 个 obs/truth 数组两次运行全部 `np.array_equal` 为真且 sha256 完全一致（`obs.D`=`07af56d14520ebee63a87b4988a0c5f8554a80d3f5e82238df82345698ae8e47`，`truth.M_tumor`=`952c832f3e7af18db83c48429d7e64b664d9306c6b756a467cfacfa7474b02d0`）；不同 seed 后 `obs.D`、`truth.M_tumor` 均不同（True/True）。
- **WBC 机制化行为**：配置 `mechanistic_depths=[0,300,3000]`、`min_support_by_depth={'300':2,'3000':3}`；depth=0（200 样本 K=4、高 VAF、prevalence=1）`keep` 全 True、`n_wbc` 全 0、`m_chip_res==M'_chip`；depth=300 高 VAF [0.05,0.1] 500/500 CHIP 位点被剔除（`n_wbc` min 7/max 40/mean 21.698）；depth=300 低 VAF [1e-5,2e-5] 500/500 CHIP 位点全保留（`n_wbc` max 1）；中等 VAF [0.0005,0.0009] 对照：depth=3000 下 `n_wbc==2` 的 278 个位点全部保留、`n_wbc>=3` 的 342 个全部剔除（`keep == ~(n_wbc>=3)`），depth=300 下 `n_wbc==2` 的 17 个全部剔除（`keep == ~(n_wbc>=2)`）；参数化模式 β=0.3、n=1000 K=4：`keep` 全 True、`m_chip_res` 严格为 `M'_chip` 的 0/1 子集、经验 escape=0.288 在容差 0.050720 内、`n` 恒等式成立（标注 sensitivity-only）。
- **tracking modes/场景**：fixed_panel K=50 元数据分组 `{'myeloid_chip':15,'chip_driver_overlap':15,'lung_specific':20}`（群组连续索引、权重和 1）；fixed_panel 10,000 样本（seed 202606，complex，WBC 300）经验 CHIP prevalence=0.4486（配置 0.45，差 0.0014 ≤ 95% 半宽 0.009751），CHIP 样本 4486，CHIP 位点 6737（每组列计数 2032/2029/2676，总和一致），max clones=2（配置 2，1–2 loci/sample），`f_chip` 观测 [0.000800433, 0.079940789] ⊂ [0.0008,0.08]，WBC keep 形状 (10000,50) bool，剔除 3991 loci，`e_hat` 跨样本行恒定、通道模式 `per_locus`；tumor_informed clean CHIP=0、`e_hat` 10,000 个唯一行（`per_sample`）、`keep` 全 True；complex 经验 CHIP=0.0847（配置 0.0875，差 0.0028 ≤ 95% 半宽 0.005538），受影响样本恰 1 位点、`f_chip` ⊂ [0.0005,0.05]，剔除 418 CHIP 位点/0 非 CHIP；residual 5,000 样本经验 0.0032（配置 0.005，3.5sd 容差 0.003491，16 CHIP 样本），`kappa=None`（映射 clean null），VAF 范围 [0.0005,0.05]。
- **参数校验/特性**：28/28 非法参数用例均抛 `SimulatorError`；`wbc_min_support_override`（depth 250+override 2）、显式 `channel_indices`、`c_override`、`depth_gamma_shape`、tf/input_ng 向量、Duplex+mild（κ=10）用例全部通过。
- **性能**：clean 10k K=16 耗时 **0.1133 s**（预算 600 s）；结果字节 obs 5,280,000 + truth 17,310,000 = 22,590,000 B；进程峰值 RSS 162,588 KB；验证 wrapper 1 s；`within_10min_budget=true`。
- **独立核验/冒烟**：`simulator_verification.json` 10/10 passed（schema/config md5、必需 checks、物理零重算一致、恒等式/完整性、seed 复现、WBC 配置与行为、fixed_panel 分组/比例、参数、性能、独立冒烟）；独立冒烟 n=200 K=8 seed=211605 两次运行 28 数组字节相等（`obs.D` sha256 `43f9f137508de7a4c6bdb2d704deebaee64a94bfc0ac5ec0f3c9c997c0b22cec`），异 seed 不同，恒等式误差 0、隔离/形状/dtype 通过；加权 fixed_panel 冒烟（seed 211606，K=8，权重仅 locus0，prevalence=1，WBC 300）强制全部 CHIP 位点为 locus 0、keep 规则成立；非法输入哨兵（n=0、wbc_depth=123、tf=1.5）均抛 `SimulatorError`。

## 已知问题与边界

- 参数化 WBC（`wbc_mode="parametric"`）仅敏感性分析：为直接刻画漏检，`keep` 全 True、`n_wbc=0`、`m_chip_res=Z*M'_chip`；主分析固定机制化模式。下游不得将其误当主结果。
- `residual` 场景的 `overdispersion_kappa="auto"` 按 clean（null）处理；`residual` 仅支持 `tumor_informed`。`mild` 的 CHIP 缺省 prevalence 按 `tumor_informed_clean_prevalence`（0.0）读取；`mild` 主要用于过离散敏感性。
- `fixed_panel` 的受影响样本克隆数在 1..`chip_max_clones_per_sample` 均匀抽（当前 2）；若需固定 1 个可显式传 `chip_max_clones_per_sample=1`。`chip_locus_weights` 存在零权重且正权重位点数小于 max clones 时抛错（不静默降级）；全 0 权重视为均匀。
- `depth_gamma_shape` 显式非空敏感性按 `(S,K)` 独立 Gamma 权重抽样并裁剪存活概率到 [0,1]；默认 pipeline `depth_gamma_shape: null` 关闭。
- 复现性基于当前环境的 numpy Generator PCG64 与固定抽样顺序，跨不同 numpy 版本不作字节级保证。
- `fixed_panel` 含 CHIP 时使用 Python 循环调用 `rng.choice` 选位点（K=50、10k 样本约 0.38 s），满足 ≤10 min 预算但大数据量扩展时需向量化优化；当前只输出校验 JSON，不落盘大矩阵。
- 规划 B 的预期数值未作为验收标准（D011）；所有通过/失败均来自实际模拟数组与解析式重算。

## 修复记录

- 开发期本地冒烟发现 L1 Poisson 池 `lambda` 形状为 `(S,1)` 时 `N_pool` 未广播到 `(S,K)`，导致 L1 拆分恒等式失败；已在生产 run 前修正为 `np.broadcast_to(..., (S,K)).copy()` 逐位点抽样，并重跑本地冒烟确认。生产 wrapper run 无失败/重跑（仅 2 个 finished run）。
- 开发期拆分超长模块/函数以满足 G-COD 行数约束（`simulator_core.py`、验证/核验模块拆分为多文件；所有文件 ≤400 行、函数 ≤80 行），均在两个生产 run 前完成；`validate_project.py` 在生产 run 后通过（0 failed / 0 warnings）。
- 未修改受保护文件：`04.RAWDATA/`、`05.results/00.rawdata/`、`05.results/01.priors/priors.json` 及旧 run、`01.src/script/01.priors/`、`lib/priors_*.py`、`lib/run_wrapper.sh`、`instruction/source_plans/`、`00.topInfo/01.config/{pipeline.yaml,paths_hku-sbms-spgpu.yaml,README.md}`、`CURRENT.md`、`DECISIONS.md`、workflow v1。

## 下游注意

- 03.callers 只消费 `obs` 的 5 个键（`D,n,e_hat,c,keep`）做得分/阈值；禁止读取 `truth`。评测/归因模块（05.evaluation）才可使用 `truth`（`M_prime_tumor`、`physical_zero`、`theoretical_zero_prob` 等）与 `obs.keep`。
- 固定 Panel 实验（07.exp2）用 `tracking_mode="fixed_panel"`、K=50、`build_fixed_panel_metadata(pipeline)` 的分组/权重；按策略显式设置 `wbc_depth`（S2=300、S3=3000；S0/S1a/S1b 机制化策略需按 `obs.keep`/位点权重实现过滤）；主分析 `wbc_mode="mechanistic"`。`chip_locus_weights` 用于按基因分组采 CHIP 位点。
- 实验一 complex 场景用 `regime="complex"` + `wbc_depth=300`（默认 CHIP prevalence 0.0875、1 locus/sample、`vaf_range_exp1`）；clean 用 `regime="clean"`（κ=null、CHIP=0）。
- 实验三 FN 双源归因用 `physical_zero` 与 `M_prime_tumor_kept_total`/`theoretical_zero_prob`（保留位点口径）；若需过滤前参考用 `physical_zero_pre_filter` 与 `theoretical_zero_prob_pre_filter`，并记录两者（WBC 过滤会通过 `keep` 移除位点及其肿瘤分子）。
- API 调用与配置加载示例见本目录 `README.md` 与 `01.src/script/lib/README.md`；生产运行必须经 `run_wrapper.sh` 并显式设置 `PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python"`。
