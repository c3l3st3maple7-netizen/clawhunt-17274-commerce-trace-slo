# Harbor 任务环境 · #17274 电商交易链路追踪与告警可观测性：W3C traceparent、Span 树与关键路径、SLO 错误预算、确定性采样与告警去重抑制

- 类型：可观测性建设 · 领域：电商交易 · 难度：expert · 超长程（Ultra Long Horizon）
- 环境：Python 3.12 纯内存（无数据库、无网络、无第三方运行时依赖）
- 入口：`scripts/run.sh`（版本 → 结构校验 → 空提交必失败 → 参考解注入 → 变异测试 → 参考解 pytest → ruff → mypy）

## 目录

- `task.yaml`：Harbor 任务定义（`database: none`，`network: none`，`min_kill_rate: 1.0`）
- `instruction.md`：完整任务契约（给被评测模型）
- `milestones.json`：里程碑拆解、显式依赖边、每里程碑检查点、遥测字段（8 个）
- `starter/`：空提交骨架（`NotImplementedError` 桩）
- `solution/solve.sh` + `solution/app/commerce_tracing.py`：参考解
- `tests/test_outputs.py`：判分测试（包级 AC 检查 + 行为/边界/对抗测试）
- `scripts/run.sh`：一键复现 gates（100755，写脱敏 `docs/test-results.txt`）
- `scripts/validate_structure.py`：结构/契约/反作弊静态不变量复核
- `scripts/mutation_check.py`：语义变异测试（写 `docs/mutation_report.json`）
- `scripts/run_milestones.py`：按拓扑序回放里程碑检查并写 `docs/run-telemetry.jsonl`
- `environment/`：`check_env.py` 自检与 `requirements-dev.txt`
- `docs/`：`SOURCES.md`、`PROVENANCE.md`、`dag.md`、`model-trial.md`、`anti-cheat-audit.md`、`audit_record.json`、`test-results.txt`、`mutation_report.json`、`run-telemetry.jsonl`
- `.github/workflows/ci.yml`：Python 3.12 CI（自检 → `scripts/run.sh` → 遥测回放）
- `LICENSE`、`pyproject.toml`、`.gitignore`

## 验收标准（AC1–AC6）对照

1. **AC1 任务环境齐全可复现**：`task.yaml`、`instruction.md`、`environment/`、`starter/`、`solution/`、`tests/test_outputs.py`、`scripts/run.sh` 齐全；`sh scripts/run.sh` 最后一行 `ALL GATES PASSED`（`docs/test-results.txt`）。
2. **AC2 参考解通过、空提交不通过**：`run.sh` 步 2 空提交非 0 退出；步 5 参考解全量 `passed`。
3. **AC3 变异测试**：`scripts/mutation_check.py` 变异体 80+ 全部 killed，`docs/mutation_report.json` 逐条记录 `label/description/module/failed_tests`。
4. **AC4 里程碑拆解**：`milestones.json`（M1–M6 + 7 条显式 edges + telemetry 8 字段）、`docs/dag.md`（Mermaid + 检查点表）、`scripts/run_milestones.py` → `docs/run-telemetry.jsonl` 6 行。
5. **AC5 模型试做与反作弊审计**：`docs/model-trial.md`（隔离目录 `.trial-17274/` 仅依据 `instruction.md` + starter 从零实现并通过判分）、`docs/anti-cheat-audit.md`、`docs/audit_record.json`。
6. **AC6 来源与授权说明**：`docs/SOURCES.md`、`docs/PROVENANCE.md`、`LICENSE`。

## 复现

```sh
python3 environment/check_env.py
sh scripts/run.sh
python3 scripts/run_milestones.py
HARBOR_WORKDIR=<submission> python3 -m pytest tests/test_outputs.py -v
```
