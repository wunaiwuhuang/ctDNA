# 00.rawdata · AUDIT

- 流程版本：v1（2026-12-16）
- 状态：**已完成**（D014 数据下载授权；5 个 study 已下载、校验并登记）
- 最近审计：2026-12-17

## 脚本

| 脚本 | 用途 | 行数 | 最近 run | 状态 |
|---|---|---|---:|---|---|
| `01.fetch_rawdata.py` | 下载/复用 5 个 study 压缩包，校验 tar.gz 可读，安全定向抽取 `data_mutations*.txt`/`data_clinical*.txt`/`meta_*.txt`，登记 `$RUN/artifacts.txt` | 381 | `20261217_110848-01.fetch_rawdata` | finished / exit 0 |
| `02.validate_rawdata.py` | 校验归档可读、抽取文件非空且表头/分隔符/关键列可识别，生成 md5/字节/行数与表头摘要 inventory JSON | 396 | `20261217_111214-02.validate_rawdata` | finished / exit 0 |
| `03.update_manifest.py` | 仅按 BEGIN/END marker 切分更新 `04.RAWDATA/00.manifest/README.md` 实际文件登记表 | 280 | `20261217_111314-03.update_manifest` | finished / exit 0 |

三个脚本均以系统 Python 3.6.8 经 `bash 01.src/script/lib/run_wrapper.sh 00.rawdata <script>` 运行；每个 run 目录含 `meta.txt`、`status`、`exit_code`、`pid`、`manifest.tsv`、`notes.md` 六件套，`status=finished`、`exit_code=0`；日志在 `01.src/logs/`：

| run_id | 时长 | 日志 | 产物 manifest 关键项 |
|---|---:|---|---|
| `20261217_110848-01.fetch_rawdata` | 181 s | `01.src/logs/20261217_110848-00.rawdata-01.fetch_rawdata.log` | 88 行产物（5 归档 + 83 抽取文件） |
| `20261217_111214-02.validate_rawdata` | 38 s | `01.src/logs/20261217_111214-00.rawdata-02.validate_rawdata.log` | `rawdata_inventory.json` md5 `18f1716ab8ce952e67beb28251e48f5d`，52,803 字节 |
| `20261217_111314-03.update_manifest` | 0 s | `01.src/logs/20261217_111314-00.rawdata-03.update_manifest.log` | `04.RAWDATA/00.manifest/README.md` md5 `9530557bbb8c56056a078a99aec0874e`，32,884 字节 |

wrapper `meta.txt` 三次均记录同一配置快照：`paths_md5=4594b9f9b03b00a017d561d5a97e8623`、`pipeline_md5=ad8c7548bf7c67a999515586fffd9cd8`、`workflow_md5=00bca8f0fa9d813656d721fe7033c554`、`seed=202604`；无 `RUN_INPUTS` 输入捕获。

## 输入/输出核对

| 项 | 期望 | 实际 | 结论 |
|---|---|---|---|
| 输入归档数 | 5 个 cBioPortal study `.tar.gz` | 5 个（均来自 D009 直链，2026-12-17 下载） | 通过 |
| 输出 study 目录 | 5 个（`01.nsclc_tracerx_2017` … `05.msk_ch_2020`） | 5 个 | 通过 |
| 归档总量 | 保留全部压缩包 | 5 个，1,732,914,221 字节（约 1.73 GB） | 通过（保留） |
| 定向抽取文件 | 至少每 study 1 MAF + 1 临床表；仅小表 | 83 个：5 `data_mutations*.txt` + 12 `data_clinical*.txt` + 66 `meta_*.txt`；519,132,831 字节 | 通过 |
| 总逻辑字节 / 行数 | 逐文件记录并与 wrapper 一致 | 88 个文件合计 2,252,047,052 字节；文本 83 个文件合计 687,507 行（含表头/注释；归档行数 null） | 通过 |
| 空文件/缺失/损坏 | 0 | 0 个空文件、0 个缺失文件；5 个 tar.gz 经 `tarfile.open(..., 'r:gz')` 读取成员成功 | 通过 |
| md5 登记与一致性 | 每个实际文件有 md5 且与文件一致 | 88 个文件全部登记；复核 inventory md5/字节与磁盘文件全部一致（0 不一致） | 通过 |
| 大表隔离 | 不抽取 `data_mrna*`/`data_cna*`/`data_methylation*`/`data_rppa*`/`data_seg*`/`data_log2*`/`data_fusion*`/`data_gene_panel*` 等 | 未抽取任何上述大表；仅小表落入 `04.RAWDATA/` | 通过 |
| 处置留痕 | 压缩包全部保留，无处置记录 | `DISPOSITIONS.md` 无处置记录 | 通过 |

### 各 study 实际文件与归档清单

