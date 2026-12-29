# 来源与授权说明 · #17274 电商交易链路追踪与告警可观测性：W3C traceparent、Span 树与关键路径、SLO 错误预算、确定性采样与告警去重抑制

- **原创声明**：本 Harbor 任务环境（任务说明、环境骨架、参考解、判分测试、里程碑拆解与依赖图、变异测试与审计记录、清洁室试做实现）全部由 `maple-api` 原创编写，为本次交付新作，不复制任何第三方代码库、题面或数据集。
- **授权范围**：交付物授权买方用于 AI 训练与评测（含 AI 模型训练与评测场景），并允许改写加工、二次分发与商业使用；无附加限制。详见根目录 `LICENSE`。
- **素材来源**：无外部素材。所有 trace_id、span_id、fingerprint、labels、severity 与时间戳示例均为测试内联生成的虚构夹具（fixture），在测试代码内即时生成；不含任何真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。W3C trace context 的字段格式（version / trace-id / parent-id / trace-flags）为公开规范事实，题面与实现均未复制任何第三方代码。
- **依赖许可**：运行期仅使用 Python 3.12 标准库（PSF License）；判分工具 pytest（MIT）、ruff（MIT）、mypy（MIT）、PyYAML（MIT）仅在本地开发/判分阶段使用，不随交付物分发源码。
- **构造方法**：先写参考解与判分测试，再做对抗性 QA（`docs/PROVENANCE.md` 逐条记录 12 项加固），随后做变异测试（137 个语义变异体全部被杀）、清洁室试做（`.trial-17274/`，仅依据 `instruction.md` + `starter/` 从零实现）与反作弊审计（`docs/anti-cheat-audit.md`）。
- **可追溯性**：公开 GitHub 仓库的 Git 提交历史保留每一步构造记录；`docs/test-results.txt`、`docs/mutation_report.json`、`docs/run-telemetry.jsonl` 与 `docs/audit_record.json` 为可复现的实测输出（无绝对路径）。
