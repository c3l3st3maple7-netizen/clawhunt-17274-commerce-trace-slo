# 任务：电商交易链路追踪与告警可观测性：W3C traceparent、Span 树与关键路径、SLO 错误预算、确定性采样与告警去重抑制

> Harbor 任务环境 · 类型：可观测性建设 · 领域：电商交易 · 难度：expert · 超长程（Ultra Long Horizon）
> 语言：中文（判分测试与参考解使用 Python 3.12 编写）

## 1. 背景

电商链路监控越做越乱：上游传来的 `traceparent` 大小写、长度、全零 ID 什么都有，服务直接崩溃；Span 数据里有孤儿和环，
调用树画不出来；慢请求的关键路径只能靠人眼比对时间戳；SLO 报表不会算错误预算和燃烧率；日志全量采集存储爆了想做采样；
同一个告警反复轰炸、低级别告警也来凑热闹。团队需要一个可复现、可判分的可观测性工程环境。

你需要在 `app/commerce_tracing.py` 中实现一个**纯内存**（无数据库、无网络、无第三方依赖）的链路追踪与告警可观测性模块，
满足下面全部契约。判分测试会直接 `import app.commerce_tracing` 并调用公开 API，同时检查任务包结构、里程碑、审计与来源文件。

## 2. 目标（交付的参考解须全部满足）

1. `parse_traceparent(header)` 严格校验 W3C：`version-trace_id-parent_id-flags`，version 为 2 位小写十六进制且 `!= "ff"`，trace_id 为 32 位小写十六进制且非全 0，parent_id 为 16 位小写十六进制且非全 0，flags 为 2 位小写十六进制；`version=="00"` 必须恰好 4 段、其他版本允许多余段；非法（含大写、空格、长度错、全零）抛 `InvalidTraceparent`（带 `reason`）；返回 `dict(version, trace_id, parent_id, flags, sampled)`。
2. `child_traceparent(header, new_span_id, sampled=None)` 保留 trace_id、把 parent_id 换 `new_span_id`（16 位小写十六进制否则 `InvalidTraceparent`）、默认继承 flags；`format_traceparent(version, trace_id, parent_id, flags)` 组装并校验字段。
3. `build_trace(spans)`：校验 `end_ms >= start_ms`（`InvalidSpan`）、`span_id` 唯一（`DuplicateSpan`）、空输入 `EmptyTrace`、多个无父根 `MultipleRoots`、未知父 `OrphanSpan`、成环 `CycleDetected`，返回 `Trace(root_id, spans, duration_ms)`。
4. `critical_path(spans)` 从根沿耗时（`end_ms-start_ms`）最大的子 span 走到叶，并列取 `span_id` 字典序靠前者，返回 span_id 列表；`self_time_by_span` 返回每个 span 的独占耗时（duration − 直接子 span 时延和，下限 0）。
5. `slo_report(total_events, bad_events, target=0.99)`：`error_budget=total*(1-target)`、`allowed_bad=floor(error_budget)`、`budget_consumed_pct`、`burn_rate=(bad/total)/(1-target)`（total=0 时 0.0）、`within_budget=bad<=allowed_bad`；total<0、bad<0、bad>total、target 不在 (0,1) 抛 `ValueError`。`burn_alerts(burn_rate, fast=14.4, slow=1.0)`：`burn_rate >= fast` 返回 `["page"]`，`>= slow` 返回 `["ticket"]`，否则 `[]`。
6. `should_sample(trace_id, rate=0.1, error=False, keep_errors=True)`：trace_id 须为 32 位小写十六进制（否则 `ValueError`）；error 且 keep_errors 直接 True；否则取末 8 位十六进制 / 2**32 < rate（严格小于）；rate 不在 [0,1] 抛 `ValueError`。
7. `dedupe_alerts(alerts, dedupe_window_sec=300.0)`：按 `(at, fingerprint)` 排序，同 fingerprint 距上次**保留**不足 window（严格小于）则抑制，返回保留列表；`inhibit_alerts(alerts, rules)` 中 rules 为 `{"source": {标签:值}, "target": {标签:值}}` 列表，匹配 source 标签的告警 severity 严格高于匹配 target 标签的告警时抑制后者，返回保留的 fingerprint 列表（升序）。

## 3. 运行环境与约束

- **Python 3.12**（开发/判分实测 Python 3.12.16）。运行期只允许 **Python 标准库**（无数据库、无网络、无第三方 SDK）。
- **无网络访问**（no network access；判分测试用 autouse 夹具把 `socket.socket` / `socket.create_connection` 置为抛错）。
- **纯内存数据结构**：模块不得读写文件、不得访问网络、不得读取系统时钟或随机源。因此模块中**不得导入**
  `time`、`datetime`、`random`、`secrets`、`uuid`、`os`、`io`、`pathlib`、`socket`、`urllib`、`http`、`requests`、`httpx`、`ftplib`、`smtplib`。
