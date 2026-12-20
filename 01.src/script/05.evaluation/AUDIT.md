# 05.evaluation · AUDIT

- 流程版本：v1（2026-12-16，confirmed；人类 2026-12-17 D015 全部批准）
- 状态：**已完成**（2026-12-17，T-EVAL-001）
- 最近审计：2026-12-17

## 脚本与 run 清单

| 脚本 | 行数 | 用途 | 最近 run | 耗时 | 状态 |
|---|---:|---|---|---:|---|
| `01.validate_evaluation.py` | 158 | 运行 9 项校验（配置/种子、Probit 数值+statsmodels+500 Bootstrap、Probit 边界/异常、8 模型 clean 校准/测试 FPR、FN mock、FN 模拟 clean/complex 理论、TF*、接口/隔离/异常/性能、API/有限输出/无大矩阵），写 `evaluation_validation.json`；失败写 false 并非零退出 | `20261217_183949-01.validate_evaluation` | 15 s | finished / exit 0 / 日志 `01.src/logs/20261217_183949-05.evaluation-01.validate_evaluation.log` |
| `02.verify_evaluation.py` | 116 | 独立核验 validation JSON（schema/config/上游产物 md5/必需 checks/指标证据与 03 复算）+ 独立 Probit 重拟/新合成案例/边界、FN mock 恒等式/理论、TF*、合成 caller 阈值规则+小模拟 M1a、API 符号/docstring，写 `evaluation_verification.json`；失败非零退出 | `20261217_184024-02.verify_evaluation` | 2 s | finished / exit 0 / 日志 `01.src/logs/20261217_184024-05.evaluation-02.verify_evaluation.log` |
| （历史失败 run，保留）`01.validate_evaluation.py` | 158 | 同上（首版开发缺陷） | `20261217_183915-01.validate_evaluation` | 15 s | failed / exit 1 / 日志 `01.src/logs/20261217_183915-05.evaluation-01.validate_evaluation.log`；`evaluation_validation.json` 曾写为 7/9 passed（md5 `fb83ca3c0f6fb12d3099e2785f7c4927`，54,778 B）；原因见修复记录 |
| （历史失败 run，保留）`02.verify_evaluation.py` | 116 | 同上（首版审计键路径错误） | `20261217_184010-02.verify_evaluation` | 2 s | failed / exit 1 / 日志 `01.src/logs/20261217_184010-05.evaluation-02.verify_evaluation.log`；`evaluation_verification.json` 曾写为 6/7 passed（md5 `c073e3c9d94c9df76ab2acbef6744342`，18,663 B）；原因见修复记录 |

共享实现：`01.src/script/lib/evaluation*.py` 26 个模块（合计 5,883 行；稳定入口 `evaluation.py` 74；核心库 `evaluation_common.py` 166、`evaluation_config.py` 270、`evaluation_fpr.py` 177、`evaluation_probit_core.py` 259、`evaluation_probit.py` 246、`evaluation_fn_core.py` 329、`evaluation_fn.py` 188、`evaluation_tf_star.py` 191；验证侧 11 模块 2,474 行；独立核验侧 6 模块 1,509 行）。全部文件 ≤400 行、所有函数与 `main()` ≤80 行、公开接口/类有 docstring、生产校验抛 `EvaluationError`、无裸 `assert`/分号拼接/硬编码绝对路径；默认数值全部来自 `pipeline.yaml`（仅过渡窗 0.01/0.999、z clip 60、容差 `1e-9`/`1e-12`、默认目标响应 0.95 等稳定常量显式文档化）。

## 输入/输出核对

