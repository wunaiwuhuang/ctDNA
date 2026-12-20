# envlists

记录环境的版本、来源、安装命令与校验和（G-ENV-03）。**截至 2026-12-17，`ctdna_mrd_bench` 已按 D010/D015 批准安装于 `02.envs/ctdna_mrd_bench`（channel `conda-forge`，Python 3.11.18）；未写入用户 home。**

| 文件/项 | 作用 | 状态 |
|---|---|---|
| `environment_ctdna_mrd_bench.yml` | 生效 conda 配方（Python 3.11 + 纯 Python 核心依赖，channel `conda-forge`；按 D015/D012 省略可选 JupyterLab，xgboost 固定 CPU build，matplotlib 用 `matplotlib-base`） | active，已安装（2026-12-17） |
| `ctdna_mrd_bench.lock.yml` | 从已安装环境导出的精确 lock（185 个 conda 包精确版本，channel `conda-forge`） | 已生成（sha256 `ec4740…f54db`） |
| `env_inventory.md` | 环境清单、实际路径、校验和与版本登记 | installed（2026-12-17） |

## 环境登记（已安装）

- 环境名：`ctdna_mrd_bench`
- 实际路径：`02.envs/ctdna_mrd_bench`（由 `paths_hku-sbms-spgpu.yaml` 的 `envs` 登记）
- 状态：installed（2026-12-17，D010/D015 批准）
- 来源：`conda-forge`（`channel_priority: strict`，solver `libmamba`，conda 24.1.2，`/opt/anaconda3/bin/conda`）
- Python：`3.11.18`
- 关键包精确版本：numpy `2.4.6`、scipy `1.17.1`、pandas `3.1.2`、pyarrow `26.0.1`、statsmodels `0.15.0`、scikit-learn `1.9.1`、xgboost `3.4.2`（CPU build）、matplotlib `3.11.2`（由 `matplotlib-base 3.11.2` 提供）、seaborn `0.13.2`、pyyaml `6.0.5`、tqdm `4.70.2`、pytest `9.2.0`；共 185 个 conda 包。
- 省略/精简说明（D015/D012 的 3.5 GB 软目标）：省略可选 `jupyterlab>=4.0`；`xgboost>=2.0=cpu*` 选择 CPU build（主机无 GPU，避免 CUDA/NCCL）；`matplotlib-base>=3.7` 提供同一 `matplotlib` 模块而避免 Qt/PySide6 GUI 栈。核心模拟/统计/ML/绘图/测试包全部保留。
- 校验和（sha256）：
  - `environment_ctdna_mrd_bench.yml`：`578b06c67d799444c807551b5845395e898f29031f62c16c9c8c1f7421ebad1f`
  - `ctdna_mrd_bench.lock.yml`：`ec474005cc343107501f4c9c0bdb2803ebc1c2e8c93ab517978d21023f8f54db`
- 磁盘占用（`du -sh`，2026-12-17 清理后）：`02.envs/ctdna_mrd_bench` **671M**；项目总计 **2.5G**（低于 3.5 GB 软目标）。
- 安装与 lock 导出命令（从项目根执行；HOME 与全部缓存/临时目录重定向到项目内 `99.temp/conda_build/`，完成后清理）：

```bash
ROOT="$PWD"; WORK="$ROOT/99.temp/conda_build"
mkdir -p "$WORK/home" "$WORK/pkgs" "$WORK/envs_dummy" "$WORK/xdg_cache" "$WORK/pip_cache" "$WORK/tmp"
printf 'channels:\n  - conda-forge\nchannel_priority: strict\nsolver: libmamba\nauto_activate_base: false\n' > "$WORK/condarc"
export HOME="$WORK/home" CONDA_PKGS_DIRS="$WORK/pkgs" CONDA_ENVS_DIRS="$WORK/envs_dummy" \
  XDG_CACHE_HOME="$WORK/xdg_cache" PIP_CACHE_DIR="$WORK/pip_cache" TMPDIR="$WORK/tmp" \
  CONDARC="$WORK/condarc" PYTHONDONTWRITEBYTECODE=1
/opt/anaconda3/bin/conda env create -y --solver libmamba \
  -p "$ROOT/02.envs/ctdna_mrd_bench" \
  -f "$ROOT/01.src/envlists/environment_ctdna_mrd_bench.yml"
/opt/anaconda3/bin/conda env export -p "$ROOT/02.envs/ctdna_mrd_bench" --no-builds \
  > "$ROOT/01.src/envlists/ctdna_mrd_bench.lock.yml"
rm -rf "$WORK"
```

- 冒烟测试（2026-12-17；`02.envs/ctdna_mrd_bench/bin/python`，`HOME`/`XDG_CACHE_HOME`/`MPLCONFIGDIR` 重定向到 `99.temp` 内并在测试后清理，`PYTHONDONTWRITEBYTECODE=1`）：Python `3.11.18`；成功导入 numpy 2.4.6、scipy 1.17.1、pandas 3.1.2、pyarrow 26.0.1、statsmodels 0.15.0、sklearn 1.9.1、xgboost 3.4.2、matplotlib 3.11.2、seaborn 0.13.2、yaml 6.0.5、tqdm 4.70.2、pytest 9.2.0；numpy sum=15.0、scipy tmean=2.5、pyarrow 8 行×2 列、statsmodels OLS r²=0.7619、sklearn 预测 `[0, 1]`、xgboost 20 轮训练预测有限（0.4256–0.5744）、matplotlib+seaborn Agg 绘图、yaml roundtrip `{'k': 1}`、pytest/tqdm 导入均通过，输出 `smoke OK`。
- 清理与边界：`99.temp/conda_build/`（conda 包缓存、临时 HOME、mplconfig、日志）已删除，`99.temp/` 仅保留 `README.md`；未写用户 home（`~/.conda/environments.txt` 与 `~/.condarc` 未修改），未改 `/opt/anaconda3` 本体，未安装系统级依赖/未用 sudo。

## 复现与审批规则

1. 环境安装已获人类批准（D010；D015 于 2026-12-17 确认全部并批准安装）；后续变更/重装仍须遵守网络动作审批与 3.5 GB 软目标（D012）。
2. 从项目根复现安装时使用上面的命令（务必先将 `HOME`、`CONDA_PKGS_DIRS`、`XDG_CACHE_HOME`、`PIP_CACHE_DIR`、`TMPDIR`、`CONDARC` 重定向到项目 `99.temp/` 内），安装后按 lock 核对版本并清理缓存。
3. 安装/变更后必须重新导出精确 lock、记录安装日期、Python/关键包精确版本、来源、sha256、磁盘占用与导入冒烟测试，并同步 `env_inventory.md` 与 `02.envs/README.md`。
4. 不写 `~/.cache`、`~/.local`、`~/miniconda3` 等 home 路径；所有缓存/临时文件位于项目内；不改系统级依赖（G-ENV-07、G-ENV-12）。
5. 如实际安装与配方版本有差异，以 lock 为准并在此记录差异与原因（本次实际版本均满足配方下限；精简项为省略 `jupyterlab`、`xgboost` CPU build 与 `matplotlib-base`）。