| # | study_id | 归档字节 | 归档 md5 | tar 成员数 | 抽取文件（mut/clin/meta） | 抽取字节 | 文本行数 | 临床表头摘要（header line / 列数） |
|---|---|---:|---|---:|---|---:|---:|---|
| 1 | `nsclc_tracerx_2017` | 21,700,758 | `c4006c662ece2e125b2f05babcac8345` | 14 | 8（1/2/5） | 82,165,809 | 209,599 | patient line 5 / 20 列（含 `CFDNA_INPUT_NG`）；sample line 5 / 15 列 |
| 2 | `luad_tcga_pan_can_atlas_2018` | 934,197,404 | `b2f4812aa1c4d686eb9fe091b1b53fe6` | 70 | 30（1/3/26） | 232,427,458 | 227,491 | patient line 5 / 38 列；sample line 5 / 19 列；hypoxia line 6 / 4 列 |
| 3 | `lusc_tcga_pan_can_atlas_2018` | 775,666,042 | `d132c813db1f68310e762406849c06f7` | 70 | 30（1/3/26） | 192,773,536 | 186,720 | patient line 5 / 38 列；sample line 5 / 19 列；hypoxia line 6 / 4 列 |
| 4 | `cfdna_msk_2019` | 224,550 | `2a43277d242f2bd49029328d1dc755c6` | 15 | 8（1/2/5） | 1,083,896 | 4,295 | patient line 5 / 5 列；sample line 5 / 15 列（含 `CTDNA_FRACTION`、`SAMPLE_CLASS`、`SAMPLE_TYPE`） |
| 5 | `msk_ch_2020` | 1,125,467 | `f8d8779b2bb21b02db92c4f70b6ce004` | 12 | 7（1/2/4） | 10,682,132 | 59,402 | patient line 5 / 45 列；sample line 5 / 6 列 |

- 每个 study 的 MAF 均检出 `Hugo_Symbol`、`Variant_Type`、`Start_Position`/`Tumor_Sample_Barcode`、`t_alt_count`、`t_ref_count` 等关键列；`msk_ch_2020/data_mutations.txt` 前 2 行为 `#` 注释，表头在第 3 行（47 列），解析时须跳过注释行。
- 完整逐文件 md5/字节/行数、临床表头预览、来源 URL、下载日期（2026-12-17）记录在 `05.results/00.rawdata/rawdata_inventory.json` 与 `04.RAWDATA/00.manifest/README.md` 的 `ACTUAL_MANIFEST` marker 区块；两者由 02/03 生产 run 生成。
- 实际抽取文件清单（按 study）以 `04.RAWDATA/00.manifest/README.md` 与 inventory 为准：每个 study 均含 `data_mutations.txt` 与对应 `data_clinical_patient.txt`/`data_clinical_sample.txt`（TCGA 另含 `data_clinical_supp_hypoxia.txt`），以及归档内所有 `meta_*.txt` 小表。

## 已知问题

1. **存储超出 workflow 原估算**：5 个归档合计 1,732,914,221 字节（约 1.73 GB，主要为 `luad` 934 MB 与 `lusc` 776 MB），远超 workflow §5.3 原估算 0.15–0.45 GB；加上 83 个抽取文件 519,132,831 字节，原始层逻辑总量 2,252,047,052 字节（约 2.25 GB；当前文件系统 `du -sh 04.RAWDATA` 约 1.8G、整个项目约 1.9G）。按 D009 保留全部压缩包，未删除；项目当前仍低于 3.5 GB 目标，但后续环境与产物需持续做存储 Gate。
2. **cfDNA input 列核对**：`nsclc_tracerx_2017` 的 cfDNA input (ng) 实际列名为 `CFDNA_INPUT_NG`，位于 `data_clinical_patient.txt`（非 sample 表）；100 个患者数据行中 96 个为数值、4 个为 NA；数值最小 0.21、中位 32.75、最大 362.0 ng。01.priors 需从患者表解析并记录 4 个缺失与分布分位点。
3. **meta 小表范围**：按约定模式抽取了所有 `meta_*.txt`（共 66 个，每文件仅百余字节到几百字节），其中 TCGA 归档包含指向未抽取大表（RNA/methylation/CNA/RPPA/SEG 等）的 meta 说明文件；这些仅是小型元数据，未抽取任何对应大表，下游勿据 meta 误认为大表已存在。
4. **原始层未清洗**：TRACERx 临床/MAF 中的 `ctDNA` 血浆行原样保留在 `04.RAWDATA/`；`msk_ch_2020` 的 TP53 低频读数亦未过滤。清洗与剔除必须在 01.priors 完成并计数留痕。
5. **文件系统占用口径**：逻辑字节数（inventory 合计）与 `du -sh` 显示占用不同（约 2.25 GB vs 1.8G），文档同时记录两者；审计以逐文件 md5/字节为准。

## 修复记录

- 无（未发生失败重跑；未覆盖或修改任何已有原始文件；无需修复）。

## 下游注意

- 仅当实际文件已下载、md5/行数登记且 rawdata 验收通过后，01.priors 才能开始；当前本阶段已完成，01.priors 尚未实现。
- 01.priors 从 paths 配置解析 `04.RAWDATA/` 与 `05.results/00.rawdata/rawdata_inventory.json`，只读原始文件，不得回写 `04.RAWDATA/`。
- `nsclc_tracerx_2017` 临床/MAF 中的 ctDNA 血浆行必须在 01.priors 清洗时剔除并计数；`ng` 分布使用 `data_clinical_patient.txt` 的 `CFDNA_INPUT_NG`（4 个 NA 显式记录）。
- `msk_ch_2020` 的 TP53 低频读数不得简单套用 2% 过滤，应单独记录；其 MAF 表头位于第 3 行（前 2 行 `#` 注释）。
- `cfdna_msk_2019` 样本表含 `CTDNA_FRACTION`、`SAMPLE_CLASS`、`SAMPLE_TYPE`，可用于匹配 cfDNA/白细胞样本；下游清洗规则（`Variant_Type == "SNP"`、单碱基、`t_alt_count >= 5`、`t_ref_count + t_alt_count >= 30`、组织 VAF >= 0.05）见 workflow §5.2。
- 压缩包默认保留（D009）；不得无记录删除或移出项目根；后续若确需删除须按 D009 在 manifest 与 `DISPOSITIONS.md` 留痕。