| 项 | 期望/基线 | 实际 | 结论 |
|---|---|---|---|
| 配置 md5 | `pipeline.yaml` `972b5590a4537c1166b98d1e0caacfca`；paths `4594b9f9b03b00a017d561d5a97e8623`；workflow `44e5e1930de3419668e700f597146728`；priors `e3f7bd694df2d0b14adb172853525410` | 最终两 run `meta.txt` 与 validation JSON `config` 完全相同；verification 逐项核对当前磁盘 md5 一致；pipeline/paths/workflow/priors/config README 未改动 | 一致 |
| 上游产物 md5 | 03 `callers_validation.json`、04 `model_metadata.json`/`features_ml_validation.json`/`m4a_logreg.pkl`/`m4b_xgb.json` | validation `config.upstream_artifacts` 记录：`callers_validation.json` `2ef8ba823862c58c4396bd1824f88bfc`（19,749 B）；`model_metadata.json` `c9acc2624f41bb9ee1f33b8967d314b8`（9,062 B）；`features_ml_validation.json` `3e24d129f63733c16b1477dc4a11dac6`（42,960 B）；`m4a_logreg.pkl` `2f28af5ec79905f9076c89932ddb93aa`（737 B）；`m4b_xgb.json` `1b30ec57c4454eaca494de424d6efbe4`（71,249 B），与磁盘一致 | 通过 |
| 主验证产物 | `evaluation_validation.json` | md5 `967da1b5fcc58a48908af70126c69a86`，**58,130 字节**；schema_version 1.0；9/9 checks passed、`all_passed=true`；environment Python 3.11.18/numpy 2.4.6/scipy 1.17.1/statsmodels 0.15.0/sklearn 1.9.1/xgboost 3.4.2/yaml 6.0.5；seed 202604 | 通过 |
| 独立核验产物 | `evaluation_verification.json` | md5 `9ed6d1a88e09969ed3cc2d197059ba68`，**18,660 字节**；7/7 checks passed、`all_passed=true`、`validation_md5=967da1b5fcc58a48908af70126c69a86`、`validation_bytes=58130` | 通过 |
| run 记录 | 六件套 + artifacts + manifest | 最终两 run `meta.txt`/`status=finished`/`exit_code=0`/`pid`/`manifest.tsv`/`notes.md` 齐全；解释器 `02.envs/ctdna_mrd_bench/bin/python`（3.11.18）；两历史 failed run 完整保留（failed/exit 1） | 齐全 |
| 缺失/空值/矩阵落盘 | 0；无 NaN/Inf；无大矩阵 | 两 JSON 严格解析与 `find_nonfinite=0`；数值空值为 JSON null；stage05 顶层只有 `README.md`、两个 JSON 与 `runs/`（无 `.npy/.npz/.parquet/.arrow/.feather/.h5/.hdf5`）；`99.temp/` 仅 `README.md`；无 `__pycache__`/`.pyc`/`.part` | 通过 |
| 失败行为 | 任一 check 失败先写 JSON 再非零退出 | 两历史 failed run 已验证：先落盘 `all_passed=false` 再抛 `EvaluationError` 非零退出；check 异常被捕获为 failed record | 符合 |

## 关键验证实测（最终产物）

### Probit LoD95 / Bootstrap / 边界

- 合成数据 `tf=[10,20,40,80,160,320,640]`、n=2000/点、真值 β0=`-1.3551463730485278`/β1=`1.5`、理论 LoD95=100 ppm、counts seed `207609` → `[1076,1418,1724,1851,1953,1983,1998]`。
- 拟合：status `ok`、`probit_converged=true`、selected 全部 7 点（core `[0..5]` + 邻点 6）；β0=`-1.4579835376472694`、β1=`1.5548270274510332`；LoD95=`98.99554707675131` ppm，相对理论误差 **1.0045%**（验收阈值 10%）；公式反解相对误差 0；等效 VAF=`0.004949777353837565`（换算相对误差 0）。
- 参考对比：statsmodels `GLM(Binomial(), Probit())` β0=`-1.4579835376125754`、β1=`1.55482702742211`、LoD=`98.99554708012691`；β0 绝对差 `3.47e-11`、β1 绝对差 `2.89e-11`、LoD 相对差 `3.41e-11`（容差 1e-6 / 1e-8）；statsmodels 7 次迭代收敛。
- Bootstrap：iters=500、seed=207610，成功 500 / 失败 0，CI `[92.88447902152218, 106.20585125567273]` ppm（含点估计）；同 seed 第二次调用 CI/成功率/点估计完全相等；首次调用耗时 **0.01107 s**；接口检查独立 500 次计时 **0.00897 s**（`bootstrap_success=500`，LoD=119.377883、CI `[114.046662, 125.228752]`）。
- 边界/稳健（seed 207610，50 次 bootstrap 仅用于检查不触发拟合）：`boundary_gt_max`→status `boundary_gt_max`、LoD 80、β=None、converged=false、CI=None；`boundary_lt_min`→`boundary_lt_min`、LoD 10；全零→`boundary_gt_max`/LoD 40；全满→`boundary_lt_min`/LoD 10；负斜率 `[950,900,100,50]/1000`→`not_estimable`（β0=6.75072184、β1=-4.65071484，converged=true，CI=None，note `probit_beta1_nonpositive`）；完全分离 `[0,0,1000,1000]/1000`→core 空、selected `[1,2]`、`not_estimable`（converged=false，β0=β1=0）；core 邻点 `[0,500,970,999]/1000`→core `[1,2]`、selected `[0,1,2,3]`、`ok`、LoD=35.10433708525491、CI `[33.49687102603228, 36.62561636797352]`、成功 50/50；准分离 `[0,0,999,1000]/1000`→selected `[1,2]`、`not_estimable`、β0=-54.6245/β1=36.0253（不收敛，无 NaN）。`classify_lod_status` 独立四例（gt_max/lt_min/fit_required/core_empty）全部通过；16/16 非法输入抛 `EvaluationError`；所有结果无 NaN/Inf。

