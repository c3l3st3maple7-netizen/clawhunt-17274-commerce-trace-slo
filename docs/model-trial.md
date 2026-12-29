# 模型试做记录 · #17274

- **目的**：交付前验证 `instruction.md` 足以让模型从零实现任务并通过判分（AC5）。
- **试做模型**：`claude`（任务作者同系列模型；在隔离目录 `.trial-17274/` 中仅依据 `instruction.md` 与 `starter/` 桩重新实现，不参考 `solution/` 代码）。
- **试做时间**：2026-12-29T02:10:00Z（UTC）。
- **环境**：Python 3.12.16 · 标准库（`re`/`math`/`dataclasses`/`decimal`/`typing`）· 纯内存无数据库 · 无网络（pytest 夹具禁用 socket）。
- **输入**：`instruction.md`（22,727 字符 / 31,073 字节 / 479 行）+ `starter/app/*`（192 字节）；估算 `tokens_in = ceil(chars/4) = 5730`。
- **产出**：`.trial-17274/app/commerce_tracing.py`（372 行，12,401 字符）；估算 `tokens_out = ceil(chars/4) = 3101`。
- **判分（全量）**：`HARBOR_WORKDIR=.trial-17274 python3 -m pytest tests/test_outputs.py -q` → **106 passed in 0.39s**（exit 0，0 failed；含包级 AC 检查与全部行为/边界/对抗测试）。
- **结论**：`instruction.md` 中的 2 个常量、7 个异常的层级与 `InvalidTraceparent.reason` 12 词表及 `str(exc)` 格式、`Trace` 冻结 dataclass 与规范化语义、11 个函数签名/默认值/校验顺序、`Decimal(str(target))` + `ROUND_FLOOR` 的 SLO 口径、去重窗口以「最后保留」为参照的稳定排序、抑制的严格 `>` 与不动点语义、边界速查表与确定性示例足以复现全部判分行为；无需查看参考解。
- **对抗性 QA 暴露的题面缺口（已在试做前修复）**：初版题面仅 4,012 字节的 7 条目标概述，未定义 reason 词表、异常优先级、`Trace.spans` 规范化、十进制 SLO 口径、去重/抑制校验与边界、任何示例 —— 见 `docs/PROVENANCE.md` 第 1–12 项。
- **局部修改记录**：试做实现与参考解相互独立（不同内部命名与结构：`_real_number`/`_real_int`/`_hex_ok`/`_text_ok`、`_check_component`、`_loop_nodes`、`_kids`、`type(v) is int`、`format(..., "02x")`、`survivors` 集合不动点等），首轮全量行为测试即通过，过程中未读取 `solution/`。
- **局限**：不是第三方盲测模型；tokens 为字符数估算（未接真实分词器）。
