#!/usr/bin/env python3
"""Validate the Harbor task package structure, milestone DAG, telemetry, audit record, license notes and anti-cheat invariants."""
from __future__ import annotations

import ast
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TASK_ID = "17274"
MODULE_REL = "app/commerce_tracing.py"
REQUIRED_FILES = (
    "task.yaml", "instruction.md", "milestones.json", "README.md", "pyproject.toml", "LICENSE",
    "starter/app/__init__.py", "starter/app/commerce_tracing.py",
    "solution/solve.sh", "solution/app/__init__.py", "solution/app/commerce_tracing.py",
    "tests/test_outputs.py", "scripts/run.sh", "scripts/validate_structure.py",
    "scripts/mutation_check.py", "scripts/run_milestones.py",
    "environment/README.md", "environment/requirements-dev.txt", "environment/check_env.py",
    "docs/SOURCES.md", "docs/PROVENANCE.md", "docs/audit_record.json", "docs/mutation_report.json",
    "docs/run-telemetry.jsonl", "docs/test-results.txt", "docs/dag.md",
    "docs/model-trial.md", "docs/anti-cheat-audit.md",
    ".github/workflows/ci.yml", ".gitignore",
)
TELEMETRY_FIELDS = ("milestone_id", "timestamp", "started_at", "finished_at",
                    "wait_ms", "tokens_in", "tokens_out", "agent_turns")
REQUIRED_TASK_KEYS = ("id", "name", "format", "difficulty", "task_type", "domain", "instruction",
                      "milestones", "solution", "tests", "entrypoint", "grading")
FORBIDDEN_IMPORTS = {"socket", "urllib", "http", "requests", "httpx", "ftplib", "smtplib",
                     "os", "io", "pathlib", "sqlite3", "subprocess"}