### 8 模型 FPR（clean K=16、input 30 ng、SSCS、wbc_depth=0、κ=None）

校准 seed 205605（n=10,000，与 03 clean 校准同队列）/测试 seed 205606（n=5,000）；target FPR=0.01，band `[0.0075,0.0125]`，`k=100`：

| 模型 | 阈值 τ | 校准 FPR（fp/10000） | 测试 FPR（fp/5000） | 在带内 | 耗时 s |
|---|---:|---:|---:|---|---:|
| M1a | 1.5852463626758884 | 0.0100（100） | 0.0106（53） | 是 | 0.0189 |
| M1b | 0.5271017274651509 | 0.0098（98） | 0.0098（49） | 是 | 0.0164 |
| M2 | 4.425263456356968 | 0.0100（100） | 0.0122（61） | 是 | 0.0164 |
| M3a | 4.812877956905922 | 0.0100（100） | 0.0110（55） | 是 | 1.1214 |
| M3b | 4.8129130066940995 | 0.0100（100） | 0.0110（55） | 是 | 1.8307 |
| M3c | 3.054816787430177 | 0.0100（100） | 0.0102（51） | 是 | 1.3856 |
| M4a | 0.8566462303829386 | 0.0100（100） | 0.0122（61） | 是 | 3.2004 |
| M4b | 0.8755702972412109 | 0.0093（93，并列保守侧） | 0.0110（55） | 是 | 3.3568 |

- **8/8 测试 FPR 全部在 `[0.0075,0.0125]`**；全部 `cal_fpr<=target`、`predict==(score>threshold)`、`test_scores_used_for_threshold=false`、`threshold_source=calibration_null_only`、`threshold_recomputed_from_cal_scores=true`、`n_cal=10000/n_test=5000`。
- 6 个统计模型的阈值/校准 FPR/测试 FPR 与 03.callers `callers_validation.json` 逐位一致（verification `_stage03_fpr_matches` 最大差均为 0.0）；M4a/M4b clean κ=None 下同样 8/8 在带内（M4a 0.0122 接近上带界但仍在带内，M4b 校准 0.0093 因离散阈值并列按严格 `>` 保守侧）。种子选择为运行前固定的 03 clean 预注册偏移（base+3001/3002），未看结果调种或回调阈值。

### FN 归因 / 理论零概率

