# 05.evaluation（结果）

对应 `01.src/script/05.evaluation/`。最近更新：2026-12-17（T-EVAL-001，**已完成**）。

## 稳定产物

| 产物 | 内容 | md5 | 字节 |
|---|---|---|---:|
| `evaluation_validation.json` | 9/9 checks passed、`all_passed=true`；schema_version 1.0；环境（Python 3.11.18 / numpy 2.4.6 / scipy 1.17.1 / statsmodels 0.15.0 / sklearn 1.9.1 / xgboost 3.4.2 / yaml 6.0.5）、配置 md5（paths `4594b9f9...`、pipeline `972b5590...`、workflow `44e5e193...`、priors `e3f7bd69...`）、上游产物 md5（03 callers_validation、04 metadata/validation/模型）、验证规格、9 项校验指标 | `967da1b5fcc58a48908af70126c69a86` | 58,130 |
| `evaluation_verification.json` | 独立核验 7/7 checks passed、`all_passed=true`、`validation_md5=967da1b5fcc58a48908af70126c69a86`、`validation_bytes=58130`、validator 环境、7 项独立核验指标 | `9ed6d1a88e09969ed3cc2d197059ba68` | 18,660 |

## run 记录（`runs/`，六件套 + artifacts + manifest；日志在 `01.src/logs/`）

| run_id | 脚本 | 耗时 | 状态 | 产物 |
|---|---|---:|---|---|
| `20261217_183949-01.validate_evaluation` | `01.validate_evaluation.py` | 15 s | finished / exit 0 | `evaluation_validation.json`（md5 `967da1b5...`，58,130 B） |
| `20261217_184024-02.verify_evaluation` | `02.verify_evaluation.py` | 2 s | finished / exit 0 | `evaluation_verification.json`（md5 `9ed6d1a8...`，18,660 B） |
| `20261217_183915-01.validate_evaluation`（历史失败，保留） | `01.validate_evaluation.py` | 15 s | failed / exit 1 | 首版开发缺陷：配置摘要键名 KeyError 与 mock 边界期望计数错误；旧 JSON 7/9 passed（md5 `fb83ca3c...`）已正确保留留痕 |
| `20261217_184010-02.verify_evaluation`（历史失败，保留） | `02.verify_evaluation.py` | 2 s | failed / exit 1 | 首版证据审计读取 mock check 路径错误；旧 JSON 6/7 passed（md5 `c073e3c9...`）保留留痕 |

## 关键结果摘要

- **8 模型 clean 独立校准/测试 FPR（复用 03 clean 零种子 205605/205606，target 0.01，带 `[0.0075,0.0125]`）**：M1a 0.0106(53/5000)、M1b 0.0098(49)、M2 0.0122(61)、M3a 0.0110(55)、M3b 0.0110(55)、M3c 0.0102(51)、M4a 0.0122(61)、M4b 0.0110(55)，**8/8 在带内**；校准 FPR 均 ≤0.01；阈值仅由校准集确定；`predict==(score>threshold)` 全一致；6 个统计模型阈值/FPR 与 03.callers 复算差 0。
- **Probit LoD95**：合成数据真值 100 ppm → 拟合 **98.995547 ppm**（相对误差 1.00%）、β0/β1 与 statsmodels 差 3.47e-11/2.89e-11、500 次 Bootstrap 成功 500/失败 0、CI **[92.884479, 106.205851] ppm**（同 seed 可复现）、首次耗时 0.0111 s；边界/全零/全满/负斜率/完全分离/准分离状态与 CI null 规则全部验证；16/16 非法输入抛 `EvaluationError`。
- **FN 双源归因**：mock 19/19 检查（10 阳性精确计数 `fn_phys=2/fn_algo=2/tp_true=5/lucky_fp=1`、恒等式误差 0、mask/n_pos=0/全 FN/n_molecule_present=0/篡改理论严格报错）；clean M3a n=2000 TF=100 ppm：`fn_phys=158/fn_algo=1230/tp_true=612/fnr_total=0.694`、理论 `0.0766396` vs 经验 `0.079`、truth 重算差 0.0；complex WBC300 M3b κ=4.0 n=2000：过滤 88 个位点、`fn_phys=155/fn_algo=314/fnr_total=0.2345`、过滤前理论 `0.0766201` < 保留 `0.0772283`、经验 `0.0775`、重算差 0.0。
- **TF***：单调穿越 177.827941 ppm、精确 0.5 命中、无穿越→`crossing_out_of_range`、None/NaN 丢弃后 28.284271 ppm、不足点→`insufficient_points`、乱序按 TF 排序 31.622777 ppm；9/9 非法输入抛 `EvaluationError`。
- **隔离/接口/性能**：`evaluate_calibration_and_test` 仅向 caller 传五键、bomb 额外键不被访问、改测试观测不改阈值；12/12 非法输入拒绝；500 次 bootstrap 计时 0.0090 s；产物无 NaN/Inf、无大矩阵（`99.temp/` 仅 `README.md`）。
- **独立核验**：7/7 通过（独立 statsmodels/新合成案例/边界、FN mock、TF*、合成 caller+M1a 小模拟、API 符号/docstring、03.callers 复算差 0）。

## 当前状态（2026-12-17）

**已完成**（T-EVAL-001）：06–08 三组实验直接复用 `lib.evaluation` 的 `evaluate_calibration_and_test`、`probit_lod95`、`classify_lod_status`、`attribute_false_negatives`、`check_theoretical_zero`、`compute_tf_star`；详细 API/字段/数学定义见 `01.src/script/05.evaluation/README.md` 与 `AUDIT.md`。下一阶段为 `06.exp1_benchmark`。
