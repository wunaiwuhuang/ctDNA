# 00.rawdata

流程版本：v1（2026-12-16）
详细方法：`00.topInfo/02.activedoc/2026-12-16_workflow_v1.md` §5.1–5.2、§3

## 目的

按人类网络审批（D014，范围仅限本阶段数据下载）获取并登记 5 个 cBioPortal 公开研究数据，定向抽取后续先验提取所需的 MAF、临床表与 meta 小表；保留压缩包并通过 manifest 与 md5 保证可追溯。本阶段只处理原始层，不做清洗派生（派生结果属于 01.priors）。

## 输入

外部公开来源（D009 主集；2026-12-17 经 D014 授权下载，未访问其他站点）：

| # | study_id | 直链 | 实际本地目录 |
|---|---|---|---|
| 1 | `nsclc_tracerx_2017` | https://datahub.assets.cbioportal.org/nsclc_tracerx_2017.tar.gz | `04.RAWDATA/01.nsclc_tracerx_2017/` |
| 2 | `luad_tcga_pan_can_atlas_2018` | https://datahub.assets.cbioportal.org/luad_tcga_pan_can_atlas_2018.tar.gz | `04.RAWDATA/02.luad_tcga_pan_can_atlas_2018/` |
| 3 | `lusc_tcga_pan_can_atlas_2018` | https://datahub.assets.cbioportal.org/lusc_tcga_pan_can_atlas_2018.tar.gz | `04.RAWDATA/03.lusc_tcga_pan_can_atlas_2018/` |
| 4 | `cfdna_msk_2019` | https://datahub.assets.cbioportal.org/cfdna_msk_2019.tar.gz | `04.RAWDATA/04.cfdna_msk_2019/` |
| 5 | `msk_ch_2020` | https://datahub.assets.cbioportal.org/msk_ch_2020.tar.gz | `04.RAWDATA/05.msk_ch_2020/` |

范围说明（D009）：`msk_impact_2017` 为可选补充，不进入核心结果；规划 A §3.3 的内置先验仅作离线兜底与一致性校验。压缩包全部保留，无删除/处置记录。

## 输出

- 原始压缩包与定向抽取表：`04.RAWDATA/<NN>.<study_id>/`；每个 study 保留 `<study_id>.tar.gz`，仅抽取 `data_mutations*.txt`、`data_clinical*.txt`、`meta_*.txt` 小表（未解压 RNA/甲基化/CNA/RPPA/SEG 等大表）。
- 数据索引：`04.RAWDATA/00.manifest/README.md`（实际文件表由 `03.update_manifest.py` 写入 `ACTUAL_MANIFEST` marker 区块，含来源 URL、获取日期、方法、相对路径、md5、字节数、行数）。
- 处置留痕：`04.RAWDATA/00.manifest/DISPOSITIONS.md`（当前无处置记录）。
- 稳定校验结果：`05.results/00.rawdata/rawdata_inventory.json`（含每文件 md5/字节/行数、tar 成员数、临床表头摘要与总计）。
- 运行与日志证据：`05.results/00.rawdata/runs/<ts>-<script>/`（六件套）与 `01.src/logs/<ts>-00.rawdata-<script>.log`。

## 主机

`hku-sbms-spgpu`（单机 CPU，不跨主机）。

## 完成标准

1. 人类已批准网络下载（D014）；5 个 study 均已获取并校验，缺失项显式记录（本次无缺失）。
2. 每个实际文件在 `04.RAWDATA/00.manifest/README.md` 有来源（URL/study ID）、获取日期、方法、本地路径、md5、字节数，表格/临床文件另记行数。
3. 压缩包可被 `tarfile` 读取、目标表头可识别、无空文件；定向抽取，不把 RNA-seq/甲基化等无关大表落入项目。
4. 满足 `ProjectEngineer/02.checklists/02.rawdata_acceptance.md` 的来源、校验、完整性、下游可读与审计要求。
5. 清洗前置要点写入文档，供 01.priors 使用：仅 SNP 且单碱基替换；`t_alt_count >= 5`、`t_ref_count + t_alt_count >= 30`、组织 VAF >= 0.05；TRACERx 血浆 `ctDNA` 行剔除；`msk_ch_2020` 的 TP53 低频单独记录；cfDNA input (ng) 来自 TRACERx 患者临床表 `CFDNA_INPUT_NG` 列（实测见 AUDIT）。
6. `01.src/script/00.rawdata/AUDIT.md` 与 `05.results/00.rawdata/` 记录核对事实；下游 01.priors 能直接读取登记路径。