- Mock（12 例=10 阳性 + 2 阴性；K=3，keep=`[T,T,F]`；F_CONST=`-ln(0.3)/200`）：`n_pos=10`、`n_physical_zero=3`、`n_molecule_present=7`、`fn_phys=2`、`fn_algo=2`、`tp_true=5`、`lucky_fp=1`、`fn_total=4`、`fnr_total=0.4`、`fnr_phys=0.2`、`fnr_algo=0.2`、`sens_cond=0.714285714`、`share_phys=0.5`/`share_algo=0.5`；理论保留均值 `0.29999999999999993`、过滤前 `0.16431676725154978`、经验 `0.3`、`theory_minus_empirical=-5.55e-17`；所有计数/速率恒等式误差 0；19/19 检查通过（mask 子集 `[0,1,3,8]`→`fn_phys=1/fn_algo=1/tp=1/lucky=1/sens_cond=0.5`；mask 选阴性拒绝；`n_pos=0` 返回零计数 + None 比率；全 FN=0→`fnr_total=0.0`、share None + note；`n_molecule_present=0`→`fn_phys=4, lucky_fp=6, sens_cond=0.0, share_phys=1.0` + note；truth 理论值改 +1e-6→`attribute` 抛 `EvaluationError`、`check_theoretical_zero` 软失败；缺 truth 理论字段可运行；非法 predictions/truth 拒绝）。
- 模拟 clean（M3a τ=4.8128779569；seed 207607；n=2000、TF=100 ppm）：`n_phys_zero=158`、`fn_phys=158`、`fn_algo=1230`、`tp_true=612`、`lucky_fp=0`、`fn_total=1388`、`fnr_total=0.694`、`fnr_phys=0.079`、`fnr_algo=0.615`、`sens_cond=0.332247557`、`share_phys=0.113832853`/`share_algo=0.886167147`；理论保留/过滤前 `0.0766395997`、经验 `0.079`、差 `-0.0023604`（tolerance 0.05，通过）；truth 理论重算最大差 **0.0**；恒等式误差 0；check_theoretical_zero 通过。
- 模拟 complex + WBC300（M3b κ=4.0 τ=8.9121478941 由 n=2000 seed 207611 complex 零队列拟合；seed 207608；n=2000、TF=100 ppm）：32,000 位点剔除 88 个（`n_keep_true=31912`）；`n_phys_zero=155`、`fn_phys=155`、`fn_algo=314`、`tp_true=1531`、`lucky_fp=0`、`fn_total=469`、`fnr_total=0.2345`、`fnr_phys=0.0775`、`fnr_algo=0.157`、`sens_cond=0.829810298`、`share_phys=0.330490405`/`share_algo=0.669509595`；理论过滤前 `0.0766201403` < 保留 `0.0772282981`（差 `-0.000608158`）、经验 `0.0775`、与保留理论差 `-0.0002717`（≤0.05）；truth 理论重算最大差 **0.0**；前置/保留字段齐全；恒等式误差 0。

### TF* / 接口 / 性能 / 产物

- TF* 8 场景通过：单调 177.827941（区间 `[100,1000]`）、精确命中 100 与 10、无穿越两类→`crossing_out_of_range`/None、None/NaN 丢弃 2 点→28.284271（区间 `[20,40]`）、有效 1 点→`insufficient_points`/None、乱序→31.622777（indices `[1,0]`）；9/9 非法输入抛 `EvaluationError`；`share_algo` 互补/不互补检查通过。
- 接口隔离：合成 `_RecordingCaller` 11/11 通过（仅见五键、3 次 obs 调用、阈值 5.300000000000001 与规范规则一致、cal_fp=11/120、test_fp=19/60、bomb 额外键忽略、改测试观测阈值不变且 test_fp 19→50、改校准观测阈值→54.1）；12/12 非法 `evaluate_calibration_and_test` 输入抛 `EvaluationError`；API 11/11 检查通过。
- 独立核验 7/7：validation schema/config/上游产物 md5/必需 checks 通过；指标证据自洽（含 03 复算差 0）；独立 Probit（记录案例 statsmodels 差 <=1e-11；新合成案例 seed 207616 对比 statsmodels、200 次 bootstrap 同 seed 可复现；4 个边界状态）；独立 FN mock（8 阳性+2 阴性→`fn_phys=1/fn_algo=2/tp=3/lucky=2`、理论 exp(-0.8) 保留/exp(-1.2) 过滤前、mask/n_pos=0/全 FN/篡改理论）；独立 TF*（中点 31.6227766 等）；合成 caller 规则复算/改测试观测不改阈值 + 模拟 M1a n=200（seed 207615/207617，target 0.05）阈值由校准集重算一致；API 符号/docstring 可用。

## 已知问题与边界

