# 08.exp3_fn_attribution · AUDIT

- 流程版本：v1（2026-12-16，confirmed；D015 全部批准）
- 状态：已完成（T-EXP3-001，2026-12-17）
- 最近审计：2026-12-17

## 脚本

| 脚本/模块 | 行数 | 用途 | 最近 run | 状态 |
|---|---:|---|---|---|
| `01.run_exp3.py` | 118 | Exp3 生产：独立校准/测试 FPR、主网格 450 行双源归因、TF* 表、10k 理论校验、40 行输入敏感性、图/CSV/metadata/artifacts | `20261217_192523-01.run_exp3`（765 s，finished / exit 0） | 完成 |
| `02.verify_exp3.py` | 249 | 独立核验 8 项 checks：metadata/config/种子/产物、主表 21 列/450 行/恒等式、TF* 复算、输入敏感性、10k 理论、校准协议审计、图文件、精确重放+新种子冒烟+理论重放 | `20261217_193830-02.verify_exp3`（3 s，finished / exit 0） | 完成 |
| `exp3_config.py` | 369 | 配置/场景/网格/模型校验、预注册 280 种子表、stage08 路径 | — | 完成 |
| `exp3_phase_utils.py` | 59 | 阈值 key、5 模型 caller（M4b `load_trained_m4_callers(kappa=None)`）、固定场景模拟 | — | 完成 |
| `exp3_runner.py` | 293 | 校准/测试阶段、主阳性阶段、输入敏感性阶段、总编排 | — | 完成 |
| `exp3_theory_tfstar.py` | 151 | TF* 计算与主表 flag 回填、10k 理论校验阶段 | — | 完成 |
| `exp3_io.py` | 198 | 表列 schema、精确 CSV 原子写、产物/上游 md5 记录、版本 | — | 完成 |
| `exp3_summaries.py` | 374 | 主表/TF*/理论/输入/校准摘要、metadata 组装、日志打印 | — | 完成 |
| `exp3_plots.py` | 239 | 双源相图与 TF* 图 PNG/PDF 绘制 | — | 完成 |
| `exp3_verify_common.py` | 327 | 独立 CSV 解析、期望配置抽取、FN 行恒等式校验、check 记录 | — | 完成 |
| `exp3_verify_metadata.py` | 266 | metadata/config/spec/种子/产物/上游核对 | — | 完成 |
| `exp3_verify_main.py` | 144 | 主表 schema/450 行覆盖/恒等式/摘要核对 | — | 完成 |
| `exp3_verify_tfstar.py` | 207 | TF* 50 组独立复算、主表 flag 与摘要一致 | — | 完成 |
| `exp3_verify_input.py` | 198 | 输入敏感性 40 行覆盖/恒等式/阈值/摘要 | — | 完成 |
| `exp3_verify_theory.py` | 226 | 10k 理论校验覆盖/种子/容差/passed/摘要 | — | 完成 |
| `exp3_verify_calibration.py` | 294 | 校准 90 条覆盖/协议 flags/种子/in-band 一致性/违规审计 | — | 完成 |
| `exp3_verify_plots.py` | 73 | PNG/PDF 魔数、非空、md5/bytes、稳定文件存在 | — | 完成 |
| `exp3_verify_independent.py` | 387 | 精确主条件重放（5 模型 max diff 0.0）、新种子冒烟（10001–10003）、10k 理论重放 | — | 完成 |

全部 18 个 `.py` 文件合计 4,172 行，均 ≤400 行、函数/`main` ≤80 行、公开接口有 docstring、生产校验抛 `EvaluationError`/配置异常、无裸 assert/无分号/无硬编码绝对路径；helper 仅放在本阶段目录，未修改 `lib/*`、`run_wrapper.sh` 或上游阶段文件。

## run 记录

