# GitHub 仓库说明（ctDNA_Toolbench 核心文件）

本仓库（`https://github.com/wunaiwuhuang/ctDNA.git`）包含 `ctdna_toolbench` 项目的核心源码、配置、文档、报告初稿、稳定结果与验证/核验记录，便于他人在遵守原项目规范的前提下复现。仓库根目录对应原项目中的 `instruction/` 目录，内容自项目根复制而来（除下列明确排除项外保持原样）。

## 未包含的内容（为控制仓库体积）

- `02.envs/`：实际安装的 conda 环境（约 671 MB），未上传。
- `04.RAWDATA/01.*` 至 `04.RAWDATA/05.*`：5 个 cBioPortal study 的实际原始数据文件（压缩包、MAF、临床表等，约 1.8 GB），未上传；仅保留 `04.RAWDATA/README.md`、`04.RAWDATA/00.manifest/README.md` 与 `04.RAWDATA/00.manifest/DISPOSITIONS.md`。
- `99.temp/` 中除 `README.md` 外的临时文件、`__pycache__/`、`*.pyc`、`*.part`、`*.tar.gz` 等（见 `.gitignore`）。

除上述排除项外，仓库内单个文件均小于 20 MB；未使用 Git LFS。

## 复现前准备

1. **环境**：按 `01.src/envlists/README.md`，使用 `01.src/envlists/environment_ctdna_mrd_bench.yml`（配方）与 `01.src/envlists/ctdna_mrd_bench.lock.yml`（精确 lock）创建 `02.envs/ctdna_mrd_bench` 环境。
2. **原始数据**：按 `04.RAWDATA/README.md`、`04.RAWDATA/00.manifest/README.md` 以及 `01.src/script/00.rawdata/` 的下载/校验/登记脚本，从 cBioPortal 获取 5 个公开 study（`nsclc_tracerx_2017`、`luad_tcga_pan_can_atlas_2018`、`lusc_tcga_pan_can_atlas_2018`、`cfdna_msk_2019`、`msk_ch_2020`）并核对 md5/字节数/行数。原始数据下载需联网并遵守原项目的数据获取与审批规则。
3. **运行**：从仓库根（按原项目布局即项目根）按 `05.results/09.report_figures/REPRODUCE.md` 使用 `01.src/script/lib/run_wrapper.sh` 或 `01.src/script/09.report_figures/03.run_all.py` 复现；全量 00–09 串行复现约 29 分钟以上（原项目 ≤10 分钟目标未达成，详见 `final_audit.md`）。

## 状态与入口

- 报告与结果：00–09 阶段已全部交付；**报告初稿与结果尚待人类最终验收（G7）**，详见根目录 `README.md` 与 `05.results/09.report_figures/final_audit.md`。
- 复现入口：`05.results/09.report_figures/REPRODUCE.md`
- 中文报告初稿：`05.results/09.report_figures/report_draft_zh.md`
- 最终审计：`05.results/09.report_figures/final_audit.md` / `final_audit.json`
- 报告核验：`05.results/09.report_figures/report_verification.json`
- 图表与表格映射：`05.results/09.report_figures/figure_table_map.csv`
- 项目原状态校验：ProjectEngineer `validate_project.py` 为 `86 passed, 0 failed, 0 warnings, Result: PASS`（上传前本地校验）。

## 参考规划与目录对应

- `source_plans/ctdna_mrd.md` 与 `source_plans/轻量化ctDNA模拟与判读基准规划.md` 对应原项目 `instruction/source_plans/` 下的两份只读参考规划（字节未改动，仅作参考，不作为生效流程）。
- 原 `instruction/README.md`（说明 `instruction/` 为只读参考目录）已另存为 `SOURCE_PLANS_README.md`；本仓库根目录 `README.md` 为原项目根 `README.md` 的副本，其中出现的 `instruction/source_plans/` 等路径沿用的是原项目本地布局，在本仓库中对应 `source_plans/`。