- 允许的导入示例：`re`、`math`、`dataclasses`、`decimal`、`typing`、`collections.abc`、`__future__`。
- 交付目录 `app/`（包内模块 `commerce_tracing.py`，以及空的 `app/__init__.py`）；环境变量 `HARBOR_WORKDIR` 指向提交根目录；判分命令为：
  ```sh
  HARBOR_WORKDIR=<submission> python3 -m pytest tests/test_outputs.py -v
  ```
- 时间戳用 Unix 毫秒（float，`*_ms` 字段，时区无关）；金额/计数用整数（int）。所有输入完全由调用方传入，实现必须是**确定性**的。
- 代码内不得出现任何真实凭证、真实个人数据或生产数据；参考解不得引用 `tests` 或 `HARBOR_WORKDIR`。
- 判分工具 `pytest`、`ruff`、`mypy`、`PyYAML` 仅在开发/判分阶段使用，不随被测模块导入。

## 4. 公共常量、类型与异常

### 4.1 常量

模块必须导出以下两个常量，值逐字等价（类型 `float`）：

```python
BURN_FAST: float = 14.4
BURN_SLOW: float = 1.0
```

`burn_alerts` 的 `fast` / `slow` 默认值必须使用它们（`fast=14.4, slow=1.0`）。

### 4.2 异常层级

```python
class TracingError(Exception): ...

class InvalidTraceparent(TracingError):
    def __init__(self, reason: str) -> None: ...

class InvalidSpan(TracingError): ...
class DuplicateSpan(TracingError): ...
class EmptyTrace(TracingError): ...
class MultipleRoots(TracingError): ...
class OrphanSpan(TracingError): ...
class CycleDetected(TracingError): ...
```

- 所有 7 个具体异常都**直接继承 `TracingError`**（`TracingError` 继承 `Exception`）。
- `InvalidTraceparent` 必须保存**实例属性 `.reason: str`**（取值见 §5 的 reason 词表），并且 `str(exc) == f"invalid traceparent: {reason}"`。
- `InvalidSpan` / `DuplicateSpan` / `EmptyTrace` / `MultipleRoots` / `OrphanSpan` / `CycleDetected` 的消息文本自由，但：
  - `DuplicateSpan` 的消息必须包含重复的 `span_id`；
  - `OrphanSpan` 的消息必须包含未知的 `parent_id`；
  - `MultipleRoots` 的消息必须包含**每一个**无父根 span 的 `span_id`；
  - `CycleDetected` 的消息必须包含**成环节点中字典序最小的 `span_id`**（若图中存在多环，取所有环上节点里字典序最小者）。
- 其它参数错误（见各函数）统一抛内置 `ValueError`（不得抛 `TypeError` / `KeyError` / `AttributeError` 代替）。

### 4.3 `Trace`

```python
@dataclass(frozen=True)
class Trace:
    root_id: str
    spans: dict[str, dict[str, Any]]
    duration_ms: float
```

- **冻结 dataclass**（`@dataclass(frozen=True)`），字段名称与顺序必须为 `root_id, spans, duration_ms`；对实例赋值必须抛 `dataclasses.FrozenInstanceError`。
- `spans` 为 `{span_id: 规范化 span dict}`，键顺序为输入中 span 首次出现的顺序；每个值是输入 span 的**浅拷贝**（保留全部原有键），其中：
  - `span_id` 为原字符串；
  - `parent_id` 缺失或 `None` 时规范化为 `None`，否则为原字符串；
  - `start_ms`、`end_ms` 规范化为 `float`；
  - 其余自定义键（如 `name`、`service`）原样保留。
- `duration_ms = root.end_ms - root.start_ms`（float）。
- `build_trace` 不得修改调用方传入的列表与 span dict（输入列表与每个 dict 在调用前后必须逐键相等）。

## 5. 通用校验规则与 reason 词表

1. **有限数值 `_is_finite_number(v)`**：`v` 是 `int` 或 `float`、**不是 `bool`**、且 `math.isfinite(float(v))` 为真。`NaN`、`+Inf`、`-Inf`、`True`、`False`、`None`、字符串、`Decimal` 一律不合法。
2. **整数 `_is_int(v)`**：`isinstance(v, int)` 且**不是 `bool`**；`float`（如 `2.0`）、字符串数字不是合法整数。
3. **小写十六进制字段**：必须是 `str` 且**整串精确匹配**（等价于 `re.fullmatch`，不允许尾随换行 `\n`、首尾空格或非 ASCII 数字）：
   - 2 位：`[0-9a-f]{2}`
   - 16 位：`[0-9a-f]{16}`
   - 32 位：`[0-9a-f]{32}`