## 脚本

| 脚本 | 作用 | 最近 run | 状态 |
|---|---|---|---|
| `01.fetch_rawdata.py` | 经 `curl -fL --retry 3 --connect-timeout 30` 下载/复用 5 个归档，校验 tar.gz 可读后移入 `04.RAWDATA`，仅定向抽取 `data_mutations*.txt`/`data_clinical*.txt`/`meta_*.txt`，登记 `$RUN/artifacts.txt` | `20261217_110848-01.fetch_rawdata`（finished/0） | 已完成 |
| `02.validate_rawdata.py` | 校验归档可读、抽取文件非空且表头/tab/关键列可识别，计算 md5/字节/行数并生成 `05.results/00.rawdata/rawdata_inventory.json` | `20261217_111214-02.validate_rawdata`（finished/0） | 已完成 |
| `03.update_manifest.py` | 从 inventory JSON 生成实际文件表，仅更新 `04.RAWDATA/00.manifest/README.md` 的 BEGIN/END marker 区块 | `20261217_111314-03.update_manifest`（finished/0） | 已完成 |

## 当前状态（2026-12-17）

**已完成**（D014 授权下载；环境安装与 01.priors 不在本次范围）：

- 5 个 study 已下载并校验：5 个归档（合计 1,732,914,221 字节，约 1.73 GB）+ 83 个定向抽取文件（合计 519,132,831 字节），逻辑总量 2,252,047,052 字节（约 2.25 GB；本文件系统 `du -sh 04.RAWDATA` 约 1.8G）；合计 687,507 行（文本抽取文件，含表头/注释；归档行数不适用）。
- 抽取文件构成：5 个 `data_mutations*.txt`、12 个 `data_clinical*.txt`、66 个 `meta_*.txt`；所有 study 均含至少 1 个 MAF 与临床表，无空文件；未抽取任何 RNA/甲基化/CNA/RPPA/SEG 大表。
- 3 个脚本均经 `run_wrapper.sh` 生产运行，六件套齐全、`status=finished`、`exit_code=0`；日志在 `01.src/logs/`（`20261217_110848-00.rawdata-01.fetch_rawdata.log`、`20261217_111214-00.rawdata-02.validate_rawdata.log`、`20261217_111314-00.rawdata-03.update_manifest.log`）。
- 压缩包全部保留，`DISPOSITIONS.md` 无处置记录；`99.temp/` 无本次临时残留。01.priors 待后续任务实现；环境仍未安装。

## 约定

- 路径从 `00.topInfo/01.config/paths_hku-sbms-spgpu.yaml` 读取（`dirs.rawdata`/`dirs.results`/`dirs.temp`/`data.rawdata_manifest`），不写死绝对路径。
- 唯一入口：`bash 01.src/script/lib/run_wrapper.sh 00.rawdata <script> [args...]`；不在本目录复制 wrapper。
- 每次执行生成 `05.results/00.rawdata/runs/YYYYMMDD_HHMMSS-<script>/`，含 `meta.txt`、`status`、`exit_code`、`pid`、`manifest.tsv`、`notes.md`，日志写 `01.src/logs/YYYYMMDD_HHMMSS-00.rawdata-<script>.log`（stdout+stderr）。
- 脚本需 $PROJECT_ROOT 与 $RUN 环境（由 wrapper 提供）；临时/部分文件仅写 `99.temp/`，成功后清理。
- 原始数据只增不改；任何删除或替换须在 manifest 与 `DISPOSITIONS.md` 留痕（D009、G-DAT-01、G-DAT-13）；已有可读归档/抽取文件只校验跳过、不覆盖。
- 每个源码文件只解决一个独立问题；目标 400 行以内，硬上限 800 行；`main()` 目标 80 行；公开接口写 docstring；生产校验抛项目异常（G-COD-17..22）。
- 新增或修改脚本时同步更新本目录 `AUDIT.md` 与 `01.src/script/AUDIT.md`。