NON_DETERMINISTIC_IMPORTS = {"time", "datetime", "random", "secrets", "uuid"}
LICENSE_KEYWORDS = ("AI", "training", "evaluation", "modify", "redistribute")
FIXTURE_LITERALS = (
    "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7", "aaaaaaaaaaaaaaaa",
    "bbbbbbbbbbbbbbbb", "db_down", "db_latency", "api_err", "db_low_conf", "db_equal",
    "ghost", "80000000", "not-a-trace-id",
)
REASON_CODES = (
    "not_str", "empty", "whitespace", "too_few_parts", "invalid_version", "invalid_trace_id",
    "invalid_parent_id", "invalid_flags", "version_00_extra_fields", "empty_extension",
    "invalid_span_id", "invalid_sampled",
)
INSTRUCTION_PHRASES = (
    "Python 3.12", "无网络", "HARBOR_WORKDIR", "字典序", "确定性", "严格小于", "十进制精确", "AC1",
    "AC2", "AC3", "AC4", "AC5", "AC6",
    "BURN_FAST", "BURN_SLOW", "TracingError", "InvalidTraceparent", "InvalidSpan", "DuplicateSpan",
    "EmptyTrace", "MultipleRoots", "OrphanSpan", "CycleDetected", "Trace",
    "parse_traceparent", "format_traceparent", "child_traceparent", "build_trace",
    "critical_path", "self_time_by_span", "slo_report", "burn_alerts", "should_sample",
    "dedupe_alerts", "inhibit_alerts",
    "root_id", "duration_ms", "error_budget", "allowed_bad", "budget_consumed_pct",
    "burn_rate", "within_budget", "total_events", "bad_events", "trace_id", "parent_id",
    "flags", "sampled", "span_id", "start_ms", "end_ms", "dedupe_window_sec",
    "keep_errors", "fingerprint", "severity", "labels", "source", "target",
    "not_str", "empty", "whitespace", "too_few_parts", "invalid_version", "invalid_trace_id",
    "invalid_parent_id", "invalid_flags", "version_00_extra_fields", "empty_extension",
    "invalid_span_id", "invalid_sampled",
    "def parse_traceparent(header: str) -> dict[str, Any]",
    "def format_traceparent(version: str, trace_id: str, parent_id: str, flags: str) -> str",
    "def child_traceparent(header: str, new_span_id: str, sampled: bool | None = None) -> str",
    "def build_trace(spans: list[dict[str, Any]]) -> Trace",
    "def critical_path(spans: list[dict[str, Any]]) -> list[str]",
    "def self_time_by_span(spans: list[dict[str, Any]]) -> dict[str, float]",
    "def slo_report(total_events: int, bad_events: int, target: float = 0.99) -> dict[str, Any]",
    "def burn_alerts(burn_rate: float, fast: float = BURN_FAST, slow: float = BURN_SLOW) -> list[str]",
    "def should_sample(trace_id: str, rate: float = 0.1, error: bool = False, keep_errors: bool = True) -> bool",
    "def dedupe_alerts(alerts: list[dict[str, Any]], dedupe_window_sec: float = 300.0) -> list[dict[str, Any]]",
    "def inhibit_alerts(alerts: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[str]",
    "class InvalidTraceparent(TracingError)",
    "@dataclass(frozen=True)",
    "ROUND_FLOOR",
)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def main() -> int:
    errors: list[str] = []
    meta = yaml.safe_load((ROOT / "task.yaml").read_text(encoding="utf-8"))
    for key in REQUIRED_TASK_KEYS:
        if key not in meta:
            errors.append(f"task.yaml missing key: {key}")
    if meta.get("format") != "harbor":
        errors.append("format must be harbor")
    if str(meta.get("id")) != TASK_ID:
        errors.append(f"task.yaml id must be {TASK_ID}")
    runtime = meta.get("runtime", {})
    if str(runtime.get("python")) != "3.12":
        errors.append("task.yaml runtime.python must be 3.12")
    if runtime.get("database") != "none":
        errors.append("task.yaml runtime.database must be none")
    if runtime.get("network") != "none":
        errors.append("task.yaml runtime.network must be none")
    packages = [str(p).lower() for p in runtime.get("packages", [])]
    for pkg in ("pytest", "ruff", "mypy", "pyyaml"):
        if pkg not in packages:
            errors.append(f"task.yaml runtime.packages missing {pkg}")
    grading = meta.get("grading", {})
    if grading.get("reference_must_pass") is not True:
        errors.append("task.yaml grading.reference_must_pass must be true")
    if grading.get("empty_must_fail") is not True:
        errors.append("task.yaml grading.empty_must_fail must be true")
    if grading.get("min_kill_rate") != 1.0:
        errors.append("task.yaml grading.min_kill_rate must be 1.0")
    for key in ("instruction", "milestones", "solution", "tests", "entrypoint"):
        if not (ROOT / str(meta.get(key, ""))).exists():
            errors.append(f"referenced file missing: {meta.get(key)}")
    bootstrap = os.environ.get("HARBOR_TELEMETRY_BOOTSTRAP") == "1"
    for rel in REQUIRED_FILES:
        if bootstrap and rel in ("docs/run-telemetry.jsonl", "docs/test-results.txt", "docs/mutation_report.json"):
            continue
        if not (ROOT / rel).exists():
            errors.append(f"required file missing: {rel}")
    instruction_text = (ROOT / "instruction.md").read_text(encoding="utf-8")
    if len(instruction_text) < 15000:
        errors.append("instruction.md shorter than 15000 chars (full contract expected)")
    for phrase in INSTRUCTION_PHRASES:
        if phrase not in instruction_text:
            errors.append(f"instruction.md missing contract phrase: {phrase}")

    ms = json.loads((ROOT / "milestones.json").read_text(encoding="utf-8"))
    nodes = ms.get("milestones", [])
    ids = [n["id"] for n in nodes]
    if len(nodes) < 6:
        errors.append("fewer than 6 milestones")
    if len(set(ids)) != len(ids):
        errors.append("duplicate milestone ids")
    graph = {n["id"]: list(n.get("depends_on", [])) for n in nodes}
    for n in nodes:
        if not n.get("checkpoint"):
            errors.append(f"{n['id']} missing checkpoint")
        if not n.get("check"):
            errors.append(f"{n['id']} missing check command")
        for dep in graph[n["id"]]:
            if dep not in graph:
                errors.append(f"{n['id']} depends on unknown {dep}")
    derived_edges = {(dep, k) for k, deps in graph.items() for dep in deps}
    explicit = ms.get("edges")
    if not isinstance(explicit, list):
        errors.append("milestones.json missing explicit edges list")
    else:
        explicit_edges = {(e.get("from"), e.get("to")) for e in explicit}
        if explicit_edges != derived_edges:
            errors.append("milestones.json edges do not match depends_on")
    indeg = {k: len([d for d in v if d in graph]) for k, v in graph.items()}
    rev: dict[str, list[str]] = {k: [] for k in graph}
    for k, deps in graph.items():
        for d in deps:
            if d in rev:
                rev[d].append(k)
    queue = [k for k, v in indeg.items() if v == 0]
    seen = 0
    while queue:
        cur = queue.pop()
        seen += 1
        for nxt in rev[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if seen != len(graph):
        errors.append("milestone DAG has a cycle")
    tele = ms.get("telemetry", {})
    fields = " ".join(tele.get("fields", [])).lower()
    for need in ("milestone_id", "timestamp", "started_at", "finished_at", "wait_ms", "token"):
        if need not in fields:
            errors.append(f"telemetry fields missing {need}")
    log_path = ROOT / str(tele.get("log_path", ""))
    if not log_path.exists():
        if not bootstrap:
            errors.append(f"telemetry log missing: {tele.get('log_path')}")
    else:
        rows = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not bootstrap and {r.get("milestone_id") for r in rows} != set(ids):
            errors.append("telemetry rows do not cover every milestone")
        for r in rows:
            for field in TELEMETRY_FIELDS:
                if field not in r:
                    errors.append(f"telemetry row {r.get('milestone_id')} missing {field}")
            for field in ("started_at", "finished_at", "timestamp"):
                try:
                    datetime.fromisoformat(str(r.get(field, "")).replace("Z", "+00:00"))
                except ValueError:
                    errors.append(f"telemetry row {r.get('milestone_id')} bad {field}")
            if not isinstance(r.get("exit_code"), int):
                errors.append(f"telemetry row {r.get('milestone_id')} missing exit_code")
    edges = sum(len([d for d in v if d in graph]) for v in graph.values())

    runner = ROOT / "scripts" / "run.sh"
    mode = os.stat(runner).st_mode & 0o777
    if mode != 0o755:
        errors.append(f"scripts/run.sh mode {oct(mode)} != 0o755")
    if not os.access(ROOT / "solution" / "solve.sh", os.X_OK):
        errors.append("solution/solve.sh not executable")

    sources = (ROOT / "docs" / "SOURCES.md").read_text(encoding="utf-8")
    for kw in ("AI 训练", "授权", "许可", "原创", "不含任何真实生产数据"):
        if kw not in sources:
            errors.append(f"SOURCES.md missing keyword: {kw}")
    for stale in ("患者", "租户", "供应商", "sqlite"):
        if stale in sources:
            errors.append(f"SOURCES.md contains unrelated term: {stale}")
    lic = (ROOT / "LICENSE").read_text(encoding="utf-8").lower()
    for kw in LICENSE_KEYWORDS:
        if kw.lower() not in lic:
            errors.append(f"LICENSE missing keyword: {kw}")
    prov = (ROOT / "docs" / "PROVENANCE.md").read_text(encoding="utf-8")
    if TASK_ID not in prov or "原创" not in prov:
        errors.append("PROVENANCE.md missing task id or originality note")

    audit = json.loads((ROOT / "docs" / "audit_record.json").read_text(encoding="utf-8"))
    if audit.get("task_id") != TASK_ID:
        errors.append("audit_record task_id mismatch")
    trial = audit.get("model_trial", {})
    if trial.get("status") != "completed" or trial.get("result") != "passed":
        errors.append("audit_record model_trial not completed/passed")
    if not (isinstance(trial.get("tokens_in"), int) and trial["tokens_in"] > 0):
        errors.append("audit_record model_trial tokens_in missing")
    if not (isinstance(trial.get("tokens_out"), int) and trial["tokens_out"] > 0):
        errors.append("audit_record model_trial tokens_out missing")
    anti = audit.get("anti_cheat", {})
    if anti.get("status") != "passed":
        errors.append("audit_record anti_cheat not passed")
    if len(anti.get("checks", [])) < 7:
        errors.append("audit_record anti_cheat needs >= 7 checks")
    for check in anti.get("checks", []):
        if check.get("result") != "pass":
            errors.append(f"anti_cheat check failed: {check.get('name')}")

    mut_path = ROOT / "docs" / "mutation_report.json"
    mut: dict[str, object] = {}
    if mut_path.exists() and not bootstrap:
        mut = json.loads(mut_path.read_text(encoding="utf-8"))
        if mut.get("task_id") != TASK_ID:
            errors.append("mutation report task_id mismatch")
        if mut.get("mutants", 0) < 80 or mut.get("killed") != mut.get("mutants"):
            errors.append("mutation report does not show all mutants killed (need >= 80)")
        if mut.get("kill_rate") != 1.0:
            errors.append("mutation kill_rate is not 1.0")
        if not str(mut.get("python", "")).startswith("3.12"):
            errors.append("mutation report python is not 3.12")
        for row in mut.get("results", []):
            if row.get("status") != "killed":
                errors.append(f"mutant not killed: {row.get('label')} ({row.get('status')})")
            if not row.get("failed_tests"):
                errors.append(f"mutant has no failing test recorded: {row.get('label')}")
            if not row.get("description"):
                errors.append(f"mutant has no description: {row.get('label')}")
    elif not bootstrap:
        errors.append("docs/mutation_report.json missing")

    sol_path = ROOT / "solution" / MODULE_REL
    sol_text = sol_path.read_text(encoding="utf-8")
    sol_imports = _imports(sol_path)
    if sol_imports & FORBIDDEN_IMPORTS:
        errors.append("solution module imports a network/database/file module that is not allowed")
    if sol_imports & NON_DETERMINISTIC_IMPORTS:
        errors.append("solution module imports a clock/random module (must be deterministic)")
    for allowed in ("math", "re", "dataclasses", "decimal"):
        if allowed not in sol_imports:
            errors.append(f"solution module missing expected import: {allowed}")
    if "tests" in sol_text or "HARBOR_WORKDIR" in sol_text:
        errors.append("solution module references tests/HARBOR_WORKDIR")
    for token in ("isinstance(value, bool)", "math.isfinite", "fullmatch", "ROUND_FLOOR",
                  "self.reason = reason", "@dataclass(frozen=True)",
                  "class InvalidTraceparent(TracingError)", "BURN_FAST: float = 14.4",
                  "BURN_SLOW: float = 1.0", "Decimal(str(target))"):
        if token not in sol_text:
            errors.append(f"solution module lacks guard/contract token: {token}")
    for reason in REASON_CODES:
        if f'InvalidTraceparent("{reason}")' not in sol_text:
            errors.append(f"solution module lacks reason code: {reason}")
    for literal in FIXTURE_LITERALS:
        if literal in sol_text:
            errors.append(f"solution module contains fixture literal: {literal}")
    for marker in ("ghp_", "github_pat_", "AKIA", "-----BEGIN", "PRIVATE KEY"):
        if marker in sol_text:
            errors.append(f"solution module contains credential marker: {marker}")
    stub_path = ROOT / "starter" / MODULE_REL
    stub_text = stub_path.read_text(encoding="utf-8")
    if "NotImplementedError" not in stub_text:
        errors.append("starter stub does not raise NotImplementedError")
    if len(stub_text) > 400:
        errors.append("starter stub looks like a real implementation")
    for sym in ("def parse_traceparent", "def build_trace", "def slo_report", "class Trace"):
        if sym in stub_text:
            errors.append(f"starter stub contains implementation symbol: {sym}")

    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    if "scripts/run.sh" not in ci or "3.12" not in ci or "run_milestones.py" not in ci:
        errors.append("ci.yml must run scripts/run.sh and run_milestones.py on Python 3.12")

    req = (ROOT / "environment" / "requirements-dev.txt").read_text(encoding="utf-8").lower()
    for pkg in ("pytest", "ruff", "mypy", "pyyaml"):
        if pkg not in req:
            errors.append(f"requirements-dev.txt missing {pkg}")

    results_path = ROOT / "docs" / "test-results.txt"
    if results_path.exists() and not bootstrap:
        results_text = results_path.read_text(encoding="utf-8")
        if "ALL GATES PASSED" not in results_text:
            errors.append("docs/test-results.txt has no ALL GATES PASSED marker")
        if "/workspace" in results_text or "bounty-work" in results_text:
            errors.append("docs/test-results.txt contains an absolute workspace path")
        if "FAIL:" in results_text:
            errors.append("docs/test-results.txt contains FAIL:")
    elif not bootstrap:
        errors.append("docs/test-results.txt missing")

    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({
        "ok": True, "task_id": TASK_ID, "milestones": len(nodes), "dag_edges": edges,
        "acyclic": True, "telemetry_rows": len(ids),
        "mutants": mut.get("mutants") if (mut_path.exists() and not bootstrap) else 0,
        "checks": ["task.yaml", "instruction.md", "milestones.json+edges", "telemetry",
                   "run.sh 100755", "SOURCES.md", "LICENSE", "PROVENANCE.md", "audit_record.json",
                   "mutation_report.json", "environment", "ci.yml", "starter-stub",
                   "no-network-or-clock", "bool/NaN guards", "fullmatch", "decimal floor",
                   "reason codes", "fixture-literal-scan"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