4. **非空文本**：`isinstance(v, str)` 且 `v.strip() != ""`（空串与纯空白串不合法）。

`InvalidTraceparent.reason` 词表（共 12 个，逐字使用）：

| reason | 触发条件 |
|---|---|
| `not_str` | `parse_traceparent` 的 `header` 不是 `str` |
| `empty` | `header == ""` |
| `whitespace` | `header` 中任意位置出现空白字符（`str.isspace()` 为真，含空格、Tab、换行） |
| `too_few_parts` | 按 `-` 分割后段数 < 4 |
| `invalid_version` | version 不匹配 `[0-9a-f]{2}` 或等于 `"ff"` |
| `invalid_trace_id` | trace_id 不匹配 `[0-9a-f]{32}` 或为全 `0`（`"0"*32`） |
| `invalid_parent_id` | parent_id 不匹配 `[0-9a-f]{16}` 或为全 `0`（`"0"*16`） |
| `invalid_flags` | flags 不匹配 `[0-9a-f]{2}` |
| `version_00_extra_fields` | version == `"00"` 且段数 != 4 |
| `empty_extension` | version != `"00"`、段数 > 4 且第 5 段起存在空段（如 `01-…-01-` 或 `01-…-01--x`） |
| `invalid_span_id` | `child_traceparent` 的 `new_span_id` 不匹配 `[0-9a-f]{16}` 或为全 `0`（含非 `str`） |
| `invalid_sampled` | `child_traceparent` 的 `sampled` 既不是 `None` 也不是 `bool`（如 `1`、`0`、`"true"`） |

## 6. 函数契约

公开函数签名（参数名与顺序、默认值、返回注解逐字一致）：

```python
def parse_traceparent(header: str) -> dict[str, Any]
def format_traceparent(version: str, trace_id: str, parent_id: str, flags: str) -> str
def child_traceparent(header: str, new_span_id: str, sampled: bool | None = None) -> str
def build_trace(spans: list[dict[str, Any]]) -> Trace
def critical_path(spans: list[dict[str, Any]]) -> list[str]
def self_time_by_span(spans: list[dict[str, Any]]) -> dict[str, float]
def slo_report(total_events: int, bad_events: int, target: float = 0.99) -> dict[str, Any]
def burn_alerts(burn_rate: float, fast: float = BURN_FAST, slow: float = BURN_SLOW) -> list[str]
def should_sample(trace_id: str, rate: float = 0.1, error: bool = False, keep_errors: bool = True) -> bool
def dedupe_alerts(alerts: list[dict[str, Any]], dedupe_window_sec: float = 300.0) -> list[dict[str, Any]]
def inhibit_alerts(alerts: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[str]
```

### 6.1 `parse_traceparent(header)`

**校验顺序（先命中先抛）**：

1. `header` 不是 `str` → `not_str`
2. `header == ""` → `empty`
3. `header` 中任意字符 `isspace()` → `whitespace`
4. `parts = header.split("-")`；`len(parts) < 4` → `too_few_parts`
5. `version, trace_id, parent_id, flags = parts[0], parts[1], parts[2], parts[3]`，依次校验（顺序固定）：
   - version → `invalid_version`
   - trace_id → `invalid_trace_id`
   - parent_id → `invalid_parent_id`
   - flags → `invalid_flags`
6. `version == "00"` 且 `len(parts) != 4` → `version_00_extra_fields`
7. `len(parts) > 4` 且第 5 段起存在空段 → `empty_extension`

**返回值**：恰好 5 个键、按下列顺序：

```python
{"version": version, "trace_id": trace_id, "parent_id": parent_id, "flags": flags,
 "sampled": (int(flags, 16) & 0x01) == 0x01}
```

- `sampled` 只看 flags 的最低位（bit 0）：`"00"`/`"02"`/`"fe"` → `False`（`0xfe & 1 == 0`）；`"01"`/`"03"`/`"ff"` → `True`。`sampled` 必须是 `bool`。
- 非 `"00"` 版本允许多余段（例如 `01-<trace>-<parent>-01-extra`），多余段只要求非空，内容不限。
- 只有 version `"00"` 严格要求恰好 4 段。
- `version` 原样返回输入里的小写字符串（不做整数化）。

### 6.2 `format_traceparent(version, trace_id, parent_id, flags)`