| run_id | 脚本 | 开始–结束 | 耗时 | 状态/退出 | 日志 | artifacts |
|---|---|---|---:|---|---|---|
| `20261217_192523-01.run_exp3` | `01.run_exp3.py` | 19:25:23–19:38:08 (+08:00) | 765 s | finished / 0 | `01.src/logs/20261217_192523-08.exp3_fn_attribution-01.run_exp3.log` | 10 项（5 CSV + 4 图 + metadata） |
| `20261217_193830-02.verify_exp3` | `02.verify_exp3.py` | 19:38:30–19:38:33 (+08:00) | 3 s | finished / 0 | `01.src/logs/20261217_193830-08.exp3_fn_attribution-02.verify_exp3.log` | 1 项（`exp3_verification.json`） |

- 两个 run 的 `meta.txt` 均记录 `paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、`seed=202604`、`status=finished`、`exit_code=0`；六件套 + `artifacts.txt` + `manifest.tsv` 齐全，manifest md5/bytes/rows 与磁盘一致。
- 生产 run 首次执行即成功，无失败 run；生产阶段实测耗时记录于 metadata：context 0.038 s、校准 272.434 s、主阳性 474.862 s、输入敏感性 5.441 s、TF* 0.007 s、理论校验 5.861 s、compute_total 758.777 s、IO/图 4.337 s、total 763.154 s（wrapper 765 s）。耗时主要来自 90 条独立校准/测试（每条 10k+5k 阴性）与 98 个阳性条件 ×5 模型的 `caller.predict` 打分（M4b 的 B8 特征提取为主）。预注册种子/网格未因耗时缩减。

## 输入/输出核对

| 项 | 期望 | 实际 | 结论 |
|---|---|---|---|
| 上游配置 md5 | paths `4594b9f9...`、pipeline `972b5590...`、workflow `44e5e193...`、priors `e3f7bd69...` | metadata/verification 一致，核验通过 | 通过 |
| 上游产物只读 md5 | 03/04/05 关键产物 md5 与 metadata 记录一致 | callers_validation `2ef8ba82...`、callers_verification `687de27a...`、model_metadata `c9acc262...`、m4a `2f28af5e...`、m4b `1b30ec57...`、features_ml_validation `3e24d129...`、evaluation_validation `967da1b5...`、evaluation_verification `9ed6d1a8...` 均与磁盘一致 | 通过 |
| 主表 schema | 严格附录 B.5 21 列顺序 | header 完全一致（`exp3_fn_attribution.csv`）；450 行 | 通过 |
| 主表覆盖 | 9 TF×5 K×2 UMI×5 模型=450 | 450 唯一组合，`n_pos=2000`；`share_phys=None` 46 行均有 `notes` 说明 | 通过 |
| TF* 覆盖 | 50 组，`exp3_tf_star.csv` 与主表 flag 同步 | 50 行，独立 `compute_tf_star` 复算全部一致，450 行 flag 一致；38 ok / 12 crossing_out_of_range / 0 insufficient | 通过 |
| 输入敏感性覆盖 | 4 input×2 UMI×5 模型（TF=100,K=16）独立队列 | 40 行完整覆盖，阈值与校准表一致，恒等式通过 | 通过 |
| 理论校验 10k | 独立 10,000 例、至少 M3a 两 UMI、`abs diff ≤0.008` | 10 行（2 UMI×5 模型）；SSCS 0.003162、Duplex 0.001458，均通过；`truth_vs_recomputed=0.0` | 通过 |
| 校准 FPR 记录 | 90 条独立校准/测试记录，仅校准集定阈值 | 90 行；协议 flags 全 true；53/90 在带内、37/90 越界（31 低 6 高）逐条记录；未回调/未换种 | 协议通过，测试带内为 **53/90**（越界已知问题如实记录） |
| 图文件 | `exp3_fn_phase.png/pdf` 及可选 TF* 图 | 4 个图文件非空、PNG/PDF 魔数/大小/元数据 md5 校验通过；含生成日期与 pipeline/workflow md5 前缀 | 通过 |
| metadata/verification | 严格 JSON、md5/bytes/rows 与磁盘一致 | metadata 101,880 B md5 `aa391dac...`；verification 23,455 B md5 `131dbcd5...`，8/8 checks passed、`all_passed=true` | 通过 |
| 缺失/空值/NaN | 无未说明空值；严格 JSON 无 NaN/Inf | 仅 `fn_total=0` 行的 share 为空并在 notes 说明；其余表字段完整；JSON 严格可解析 | 通过 |
| 隔离与阈值规则 | 只传 obs 五键；caller 只拟合校准集；预测严格 `score > threshold` | `evaluate_calibration_and_test`/`caller.predict` 官方接口；协议 flags 全 true；独立重放 `strict_rule_m3a_equal=true` | 通过 |
| `artifacts.txt`/manifest | 所有产物登记且 md5/bytes/rows 一致 | 生产 10 项、核验 1 项全部登记；manifest 与磁盘一致 | 通过 |

## 实际结果

### 主表与恒等式

- 450 行，`n_pos=2000` 全部；线程恒等式：`fn_phys+fn_algo == fn_total`（计数拆分与 `n_pos` 总和）、`fnr_phys+fnr_algo == fnr_total`、`share_phys+share_algo == 1`（定义时），`empirical_zero_prob = n_physical_zero/n_pos`，`sens_cond = tp_true/n_molecule_present`；核验最大恒等式误差 **2.22e-16**（容差 1e-12），`identities_ok_all_rows=true`。
- `fn_total=0` 的 46 行（M3a/M3b/M4b 各 11、M3c 10、M1b 3）`share_phys/share_algo` 为空、`notes` 含 `no_false_negatives_share_undefined`；TF* 计算对这些点按 `compute_tf_star` 丢弃（`n_dropped` 1–3，最高 TF 的 2–3 个点），未手填份额。
- 主模型 M3a 主窗口（TF=100 ppm、K=16）：SSCS `n_physical_zero=141`, `fn_phys=140`, `fn_algo=1287`, `tp_true=572`, `lucky_fp=1`, `fnr_total=0.7135` (`fnr_phys=0.07`, `fnr_algo=0.6435`), `sens_cond=0.307692`, `theory=0.0760733`, `empirical=0.0705`, `share_phys=0.098108`, `share_algo=0.901892`, `tf_star=27.547934 ppm`；Duplex `n_physical_zero=190`, `fn_phys=188`, `fn_algo=284`, `tp_true=1526`, `lucky_fp=2`, `fnr_total=0.236` (`fnr_phys=0.094`, `fnr_algo=0.142`), `sens_cond=0.843094`, `theory=0.104361`, `empirical=0.095`, `share_phys=0.398305`, `share_algo=0.601695`, `tf_star=400.0 ppm`（精确命中 0.5）。
- 主表 2000 样本单行理论偏差 `>0.008` 共 110/450（max 0.022254、mean 0.004838、median 0.002453），为 n=2000 抽样波动；逐行偏差保留于主表并在 metadata `main_table_summary.rows_theory_abs_diff_gt_tolerance` 列出，未删改。

### TF* 结果（50 组；完整值/区间/`n_dropped`/note 见 `exp3_tf_star.csv`）

- 状态：`ok=38`、`crossing_out_of_range=12`、`insufficient_points=0`。
- M3a（K × UMI → TF* ppm）：1×sscs `656.124`（[400,800]）、1×duplex `crossing_out_of_range`；5×sscs `101.850`、5×duplex `311.811`；16×sscs `27.548`、16×duplex **`400.000` 精确命中**（`crossing_interval=[400,400]`、`exact_hit_share_phys_0.5`、`n_valid=8`/`n_dropped=1`）；32×sscs `13.731`、32×duplex `23.206`；64×sscs `crossing_out_of_range`、64×duplex `10.067`（`n_valid=6`/`n_dropped=3`）。
- 12 个越界组：`(1,duplex)` 的 M3a/M3b/M4b（全区间 `share_phys=1.0`，无算法 FN，交点在范围外）；`(64,sscs)` 全 5 模型与 `(64,duplex)` 的 M1b/M3b/M3c/M4b（全区间 `share_phys<0.5`，交点低于扫描下界）。均标 `crossing_out_of_range`，未外推；主表 `tf_star_flag` 与 TF* 表逐行一致。

### 理论零概率 10k 校验

| UMI | n_pos | n_physical_zero | empirical | theoretical（retained） | pre-filter | abs_diff | tolerance | passed | seed |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| sscs | 10000 | 729 | 0.072900 | 0.07606150069056578 | 0.07606150069056578 | 0.003161500690565769 | 0.008 | true | 211004 |
| duplex | 10000 | 1035 | 0.103500 | 0.1049576448272067 | 0.1049576448272067 | 0.0014576448272067 | 0.008 | true | 211005 |

- `exp3_theory_validation.csv` 共 10 行（2 UMI×5 模型，每 UMI 共享同 10k 队列，truth 同一）；全部 `truth_vs_recomputed_max_abs_diff=0.0`、`check_theoretical_abs_diff` 与 attribution 一致、`passed=true`。clean `wbc_depth=0` 下 `theoretical_zero_prob_pre_filter == theoretical_zero_prob`；WBC 过滤前后重算函数已在 05 complex WBC300 验证。
- 独立核验按 seed `211004` 重放 SSCS 10k 队列，empirical/theory/abs_diff 与表完全一致。

### 输入敏感性

- `exp3_input_sensitivity.csv` 40 行完整覆盖 4 input（10/20/30/50 ng）×2 UMI×5 模型（TF=100 ppm, K=16）；4 个 input 各有独立校准（10k/5k）与独立阳性 2k 队列（含 input=30 ng，未复用主网格样本/种子）；阈值与 `exp3_calibration_fpr.csv` 输入敏感性记录逐行一致；恒等式最大误差 2.22e-16。
- M3a 关键变化：随 input 10→50 ng，理论/经验物理零概率 SSCS `0.4219→0.0138` / `0.4205→0.0150`，Duplex `0.4707→0.0236` / `0.4560→0.0275`；总 FNR SSCS `0.861→0.5585`、Duplex `0.6125→0.11`；`share_phys` SSCS `0.4820→0.0269`、Duplex `0.7355→0.25`；`sens_cond` SSCS `0.2304→0.4482`、Duplex `0.7022→0.9152`。参考 4 模型完整结果在 CSV。

### 校准/测试 FPR 审计与越界（如实记录，不掩盖）

- 90 条记录（main 50 + input_sensitivity 40）：所有 `n_cal=10000`、`n_test=5000`、`target_fpr=0.01`、band `[0.0075,0.0125]`；协议 flags 全 true：`calibration_leq_target_all=true`、`predict_equals_score_gt_threshold_all=true`、`threshold_recomputed_from_cal_scores_all=true`、`test_scores_used_for_threshold_none=true`、`threshold_source_calibration_null_only_all=true`；`cal_fp <= floor(0.01*10000)=100` 全部成立；测试集从未用于拟合阈值。
- **测试 FPR 在带内 53/90，越界 37/90（31 低于下界、6 高于上界）**：
  - 24 条越界记录校准 FPR 本身低于下界（固定 03 严格 `>` 阈值规则离散/并列保守侧；M1b 12、M3c 7、M4b 4、M3b 1；其中 22 条阈值为 0，如 K=1 M1b `min_loci=2`/M3c `min_k=5` 全 0 分数及 Duplex 稀疏/低 input 条件）。
  - 7 条校准 FPR 在带内但测试低于下界（抽样）；6 条测试高于上界（M3a 3 条：main K=5 SSCS 0.0128、input10 SSCS 0.0132、input50 SSCS 0.0130；M4b 3 条：main K=16 Duplex 0.0128、main K=64 SSCS 0.0142（最大）、input20 Duplex 0.0130）。
  - 分 scope/UMI：main 23/50（sscs 7：5 低 2 高；duplex 16：15 低 1 高）；input 14/40（sscs 5：3 低 2 高；duplex 9：8 低 1 高）；`sscs` 33/45 在带内、`duplex` 20/45 在带内。逐条违规（含 `cal_seed`/`test_seed`/band）见 `exp3_metadata.json` `calibration_fpr_summary.violations`、`exp3_verification.json` 与 `exp3_calibration_fpr.csv` `notes`/字段。
- 按治理要求未在测试集上回调阈值、未换种、未改阈值规则；越界原因（离散/全零阈值保守侧 + 5000 例二项抽样）已记录，作为已知问题交下游报告如实披露。

## 核验结果（`exp3_verification.json`，8/8 passed）

| check | passed | 关键证据 |
|---|---|---|
| `metadata_and_config` | true | schema/config md5（paths/pipeline/priors/workflow）、exp3 spec 对 pipeline、280 种子唯一且与 02–05 偏移不重叠、9 产物 md5/bytes/rows 与磁盘一致、上游产物 md5 一致 |
| `main_table_schema_and_identities` | true | 21 列精确顺序、450 行唯一覆盖、全部计数/比例/份额/理论/敏感性恒等式、最大恒等式误差 2.22e-16、摘要一致（share undefined 46、单行理论 >0.008 110、max 0.022254） |
| `tf_star_table_and_flags` | true | 50 行业务列齐全、全部 50 组独立 `compute_tf_star` 复算一致、status/区间/`n_valid`/`n_dropped` 一致、450 行主表 flag 一致、摘要一致（38 ok/12 OOR/0 insufficient） |
| `input_sensitivity_coverage` | true | 40 行完整覆盖、恒等式最大误差 2.22e-16、阈值与校准表一致、摘要一致 |
| `theory_validation_10k` | true | 10 行覆盖、n_pos=10000、tolerance=0.008、种子匹配、truth diff=0、SSCS 0.003162/Duplex 0.001458 ≤0.008 且 M3a 两 UMI passed、摘要一致 |
| `calibration_fpr_protocol_and_audit` | true | 90 行覆盖、n_cal/n_test/target/band/计数/比例/flags/种子/in-band 一致性、协议全 true、37 条违规逐条等于 metadata 摘要（`all_test_fpr_in_band=false` 显式报告） |
| `plots_and_artifacts` | true | 4 个图文件非空、PNG/PDF 魔数、元数据 md5/bytes、稳定 CSV/metadata 存在 |
| `independent_resimulation_and_codes` | true | 按保存 seed/阈值精确重放 main TF=100,K=16,SSCS 全 5 模型 `max_abs_float_diff=0.0`、`strict_rule_m3a_equal=true`；新种子 212605–212607 校准/规则/归因冒烟（cal_fpr=0.01、rule/identities ok、truth diff=0）；重放 SSCS 10k 理论队列与表完全一致 |

- verification 顶层 `metadata_md5=aa391dacdc9c9c74ffa6e2cf2ad9f7c1`、`metadata_bytes=101880`、`main_table_rows=450`、`all_passed=true`、`summary={n_checks:8,n_passed:8,n_failed:0}`；`verified_artifacts` 含 10 个稳定产物 md5/bytes/rows，与磁盘一致。核验 run 日志与 `artifacts.txt`/manifest 一致。

## 已知问题

1. **测试 FPR 37/90 越界**：53/90 在 `[0.0075,0.0125]`，31 低于下界、6 高于上界；其中 24 条源于校准 FPR 本身低于下界（阈值并列/全零分数下严格 `>` 保守侧，含 22 条阈值 0），7 条抽样低于下界，6 条抽样高于上界。未回调阈值/未换种；下游与报告必须明确披露，不得把“90 条协议合规”误写为“全部在带内”。
2. 主表 2000 样本单行理论零概率偏差 >0.008 共 110/450 行（max 0.022254），属抽样波动；正式 10k 校验通过；单行值未删改，逐行清单在 metadata。
3. 46 行 `fn_total=0`（高 TF/高 K/高灵敏度条件）`share_phys/share_algo` 为空，TF* 计算丢弃对应点（`n_dropped` 1–3），未手填；`notes` 已标注。
4. TF* 12/50 为 `crossing_out_of_range`（无 `insufficient_points`）：`(K=1,duplex)` M3a/M3b/M4b 全区间 `share_phys=1.0`；`(K=64,sscs)` 全模型及 `(K=64,duplex)` 4 模型全区间 `share_phys<0.5`；未静默外推。M3a K=16 Duplex 为精确命中 `400.0 ppm`（`crossing_interval=[400,400]`），K=64 SSCS 交点位于扫描下界 10 ppm 之外，需在报告中说明。
5. 本实验仅 clean tumor-informed/无 WBC/无 CHIP/无过离散 κ；M3b 为 Binomial、M4b 为 clean `kappa=None` 绑定；阈值/份额不可直接用于 complex/mild/固定 Panel 场景。输入敏感性仅覆盖 TF=100 ppm,K=16 的 4 个 input；TF* 仅覆盖 main input=30 ng 主网格。
6. 仅 5 个预设模型（M3a+M1b/M3b/M3c/M4b）；未跑 M1a/M2/M4a/A12 或其它场景；无逐样本得分/大矩阵落盘。
7. 开发期在 99.temp 内做过 smoke 自测并删除临时目录；本阶段 `99.temp/mpl_exp3` 已清理，本阶段未在 `99.temp/` 留下持久文件；无 `__pycache__`/`.pyc`/`.part`。未修改任何共享 `lib/*`、`run_wrapper.sh`、配置/受保护文档/前序阶段及旧 run。

## 修复记录

- 生产 run 无失败/无重跑：`01.run_exp3.py` 首次 wrapper 运行即 finished/exit 0；独立核验 `02.verify_exp3.py` 首次 wrapper 运行即 finished/exit 0（8/8 checks passed）。
- 开发期（未写入生产产物）在内存 smoke 自测中修复：验证侧 `_check_main_coverage` 读取解析行时漏带 `tf_star_flag` 导致误报“row tf_star_flag empty”，补齐字段解析后 smoke 8/8 通过；将超 400 行/超 80 行函数的 helper 模块拆分并消除 `exp3_output` 旧文件，最终源码均 ≤400 行/函数 ≤80 行；修正 seed coverage 中 test 集合仅含 input 记录的测试辅助逻辑。修复均未改变科学定义、网格、阈值规则、模型或生产种子，不影响最终数值。

## 下游注意

- 稳定产物路径：`05.results/08.exp3_fn_attribution/exp3_fn_attribution.csv`、`exp3_tf_star.csv`、`exp3_input_sensitivity.csv`、`exp3_theory_validation.csv`、`exp3_calibration_fpr.csv`、`exp3_metadata.json`、`exp3_verification.json`、`exp3_fn_phase.{png,pdf}`、`exp3_tf_star.{png,pdf}`；09 报告只读这些稳定路径，不直接依赖 `runs/` 临时文件。
- 主表 `tf_star_flag` 格式：`ok` 行为 `tf_star=<repr(float)>`（ppm），非 ok 行直接为状态字符串 `crossing_out_of_range`（或 `insufficient_points`，本数据未出现）；`share_phys/share_algo` 在 `fn_total=0` 时为 CSV 空字符串（None），消费时按缺失处理并在图/表中注释，不得当 0 或手填 TF*。不得对 `crossing_out_of_range` 外推 `tf_star_ppm`。
- 校准 FPR 审计：必须把 53/90 在带内、37/90 越界（31 低 6 高）作为已知质量问题如实写入报告/审计；不得把 calibration CSV 的阈值/FPR 写成全部达标，也不得用测试集回调阈值或换种。
- 主表单行 2000 样本理论偏差 >0.008 的 110 行属抽样波动；正式理论校验引用 10k 表（SSCS 0.003162、Duplex 0.001458 ≤0.008）与 verification 中重放证据；`theoretical_zero_prob`/`empirical_zero_prob` 均为 retained-loci 口径，clean keep 全 True 故 pre-filter 相同。
- 本阶段结果只适用于 clean tumor-informed/wbc_depth=0/CHIP=0/clean κ=None/M3b Binomial/M4b clean kappa 绑定；其他场景必须按 03/04/05 契约独立重校准阈值并使用对应 κ。
- 原始产物与旧 run 保持只读；复核使用 `python3 /data/users/wuguojia/data/source/ProjectEngineer/03.scripts/validate_project.py "$PWD"`（主 Agent 统一汇总）与两个阶段 wrapper 命令复跑（生产约 13 分钟）。
