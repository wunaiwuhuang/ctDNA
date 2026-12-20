# 03.callers（结果）

对应 `01.src/script/03.callers/`。最近更新：2026-12-17（T-CALL-001，已完成）。

## 稳定产物

| 文件 | 说明 | md5 | 字节 |
|---|---|---|---:|
| `callers_validation.json` | 12 项验证汇总（schema_version 1.0；环境、seed、config md5、validation_spec、checks、summary、all_passed）：校准/测试阴性模拟（10,000/5,000）、6 模型阈值/FPR/耗时/接口一致性、阈值规则、M3b κ/binomial、M3c 单点 CHIP 极端用例、M1a/M1b、零/边界、keep 掩码/观测隔离、异常输入、`MLCaller` 适配器 | `2ef8ba823862c58c4396bd1824f88bfc` | 19,749 |
| `callers_verification.json` | 独立核验（schema/config md5、12 项必需 check 全通过、6 模型 FPR 指标重算、边界证据）+ n=200 K=8 固定 seed 独立冒烟（阈值三方复算、`predict==score>threshold`、非法输入、观测隔离）；含 `validation_md5`/`validation_bytes`/`validated_at`/`checks`/`summary`/`all_passed` | `687de27a5d03872f0913b6e98f4aa631` | 12,219 |

两个产物 `all_passed=true`（12/12 与 5/5），无 NaN/Inf；不落盘样本矩阵或逐样本得分。临时原子写入使用 `99.temp/` 并在写后清空。

## run 记录

| run | 脚本 | 耗时 | 状态 | 产物 |
|---|---|---:|---|---|
| `runs/20261217_173509-01.validate_callers/` | `01.validate_callers.py` | 8 s | finished / exit 0 | `callers_validation.json`；六件套齐全 + artifacts；日志 `01.src/logs/20261217_173509-03.callers-01.validate_callers.log` |
| `runs/20261217_173521-02.verify_callers/` | `02.verify_callers.py` | 2 s | finished / exit 0 | `callers_verification.json`；六件套齐全 + artifacts；日志 `01.src/logs/20261217_173521-03.callers-02.verify_callers.log` |

两 run `meta.txt` 记录解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18；numpy 2.4.6 / scipy 1.17.1 / sklearn 1.9.1 / yaml 6.0.5）、`paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、seed=202604；`callers_validation.json.config` 记录 priors md5 `e3f7bd694df2d0b14adb172853525410`。

## 关键验证结果（实际计算）

- 校准/测试阴性（clean `tumor_informed` K=16、input 30 ng、SSCS、wbc_depth=0、tf=0；seed 205605/205606，由 project.seed 202604 派生；独立 M3b complex 冒烟 seed 205607）：obs 严格五键且与 truth 无交集。

| 模型 | 阈值 τ | 校准 FPR | 测试 FPR | 在 [0.0075,0.0125] | 耗时 s |
|---|---:|---:|---:|---|---:|
| M1a | 1.5852463626758884 | 0.0100（100/10000） | 0.0106（53/5000） | 是 | 0.0176 |
| M1b | 0.5271017274651509 | 0.0098（98/10000） | 0.0098（49/5000） | 是 | 0.0171 |
| M2 | 4.425263456356968 | 0.0100（100/10000） | 0.0122（61/5000） | 是 | 0.0188 |
| M3a | 4.812877956905922 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 1.1613 |
| M3b | 4.8129130066940995 | 0.0100（100/10000） | 0.0110（55/5000） | 是 | 1.9335 |
| M3c | 3.054816787430177 | 0.0100（100/10000） | 0.0102（51/5000） | 是 | 1.4939 |

- 6/6 测试 FPR 在带内；阈值为 `k=floor(0.01*10000)=100`，`threshold=sorted_ascending[10000-100-1]` 规则返回值 Python float，仅由校准集重算一致，`predict==(score>threshold)` 全测试一致；阈值规则契约（精确切点、k=0→max、并列保守、全等安全、near-one）与非法输入拒绝全部通过。
- M3b：clean 默认 `kappa=None→kappa_effective="binomial"`；complex 500 例（regime=complex、wbc_depth=0、seed=205607）`overdispersion.complex=4.0` 传入有效，`kappa_effective=4.0`，score 有限（max=9.659479），46/500 与 binomial 不同；7/7 非法 κ 拒绝。
- M3c 极端单点 CHIP（K=20、D=3000、e_hat=1e-5、c=0.5，locus 7 n=40、其余 n=0）：M3a score=257.140211（theta_hat=0.00127363，status ok），M3c score=0.0（修剪 `trimmed_indices=[[7]]`，K_valid=20、K_kept=19、theta_status=boundary_zero）；tie-break `n=[5,5,0,0,0]` → `trimmed_indices=[[0]]`。M3c K_valid=4<min_k=5 → score=0、`status=insufficient_loci`。
- M1a/M1b：单点 n=20 → M1a=47.979884、M1b=0；两位点 n=8,8 → M1a=M1b=15.899625；`min_loci=3` → 0。零读数/零深度/全掩码 6 模型均 0 且有限；部分 keep 与额外 truth-like 键下 6 模型得分差均为 0.0；18/18 非法 obs、9/9 非法构造、6/6 非法阈值、5/5 非法 target FPR 均抛 `CallerError`。
- `MLCaller` 适配器：callable、sklearn `LogisticRegression.predict_proba`（C=1.0、max_iter=1000）、`decision_function` 三路径误差均为 0.0/得分有限；feature_fn 只接收五键；11/11 非法用例抛 `CallerError`；不含 B8 定义。
- 独立核验：`callers_verification.json` 5/5；n=200 K=8 seed 205614/205615 独立冒烟 6 模型阈值与 `fit_threshold`/`fit_threshold_from_scores`/独立复算完全一致、`predict` 一致、校准 FPR 0.01≤target、非法输入 7/7 拒绝、观测隔离差 0.0。

## 复现

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 03.callers 01.validate_callers.py
PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 03.callers 02.verify_callers.py
```

## 边界与下游

- 本阶段只产校验/核验 JSON，不保存得分矩阵；04 阶段通过 `from lib.callers import build_statistical_caller, MLCaller` 复用 6 个统计模型与 `M3aCaller.score_details(obs)["theta_hat"]`，并以 `MLCaller` 接入 M4a/M4b（B8/A12 特征与训练在 04 实现）。
- 判读器只消费 obs 五键；M3b κ 为场景先验（不读 truth `e_i`）；阈值规则与 M3c tie-break 不得修改（改动须升 workflow 版本）。
- 已知问题（M1b 阈值并列保守侧、M2 测试 FPR 0.0122 接近上带界、M4a/M4b 训练在 04）见 `01.src/script/03.callers/AUDIT.md`。