- 依次校验 version → trace_id → parent_id → flags（与 §6.1 第 5 步相同的规则和 reason；任何字段不是 `str` 也归入对应 reason，例如 `version=0` → `invalid_version`）。
- 合法时返回 `f"{version}-{trace_id}-{parent_id}-{flags}"`（恰好 4 段）。
- 不额外校验各字段之间的语义关系（如 trace_id 是否被复用等）。

### 6.3 `child_traceparent(header, new_span_id, sampled=None)`

**校验顺序**：

1. 先用 §6.1 解析 `header`（错误原样抛出，reason 不变）。
2. 校验 `new_span_id`：必须是 16 位小写十六进制且非全 0，否则 `InvalidTraceparent("invalid_span_id")`。
3. 校验 `sampled`：必须是 `None` 或 `bool`（`isinstance(sampled, bool)`），否则 `InvalidTraceparent("invalid_sampled")`。

**语义**：

- `version`、`trace_id` 原样保留；`parent_id` 替换为 `new_span_id`。
- `sampled is None`：`flags` 原样继承。
- `sampled is True`：`flags = f"{int(flags, 16) | 0x01:02x}"`（置 bit 0，其余位保留）。
- `sampled is False`：`flags = f"{int(flags, 16) & ~0x01:02x}"`（清 bit 0，其余位保留）。
- 恒返回 4 段：`f"{version}-{trace_id}-{new_span_id}-{flags}"`；**不保留**原 header 的未来版本扩展段（第 5 段起丢弃）。

### 6.4 `build_trace(spans)`

**输入校验与异常优先级（先命中先抛）**：

1. `spans` 不是 `list` 也不是 `tuple` → `InvalidSpan`。
2. `len(spans) == 0` → `EmptyTrace`。
3. 逐元素结构校验（对列表每一项按顺序；任一项不合法立即 `InvalidSpan`）：
   - 元素不是 `dict` → `InvalidSpan`；
   - `span_id` 必须是非空文本（§5 第 4 条）→ 否则 `InvalidSpan`；
   - `start_ms`、`end_ms` 必须是有限数值（§5 第 1 条）→ 否则 `InvalidSpan`；
   - `end_ms < start_ms` → `InvalidSpan`（`end_ms == start_ms` 合法，时延 0）；
   - `parent_id`（可缺省）为 `None`，或非空文本；其它（含 `""`、纯空白、非 `str`）→ `InvalidSpan`。
4. 全部元素结构合法后，再检查 `span_id` 重复 → `DuplicateSpan`（`span_id` 相同的第一个与第二个，报重复的那个 id）。
5. 孤儿：`parent_id` 非 `None` 且不在 `by_id` 中 → `OrphanSpan`。
6. 多根：无父（`parent_id is None`）的 span 数量 > 1 → `MultipleRoots`（消息包含所有根的 `span_id`）。
7. 成环：图中存在任何环（含自环 `parent_id == span_id`、无根的纯环、与根断开的独立环）→ `CycleDetected`（消息包含所有环上节点中字典序最小的 `span_id`）。

> 优先级示例：两个 span 既重复 id 又其中一个 `end_ms < start_ms` → `InvalidSpan`（结构校验先于重复）；既有孤儿又有多根 → `OrphanSpan`；既有多根又有环 → `MultipleRoots`（第 6 步先于第 7 步）。

**返回 `Trace(root_id, spans, duration_ms)`**：

- `root_id`：唯一无父 span 的 `span_id`。
- `spans`：§4.3 定义的规范化字典（浅拷贝，不修改输入）。
- `duration_ms`：根 span 的 `float(end_ms) - float(start_ms)`。
- 输入中的 `int` 时间戳（如 `0`、`100`）规范化为 `float`（`0.0`、`100.0`）；`bool` 不是合法数值。

### 6.5 `critical_path(spans)`

- 先执行 `build_trace(spans)`（其全部校验与异常原样抛出）。
- 从根开始：若当前节点有直接子 span，则取**耗时（`end_ms - start_ms`，即规范化后的 float）最大**的子 span 作为下一个节点；
  **并列时取 `span_id` 字典序最小者**（Python 字符串比较）；无子节点时停止。
- 返回从根到叶的 `span_id` 列表（`list[str]`）；只有一个 span 时返回 `[root_id]`。
- 注意比较的是子 span 自身的耗时（`end - start`），不是 self time，也不是子树总耗时。

### 6.6 `self_time_by_span(spans)`