- **历史失败 run**：`20261217_183915-01.validate_evaluation`（首版：环境校验读取不存在的 `config["paths_file"]` 键导致 KeyError；mock 的 `n_molecule_present=0` 期望计数与固定的 10 阳性预测不一致）与 `20261217_184010-02.verify_evaluation`（首版：证据审计读取 mock check 路径写成 `metrics.primary.checks` 而非 `metrics.checks`）均已修正并重跑通过；旧 run 与旧日志保留不删，最终产物为后续 finished run 所写。
- **Probit 边界/CI 空值约定**：边界预检（`boundary_gt_max`/`boundary_lt_min`）不拟合，`probit_beta0/1=None`、`probit_converged=false`、CI=None、`bootstrap_success=failed=0`；拟合后 LoD 落到网格外时保留有限 β 诊断、status 改边界、LoD 截到 min/max 网格、CI=None；`not_estimable` 时 LoD/CI=None，β 若有限则保留诊断（如负斜率/准分离）否则 None；所有结果 JSON null 而非 NaN。`bootstrap_iterations=0` 显式允许但不产生 CI。
- **Bootstrap 随机性**：CI 仅反映 within-grid 二项重抽样波动；相同 seed 可复现，不同 seed 略有浮动；失败（分离/不收敛/β1<=0）计入 `bootstrap_failed`，成功数 0 时 CI=None。下游 06–08 应为每个条件派生固定且互异的 seed 并记录到结果/notes。
- **Probit 算法/性能**：自实现向量化 2 参数 Fisher scoring，与 statsmodels 一致到 ~1e-11；500 次 bootstrap 在 7 点合成数据约 0.01 s（接口平滑 5 点约 0.009 s），但极端数据/更多点/更多 bootstrap 会线性增长；完全/准分离按不收敛或确定性 0/n 模式判 `not_estimable`，不做 Firth 惩罚或外推。
- **FPR seed 复用与带内边界**：clean 8 模型 FPR 复用 03.callers 预注册 clean 零种子（205605/205606）以保证跨阶段复算一致；M2/M4a 测试 FPR 0.0122（61/5000）接近上带界 0.0125 但仍在带内；未用测试结果回调阈值或挑种子。其他场景（complex/fixed_panel 等）下游必须独立重新校准阈值并记录实测 FPR。
- **FN/理论边界**：`n_pos=0` 返回零计数与 None 比率/share；`fn_total=0` share=None；`n_molecule_present=0` 取 `sens_cond=0.0` 并记 note；`attribute_false_negatives` 对理论重算与 truth 理论字段差 >1e-9 及计数/速率恒等式失败严格抛 `EvaluationError`，`check_theoretical_zero` 将差异/容差失败写入 `passed=false`；模拟单次 tolerance 0.05 仅用于验证抽样波动（小样本/论文级验收仍按项目阈值 0.008 在多条件汇总时评估）；WBC 过滤后物理零概率上升（保留理论均值 >= 过滤前，pre_minus_kept <=0）。
- **TF***：无交点/交点落在扫描范围外统一 `crossing_out_of_range`，有效点 <2 `insufficient_points`，均返回 None；缺失值按点对丢弃并在 `n_dropped` 记录；多交点取第一段并在 note 标注；精确 0.5 按 `1e-12` 容差命中；重复 TF 抛 `EvaluationError`。
- **隔离**：判读器/特征/模型从不见 truth；evaluate helper 与验证用 bomb 对象验证额外键不被访问；`attribute_false_negatives`/`check_theoretical_zero` 才读取 truth；`MLCaller` 只收五键投影。评估库不修改 03/04 规则或模型。
- **其他**：验证期间误写到项目外路径 `/data/users/wuguojia/data/project/ctDNA_Toolbench/01.src/script/lib/evaluation_config.py`（路径拼写少 `s`），立即删除该文件并按创建层级 `rmdir` 清理新建空目录，无遗留、未写入其他项目外位置；`99.temp/` 仅 `README.md`；无 `__pycache__`/`.pyc`/`.part`。

## 修复记录

