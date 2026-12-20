# 01.priors

流程版本：v1（2026-12-16）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §5.2、§3、附录 B.1

## 目的

清洗 5 个 study 的 MAF 与临床表，提取肺癌 6 通道（及 12 通道）突变频谱、克隆结构（主干/亚克隆）、CHIP 先验（VAF 分布与基因权重）以及 cfDNA input 分布，形成可追溯的单一先验文件 `priors.json`。

## 输入

- 上游阶段：`00.rawdata` 的登记产物（已通过 rawdata 验收）。
- 实际路径（只读）：`04.RAWDATA/01.nsclc_tracerx_2017/`、`04.RAWDATA/02.luad_tcga_pan_can_atlas_2018/`、`04.RAWDATA/03.lusc_tcga_pan_can_atlas_2018/`、`04.RAWDATA/04.cfdna_msk_2019/`、`04.RAWDATA/05.msk_ch_2020/` 及 `04.RAWDATA/00.manifest/README.md`、`05.results/00.rawdata/rawdata_inventory.json`。
- 参数与配置：`00.topInfo/01.config/pipeline.yaml`（`simulator.clonality`、`simulator.default_input_ng`、`chip.vaf_distribution` 只读引用，不在本阶段私改默认值）；路径经 `$PROJECT_ROOT` 与 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 解析。

## 输出

- 主产物：`05.results/01.priors/priors.json`（schema_version `"1.0"`；含 `schema_version`、`generated_at`、`sources[]`、`mutation_spectrum_6`、`mutation_spectrum_6_counts`、`mutation_spectrum_12`、`mutation_spectrum_by_study`、`k_avail`、`clonal_fraction`、`chip_vaf`、`chip_gene_weights`、`cfdna_input_ng`、`filter_audit`、`method_notes`、`notes[]`）。
- 稳定校验产物：`05.results/01.priors/priors_validation.json`（14 项检查，`all_passed=true`，记录 `validated_at`、`priors_md5`、`priors_bytes` 与逐项 `checks`）。
- run 记录：`05.results/01.priors/runs/` 与 `01.src/logs/`。

## 主机

`hku-sbms-spgpu`（系统 Python 3.6.8 + 标准库 + PyYAML 生产运行；`ctdna_mrd_bench` 环境未安装）。

## 完成标准

1. 仅纳入 `Variant_Type == "SNP"` 且 ref/alt 为单碱基 A/C/G/T 且 ref != alt 的记录；组织肿瘤过滤要求可解析数值 `t_alt_count >= 5`、总深度 `t_ref_count + t_alt_count >= 30`、组织 VAF >= 0.05；解析成功但含负计数（`t_alt_count < 0` 或 `t_ref_count < 0`）的异常行以 `exclusions.negative_counts` 剔除；不按 `FILTER` 列过滤（非 PASS 保留行仅审计计数）。
2. TRACERx 样本/患者 ID 含 `ctDNA` 的血浆记录全部剔除并计数记入 `notes`/`filter_audit`；组织频谱用非 ctDNA 组织（R+LN），可用位点与主干/亚克隆仅用原发多区域 `-R\d+$` 样本，全部 `-R` 区域为 clonal、部分为 subclonal。
3. `msk_ch_2020` 的 TP53 不套用 2% 过滤；实测 `t_alt_count`/`t_ref_count` 列存在但全为空且无 VAF 列，故保留全部单碱基 SNP，并在 `notes`/`tp53_note` 明确记录 TP53 低频 VAF 分布无法从本提取物验证（不伪造）；CHIP VAF 分布来自 `cfdna_msk_2019`（`not_in_tumor` 作为 CHIP 富集代理，非 WBC 金标准），15 个基因权重以单碱基 SNP 突变数为分母。
4. 从 `nsclc_tracerx_2017/data_clinical_patient.txt` 的 `CFDNA_INPUT_NG` 列（实际位于患者表而非样本表；100 患者中 96 数值、4 缺失）提取 cfDNA input (ng) 分布并记录分位点、样本数与缺失计数。
5. `mutation_spectrum_6` 键严格为 `C>A,C>T,T>C,T>G,C>G,T>A`，比例和为 1（容差 1e-12）；`mutation_spectrum_12` 保存 12 类比例/计数、`mapping_to_6` 与 normalization 说明，和也为 1。
6. `priors.json` 可按附录 B.1 解析；缺失/异常行计数、无 fallback（未使用规划 A §3.3 内置兜底先验）与无 NaN/Inf 写入 `notes`。
7. 脚本通过 `run_wrapper.sh` 运行并留下完整 run 记录；`AUDIT.md` 与全局 `AUDIT.md` 同步。

## 脚本

| 脚本 | 作用 | 状态 |
|---|---|---|
| `01.extract_priors.py`（385 行） | 读取配置/inventory，流式清洗 5 study，计算全部先验并原子写出 `priors.json` 与 `artifacts.txt` | 已完成（2026-12-17）；run `20261217_140235-01.extract_priors` finished/0，耗时 14 s |
| `02.validate_priors.py`（183 行） | 严格解析 `priors.json`，执行 schema/来源 md5/频谱/k_avail/clonal/chip/input/notes/filter_audit 等 14 项校验并写 `priors_validation.json` | 已完成（2026-12-17）；run `20261217_140252-02.validate_priors` finished/0，耗时 2 s |
| 辅助模块（`01.src/script/lib/priors_*.py`） | 可复用配置/IO/统计/清洗/验证模块：`priors_common.py`、`priors_stats.py`、`priors_tissue.py`、`priors_summary.py`、`priors_clonal.py`、`priors_chip.py`、`priors_chip_genes.py`、`priors_notes.py`、`priors_validation_meta.py`、`priors_validation_distribution.py`、`priors_validation_science.py`（11 个，共 3,222 行） | 已完成（2026-12-17） |

