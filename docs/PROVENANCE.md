# 构造与加固记录（对抗性 QA） · #17274

- **原创声明**：本任务包全部文件为本次交付原创编写（`maple-api`，2026-12-25 初稿，2026-12-29 对抗性 QA 加固）。
- **初版状态**：`bids-20261225/17274` PoC 仅有 4,012 字节概述型 `instruction.md`、293 行参考解、17 条测试、3 个变异体、pending 的审计记录，缺少 `environment/`、`LICENSE`、CI、遥测、清洁室试做与完整契约。
- **加固基线**：以 B4 对抗性 QA 清单（bool/NaN/Inf、边界翻转、守卫删除、异常优先级、输入不可变、确定性）与本仓库同批交付（#17354 等）的 Gate D 标准为基线，逐项实测修正。

| # | 发现 | 类别 | 加固 |
|---|---|---|---|
| 1 | 题面仅 4,012 字节概述，未定义异常优先级、`.reason` 词表、`Trace` 规范化语义、`slo_report` 十进制口径、去重/抑制边界、任何确定性示例 | 契约完整性 | `instruction.md` 重写为完整契约（约 30k 字符）：7 条目标、12 个 `InvalidTraceparent.reason` 词表与校验顺序、全部 11 个函数签名/默认值/异常优先级/示例、边界速查表、AC1–AC6 |
| 2 | `InvalidTraceparent` 只有消息文本，没有目标 1 要求的 `reason` 属性 | 契约缺陷 | `__init__(self, reason)` 保存 `self.reason`，消息固定为 `invalid traceparent: {reason}`；`validate_structure.py` 复核 12 个 reason 字面量 |
| 3 | 正则用 `$` 锚定：`"01\n"` 可被 `format_traceparent(..., flags="01\n")` 与 `should_sample("a"*31+"\n")` 接受（Python `$` 匹配末尾换行前） | 边界漏洞 | 全部改用 `re.Pattern.fullmatch`；新增 `01\n`/长度 32 含换行用例杀死 `match` 变异体 |
| 4 | `build_trace` 用 `isinstance(x, int \| float)` 收时间戳：`bool`（`True/False`）被当作 0/1 接受；`slo_report` 的计数与 `target`、`burn_alerts` 的 `burn_rate`、`should_sample` 的 `rate` 同样接受 `bool`/字符串/NumberLike | 类型守卫缺陷 | 统一 `_is_int`（`isinstance(v, int) and not isinstance(v, bool)`）与 `_is_finite_number`（非 bool 且 `math.isfinite`）；`bool`/字符串/`Decimal` 一律 `ValueError`/`InvalidSpan` |
| 5 | `float("nan") < float("nan")` 为 False：NaN/Inf 时间戳绕过 `end_ms >= start_ms` 校验进入 Span 树 | NaN/Inf 漏洞 | `_is_finite_number` 先行拒绝 NaN/±Inf；`test_build_trace_rejects_bad_timestamps` 逐字段覆盖 |
| 6 | `slo_report` 用二进制浮点 `floor(total*(1-target))`：`total=1000, target=0.9` 得 99 而非 100（`1-0.9=0.09999999999999998`） | 数值精确性 | 改用 `Decimal(str(target))` + `ROUND_FLOOR`，`burn_rate`/`budget_consumed_pct` 同用十进制；新增 target=0.9、total=3/7 确定性用例 |
| 7 | 初版 `build_trace` 把 `parent_id=""` 用 `or None` 静默当作根；`parent_id` 为空白串/非 `str` 的行为未定义 | 输入守卫缺陷 | 契约明确 `parent_id` 为 `None` 或非空文本，其它一律 `InvalidSpan`；`""`/`"   "`/`123`/`True`/列表全部拒绝 |
| 8 | 初版 `build_trace` 先 DFS 判环再数根，多根+环、孤儿+多根等组合的异常类型不确定；`CycleDetected` 参数依赖 dict 插入顺序 | 异常优先级/确定性 | 固定优先级 `EmptyTrace → InvalidSpan → DuplicateSpan → OrphanSpan → MultipleRoots → CycleDetected`；`CycleDetected` 固定报所有环上节点中字典序最小者（`min(_cycle_members)`），并用 a↔b 双环、自环、与根断开的独立环、多根+环四类用例锁定 |
| 9 | 初版 `Trace.spans` 是否保留自定义字段、是否改写输入列表/dict、int 时间戳是否转 float 均未规定，且无输入不可变测试 | 契约模糊 | 契约 §4.3 固定：浅拷贝、保留自定义键、`start_ms/end_ms` 规范化为 float、`parent_id` 缺失→None、输入不可变；`test_build_trace_does_not_mutate_input` 验证（杀死 `span = raw` 变异体） |
| 10 | `critical_path` 并列规则、`self_time_by_span` 下限与只减直接子 span 的语义无测试；`children` 只取直接子 | 边界缺失 | 新增并列字典序、子 span 耗时 vs 子树、单 span、深链、超过父耗时的重叠、多子求和、零耗时叶等用例；杀死取最小耗时/并列反向/不减子/不夹紧等变异体 |
| 11 | `dedupe_alerts` 缺参数校验（缺 fingerprint/at、NaN/Inf/bool window、NaN/字符串 at、非 list）与稳定性约定；`inhibit_alerts` 缺重复 fingerprint、severity 类型、labels/规则结构校验，且未明确「被抑制者不再抑制他人」与空选择器语义 | 防御缺失 | 两个函数补全 `ValueError` 校验与稳定排序/不动点契约；新增「抑制者自身被抑制不再抑制他人」「空选择器匹配任意」「子集匹配」「source 选择器必须命中」「多规则」「多目标分批抑制」等 15+ 用例 |
| 12 | 初版任务包只有 17 测试 / 3 变异体 / audit pending：无 `environment/`、`LICENSE`、CI、`docs/dag.md`、`model-trial.md`、`anti-cheat-audit.md`、`run-telemetry.jsonl`、`run_milestones.py`；`milestones.json` 无显式 edges；SOURCES 混入其他领域术语 | 任务包完整性 | 补齐上述全部文件；`milestones.json` 6 里程碑 + 7 条显式 edges + 8 遥测字段；`task.yaml` `database: none` / `packages` 含 PyYAML；测试扩至包级 + 行为/边界/对抗（100+ 条）；变异体扩至 137 个（全部 killed）；清洁室试做 completed/passed；反作弊审计 7 项 passed；`validate_structure.py` 每次 gate 静态复核契约短语、守卫 token、12 reason、夹具字面量、凭证标记 |

## 其它加固

- `should_sample`：明确 `rate == 0.0` 恒 `False`、`rate == 1.0` 恒 `True`、`error and keep_errors` 仅按真值、`trace_id` 允许全 0、末 8 位严格小于；杀死 `<=`、2**31、取前 8 位、`and→or`、`rate < 0`/`< 1` 等变异体。
- `child_traceparent`：明确校验顺序（header → new_span_id → sampled）、`sampled` 仅接受 `None`/`bool`、保留 flags 其余位（`03`+False→`02`，`02`+True→`03`）、丢弃 future version 扩展段、恒 4 段；杀死逐位反转、硬编码 `00`、继承父 ID 等变异体。
- `burn_alerts`：固定常量 `BURN_FAST=14.4` / `BURN_SLOW=1.0` 并作为默认值；阈值校验 `fast>0, slow>0, fast>=slow`；等号边界 `14.4→page`、`1.0→ticket`。
- 所有行为测试在 autouse 夹具下禁用 `socket.socket` / `socket.create_connection`；AST 扫描禁止模块导入网络/文件/时钟/随机库，并禁止参考解字符串出现 `tests`/`HARBOR_WORKDIR`。