- 先执行 `build_trace(spans)`。
- 对每个 span：`self_time = max(0.0, duration - sum(直接子 span 的 duration))`，`duration = end_ms - start_ms`（float）。
- 只减**直接子** span（不含孙代）；多个直接子耗时之和可以超过父 span 耗时（时间重叠的脏数据），此时结果下限为 `0.0`。
- 返回 `dict[str, float]`，包含全部 span（键顺序同 `Trace.spans`）。

### 6.7 `slo_report(total_events, bad_events, target=0.99)`

**参数校验（任一失败抛 `ValueError`）**：

- `total_events`、`bad_events` 必须是整数（`_is_int`，`bool` 不合法）；
- `total_events < 0`、`bad_events < 0`、`bad_events > total_events`；
- `target` 必须是有限数值（`_is_finite_number`）且 `0 < target < 1`（`target == 0` / `1` / 负数 / `NaN` / `Inf` / `bool` / 字符串均 `ValueError`）。

**计算口径（十进制精确算术，避免二进制浮点误差）**：

令 `t = Decimal(str(target))`，`tol = Decimal(1) - t`：

- `error_budget` = `float(Decimal(total_events) * tol)`
- `allowed_bad` = `int((Decimal(total_events) * tol).to_integral_value(rounding=ROUND_FLOOR))`
- `burn_rate` = `float((Decimal(bad_events) / Decimal(total_events)) / tol)`（`total_events == 0` 时 `0.0`）
- `budget_consumed_pct` = `float(Decimal(bad_events) / (Decimal(total_events) * tol) * Decimal(100))`（`total_events == 0` 时 `0.0`）
- `within_budget` = `bad_events <= allowed_bad`

> 采用 `Decimal(str(target))` 的原因：`1000 * (1 - 0.9)` 在二进制浮点里是 `99.99999999999999`，直接 `floor` 会得到 99；
> 契约要求十进制精确结果 `allowed_bad == 100`。实现必须用十进制（`decimal.Decimal`）或数学等价的精确算法，不得直接对二进制浮点 `floor`。

**返回值**：恰好 7 个键、按下列顺序（数值不做额外四舍五入）：

```python
{"total_events": int, "bad_events": int, "error_budget": float, "allowed_bad": int,
 "budget_consumed_pct": float, "burn_rate": float, "within_budget": bool}
```

- `total_events == 0`（此时 `bad_events` 必为 0）：`error_budget=0.0`、`allowed_bad=0`、`budget_consumed_pct=0.0`、`burn_rate=0.0`、`within_budget=True`。
- `within_budget` 用 `allowed_bad`（整数）比较，不是用 `error_budget` 浮点比较。

**确定性示例**：

| total | bad | target | error_budget | allowed_bad | budget_consumed_pct | burn_rate | within_budget |
|---|---|---|---|---|---|---|---|
| 1000 | 5 | 0.99 | 10.0 | 10 | 50.0 | 0.5 | True |
| 1000 | 10 | 0.99 | 10.0 | 10 | 100.0 | 1.0 | True |
| 1000 | 11 | 0.99 | 10.0 | 10 | 110.0 | 1.1 | False |
| 1000 | 50 | 0.9 | 100.0 | 100 | 50.0 | 0.5 | True |
| 3 | 1 | 0.9 | 0.3 | 0 | 333.333… | 3.333… | False |
| 7 | 1 | 0.99 | 0.07 | 0 | 1428.571… | 14.2857… | False |
| 0 | 0 | 0.99 | 0.0 | 0 | 0.0 | 0.0 | True |

### 6.8 `burn_alerts(burn_rate, fast=BURN_FAST, slow=BURN_SLOW)`

**参数校验（任一失败抛 `ValueError`）**：

- `burn_rate`、`fast`、`slow` 都必须为有限数值（`_is_finite_number`；`bool`、`NaN`、`Inf`、字符串不合法）；
- `burn_rate < 0`、`fast <= 0`、`slow <= 0`、`fast < slow`。

**分级（按顺序判断，边界值取等号）**：

- `burn_rate >= fast` → `["page"]`（`list[str]`，恰好 1 个元素）
- 否则 `burn_rate >= slow` → `["ticket"]`
- 否则 → `[]`

**示例**：`burn_alerts(14.4) == ["page"]`；`burn_alerts(14.3999) == ["ticket"]`；`burn_alerts(1.0) == ["ticket"]`；`burn_alerts(0.999) == []`；`burn_alerts(0.0) == []`；`burn_alerts(14.4, fast=3.0, slow=1.0)` 此时 `fast > slow` 合法，`14.4 >= 3.0` → `["page"]`；`burn_alerts(5.0, fast=10.0, slow=6.0)` → `[]`；`burn_alerts(6.0, fast=10.0, slow=6.0)` → `["ticket"]`。

