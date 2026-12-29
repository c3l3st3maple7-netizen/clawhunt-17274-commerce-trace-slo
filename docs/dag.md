# 里程碑拆解与依赖图 · #17274

## 依赖图（Mermaid）

```mermaid
graph TD
  M1["M1 环境与规格骨架<br/>check_env.py + validate_structure.py"]
  M2["M2 traceparent 解析与传播<br/>pytest -k 'traceparent or parse or child or format'"]
  M3["M3 Span 树校验与关键路径<br/>pytest -k 'build_trace or critical or self_time or span'"]
  M4["M4 SLO 错误预算与燃烧告警<br/>pytest -k 'slo or budget or burn'"]
  M5["M5 确定性采样与告警去重抑制<br/>pytest -k 'sample or dedupe or inhibit'"]
  M6["M6 判分测试、变异、审计与文档<br/>sh scripts/run.sh"]
  M1 --> M2
  M1 --> M4
  M2 --> M3
  M2 --> M5
  M4 --> M5
  M3 --> M6
  M5 --> M6
```

## 里程碑与检查点

| 里程碑 | 依赖 | 检查点 | 检查命令 | 估算（分钟） |
|---|---|---|---|---|
| M1 环境与规格骨架 | — | Python ≥ 3.12、任务包文件齐全；`task.yaml` / `instruction.md` / `validate_structure.py` 通过；`app.commerce_tracing` 可导入且 2 常量、7 异常、1 冻结 dataclass、11 函数齐全 | `python3 environment/check_env.py && python3 scripts/validate_structure.py` | 90 |
| M2 traceparent 解析与传播 | M1 | 合法解析 5 键与 sampled 位、future version 扩展段、00 版本恰 4 段、12 个 reason 词表、大写/全零/长度错/ff/空白/尾随换行拒绝、format 字段校验、child 继承与 sampled 覆写及高位保留 | `python3 -m pytest tests/test_outputs.py -k 'traceparent or parse or child or format' -q` | 90 |
| M3 Span 树校验与关键路径 | M2 | 空输入 EmptyTrace；bool/NaN/Inf 时间戳与 end<start 的 InvalidSpan；重复/孤儿/多根/自环/双环/断连环；异常优先级；输入不可变；关键路径并列字典序；self_time 下限 0 | `python3 -m pytest tests/test_outputs.py -k 'build_trace or critical or self_time or span' -q` | 90 |
| M4 SLO 错误预算与燃烧告警 | M1 | Decimal 精确 error_budget / allowed_bad（target=0.9 total=1000 → 100）、within_budget 边界、total=0、bool/NaN/Inf/越界 ValueError；burn_alerts >=14.4 page、>=1.0 ticket、等号边界与非法阈值 | `python3 -m pytest tests/test_outputs.py -k 'slo or budget or burn' -q` | 90 |
| M5 确定性采样与告警去重抑制 | M2, M4 | 末 8 位严格小于边界、rate 0/1、error 必采、非法 trace_id/rate 拒绝；dedupe (at,fingerprint) 稳定排序、以最后保留为参照、窗口严格小于、window=0 全保留；inhibit 严格大于 severity、空选择器、子集匹配、被抑制者不再抑制他人、fingerprint 升序 | `python3 -m pytest tests/test_outputs.py -k 'sample or dedupe or inhibit' -q` | 90 |
| M6 判分测试、变异、审计与文档 | M3, M5 | 空提交失败、参考解全量通过、137/137 语义变异体被杀（kill_rate 1.0）、ruff/mypy 0、模型试做与反作弊审计 completed/passed、遥测 6 行 × 8 字段、结构校验 ok:true | `sh scripts/run.sh` | 150 |

依赖边（7 条）：M1→M2, M1→M4, M2→M3, M2→M5, M4→M5, M3→M6, M5→M6（与 `milestones.json` 的 `edges` 一致）。

## 遥测记录

`scripts/run_milestones.py` 按拓扑序回放每个里程碑的检查命令，并写出 `docs/run-telemetry.jsonl`；
每行包含 `milestone_id, timestamp, started_at, finished_at, wait_ms, tokens_in, tokens_out, agent_turns`
（另附 `check`, `exit_code`, `duration_ms`, `mode`）。回放为确定性 shell / pytest 工作，不调用 LLM，
因此 token 与 turn 计数为 0；`wait_ms` 记录检查前的外部等待（回放无等待，为 0）；
`started_at` / `finished_at` / `timestamp` 为真实 UTC 时间戳，`duration_ms` 为实测耗时。
