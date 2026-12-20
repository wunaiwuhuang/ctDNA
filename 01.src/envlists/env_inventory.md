# env_inventory

环境与版本清单（G-ENV-03、G-ENV-10）。**`ctdna_mrd_bench` 已于 2026-12-17 按 D010/D015 安装于项目内；以下为实际安装记录与校验和。**

| 环境名 | 实际位置 | Python | 用途 | 来源 channels | 状态 | 配方 sha256 | lock sha256 |
|---|---|---|---|---|---|---|---|
| `ctdna_mrd_bench` | `02.envs/ctdna_mrd_bench` | 3.11.18 | 模拟、统计、机器学习、绘图与测试（纯 Python 栈） | `conda-forge` | installed（2026-12-17，D010/D015） | `578b06c67d799444c807551b5845395e898f29031f62c16c9c8c1f7421ebad1f` | `ec474005cc343107501f4c9c0bdb2803ebc1c2e8c93ab517978d21023f8f54db` |

## 实际安装记录（2026-12-17）

- 配方：`01.src/envlists/environment_ctdna_mrd_bench.yml`（1,157 字节；sha256 `578b06c67d799444c807551b5845395e898f29031f62c16c9c8c1f7421ebad1f`）
- 精确 lock：`01.src/envlists/ctdna_mrd_bench.lock.yml`（`conda env export --no-builds`，4,172 字节，190 行，185 个 conda 包精确版本，channel `conda-forge`；sha256 `ec474005cc343107501f4c9c0bdb2803ebc1c2e8c93ab517978d21023f8f54db`）
- 安装日期：2026-12-17
- 来源：`conda-forge`（strict channel priority，solver `libmamba`，conda 24.1.2，`/opt/anaconda3/bin/conda`）
- 安装命令（从项目根执行；`HOME`/`CONDA_PKGS_DIRS`/`CONDA_ENVS_DIRS`/`XDG_CACHE_HOME`/`PIP_CACHE_DIR`/`TMPDIR`/`CONDARC` 均重定向到 `99.temp/conda_build/`，安装与导出后已清理）：

```bash
/opt/anaconda3/bin/conda env create -y --solver libmamba \
  -p "$PWD/02.envs/ctdna_mrd_bench" \
  -f 01.src/envlists/environment_ctdna_mrd_bench.yml
/opt/anaconda3/bin/conda env export -p 02.envs/ctdna_mrd_bench --no-builds \
  > 01.src/envlists/ctdna_mrd_bench.lock.yml
```

- 精简说明（D015/D012 的 3.5 GB 软目标）：省略可选 `jupyterlab>=4.0`；`xgboost>=2.0=cpu*` 使用 CPU build（无 GPU，避免 CUDA/NCCL）；`matplotlib-base>=3.7` 替代 `matplotlib` GUI 元包（导入模块仍为 `matplotlib`，不含 Qt/PySide6）。核心包全部保留。

### 关键包精确版本

| 包（导入名） | 版本 | 说明 |
|---|---|---|
| python | 3.11.18 | conda-forge |
| numpy | 2.4.6 | conda-forge |
| scipy | 1.17.1 | conda-forge |
| pandas | 3.1.2 | conda-forge |
| pyarrow | 26.0.1 | conda-forge |
| statsmodels | 0.15.0 | conda-forge |
| scikit-learn (sklearn) | 1.9.1 | conda-forge |
| xgboost | 3.4.2 | conda-forge，CPU build（`xgboost 3.4.2 cpu_pyhb39878e_2` / `libxgboost 3.4.2 cpu_hcb71bd3_2`） |
| matplotlib | 3.11.2 | conda-forge，`matplotlib-base 3.11.2 py311hfea5af0_2` |
| seaborn | 0.13.2 | conda-forge |
| pyyaml (yaml) | 6.0.5 | conda-forge |
| tqdm | 4.70.2 | conda-forge |
| pytest | 9.2.0 | conda-forge |

### 占用与冒烟测试

- `du -sh 02.envs/ctdna_mrd_bench`：**671M**（`du --apparent-size` 1.1G）
- `du -sh .`（项目总计）：**2.5G**（低于 3.5 GB 软目标）
- 冒烟测试（`02.envs/ctdna_mrd_bench/bin/python`，测试时 `HOME`/`XDG_CACHE_HOME`/`MPLCONFIGDIR` 重定向到 `99.temp` 后清理）：成功导入全部关键包并打印上述版本；numpy sum=15.0、scipy tmean=2.5、pyarrow 表 8 行×2 列、statsmodels OLS r²=0.7619、sklearn 预测 `[0, 1]`、xgboost 20 轮训练预测有限（0.4256–0.5744）、matplotlib+seaborn Agg 绘图、yaml roundtrip、pytest/tqdm 导入均通过，输出 `smoke OK`。
- 清理与边界：`99.temp/` 仅保留 `README.md`（`99.temp/conda_build/` 已删除）；未写用户 home（`~/.conda/environments.txt`、`~/.condarc` 未变）；未改 `/opt/anaconda3` 本体、未装系统级依赖。

## 来源与版本约束

- 配方见 `01.src/envlists/environment_ctdna_mrd_bench.yml`；版本下限为配方约束，最终精确版本以 `01.src/envlists/ctdna_mrd_bench.lock.yml` 为准（本次均满足下限）。
- 不安装系统级依赖，不使用 `sudo`；不污染 home（G-ENV-07、G-ENV-12）。
- 环境更新/重装时须再次记录日期、来源、命令、sha256、占用与冒烟结果，并同步 `README.md` 与 `02.envs/README.md`。