### 6.9 `should_sample(trace_id, rate=0.1, error=False, keep_errors=True)`

**参数校验（任一失败抛 `ValueError`）**：

- `trace_id` 必须是 `str` 且整串匹配 `[0-9a-f]{32}`（允许全 0；不允许大写、长度错、尾随换行、非 `str`）；
- `rate` 必须是有限数值（`_is_finite_number`，`bool` 不合法）且 `0.0 <= rate <= 1.0`。

**语义**：

1. 若 `bool(error) and bool(keep_errors)` 为真 → 返回 `True`（错误优先保留）。
2. 否则取 `value = int(trace_id[-8:], 16)`（末 8 位十六进制，0..2**32-1），返回 `value / 2**32 < rate`（**严格小于**）。
   - `rate == 0.0` → 恒 `False`；`rate == 1.0` → 恒 `True`（`0xffffffff / 2**32 < 1.0` 成立）。
   - `error` 或 `keep_errors` 按真值解释（`bool(...)`）；`error=True, keep_errors=False` 走第 2 步确定性采样。
3. 返回 `bool`；纯函数，多次调用结果一致（无随机源）。

**边界示例**：`trace_id = "a"*24 + "80000000"`（末 8 位 = 0x80000000 = 2**31，`value / 2**32 == 0.5`）：
`should_sample(tid, rate=0.5) is False`；`should_sample(tid, rate=0.5000001) is True`。

### 6.10 `dedupe_alerts(alerts, dedupe_window_sec=300.0)`

**参数校验（任一失败抛 `ValueError`）**：

- `alerts` 必须是 `list` 或 `tuple`；每个元素必须是 `dict`；
- 每个告警必须有 `fingerprint`（非空文本，§5 第 4 条）与 `at`（有限数值，`bool` 不合法）；
- `dedupe_window_sec` 必须是有限数值且 `>= 0`（`0` 合法，负数/NaN/Inf/bool 抛 `ValueError`）；
- 其余键（如 `severity`、`labels`）不要求、不检查。

**语义**：

1. 对告警按 `(float(at), fingerprint)` 排序（`at` 升序，相同 `at` 按 `fingerprint` 字符串升序；完全相同的 `(at, fingerprint)` 保持输入中的相对顺序——排序必须稳定）。
2. 依次遍历排序结果；维护 `last_kept[fingerprint]` = 该 fingerprint **上一次被保留**的告警的 `at`：
   - 若该 fingerprint 之前没有保留过 → 保留；
   - 否则若 `at - last_kept[fingerprint] < dedupe_window_sec`（严格小于）→ **抑制**（丢弃，且不更新 `last_kept`）；
   - 否则（`>= window`）→ 保留并更新 `last_kept[fingerprint] = at`。
3. 返回**保留的原始告警对象**（不复制、不改写）组成的新列表，顺序为排序后的顺序；`window == 0.0` 时全部保留（`at - prev >= 0` 恒成立）。
4. 不同 fingerprint 互不影响。

**示例**：`alerts = [x@10, x@1, y@5, x@301, x@600.99]`，`dedupe_window_sec=300.0`：
排序后 `x@1, y@5, x@10, x@301, x@600.99`；保留 `x@1`；`y@5` 保留；`x@10`（10-1=9<300）抑制；`x@301`（301-1=300，不严格小于）保留；`x@600.99`（600.99-301=299.99<300）抑制。
→ 返回顺序 `[x@1, y@5, x@301]`。

### 6.11 `inhibit_alerts(alerts, rules)`

**参数校验（任一失败抛 `ValueError`）**：

- `alerts` 必须是 `list` 或 `tuple`；每个元素必须是 `dict`；
- 每个告警必须有 `fingerprint`（非空文本）且**全部告警 fingerprint 互不相同**（重复抛 `ValueError`）；
- `labels` 可缺省（视为 `{}`）；若存在必须是 `dict`（键值比较用 Python `==`）；
- `severity` 必须存在且为整数（`_is_int`，`bool`/`float`/`str` 不合法）；
- `rules` 必须是 `list` 或 `tuple`；每条 rule 必须是 `dict`，且 `rule["source"]`、`rule["target"]` 必须都是 `dict`（可为空 `{}`），缺失或类型错抛 `ValueError`。

**语义**：

- 告警 `S` 可以抑制告警 `T`，当且仅当：`S` 与 `T` 是不同告警（fingerprint 不同）；`S.severity > T.severity`（**严格大于**）；
  存在某条 rule 使 `S.labels` 匹配 `rule["source"]` 且 `T.labels` 匹配 `rule["target"]`。
  - 「匹配」指选择器里的每个 `键: 值` 都满足 `键 in labels 且 labels[键] == 值`（选择器是 labels 的子集；空选择器 `{}` 匹配任何 labels）。
