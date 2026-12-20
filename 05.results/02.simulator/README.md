# 02.simulator（结果）

对应 `01.src/script/02.simulator/`。最近更新：2026-12-17（T-SIM-001，已完成）。

## 稳定产物

| 文件 | 说明 | md5 | 字节 |
|---|---|---|---:|
| `simulator_validation.json` | 13 项数学/契约/场景/参数/性能验证汇总（schema_version 1.0；环境、seed、config md5、validation_spec、checks、summary、all_passed） | `f118e7da98deeff22cceef25b7d8427d` | 39,427 |
| `simulator_verification.json` | 独立核验（schema/config md5、必需 check、物理零重算、恒等式/完整性、seed 复现、WBC 配置与行为、fixed_panel 分组/比例、参数、性能）+ n=200 K=8 独立冒烟；含 `validation_md5`/`validation_bytes`/`validated_at`/`checks`/`summary`/`all_passed` | `f2e5189d988fb9324dfdd5214bcd20df` | 11,603 |

两个产物 `all_passed=true`，无 NaN/Inf；验证 13/13、核验 10/10 均通过。不落盘样本矩阵；临时原子写入使用 `99.temp/` 并在写后清空。

## run 记录

| run | 脚本 | 耗时 | 状态 | 产物 |
|---|---|---:|---|---|
| `runs/20261217_170510-01.run_simulator_validation/` | `01.run_simulator_validation.py` | 1 s | finished / exit 0 | `simulator_validation.json`；六件套齐全；日志 `01.src/logs/20261217_170510-02.simulator-01.run_simulator_validation.log` |
| `runs/20261217_170520-02.verify_simulator/` | `02.verify_simulator.py` | 1 s | finished / exit 0 | `simulator_verification.json`；六件套齐全；日志 `01.src/logs/20261217_170520-02.simulator-02.verify_simulator.log` |

两 run `meta.txt` 记录解释器 `02.envs/ctdna_mrd_bench/bin/python`（Python 3.11.18）、`paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=972b5590a4537c1166b98d1e0caacfca`、`workflow_md5=44e5e1930de3419668e700f597146728`、seed=202604。

## 关键验证结果（实际计算）

- clean 物理零解析校验（10,000 例 K=16 30ng SSCS TF=100ppm，seed=202604）：经验 0.080400 vs 解析 0.076269244，偏差 0.004130756 ≤0.008。
- complex+WBC300（seed=202605，默认 CHIP prevalence 0.0875/1 locus）：保留位点经验 0.081000 vs 解析 0.076797726，偏差 0.004202274 ≤0.008；过滤前 0.080400 vs 0.076241476，偏差 0.004158524 ≤0.008；CHIP 样本 847（0.0847），WBC 剔除 418 loci（全 CHIP、非 CHIP=0），`f_chip` [0.000500611,0.049778250] ⊂ [0.0005,0.05]。
- 恒等式（clean K=16 / complex K=16 / fixed_panel K=50 各 10,000 例）：`n`、`D`、`N_pool`、定义项 `max_abs_err=0`（元素 160,000/160,000/500,000）；解析式重算误差 0.0；28 个数组 shape/dtype 全对；NaN/Inf=0、负值=0；`obs` 严格 5 键且无 truth 键。
- 复现：n=2,000 K=16 complex seed=202614 两次 28 数组字节/sha256 一致（`obs.D` `07af56d14520ebee63a87b4988a0c5f8554a80d3f5e82238df82345698ae8e47`），异 seed=202615 不同。
- WBC：配置 `300→2`、`3000→3`、深度 `[0,300,3000]`；depth0 keep 全 True/`m_chip_res==M'_chip`；高 VAF depth300 500/500 剔除，低 VAF depth300 500/500 保留；depth3000 `n_wbc==2` 278/278 保留、`>=3` 342/342 剔除，depth300 `n_wbc==2` 17/17 剔除；参数化 β=0.3 经验 escape=0.288（敏感性标注）。
- 场景：fixed_panel K=50 分组 15/15/20，经验 CHIP 0.4486（配置 0.45），max clones 2，`f_chip` ∈ [0.0008,0.08]，WBC keep (10000,50) bool，剔除 3,991 loci；clean CHIP=0；complex 经验 CHIP 0.0847（配置 0.0875）；residual 0.0032（配置 0.005，κ=null）。
- 参数/性能：28/28 非法输入抛 `SimulatorError`，6 个特性用例通过；clean 10k K=16 耗时 0.1133 s，obs+truth 22,590,000 B（obs 5,280,000 B + truth 17,310,000 B），峰值 RSS 162,588 KB。
- 独立核验与冒烟：10/10 通过；n=200 K=8 seed=211605 字节复现/恒等式误差 0/隔离通过；加权 fixed_panel 冒烟强制 locus 0；非法哨兵抛错。

## 复现

```bash
PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 02.simulator 01.run_simulator_validation.py
PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
  bash 01.src/script/lib/run_wrapper.sh 02.simulator 02.verify_simulator.py
```

## 边界与下游

- 本阶段只产校验/核验 JSON，不保存大矩阵；下游（03–08）通过 `lib.simulator` 按需在内存中生成队列。
- 参数化 WBC 为敏感性分析，不进入主分析；`residual` κ auto 按 clean null；`depth_gamma_shape` 为可选敏感性；`chip_locus_weights` 用于固定 Panel 分组权重。
- 详细 API/字段/语义见 `01.src/script/02.simulator/README.md`、`01.src/script/02.simulator/AUDIT.md`、`01.src/script/lib/README.md`。
