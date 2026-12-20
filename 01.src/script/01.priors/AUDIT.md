# 01.priors · AUDIT

- 流程版本：v1（2026-12-16）
- 状态：已完成（2026-12-17，T-PRIORS-001 初版；T-PRIORS-002 负计数异常行清洗修正并重跑）
- 最近审计：2026-12-17

## 脚本

| 脚本 | 用途 | 行数 | 最近 run | 状态 |
|---|---|---:|---|---|
| `01.extract_priors.py` | 读取配置/inventory，流式清洗 5 study（含负计数异常行排除），提取全部先验并原子写入 `priors.json`；写 `$RUN/artifacts.txt` | 385 | `20261217_140235-01.extract_priors`（14 s，finished/0） | 已完成 |
| `02.validate_priors.py` | 严格解析 `priors.json`，执行 14 项 schema/来源/科学一致性校验并写 `priors_validation.json` | 183 | `20261217_140252-02.validate_priors`（2 s，finished/0） | 已完成 |
| `lib/priors_*.py`（11 个辅助模块） | `priors_common.py` 384、`priors_stats.py` 149、`priors_tissue.py` 328、`priors_summary.py` 255、`priors_clonal.py` 207、`priors_chip.py` 307、`priors_chip_genes.py` 275、`priors_notes.py` 328、`priors_validation_meta.py` 319、`priors_validation_distribution.py` 305、`priors_validation_science.py` 365 | 3,222 | 随上述两个 run | 已完成 |

- 所有源码文件 ≤400 行；所有函数与 `main()` ≤80 行；公开函数/类含 docstring；生产校验使用自定义 `PriorsError`，无裸 `assert`、无分号拼接、无 `/data/users/` 或 `/storage3/` 硬编码路径；路径经 `$PROJECT_ROOT` 与 `paths_hku-sbms-spgpu.yaml` 解析；默认值只读自 `pipeline.yaml`。
- 历史 run：T-PRIORS-001 的 `20261217_135309-01.extract_priors` 与 `20261217_135331-02.validate_priors` 保留在 `05.results/01.priors/runs/` 不删除、不覆盖；当前文档与稳定产物对应 T-PRIORS-002 新 run。

## 输入/输出核对

| 项 | 期望 | 实际 | 结论 |
|---|---|---|---|
| 输入文件数 | 5 个 study 的登记 MAF/临床表 | `sources[]` 5 study 共 11 个实际读取文件：TRACERx MAF+样本表+患者表 3 个；LUAD/LUSC/cfdna_msk_2019/msk_ch_2020 各 MAF+样本表 2 个；md5/rows/bytes 取自 `rawdata_inventory.json`，校验脚本以分块 md5 核对磁盘文件 11/11 一致 | 通过 |
| 主产物 | `05.results/01.priors/priors.json` | 已生成：37,799 字节，md5 `e3f7bd694df2d0b14adb172853525410`；JSON 可解析、递归无 NaN/Inf、`allow_nan=False` 写出 | 通过 |
| 校验产物 | `05.results/01.priors/priors_validation.json` | 已生成：2,436 字节，md5 `0b8a7e76be9b5dbeba16d5d73672d565`；14/14 checks 通过，`all_passed=true`；`priors_md5`/`priors_bytes` 与主产物一致 | 通过 |
| schema | 附录 B.1 必填字段齐全 | 顶层含 `schema_version`、`generated_at`、`sources`、`mutation_spectrum_6`、`mutation_spectrum_6_counts`、`mutation_spectrum_12`、`mutation_spectrum_by_study`、`k_avail`、`clonal_fraction`、`chip_vaf`、`chip_gene_weights`、`cfdna_input_ng`、`filter_audit`、`method_notes`、`notes` | 通过 |
| 频谱和 | 6 通道和 = 1（容差 1e-12）；12 通道若存在也为 1 | 6 通道和 = `1.0`；12 通道和 = `1.0`；C>A = 0.370618；总 n = 480,554 | 通过 |
| TRACERx ctDNA 排除 | 剔除全部含 ctDNA 行并计数 | 剔除 2,734 行 / 120 个唯一 ctDNA 样本；保留组织谱 R 行 155,496 + LN 行 646；`k_avail` 与 clonal 仅用 323 个 `-R` 区域 | 通过 |
| 异常行清洗 | 负计数行剔除并记录 | TRACERx `exclusions.negative_counts=11`（解析成功但 `t_ref_count < 0` 的 11 行，含 VAF>1 行）全部剔除，不再进入频谱/k_avail/clonal；LUAD/LUSC/cfdna_msk_2019 的 `negative_counts=0`；`negative_count_rows_retained=0`、`vaf_gt_1_rows_retained=0`；msk_ch_2020 `t_alt_count`/`t_ref_count` 全空（11,076 行实测 0 非空）与 CFDNA_INPUT_NG 4 缺失均记入 notes；无 fallback | 通过 |
| 校验检查 | 全部检查通过才 exit 0 | `02.validate_priors.py` exit 0；14 项 checks 全部 passed；`filter_audit` 对账含 `negative_counts` 键及 retained=0/vaf_gt_1=0 校验；失败路径会写 `all_passed=false` 并非零退出（未触发） | 通过 |
| run 记录 | 六件套齐全、finished/0、日志落盘 | 新 run 均含 `meta.txt`/`status`/`exit_code`/`pid`/`manifest.tsv`/`notes.md` + `artifacts.txt`；状态 finished、exit_code 0；日志 `01.src/logs/20261217_140235-01.priors-01.extract_priors.log`、`20261217_140252-01.priors-02.validate_priors.log` | 通过 |
| 原始数据只读 | `04.RAWDATA/` 与 inventory/manifest 不变 | `05.results/00.rawdata/rawdata_inventory.json` md5 仍为 `18f1716ab8ce952e67beb28251e48f5d`；`04.RAWDATA/00.manifest/README.md` md5 仍为 `9530557bbb8c56056a078a99aec0874e`；校验脚本对 11 个源文件磁盘 md5 核对一致 | 通过 |
| 临时清理 | `99.temp/` 仅剩 README、无 `__pycache__`/`.part` | 原子写临时文件经 `99.temp/` 后已清理；当前 `99.temp/` 仅 `README.md`；无 `__pycache__`/`.pyc`/`.part` | 通过 |