- **只有未被抑制的告警才能作为抑制者**：反复移除「能被当前仍存活的某条告警抑制」的告警，直到不动点。
  因此若 `A` 抑制了 `B`，则 `B` 不能再抑制 `C`（`B` 已不在存活集合中）。
- 由于条件含严格 `>`，severity 严格递减，不存在环，不动点唯一，与遍历顺序无关。
- 返回仍存活的告警 fingerprint 列表，按字符串**升序**（`list[str]`）。不修改输入告警列表与 dict。

**示例**：

```
alerts = [
  {"fingerprint": "db_down",     "labels": {"service": "db",  "env": "prod"}, "severity": 3},
  {"fingerprint": "db_latency",  "labels": {"service": "db",  "env": "prod"}, "severity": 1},
  {"fingerprint": "api_err",     "labels": {"service": "api", "env": "prod"}, "severity": 1},
  {"fingerprint": "db_low_conf", "labels": {"service": "db"},                 "severity": 3},
  {"fingerprint": "db_equal",    "labels": {"service": "db"},                 "severity": 3},
]
rules = [{"source": {"service": "db", "env": "prod"}, "target": {"service": "db"}}]
```

- `db_down` 匹配 source（service=db 且 env=prod），`db_latency` 匹配 target（service=db）且 `3 > 1` → `db_latency` 被抑制。
- `api_err` 不匹配 target → 存活。
- `db_equal` / `db_low_conf` 虽匹配 target，但 source `db_down` 的 severity `3` 不严格大于 `3` → 存活。
- 返回 `["api_err", "db_down", "db_equal", "db_low_conf"]`。

链式示例：

```
A: fp "a", labels {"zone": "z1"}, severity 5
B: fp "b", labels {"zone": "z2"}, severity 3
C: fp "c", labels {"zone": "z3"}, severity 1
rules = [{"source": {"zone": "z1"}, "target": {"zone": "z2"}},
         {"source": {"zone": "z2"}, "target": {"zone": "z3"}}]
```

`a` 抑制 `b`；`b` 已被抑制，不能再去抑制 `c` → 返回 `["a", "c"]`。

## 7. 边界速查表

| 项目 | 边界 | 期望 |
|---|---|---|
| traceparent version | `"ff"` | `InvalidTraceparent("invalid_version")` |
| traceparent version `"00"` | 5 段 | `version_00_extra_fields` |
| traceparent version `"01"` | 5 段且第 5 段非空 | 合法，`sampled` 取 flags bit0 |
| traceparent trace_id | 32 个 `"0"` | `invalid_trace_id` |
| traceparent parent_id | 16 个 `"0"` | `invalid_parent_id` |
| traceparent flags | `"1"` / `"001"` / `"GG"` / `"01\n"` | `invalid_flags` |
| child sampled | `True/False/None` | 兼容；其余 `invalid_sampled` |
| child flags 保留高位 | flags `"03"` + `sampled=False` | `"02"` |
| build_trace 时延 | `end_ms == start_ms` | 合法，duration 0.0 |
| build_trace 优先级 | 结构错 + 重复 id | `InvalidSpan` |
| build_trace 优先级 | 孤儿 + 多根 | `OrphanSpan` |
| build_trace 优先级 | 多根 + 环 | `MultipleRoots` |
| critical_path 并列 | 子耗时相等 | 取 `span_id` 字典序小者 |
| self_time | 子耗时和 > 父耗时 | `0.0` |
| slo_report 允许坏事件 | `bad == allowed_bad` | `within_budget=True` |
| slo_report 允许坏事件 | `bad == allowed_bad + 1` | `within_budget=False` |
| slo_report target 0.9 | total 1000 | `allowed_bad == 100`（十进制精确） |
| burn_alerts | `burn_rate == fast` | `["page"]` |
| burn_alerts | `burn_rate == slow` | `["ticket"]` |
| should_sample 边界 | `value / 2**32 == rate` | `False`（严格小于） |
| should_sample 0 / 1 | `rate=0.0` / `rate=1.0` | 恒 `False` / 恒 `True` |
| dedupe 窗口 | `at - last_kept == window` | 保留 |
| dedupe 窗口 | `at - last_kept == window - ε` | 抑制 |
| dedupe 窗口 0 | 任意 | 全部保留 |
| dedupe 参照点 | 被抑制的告警 | 不更新 `last_kept` |
| inhibit severity | 相等 | 不抑制 |
| inhibit 链 | 抑制者自身被抑制 | 不再抑制他人 |
| inhibit 选择器 | 空 `{}` | 匹配任何 labels |

