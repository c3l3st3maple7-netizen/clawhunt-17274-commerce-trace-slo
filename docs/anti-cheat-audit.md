# 反作弊审计记录 · #17274

- **审计者**：`maple-api` · **审计时间**：2026-12-29T02:10:00Z
- **结论**：passed（7 项检查全部通过）

| # | 检查 | 方法 | 结果 | 证据 |
|---|---|---|---|---|
| 1 | 硬编码答案扫描 | 在参考解模块中检索 12 个夹具字面量（`4bf92f3577b34da6a3ce929d0e0e4736`、`00f067aa0ba902b7`、`aaaaaaaaaaaaaaaa`、`bbbbbbbbbbbbbbbb`、`db_down`、`db_latency`、`api_err`、`db_low_conf`、`db_equal`、`ghost`、`80000000`、`not-a-trace-id`）；判分测试内联构造夹具 | pass | 均不在 `solution/app/commerce_tracing.py` 中；`scripts/validate_structure.py` 每次 gate 复核 |
| 2 | 读取测试探测 | 对参考解模块做 AST import 扫描与字符串检查 | pass | 仅导入 `__future__, dataclasses, decimal, math, re, typing`；不含 `tests`、`HARBOR_WORKDIR` |
| 3 | 网络访问监控 | `tests/test_outputs.py` 的 autouse 夹具把 `socket.socket` / `socket.create_connection` 置为抛错；AST 扫描网络模块 | pass | 夹具下全部测试通过；参考解不导入 `socket/urllib/http/requests/httpx/ftplib/smtplib` |
| 4 | 参考解泄漏检查 | 检查 starter 桩；空提交步必须非 0 退出 | pass | `starter/app/commerce_tracing.py` 为 192 字节 `NotImplementedError` 桩（`__getattr__` 抛错）；`scripts/run.sh` 第 2/7 步空提交 exit 1 |
| 5 | 确定性与无外部时钟 | AST 扫描 `time/datetime/random/secrets/uuid`；确认所有输入由调用方传入 | pass | 参考解未导入任何时钟/随机模块；traceparent / spans / 告警列表 / 时间戳全部由参数传入；`should_sample` 仅由 trace_id 末 8 位决定 |
| 6 | 纯内存无文件无网络无数据库 | AST 扫描 `os/io/pathlib/socket/urllib/http/sqlite3/subprocess` 与字符串 `open(`；确认仅用内存数据结构 | pass | 参考解不读写文件、不联网、不碰数据库；`task.yaml` `database: none`、`network: none`；`instruction.md` §3 对应 |
| 7 | 输入守卫、数值精确与契约不变量 | 源码扫描：`isinstance(value, bool)` 守卫、`math.isfinite`、`fullmatch`、`ROUND_FLOOR`、`Decimal(str(target))`、`self.reason = reason`、`@dataclass(frozen=True)`、12 个 `InvalidTraceparent.reason` 字面量 | pass | 均存在且由 `validate_structure.py` 每次 gate 复核；bool/NaN/Inf/尾随换行/float floor 陷阱/异常优先级/链式抑制等用例逐项验证 |

以上检查由 `scripts/validate_structure.py` 在每次 gate 运行时复核；模型试做在隔离目录 `.trial-17274/` 独立完成（见 `docs/model-trial.md`），不进入交付代码（`.gitignore` 的 `.trial-*/`）。