## 关键实测值

- 组织过滤计数（数据行）：TRACERx raw 209,017 → 排除 ctDNA 2,734 → kept 156,142（排除：non_snp 7,940、counts_unparseable 7,004、negative_counts 11、alt<5 9,942、VAF<0.05 25,244；primary R 155,496 + LN 646）；LUAD raw 225,653 → kept 177,738（非 PASS 保留 19,525；negative_counts 0）；LUSC raw 185,067 → kept 146,674（非 PASS 保留 5,497；negative_counts 0）；`FILTER` 未用于排除。cfdna_msk_2019 raw 3,890 → kept 3,123（cfDNA 2,427 + paired tumor 696；exclusions non_snp 507、negative_counts 0、alt<5 260）；msk_ch_2020 raw 11,076 → kept SNP 9,240（non_snp 1,836）。
- 频谱 counts：`C>A` 178,102；`C>T` 132,090；`T>C` 43,749；`T>G` 13,570；`C>G` 69,439；`T>A` 43,604；合计 480,554。
- `k_avail`：n=1,153；median 245.0；IQR 281.0（q25 130.0、q75 411.0）；min 0 / max 3143；mean 337.47；histogram 25/89/101/378/353/147/60，sum=1,153；by_study：TRACERx n=100 median 481.5 / IQR 706.25、LUAD n=566 median 219.0、LUSC n=487 median 252.0。
- `clonal_fraction`：pipeline default 未改（clonal_prob 0.80、clonal_c 0.50、subclonal_range [0.10,0.35]）；TRACERx 100 患者 / 323 区域，pairs 64,692（clonal 35,741 / subclonal 28,951），pooled 0.5525（0.552479），per-patient mean 0.5774 / median 0.6146；top-16 pooled 0.7556 / median 0.8125；top-32 pooled 0.7519 / median 0.8438；top-50 pooled 0.7602 / median 0.8500。
- `chip_vaf`（与 T-PRIORS-001 相比未变）：主分析子集 `cfdna_msk_2019_cfdna_nsclc_not_in_tumor` n=368、low_vaf_share(<0.01)=0.8587、median 0.002488、min 0.000458、max 0.1363、log10 mean −2.5148 / sd 0.4652；by_subset n：nsclc_not_in_tumor 368、nsclc_all 594、all_cancers_not_in_tumor 1,898、all_cancers_all 2,427（all_cancers_not_in_tumor min 0.000401 / max 0.2162）；4 个子集 VAF 均正值。
- `chip_gene_weights`（未变）：msk_ch_2020 raw 11,076（SNP 9,240、DEL 1,305、INS 507、DNP 24）→ kept SNP 9,240；SNP 携带者 6,409 / 任一变异携带者 7,216 / 总患者 24,146（prevalence 0.2654 / 0.2988）；mutations_per_carrier_snp mean 1.4417 / median 1；top15 依次 DNMT3A 2330、TET2 495、PPM1D 348、TP53 256、CHEK2 201、ASXL1 160、ATM 152、SF3B1 119、FAT1 114、KMT2D 85、JAK2 83、GRIN2A 63、SRSF2 63、KMT2C 59、NF1 59；top_15_share 0.4964；TP53 256 SNP / 237 携带者。
- `cfdna_input_ng`（未变）：n=96 / 100、missing=4；min 0.21、max 362.0、median 32.75、mean 47.5617、q25 20.35、q75 51.2375、IQR 30.8875、skewness G1 3.2356、right_skewed=true。

