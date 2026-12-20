# 01.priors（结果）

对应 `01.src/script/01.priors/`。当前状态（2026-12-17，T-PRIORS-002 修正后）：**已完成**，实际结果与校验产物已生成。

## 稳定产物

| 文件 | 内容 | md5 / 字节 |
|---|---|---|
| `05.results/01.priors/priors.json` | 唯一先验参数文件，schema_version `"1.0"` | md5 `e3f7bd694df2d0b14adb172853525410` / 37,799 字节 |
| `05.results/01.priors/priors_validation.json` | 14 项校验结果，`all_passed=true`、`n_checks=14`、`n_passed=14`、`n_failed=0` | md5 `0b8a7e76be9b5dbeba16d5d73672d565` / 2,436 字节 |

## priors.json schema 概要

- `schema_version`（`"1.0"`）、`generated_at`（ISO-8601 UTC，`2026-12-17T06:02:49Z`）。
- `sources[]`：5 个 study（TRACERx 含 MAF/样本表/患者表 3 文件，其余各 MAF/样本表 2 文件，共 11 个实际读取文件；取自 `rawdata_inventory.json` 的 md5/rows/bytes + 相对路径；`retained=true`）。
- `mutation_spectrum_6`（六键严格 `C>A,C>T,T>C,T>G,C>G,T>A`，和=1）、`mutation_spectrum_6_counts`、`mutation_spectrum_12`（`proportions`/`counts`/`mapping_to_6`/`normalization`，和=1）、`mutation_spectrum_by_study`（TRACERx/LUAD/LUSC 的 `n_kept`/`counts`/`spectrum_6`/`definition`）。
- `k_avail`：`n`、`median`、`iqr`、`histogram`（固定分箱 `0,1-50,51-100,101-250,251-500,501-1000,>1000`，计数和 = n）、`q25`/`q75`/`min`/`max`/`mean`、`histogram_bins`、`quantile_method`（p*(n-1) 线性插值，numpy 默认等价）、`by_study`（同结构）、`definition`。
- `clonal_fraction`：必填 `clonal_prob`、`clonal_c`、`subclonal_range`、`source` 对齐 `pipeline.yaml`；另含 `pipeline_default` 与 `empirical_checks`（n_patients=100、pairs、clonal/subclonal、pooled/per-patient mean/median、`top_k_by_mean_vaf` 的 top-16/32/50、定义与对比说明）。
- `chip_vaf`：`distribution`（`log_uniform`）、`params`（`log_uniform_min`/`log_uniform_max`/`log10_vaf_mean`/`log10_vaf_sd`）、`bounds`、`n_obs`、`low_vaf_share`、`low_vaf_threshold=0.01`、`subset`、`main_subset_key`、`by_subset`（4 子集：n/min/p25/median/p75/max/mean/low_vaf_share/log10_vaf_mean/log10_vaf_sd）、`source_study`、`proxy_definition`、`fit_note`。
- `chip_gene_weights`：`source_study`、`denominator`、`n_snp_mutations`、`n_input_rows`、`n_carriers_snp`、`n_carriers_any_variant`、`n_patients_total`、`carrier_prevalence_snp`、`carrier_prevalence_any_variant`、`mutations_per_carrier_snp`、`top_15`、`weights`、`counts`、`top_15_share`、`remaining_genes_share`、`n_genes_total`、`tp53_snp_mutations`、`tp53_snp_carriers`、`tp53_note`、`vaf_counts_available=false`。
- `cfdna_input_ng`：`source_study`、`source_file`、`source_column`、`unit`、`n`、`n_total`、`n_missing`、`min`/`max`/`range`、`median`/`mean`/`q25`/`q75`/`iqr`、`quantiles`（p05/p10/p25/p50/p75/p90/p95）、`quantile_method`、`right_skewed`、`skewness`、`skewness_method`、`pipeline_default_input_ng`。
- `filter_audit`（清洗规则、排除顺序与 5 study 结构化计数；TRACERx `exclusions.negative_counts=11`，负计数行已剔除；`negative_count_rows_retained=0`、`vaf_gt_1_rows_retained=0`）、`method_notes`、`notes[]`（12 条非空字符串，覆盖清洗计数、ctDNA 剔除 2,734 行/120 样本、负计数异常行剔除、LN 处理、TP53 无 VAF 实测事实、CHIP not_in_tumor 代理与 NSCLC 低 VAF、clonal 0.5525 vs 默认 0.80 与 top-16 0.7556/0.8125、cfDNA input 位于患者表、无 fallback、无 NaN/Inf）。

## 关键数值摘要（实测）