## 当前状态（2026-12-17，T-PRIORS-002 修正后）

**已完成**。经 `run_wrapper.sh` 生产运行两个脚本（系统 Python 3.6.8），run 六件套齐全、`status=finished`、`exit_code=0`，日志在 `01.src/logs/`；T-PRIORS-001 旧 run 保留在 `runs/` 作为历史证据：
- `20261217_140235-01.extract_priors`（14 s）→ `05.results/01.priors/priors.json`（md5 `e3f7bd694df2d0b14adb172853525410`，37,799 字节）。
- `20261217_140252-02.validate_priors`（2 s）→ `05.results/01.priors/priors_validation.json`（md5 `0b8a7e76be9b5dbeba16d5d73672d565`，2,436 字节；14/14 检查通过，`all_passed=true`）。

主要实测先验要点：
- 异常行清洗（T-PRIORS-002）：解析成功但 `t_alt_count < 0` 或 `t_ref_count < 0` 的负计数行归入 `exclusions.negative_counts` 剔除；TRACERx 剔除 11 行（VAF>1 的 11 行不再保留），LUAD/LUSC/cfdna_msk_2019 均为 0；`negative_count_rows_retained=0`、`vaf_gt_1_rows_retained=0`。
- 组织频谱：合并 filtered tissue SNP n = 480,554（TRACERx 非 ctDNA 组织 156,142 = R 155,496 + LN 646；LUAD 177,738；LUSC 146,674）；C>A 比例 0.370618（>0.30），6 通道和 = 1（浮点 1.0，容差 1e-12）；12 通道和 = 1。
- TRACERx 剔除 ctDNA 行 2,734、唯一 ctDNA 样本 120；100 患者 / 323 个 `-R` 区域；TRACERx 排除计数：non_snp 7,940、counts_unparseable 7,004、negative_counts 11、alt<5 9,942、VAF<0.05 25,244。
- `k_avail`：n = 1,153（TRACERx 100、LUAD 566、LUSC 487），median 245.0，IQR 281.0（q25 130.0、q75 411.0），min 0 / max 3143，histogram 合计 = 1,153；by_study median：TRACERx 481.5、LUAD 219.0、LUSC 252.0。
- `clonal_fraction`：四键与 `pipeline.yaml` 对齐（clonal_prob 0.80、clonal_c 0.50、subclonal_range [0.10,0.35]）；实测 64,692 mutation-patient pairs，clonal 35,741 / subclonal 28,951，pooled 0.5525（0.552479），per-patient mean 0.5774 / median 0.6146；top-16 高平均 VAF 位点 pooled 0.7556 / per-patient median 0.8125（top-32 0.7519 / 0.8438；top-50 0.7602 / 0.8500）。默认值未改，待 D007 人类复核。
- `chip_vaf`：主分析子集 `cfdna_msk_2019_cfdna_nsclc_not_in_tumor` n = 368，low-VAF（<0.01）占比 0.8587，median 0.002488，min 0.000458，max 0.1363，log10 VAF mean −2.5148 / sd 0.4652；`distribution=log_uniform` 取自 pipeline，bounds [min,max]；同时输出 4 个子集（n=368/594/1,898/2,427）；`not_in_tumor` 为 CHIP 富集代理（MAF 无 WBC 变异标签）；cfDNA 过滤中 `exclusions.negative_counts=0`。
- `chip_gene_weights`：msk_ch_2020 输入 11,076 行 → 单碱基 SNP 9,240（SNP 携带者 6,409/24,146 = 0.2654；任意变异携带者 7,216/24,146 = 0.2988）；top15 权重分母 9,240，top15_share 0.4964；Top5 = DNMT3A 2330、TET2 495、PPM1D 348、TP53 256、CHEK2 201；TP53 256 SNP / 237 携带者；`t_alt_count`/`t_ref_count` 全空，未做 2% VAF 过滤，无法验证 TP53 低频分布（已写入 notes，不伪造）。
- `cfdna_input_ng`：`CFDNA_INPUT_NG` 位于 TRACERx 患者临床表；n = 96 / 100（4 缺失/空），min 0.21、max 362.0、median 32.75、mean 47.5617、IQR 30.8875，右偏（skewness G1 3.2356）；notes 报告 pipeline 默认投入 30 ng 参照。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取，不写死；数值默认值只从 `pipeline.yaml` 读取（本阶段不改）。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 01.priors <script> [args...]`。
- 日志写 `01.src/logs/YYYYMMDD_HHMMSS-01.priors-<script>.log`；每次执行生成新的 run 目录，不覆盖历史。
- 每个源码文件目标 ≤400 行、硬上限 800 行；`main()` 与函数目标 ≤80 行；公开接口写 docstring；生产校验抛 `PriorsError`，不用裸 `assert`。
- 新增或修改脚本时同步更新本目录 `AUDIT.md` 与 `01.src/script/AUDIT.md`；原始数据只读，派生数据只写 `05.results/`。
