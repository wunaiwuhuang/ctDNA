# 01.config · 配置注册表

`00.topInfo/01.config/` 只放路径注册表、方法参数、冻结表（当前无）与配置说明（G-CFG-01）；不放日志、结果、临时文件、脚本、conda 环境。相对路径以项目根为基准（G-CFG-05）。

| 文件 | 作用 | 状态 | 最后修改 | md5 |
|---|---|---|---|---|
| `paths_hku-sbms-spgpu.yaml` | 路径注册表：项目根、目录、00–09 阶段映射、环境 `ctdna_mrd_bench`、数据 manifest 与应用主机角色 | active（`envs` 指向已安装环境 `02.envs/ctdna_mrd_bench`，Python 3.11.18，约 671M；D010/D015，2026-12-17 已安装） | 2026-12-17 | `4594b9f9b03b00a017d561d5a97e8623` |
| `pipeline.yaml` | 唯一方法参数源：`global`/`simulator`/`chip`/`error_channels`/`overdispersion`/`wbc_filter`/`callers`/`features`/`ml`/`experiments`；不放绝对路径与密钥 | active（人类 2026-12-17 确认，`plan_status=confirmed`；D015） | 2026-12-17 | `972b5590a4537c1166b98d1e0caacfca` |
| `README.md` | 本注册表与配置规则说明 | active | 2026-12-17 | — |

## 路径规则

- 代码不硬编码 `/storage3/`、`/data/...` 等绝对路径；路径只从 `paths_hku-sbms-spgpu.yaml` 解析（G-CFG-04）。
- `stages` 映射：`"00"`–`"09"` 对应 `00.rawdata`、`01.priors`、`02.simulator`、`03.callers`、`04.features_ml`、`05.evaluation`、`06.exp1_benchmark`、`07.exp2_chip_filter`、`08.exp3_fn_attribution`、`09.report_figures`。
- `envs.ctdna_mrd_bench` 指向已安装环境 `02.envs/ctdna_mrd_bench`（Python 3.11.18，约 671M；D010/D015 批准并按 `01.src/envlists/ctdna_mrd_bench.lock.yml` 安装，2026-12-17 已验证）。

## 变更规则

1. 改参数（含默认值/网格）须记 `DECISIONS.md`；若改变方法学语义、实验设计、阶段或 schema，同时按 workflow §8 新建版本（G-CFG-07）。
2. 冻结表（panel、阈值表等）一旦产生，须为本目录下 `*.tsv` 并在 `04.RAWDATA/00.manifest/README.md` 登记 md5；run `meta.txt` 会自动逐行记录 `frozen.<file>`（G-CFG-06、G-CFG-12）。当前无冻结表。
3. 配置不含 API key、密码、私钥或 token（G-CFG-08）。
4. 每次生产 run 的 `meta.txt` 必须记录 `paths_<host>.yaml`、`pipeline.yaml` 与当前 workflow 三个 md5 及 `seed`（G-CFG-12、G-QA-10）；由 `01.src/script/lib/run_wrapper.sh` 自动写入。