- 组织 filtered SNP n=480,554（TRACERx 156,142 = R 155,496 + LN 646；LUAD 177,738；LUSC 146,674）；`C>A` 比例 0.370618（counts 178,102），`C>T` 0.274870（132,090），`T>C` 0.091039（43,749），`T>G` 0.028238（13,570），`C>G` 0.144498（69,439），`T>A` 0.090737（43,604）；6 通道和=1；12 通道和=1。
- `k_avail`：n=1,153；median 245.0；IQR 281.0（q25 130.0、q75 411.0）；min 0 / max 3143；mean 337.47；histogram：`0`=25、`1-50`=89、`51-100`=101、`101-250`=378、`251-500`=353、`501-1000`=147、`>1000`=60（和=1,153）；by_study：TRACERx 100（median 481.5、IQR 706.25）、LUAD 566（median 219.0）、LUSC 487（median 252.0）。
- `clonal_fraction`：全部 filtered TRACERx pairs=64,692（clonal 35,741 / subclonal 28,951），pooled 0.5525（0.552479），per-patient mean 0.5774 / median 0.6146；top-16 pooled 0.7556 / per-patient median 0.8125；top-32 0.7519 / 0.8438；top-50 0.7602 / 0.8500；默认值 0.80/0.50/[0.10,0.35] 未改，待 D007 人类复核。
- `chip_vaf` 主分析 `cfdna_msk_2019_cfdna_nsclc_not_in_tumor`（与修正前未变）：n=368，low_vaf_share(<0.01)=0.8587，median 0.002488，min 0.000458，max 0.1363，log10 mean −2.5148 / sd 0.4652；by_subset n=368 / 594 / 1,898 / 2,427；cfDNA 过滤 `exclusions.negative_counts=0`；`not_in_tumor` 为代理非 WBC 金标准。
- `chip_gene_weights`（未变）：input 11,076 → SNP 9,240；SNP carriers 6,409（0.2654）/ any carriers 7,216（0.2988）/ patients 24,146；top15：DNMT3A 2330、TET2 495、PPM1D 348、TP53 256、CHEK2 201、ASXL1 160、ATM 152、SF3B1 119、FAT1 114、KMT2D 85、JAK2 83、GRIN2A 63、SRSF2 63、KMT2C 59、NF1 59；top_15_share 0.4964；TP53 256 / 237 携带者；count 列全空，无 2% VAF 过滤，TP53 低频无法验证（不伪造）。
- `cfdna_input_ng`（未变）：n=96/100、missing=4；min 0.21、max 362.0、median 32.75、mean 47.5617、IQR 30.8875；right_skewed=true，skewness G1 3.2356；默认投入 30 ng 参照（pipeline）。

## 生产 run 记录（经 `run_wrapper.sh`；当前有效 T-PRIORS-002）

| run_id | 脚本 | 状态 | 耗时 | 关键产物 | 日志 |
|---|---|---|---:|---|---|
| `20261217_140235-01.extract_priors` | `01.extract_priors.py` | finished / 0 | 14 s | `priors.json`（37,799 B，md5 `e3f7bd694df2d0b14adb172853525410`） | `01.src/logs/20261217_140235-01.priors-01.extract_priors.log` |
| `20261217_140252-02.validate_priors` | `02.validate_priors.py` | finished / 0 | 2 s | `priors_validation.json`（2,436 B，md5 `0b8a7e76be9b5dbeba16d5d73672d565`；14/14 passed，`all_passed=true`） | `01.src/logs/20261217_140252-01.priors-02.validate_priors.log` |

两个新 run 目录位于 `05.results/01.priors/runs/`，六件套（`meta.txt`/`status`/`exit_code`/`pid`/`manifest.tsv`/`notes.md`）+ `artifacts.txt` 齐全；`meta.txt` 记录三份配置 md5（paths `4594b9f9b03b00a017d561d5a97e8623`、pipeline `ad8c7548bf7c67a999515586fffd9cd8`、workflow `00bca8f0fa9d813656d721fe7033c554`）与 seed `202604`。T-PRIORS-001 历史 run 保留在 `runs/`（旧 run 不删不覆盖，不再作为当前稳定产物依据）。

## 注意

- 派生数据只写本目录，不回写 `04.RAWDATA/`；本阶段未改动原始数据、manifest、inventory 与 00.rawdata runs。
- 唯一先验数值来源为本目录 `priors.json` 与 `00.topInfo/01.config/pipeline.yaml`；下游 02.simulator 等不得私改默认值。
- 已知局限（msk_ch_2020 无 VAF 列、cfdna_msk_2019 无 WBC 变异标签/not_in_tumor 代理、clonal 默认 0.80 与实测差异、TRACERx 负计数异常行剔除）详见 `01.src/script/01.priors/AUDIT.md` 与 `priors.json` 的 `notes`。
