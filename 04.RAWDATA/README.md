# 04.RAWDATA

原始数据层，只增不改（G-DAT-01）。每个实际数据集必须登记来源、日期、方法、本地路径、md5、字节数与行数/记录数；派生清洗结果写 `05.results/`，不回写本目录（G-DAT-05）。

## 当前状态（2026-12-17）

**已完成下载、校验与登记（D014 授权；5 个 cBioPortal study）。** 实际文件共 88 个（5 个 `.tar.gz` 归档 + 83 个定向抽取的 MAF/临床/meta `*.txt` 小表），逻辑总量 2,252,047,052 字节（约 2.25 GB；其中归档 1,732,914,221 字节、抽取表 519,132,831 字节；本文件系统 `du -sh 04.RAWDATA` 约 1.8G）。**全部压缩包按 D009 保留，无删除/处置记录。** 未抽取任何 RNA/甲基化/CNA/RPPA/SEG 等无关大表。

- `00.manifest/README.md`：数据索引；实际文件表由 `00.rawdata` 的生产 run 写入 `ACTUAL_MANIFEST` marker 区块（来源 URL、获取日期、方法、相对路径、md5、字节、行数）。
- `00.manifest/DISPOSITIONS.md`：删除/处置留痕表（当前无处置记录）。
- `05.results/00.rawdata/rawdata_inventory.json`：机器可读校验结果（逐文件 md5/字节/行数、tar 成员数、临床表头摘要、总计）。

## 实际数据集目录

| # | study_id | 实际本地目录 | 实际内容概述 | 逻辑字节 | 用途 |
|---|---|---|---|---:|---|
| 1 | `nsclc_tracerx_2017` | `04.RAWDATA/01.nsclc_tracerx_2017/` | 归档 + 8 抽取文件（MAF 1、临床 2、meta 5） | 103,866,567 | TRACERx 早期 NSCLC 克隆结构、肺癌替换谱、cfDNA input |
| 2 | `luad_tcga_pan_can_atlas_2018` | `04.RAWDATA/02.luad_tcga_pan_can_atlas_2018/` | 归档 + 30 抽取文件（MAF 1、临床 3、meta 26） | 1,166,624,862 | TCGA 肺腺癌突变谱与驱动基因携带率 |
| 3 | `lusc_tcga_pan_can_atlas_2018` | `04.RAWDATA/03.lusc_tcga_pan_can_atlas_2018/` | 归档 + 30 抽取文件（MAF 1、临床 3、meta 26） | 968,439,578 | TCGA 肺鳞癌突变谱与候选位点池 |
| 4 | `cfdna_msk_2019` | `04.RAWDATA/04.cfdna_msk_2019/` | 归档 + 8 抽取文件（MAF 1、临床 2、meta 5） | 1,308,446 | 血浆 cfDNA–WBC 配对 CHIP VAF 分布 |
| 5 | `msk_ch_2020` | `04.RAWDATA/05.msk_ch_2020/` | 归档 + 7 抽取文件（MAF 1、临床 2、meta 4） | 11,807,599 | 肿瘤患者 CHIP 患病率、克隆数、基因权重与 VAF 谱 |

`msk_impact_2017` 为可选补充，不进入核心结果（D009）。规划 A §3.3 的内置先验仅作离线兜底与一致性校验，不得替代本目录登记的实际数据来源说明。

## 规则

1. 原始数据只增不改；修正以新版本目录/文件名 + manifest 记录，不覆盖旧文件。
2. 下载/抽取须经人类网络审批（本次 D014 仅限 `00.rawdata` 下载）；下载后逐文件登记 md5、字节数、行数/记录数与获取日期。
3. 压缩包默认保留（D009）；确需删除时须先在 `00.manifest/README.md` 与 `00.manifest/DISPOSITIONS.md` 记录 md5、原因、审批人与日期，禁止无记录删除（G-DAT-13）。
4. 定向抽取 MAF/临床表/meta 小表，不把 RNA-seq、甲基化等无关大表放入项目；控制项目占用（目标 <3.5 GB、硬限 50 GB，D012）。
5. 派生清洗文件、分析结果、run 记录一律写 `05.results/`。