- 开发期将 `evaluation_fn.py`（486 行）拆分为 `evaluation_fn_core.py`（329）与 `evaluation_fn.py`（188）；将验证/核验大模块拆分为 `evaluation_validation_{env,api,probit_numeric,fn_sim}.py` 与 `evaluation_verification_{checks,evidence}.py`；拆分超 80 行函数（`attribute_false_negatives`、`_isolation_metrics`、`check_eight_models_calibration_and_test_fpr`、`check_probit_numeric_reference_and_bootstrap`、`_complex_metrics`、`_mask_and_boundary_checks`、`_verify_mock_case`、`_fn_and_misc_evidence` 等），最终所有新文件 ≤400 行、函数/`main()` ≤80 行。
- 修复 `evaluation_probit_core._select_transition_indices` core 为空时相邻穿越判定条件反写（`below[index] != below[index+1]` 而非原 `low_side != high_side`），使 `[0,0,1000,1000]` 正确选取 `[1,2]`；`evaluation_config._stage05_dirs` 扩展解析 stage03/04/05。
- 首次生产校验失败（`20261217_183915`）：`evaluation_validation_env._config_digest_checks` 使用了不存在的 `config[name+"_file"]` 键 → 改为显式 `(abs, md5, rel)` 映射；mock `n_molecule_present=0` 期望 `fn_phys/lucky_fp` 改为与应用全部 10 阳性均 physical_zero 时实际预测分布一致的 `4/6`；重跑通过。
- 首次生产核验失败（`20261217_184010`）：`evaluation_verification_evidence._fn_evidence` 读取 mock check 键路径给 `metrics.primary.checks` → 实际为 `metrics.checks.primary_counts_exact`，修正后重跑通过（validation JSON 未变，md5 仍 `967da1b5...`）。
- 清理误写项目外文件/目录（见上）；确认无残留。

## 下游注意

- **06.exp1_benchmark**：用 `from lib.evaluation import evaluate_calibration_and_test, probit_lod95, classify_lod_status`；每个 regime（clean κ=None / complex κ=4）独立用 `n_calibration_null=10000` 阴性队列拟合阈值并测试 `n_test_null=5000`；Probit 仅用阳性 TF 网格（排除 0），每梯度 n=2000，`bootstrap_iters=500` 且传显式派生 seed；`lod95_status`/CI 空值/notes 按附录 B.2/B.3 列直接输出，不得把 `not_estimable`/边界填成数值或对边界外推。
- **07.exp2_chip_filter**：重校准 LoD95 等使用同一 `probit_lod95` 与 `evaluate_calibration_and_test`；未校准特异性冲击可由同一 helper 或统一阈值规则计算，但不得改阈值规则或读 truth 打分；`fixed_panel` 模拟经 `lib.simulator.build_fixed_panel_metadata`，`wbc_depth` 显式传 0/300/3000；结果表 `recalibrated_lod95_ppm/status` 直接取 `probit_lod95` 输出。
- **08.exp3_fn_attribution**：用 `attribute_false_negatives(obs, truth, predictions, sample_mask=None)` 输出附录 B.5 全部列（`n_pos,n_physical_zero,n_molecule_present,fn_phys,fn_algo,tp_true,lucky_fp,fnr_total,fnr_phys,fnr_algo,sens_cond,theoretical_zero_prob,empirical_zero_prob,share_phys,share_algo`），并保留 `theoretical_zero_prob_pre_filter`/`max_truth_vs_recomputed_diff`（可写 notes/扩展列）；用 `check_theoretical_zero` 做独立理论校验（WBC 前后）；每行保留 `fnr_total == fnr_phys+fnr_algo` 恒等式证据；TF* 用 `compute_tf_star(tf_ppm, share_phys, share_algo)`，`tf_star_flag`/notes 记录 `tf_star_status` 与区间。共享 phase 图/表格字段与 workflow B.5 一致，不得复制公式。
- **种子/可复现**：下游不得复用验证专用 50xx 种子作为实验随机种子，应按自身阶段派生固定偏移并在每行/meta 记录；同一条件重复运行须保持相同 seed。
- **受保护文件**：不得修改 `05.results/03.callers`、`05.results/04.features_ml`、`05.results/05.evaluation` 现有 JSON/旧 run、`lib/callers*.py`/`features*.py`/`ml*.py`/`simulator*.py`、`pipeline.yaml`/`paths`/workflow/`DECISIONS.md` 等；如方法学或参数变更须按 workflow §8 升版并全链重跑。