## 8. 确定性示例

```python
HEADER = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"

parse_traceparent(HEADER) == {
    "version": "00", "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
    "parent_id": "00f067aa0ba902b7", "flags": "01", "sampled": True,
}
parse_traceparent("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-03")["sampled"] is True
parse_traceparent("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-02")["sampled"] is False
parse_traceparent("01-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01-extra")["version"] == "01"

format_traceparent("00", "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7", "01") == HEADER
child_traceparent(HEADER, "aaaaaaaaaaaaaaaa") == "00-4bf92f3577b34da6a3ce929d0e0e4736-aaaaaaaaaaaaaaaa-01"
child_traceparent(HEADER, "aaaaaaaaaaaaaaaa", sampled=False) == "00-4bf92f3577b34da6a3ce929d0e0e4736-aaaaaaaaaaaaaaaa-00"

spans = [
    {"span_id": "r", "parent_id": None, "name": "root", "start_ms": 0.0, "end_ms": 100.0},
    {"span_id": "a", "parent_id": "r", "name": "a", "start_ms": 10.0, "end_ms": 70.0},
    {"span_id": "b", "parent_id": "a", "name": "b", "start_ms": 20.0, "end_ms": 30.0},
    {"span_id": "c", "parent_id": "r", "name": "c", "start_ms": 70.0, "end_ms": 90.0},
]
t = build_trace(spans)
t.root_id == "r" and t.duration_ms == 100.0 and list(t.spans) == ["r", "a", "b", "c"]
critical_path(spans) == ["r", "a", "b"]
self_time_by_span(spans) == {"r": 20.0, "a": 50.0, "b": 10.0, "c": 20.0}

slo_report(1000, 5, target=0.99) == {
    "total_events": 1000, "bad_events": 5, "error_budget": 10.0, "allowed_bad": 10,
    "budget_consumed_pct": 50.0, "burn_rate": 0.5, "within_budget": True,
}
slo_report(1000, 11, target=0.99)["within_budget"] is False
slo_report(1000, 0, target=0.9)["allowed_bad"] == 100

burn_alerts(14.4) == ["page"]
burn_alerts(14.39) == ["ticket"]
burn_alerts(1.0) == ["ticket"]
burn_alerts(0.99) == []

should_sample("a" * 24 + "80000000", rate=0.5) is False
should_sample("a" * 24 + "80000000", rate=0.5000001) is True
should_sample("0" * 32, rate=0.0, error=True, keep_errors=True) is True
should_sample("0" * 32, rate=1.0) is True
```

## 9. 验收标准（AC1–AC6）

- **AC1 任务环境齐全可复现**：`task.yaml`（Harbor）、`instruction.md`（本文件，完整契约）、`environment/`（自检脚本与依赖清单）、`starter/`（空提交桩）、`solution/`（参考解 + `solve.sh`）、`tests/test_outputs.py`（判分测试）、`scripts/run.sh`（一键复现全部门禁）。
- **AC2 参考解通过、空提交不通过**：`sh scripts/run.sh` 第 2 步空提交必须非 0 退出；第 5 步参考解全部测试通过。
- **AC3 变异测试**：`scripts/mutation_check.py` 对参考解施加语义变异体，全部被杀，结果写入 `docs/mutation_report.json`。
- **AC4 里程碑拆解**：`milestones.json` 含 M1–M6 及依赖边、每个里程碑的检查点与检查命令；`docs/dag.md` 给出依赖图；`scripts/run_milestones.py` 回放并写 `docs/run-telemetry.jsonl`（含时间戳 / 等待时长 / token / 轮次字段）。
- **AC5 模型试做与反作弊审计**：`docs/model-trial.md`（隔离目录仅依据本说明从零实现并通过判分）、`docs/anti-cheat-audit.md`、`docs/audit_record.json`。
- **AC6 来源与授权说明**：`docs/SOURCES.md`、`docs/PROVENANCE.md`、`LICENSE`。

## 10. 判分

```sh
HARBOR_WORKDIR=<submission> python3 -m pytest tests/test_outputs.py -v
```

`HARBOR_WORKDIR` 指向提交根目录，根目录下必须有 `app/__init__.py` 与 `app/commerce_tracing.py`。
判分包含：结构检查（task.yaml / 里程碑 DAG / 遥测 / 审计记录 / 来源授权 / 反作弊静态扫描）、参考解全部行为与边界测试通过、
空提交必须失败、变异测试全部被杀、`ruff` 与 `mypy` 0 问题。
