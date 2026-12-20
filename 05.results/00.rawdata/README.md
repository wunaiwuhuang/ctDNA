# 00.rawdata（结果）

对应 `01.src/script/00.rawdata/`。原始数据本体在 `04.RAWDATA/`，本目录保存校验结果与运行证据。

## 当前状态（2026-12-17）

**已完成**（T-RAW-001，D014 授权下载）。本目录包含稳定校验产物 `rawdata_inventory.json` 与 3 个生产 run 记录（均经 `run_wrapper.sh`，六件套齐全、`status=finished`、`exit_code=0`，日志在 `01.src/logs/`）。

| run_id | 脚本 | 状态 | 关键产物 |
|---|---|---|---|
| `20261217_110848-01.fetch_rawdata` | `01.fetch_rawdata.py` | finished / 0 | 5 个归档 + 83 个抽取文件（`artifacts.txt` 88 行，wrapper `manifest.tsv` 88 行） |
| `20261217_111214-02.validate_rawdata` | `02.validate_rawdata.py` | finished / 0 | `05.results/00.rawdata/rawdata_inventory.json`（md5 `18f1716ab8ce952e67beb28251e48f5d`，52,803 字节） |
| `20261217_111314-03.update_manifest` | `03.update_manifest.py` | finished / 0 | 更新 `04.RAWDATA/00.manifest/README.md` marker 区块（md5 `9530557bbb8c56056a078a99aec0874e`，32,884 字节） |

## rawdata_inventory.json

- 由 `02.validate_rawdata.py` 从实际磁盘文件计算生成，schema_version=1，`validation_date=2026-12-17`；记录每个 study 的 URL、下载日期（归档 mtime 日期 2026-12-17）、本地目录、归档信息（md5/字节/tar 可读/成员数/方法/状态）与逐文件信息（basename、相对路径、类别、md5、字节、行数、方法、状态、表头 line/列数/preview/key_columns）。
- 汇总（与 `04.RAWDATA/00.manifest/README.md` 实际表一致）：studies=5；archives=5；extracted_files=83（`data_mutations*.txt` 5、`data_clinical*.txt` 12、`meta_*.txt` 66）；archive_bytes=1,732,914,221；extracted_bytes=519,132,831；total_bytes=2,252,047,052；total_rows=687,507（文本文件，含表头/注释，按 `\n` 计数与 wrapper rows 口径一致）；空文件/缺失=0。
- 逐 study 抽取文件数：`nsclc_tracerx_2017` 8、`luad_tcga_pan_can_atlas_2018` 30、`lusc_tcga_pan_can_atlas_2018` 30、`cfdna_msk_2019` 8、`msk_ch_2020` 7。归档 md5 见 inventory 与 manifest（如 `luad` `b2f4812aa1c4d686eb9fe091b1b53fe6`、`lusc` `d132c813db1f68310e762406849c06f7`）。
- 关键核对：`nsclc_tracerx_2017` 的 `CFDNA_INPUT_NG` 在 `data_clinical_patient.txt`（100 患者行中 96 数值、4 NA）；`msk_ch_2020/data_mutations.txt` 表头位于第 3 行（前 2 行 `#` 注释）。原始数据未清洗，派生先验留待 `01.priors`。

## 注意

- 本目录不存放原始数据；不得在 `05.results/00.rawdata/` 回写或修改 `04.RAWDATA/` 原始文件。
- 重跑 `00.rawdata` 脚本时，已有可读归档/抽取文件只校验复用、不覆盖；新增 run 不覆盖历史 run。
- 当前原始层逻辑总量约 2.25 GB（压缩包约 1.73 GB 全部保留，D009）；`99.temp/` 无本次临时残留。01.priors 尚未实现、环境未安装。
