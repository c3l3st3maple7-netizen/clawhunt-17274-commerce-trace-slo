# 运行环境 · #17274 电商交易链路追踪与告警可观测性

- **运行时**：Python 3.12.x（开发/判分实测 Python 3.12.16），仅使用 Python 标准库（`re`、`math`、`dataclasses`、`decimal`、`typing`）。**无第三方运行时依赖**，**无数据库**（纯内存数据结构），**无网络访问**（no network access；判分测试用 autouse 夹具禁用 `socket.socket` / `socket.create_connection`）。
- **操作系统**：Linux / macOS（任意有 Python 3.12 的系统）。不需要任何账号、密钥、GPU 或容器权限。
- **确定性**：实现不得读取系统时钟或随机源（不得导入 `time`/`datetime`/`random`/`secrets`/`uuid`），也不得导入文件/网络模块（`os`/`io`/`pathlib`/`socket`/`urllib`/`http`/`requests`/`httpx`）。
- **数据**：所有 trace_id / span_id / fingerprint / labels / 时间戳示例均为测试内联生成的虚构夹具，不含真实生产数据。

## 开发/判分依赖（仅这些包）

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r environment/requirements-dev.txt
```

`environment/requirements-dev.txt` 列出 `pytest`、`ruff`、`mypy`、`PyYAML`（均为 MIT 系许可），仅在开发/判分阶段使用，不随被测模块导入。

## 自检

```sh
python3 environment/check_env.py
```

检查 Python 版本 ≥ 3.12、关键文件是否齐全、判分工具是否就绪。

## 一键复现 gates

```sh
sh scripts/run.sh
```

依次执行：版本 → 结构校验 → 空提交必失败 → 参考解注入 → 变异测试 → 参考解 pytest -v → ruff → mypy。
退出码 0 且最后一行输出 `ALL GATES PASSED` 表示环境可稳定复现；`docs/test-results.txt` 保存原样输出（绝对路径已脱敏）。

## 里程碑遥测回放

```sh
python3 scripts/run_milestones.py
```

按拓扑序回放 6 个里程碑检查命令并写 `docs/run-telemetry.jsonl`（每行 8 个遥测字段 + `check` / `exit_code` / `duration_ms` / `mode`）。
