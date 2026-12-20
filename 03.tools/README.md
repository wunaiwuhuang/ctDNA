# 03.tools

工具本体。一个工具一个目录，附 `PROJECT_NOTES.md`（记录版本、来源、安装方式、许可证、入口、依赖、冒烟测试与本项目用途）；vendor 自带 README 保留不动（G-ENV-04、G-ENV-05、G-ENV-06）。

## 当前状态（2026-12-17）

- 当前无外部工具（项目计划为纯 Python 依赖，统一在 conda 环境 `ctdna_mrd_bench` 中运行；`lib/run_wrapper.sh` 属项目源码，不是工具）。
- 工具与运行时分离：源码/二进制工具放 `03.tools/<tool>/`，不把 conda 环境或 pip 包放入此处。
- 若后续新增工具（例如序列工具或外部可视化工具），须一工具一目录、登记许可证与版本/来源/校验和，并在 `PROJECT_NOTES.md` 中做冒烟测试记录。