## 已知问题

- `msk_ch_2020` 的 cBioPortal 提取物无 count/VAF 列：实测 `t_alt_count`/`t_ref_count` 在 11,076 行全部为空；无法计算 VAF、无法验证 TP53 低频（<2%）分布，也未套用 2% 过滤；仅用于基因权重与携带率。若需真实 CHIP VAF/TP53 低频分布，需补充含 VAF 的源数据（需人类审批），不得伪造。
- `cfdna_msk_2019` MAF 无 WBC 变异标签（`Matched_Norm_Sample_Barcode` 仅指向 `_wbc`）；`not_in_tumor` 为同患者配对肿瘤缺失的代理，非 WBC 金标准，可能混入肿瘤未检出变异或非 CHIP 克隆性变异。
- 主分析子集实际 min/max 为 0.000458/0.1363（NSCLC not_in_tumor）；0.000401/0.2162 对应 all-cancers not_in_tumor 子集；notes 与 by_subset 均按实际实测记录，未采用预期估算值。
- 全过滤 TRACERx 变异的 pooled clonal share（0.5525）低于 `pipeline.yaml` 默认 `clonal_prob=0.80`；top-16 高平均 VAF 位点 pooled 0.7556 / per-patient median 0.8125 与定制 Panel 选点近似相容。默认值未改，待人类 D007 复核决定是否调整参数或记录理由。
- TRACERx 源数据存在 11 行负 `t_ref_count`（VAF>1）的记录，已在通用 `classify_snp_row` 中作为异常行以 `exclusions.negative_counts` 剔除，不再保留进入任何先验统计；`negative_count_rows_retained=0`、`vaf_gt_1_rows_retained=0`。该清洗修正不改动 workflow 文本，按异常行清洗口径记录于 notes/AUDIT/PROGRESS。
- 压缩包按 D009 保留（原始层逻辑约 2.25 GB，高于原估算但项目占用仍低于 3.5 GB 目标）；`ctdna_mrd_bench` 环境仍未安装（D010 待审批），本阶段以系统 Python 3.6.8 + PyYAML 生产运行。

## 修复记录

- T-PRIORS-001 初版（已保留历史 run）：完成先验提取与校验；发现 TRACERx 11 行负 `t_ref_count`（VAF>1）按 workflow §5.2 字面阈值被保留，仅记入 audit/notes。
- T-PRIORS-002（本轮）：在 `priors_common.classify_snp_row` 中新增排除类别 `negative_counts`（`EXCLUSION_KEYS` 位于 `counts_unparseable` 之后），解析成功但 `t_alt_count < 0` 或 `t_ref_count < 0` 的异常行一律剔除；同步 cfdna 审计 exclusions 键、`filter_audit` 清洗规则、notes 文本与校验 `filter_audit` 对账（含 `negative_counts` 键、retained=0/vaf_gt_1=0 校验）；重新经 wrapper 生产运行提取与校验（新 run `20261217_140235-01.extract_priors` 14 s、`20261217_140252-02.validate_priors` 2 s，均 finished/0），旧 run 不删；同步更新全部受影响文档与数字。生产运行无失败重跑、无覆盖原始文件或历史 run。

## 下游注意

- `priors.json` 是唯一先验数值来源，下游 02.simulator 等只读该文件与 `pipeline.yaml`，不得另立默认值；`clonal_fraction` 的 `clonal_prob`/`clonal_c`/`subclonal_range` 当前与 `pipeline.yaml` 一致（0.80/0.50/[0.10,0.35]），D007 复核前保持不变。
- `chip_vaf.params` 的 log-uniform bounds 来自 `cfdna_msk_2019` NSCLC not_in_tumor 主分析子集（n=368）；`fit_note` 同时给出 log10 矩估计（log-normal 敏感性参考），下游如切换分布或子集需显式记录并保持可追溯。
- `chip_gene_weights.weights` 分母为 9,240 个单碱基 SNP，top15 权重和 0.4964（非 1），其余基因占 0.5036；下游按相对权重生成 Panel 时注意归一化或使用 counts。
- `cfdna_input_ng` 4 个缺失值未填补；默认投入 30 ng 来自 `pipeline.yaml`，当前只作为 notes 参照，不在本阶段改默认值。
- 清洗口径补充：负计数异常行现已从不进入先验统计；下游读取 `filter_audit.studies.*.exclusions.negative_counts` 可追溯（TRACERx=11，其余=0）。任何参数或清洗口径变化须按 workflow §8 升版并同步更新 pipeline/DECISIONS；不得静默改写 `priors.json` 或修改 `04.RAWDATA/`。
